"""REST API router for İSKİ Water Digital Twin & Hydraulic Simulation (/api/v1/water)."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Body, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.cities.registry import DEFAULT_CITY_SLUG, city_registry
from app.core.database import get_db
from app.core.models import Alert, InfraEdge, InfraNode
from app.core.redis_ws import publish_event
from app.core.state_cache import parse_bbox, project_network_payload
from app.modules.water.engine import (
    DISTRICT_DISPLAY_NAMES,
    VALVE_NODE_TYPES,
    WaterSimulationEngine,
    water_engines,
)

router = APIRouter(tags=["water"])


class ValveSimulateRequest(BaseModel):
    valve_id: str = Field(..., min_length=1)
    open_ratio: float = Field(..., ge=0.0, le=1.0)
    district: str | None = Field(default=None)
    city: str | None = Field(default=None)


class BurstSimulateRequest(BaseModel):
    edge_id: str = Field(..., min_length=1)
    active: bool = Field(default=True)
    district: str | None = Field(default=None)
    city: str | None = Field(default=None)


class ResetSimulateRequest(BaseModel):
    district: str | None = Field(default=None)
    city: str | None = Field(default=None)


def _normalize_district(district: str | None, engine: WaterSimulationEngine) -> str:
    val = (district or "all").strip().lower()
    if val not in engine.valid_districts:
        return "all"
    return val


def _district_label(
    city_slug: str,
    district_slug: str,
    engine: WaterSimulationEngine | None = None,
) -> str:
    if engine is not None and district_slug in engine.district_names:
        return engine.district_names[district_slug]
    pack = city_registry.get(city_slug)
    for p in pack.pilots:
        if p.slug == district_slug:
            return p.name
    return DISTRICT_DISPLAY_NAMES.get(district_slug, district_slug.title())


def _serialize_alert(alert: Alert) -> dict[str, Any]:
    return {
        "id": str(alert.id),
        "severity": alert.severity,
        "domain": alert.domain,
        "title": alert.title,
        "message": alert.message,
        "district": alert.district,
        "affected_summary": alert.affected_summary or {},
        "acknowledged": alert.acknowledged,
        "created_at": alert.created_at.isoformat() if alert.created_at else None,
    }


def _format_tr_int(val: int) -> str:
    return f"{val:,}".replace(",", ".")


async def _get_engine(db: AsyncSession, city: str | None = None) -> tuple[str, WaterSimulationEngine]:
    city_slug = city_registry.normalize_slug(city or DEFAULT_CITY_SLUG)
    eng = water_engines.get(city_slug)
    if not eng.is_initialized:
        await eng.initialize(db)
    return city_slug, eng


@router.get("/dams")
async def get_city_dams(
    city: str = Query(default=DEFAULT_CITY_SLUG),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Return major water dams for the requested city with weighted fill %, volumes, and supply."""
    city_slug = city_registry.normalize_slug(city)
    pack = city_registry.get(city_slug)
    stmt = (
        select(
            InfraNode.id,
            InfraNode.name,
            InfraNode.status,
            InfraNode.properties,
            func.ST_X(InfraNode.geom).label("lng"),
            func.ST_Y(InfraNode.geom).label("lat"),
        )
        .where(
            InfraNode.city_slug == city_slug,
            InfraNode.domain == "water",
            InfraNode.node_type == "dam",
        )
        .order_by(InfraNode.name.asc())
    )
    rows = (await db.execute(stmt)).all()

    dams: list[dict[str, Any]] = []
    total_capacity = 0.0
    total_current = 0.0
    total_daily_supply = 0

    if rows:
        for row in rows:
            props = dict(row.properties or {})
            cap = float(props.get("capacity_mcm") or 0.0)
            fill = float(props.get("fill_pct") or 0.0)
            current = float(props.get("current_mcm") or round(cap * fill / 100.0, 2))
            daily = int(props.get("daily_supply_m3") or 0)
            side = str(props.get("side") or "merkez")
            dam_status = "critical" if fill < 40.0 else ("warning" if fill < 60.0 else "normal")
            total_capacity += cap
            total_current += current
            total_daily_supply += daily
            dams.append(
                {
                    "id": str(row.id),
                    "name": row.name,
                    "side": side,
                    "fill_pct": round(fill, 1),
                    "capacity_mcm": round(cap, 2),
                    "current_mcm": round(current, 2),
                    "daily_supply_m3": daily,
                    "status": dam_status,
                    "lng": round(float(row.lng), 5),
                    "lat": round(float(row.lat), 5),
                }
            )
    else:
        for d in pack.dams:
            cap = float(d.get("capacity_mcm") or 0.0)
            fill = float(d.get("fill_pct") or 0.0)
            current = round(cap * fill / 100.0, 2)
            daily = int(d.get("daily_supply_m3") or 0)
            dam_status = "critical" if fill < 40.0 else ("warning" if fill < 60.0 else "normal")
            total_capacity += cap
            total_current += current
            total_daily_supply += daily
            dams.append(
                {
                    "id": str(d["id"]),
                    "name": d["name"],
                    "side": str(d.get("side") or "merkez"),
                    "fill_pct": round(fill, 1),
                    "capacity_mcm": round(cap, 2),
                    "current_mcm": current,
                    "daily_supply_m3": daily,
                    "status": dam_status,
                    "lng": round(float(d["lng"]), 5),
                    "lat": round(float(d["lat"]), 5),
                }
            )

    dams.sort(key=lambda d: -d["capacity_mcm"])
    weighted_fill = round((total_current / total_capacity) * 100.0, 1) if total_capacity > 0 else 0.0

    return {
        "city": city_slug,
        "weighted_fill_pct": weighted_fill,
        "total_capacity_mcm": round(total_capacity, 2),
        "current_volume_mcm": round(total_current, 2),
        "daily_supply_m3": total_daily_supply,
        "dams": dams,
    }


@router.get("/network")
async def get_water_network(
    district: str = Query(default="all"),
    city: str = Query(default=DEFAULT_CITY_SLUG),
    lod: int = Query(default=2, ge=0, le=2),
    bbox: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Return real-time hydraulic state of city water networks with LOD & BBox culling."""
    city_slug, eng = await _get_engine(db, city)
    district_filter = _normalize_district(district, eng)
    full_res = eng.compute_state(district=district_filter)
    projected = project_network_payload(
        full_res,
        domain="water",
        lod=lod,
        bbox=parse_bbox(bbox),
        state_version=eng.state_version,
    )
    projected["city"] = city_slug
    return projected


@router.post("/simulate/valve")
async def simulate_valve_operation(
    payload: ValveSimulateRequest,
    city: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Set a valve's open_ratio (0.0..1.0), recompute hydraulics, persist, alert, and broadcast."""
    city_slug, eng = await _get_engine(db, payload.city or city)
    response_district = _normalize_district(payload.district, eng)

    node_meta = eng.get_node(payload.valve_id)
    if node_meta is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Water node '{payload.valve_id}' not found in '{city_slug}'.",
        )
    if node_meta["node_type"] not in VALVE_NODE_TYPES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Node '{node_meta['name']}' (type={node_meta['node_type']}) is not a controllable valve.",
        )

    open_ratio = eng.set_valve_open_ratio(payload.valve_id, payload.open_ratio)

    try:
        node_uuid = uuid.UUID(payload.valve_id)
        db_node = await db.get(InfraNode, node_uuid)
        if db_node is not None:
            db_node.status = (
                "closed" if open_ratio <= 0.0 else ("throttled" if open_ratio < 0.99 else "operational")
            )
            props = dict(db_node.properties or {})
            props["open_ratio"] = open_ratio
            db_node.properties = props
    except ValueError:
        pass

    valve_district = node_meta["district_slug"]
    district_result = eng.compute_state(district=valve_district)
    response_result = (
        district_result
        if response_district == valve_district
        else eng.compute_state(district=response_district)
    )
    response_result["city"] = city_slug

    created_alert: Alert | None = None
    d_summary = district_result["summary"]
    if open_ratio < 0.99 and d_summary["affected_population"] > 0:
        has_no_water = any(
            nh["impact_level"] == "no_water" for nh in district_result["affected_neighborhoods"]
        )
        hospitals = [
            f["name"]
            for f in district_result["affected_facilities"]
            if f["domain"] == "health" or "hospital" in f["facility_type"]
        ]
        nh_names = [nh["name"] for nh in district_result["affected_neighborhoods"]]
        severity = "critical" if (has_no_water or len(hospitals) > 0) else "warning"
        district_label = _district_label(city_slug, valve_district, eng)

        action_tr = "Kapatıldı" if open_ratio <= 0.0 else f"%{int(round(open_ratio * 100))} Kısıldı"
        title = f"{district_label}: {node_meta['name']} {action_tr}"

        nh_preview = ", ".join(nh_names[:4]) + (" vd." if len(nh_names) > 4 else "")
        pop_fmt = _format_tr_int(d_summary["affected_population"])
        msg_parts = [
            f"{node_meta['name']} {'kapatıldı' if open_ratio <= 0.0 else f'%{int(round(open_ratio * 100))} açıklığa kısıldı'}.",
            f"Etkilenen mahalleler ({len(nh_names)}): {nh_preview}.",
            f"Tahmini etkilenen nüfus: {pop_fmt} kişi.",
        ]
        if hospitals:
            msg_parts.append(f"Etkilenen hastaneler: {', '.join(hospitals)}.")

        created_alert = Alert(
            city_slug=city_slug,
            severity=severity,
            domain="water",
            title=title[:200],
            message=" ".join(msg_parts),
            district=district_label,
            affected_summary={
                "city": city_slug,
                "valve_id": payload.valve_id,
                "valve_name": node_meta["name"],
                "open_ratio": open_ratio,
                "affected_population": d_summary["affected_population"],
                "affected_neighborhoods": nh_names,
                "affected_hospitals": hospitals,
                "flow_loss_ls": d_summary["flow_loss_ls"],
            },
            acknowledged=False,
        )
        db.add(created_alert)

    await db.commit()
    if created_alert is not None:
        await db.refresh(created_alert)

    await eng.sync_state_to_redis()

    if created_alert is not None:
        await publish_event("alerts.new", {**_serialize_alert(created_alert), "city": city_slug}, domain="water")

    await publish_event(
        "sim.state",
        {
            "city": city_slug,
            "domain": "water",
            "action": "valve",
            "valve_id": payload.valve_id,
            "valve_name": node_meta["name"],
            "open_ratio": open_ratio,
            "district": response_district,
            "summary": response_result["summary"],
        },
        domain="water",
    )

    return response_result


@router.post("/simulate/burst")
async def simulate_pipe_burst(
    payload: BurstSimulateRequest,
    city: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Toggle a simulated pipe burst on a water edge, persist, alert, and broadcast."""
    city_slug, eng = await _get_engine(db, payload.city or city)
    response_district = _normalize_district(payload.district, eng)

    edge_meta = eng.get_edge(payload.edge_id)
    if edge_meta is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Water pipe edge '{payload.edge_id}' not found in '{city_slug}'.",
        )

    eng.set_burst_edge(payload.edge_id, payload.active)

    try:
        edge_uuid = uuid.UUID(payload.edge_id)
        db_edge = await db.get(InfraEdge, edge_uuid)
        if db_edge is not None:
            db_edge.status = "burst" if payload.active else "operational"
    except ValueError:
        pass

    edge_district = edge_meta["district_slug"]
    district_result = eng.compute_state(district=edge_district)
    response_result = (
        district_result
        if response_district == edge_district
        else eng.compute_state(district=response_district)
    )
    response_result["city"] = city_slug

    created_alert: Alert | None = None
    if payload.active:
        d_summary = district_result["summary"]
        district_label = _district_label(city_slug, edge_district, eng)
        nh_names = [nh["name"] for nh in district_result["affected_neighborhoods"]]
        hospitals = [
            f["name"]
            for f in district_result["affected_facilities"]
            if f["domain"] == "health" or "hospital" in f["facility_type"]
        ]
        nh_preview = ", ".join(nh_names[:4]) + (" vd." if len(nh_names) > 4 else "")
        pop_fmt = _format_tr_int(d_summary["affected_population"])

        msg_parts = [
            f"{edge_meta['street_name']} üzerindeki Ø{edge_meta['diameter_mm']}mm '{edge_meta['name']}' hattında ani boru patlaması simüle edildi.",
            f"Tahmini su kaybı: {d_summary['flow_loss_ls']} L/sn.",
        ]
        if nh_names:
            msg_parts.append(f"Etkilenen mahalleler: {nh_preview} ({pop_fmt} kişi).")
        if hospitals:
            msg_parts.append(f"Kritik sağlık tesisleri etkilendi: {', '.join(hospitals)}.")

        created_alert = Alert(
            city_slug=city_slug,
            severity="critical",
            domain="water",
            title=f"ACİL BORU PATLAMASI · {district_label} ({edge_meta['street_name']})"[:200],
            message=" ".join(msg_parts),
            district=district_label,
            affected_summary={
                "city": city_slug,
                "edge_id": payload.edge_id,
                "edge_name": edge_meta["name"],
                "street_name": edge_meta["street_name"],
                "diameter_mm": edge_meta["diameter_mm"],
                "affected_population": d_summary["affected_population"],
                "affected_neighborhoods": nh_names,
                "affected_hospitals": hospitals,
                "flow_loss_ls": d_summary["flow_loss_ls"],
            },
            acknowledged=False,
        )
        db.add(created_alert)

    await db.commit()
    if created_alert is not None:
        await db.refresh(created_alert)

    await eng.sync_state_to_redis()

    if created_alert is not None:
        await publish_event("alerts.new", {**_serialize_alert(created_alert), "city": city_slug}, domain="water")

    await publish_event(
        "sim.state",
        {
            "city": city_slug,
            "domain": "water",
            "action": "burst",
            "edge_id": payload.edge_id,
            "edge_name": edge_meta["name"],
            "active": payload.active,
            "district": response_district,
            "summary": response_result["summary"],
        },
        domain="water",
    )

    return response_result


@router.post("/simulate/reset")
async def reset_water_simulation(
    payload: ResetSimulateRequest | None = Body(default=None),
    city: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Reset valves to 100% open and clear simulated pipe bursts (all or single district)."""
    city_slug, eng = await _get_engine(db, (payload.city if payload else None) or city)
    target_district = _normalize_district(payload.district if payload else None, eng)

    reset_valve_ids, cleared_burst_ids = eng.reset_state(district=target_district)

    if reset_valve_ids:
        valve_uuids = [uuid.UUID(vid) for vid in reset_valve_ids]
        db_nodes = (
            await db.scalars(select(InfraNode).where(InfraNode.id.in_(valve_uuids)))
        ).all()
        for node in db_nodes:
            node.status = "operational"
            props = dict(node.properties or {})
            props["open_ratio"] = 1.0
            node.properties = props

    if cleared_burst_ids:
        edge_uuids = [uuid.UUID(eid) for eid in cleared_burst_ids]
        db_edges = (
            await db.scalars(select(InfraEdge).where(InfraEdge.id.in_(edge_uuids)))
        ).all()
        for edge in db_edges:
            edge.status = "operational"

    await db.commit()
    await eng.sync_state_to_redis()

    result = eng.compute_state(district=target_district)
    result["city"] = city_slug

    await publish_event(
        "sim.state",
        {
            "city": city_slug,
            "domain": "water",
            "action": "reset",
            "district": target_district,
            "summary": result["summary"],
        },
        domain="water",
    )

    return result

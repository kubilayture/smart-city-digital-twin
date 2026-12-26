"""REST API router for İBB Mobilite Traffic & Roadwork Diversion Simulation (/api/v1/traffic)."""

from __future__ import annotations

import uuid
from typing import Any, Literal

from fastapi import APIRouter, Body, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.cities.registry import DEFAULT_CITY_SLUG, city_registry
from app.core.database import get_db
from app.core.models import Alert, InfraEdge
from app.core.redis_ws import publish_event
from app.core.state_cache import parse_bbox, project_network_payload
from app.modules.traffic.engine import (
    DISTRICT_DISPLAY_NAMES,
    INCIDENT_STATUS_MAP,
    MAX_DEMAND_MULTIPLIER,
    MIN_DEMAND_MULTIPLIER,
    TrafficSimulationEngine,
    traffic_engines,
)

router = APIRouter(tags=["traffic"])

INCIDENT_LABELS_TR: dict[str, str] = {
    "closure": "Tamamen Kapatıldı",
    "roadwork": "Yol Çalışması Başlatıldı",
    "accident": "Trafik Kazası Bildirildi",
}


class IncidentSimulateRequest(BaseModel):
    edge_id: str = Field(..., min_length=1)
    incident_type: Literal["roadwork", "closure", "accident", "clear"]
    capacity_factor: float | None = Field(default=None, ge=0.0, le=1.0)
    district: str | None = Field(default=None)
    city: str | None = Field(default=None)


class DemandSimulateRequest(BaseModel):
    demand_multiplier: float = Field(
        ..., ge=MIN_DEMAND_MULTIPLIER, le=MAX_DEMAND_MULTIPLIER
    )
    district: str | None = Field(default=None)
    city: str | None = Field(default=None)


class ResetSimulateRequest(BaseModel):
    district: str | None = Field(default=None)
    city: str | None = Field(default=None)


def _normalize_district(district: str | None, engine: TrafficSimulationEngine) -> str:
    val = (district or "all").strip().lower()
    if val not in engine.valid_districts:
        return "all"
    return val


def _district_label(
    city_slug: str,
    district_slug: str,
    engine: TrafficSimulationEngine | None = None,
) -> str:
    if engine is not None and district_slug in engine.districts:
        return str(engine.districts[district_slug]["name"])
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


def _format_tr_int(val: int | float) -> str:
    return f"{int(round(val)):,}".replace(",", ".")


async def _get_engine(db: AsyncSession, city: str | None = None) -> tuple[str, TrafficSimulationEngine]:
    city_slug = city_registry.normalize_slug(city or DEFAULT_CITY_SLUG)
    eng = traffic_engines.get(city_slug)
    if not eng.is_initialized:
        await eng.initialize(db)
    return city_slug, eng


@router.get("/network")
async def get_traffic_network(
    district: str = Query(default="all"),
    city: str = Query(default=DEFAULT_CITY_SLUG),
    lod: int = Query(default=2, ge=0, le=2),
    bbox: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Return real-time BPR traffic flow, diversions, gridlocked streets, and transit corridors."""
    city_slug, eng = await _get_engine(db, city)
    district_filter = _normalize_district(district, eng)
    full_res = eng.compute_state(district=district_filter)
    res = project_network_payload(
        full_res,
        domain="traffic",
        lod=lod,
        bbox=parse_bbox(bbox),
        state_version=eng.state_version,
    )
    res["city"] = city_slug
    return res


@router.post("/simulate/incident")
async def simulate_road_incident(
    payload: IncidentSimulateRequest,
    city: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Apply or clear a road closure/roadwork/accident, recompute diversions, persist, alert, and broadcast."""
    city_slug, eng = await _get_engine(db, payload.city or city)
    response_district = _normalize_district(payload.district, eng)

    edge_meta = eng.get_edge(payload.edge_id)
    if edge_meta is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Traffic road edge '{payload.edge_id}' not found in '{city_slug}'.",
        )

    incident_entry = eng.set_incident(
        payload.edge_id,
        payload.incident_type,
        payload.capacity_factor,
    )

    try:
        edge_uuid = uuid.UUID(payload.edge_id)
        db_edge = await db.get(InfraEdge, edge_uuid)
        if db_edge is not None:
            props = dict(db_edge.properties or {})
            if incident_entry is None:
                db_edge.status = "operational"
                props.pop("incident_type", None)
                props.pop("capacity_factor", None)
            else:
                db_edge.status = INCIDENT_STATUS_MAP[incident_entry["incident_type"]]
                props["incident_type"] = incident_entry["incident_type"]
                props["capacity_factor"] = incident_entry["capacity_factor"]
            db_edge.properties = props
    except ValueError:
        pass

    edge_district = edge_meta["district_slug"]
    district_result = eng.compute_state(district=edge_district)
    response_result = dict(
        district_result
        if response_district == edge_district
        else eng.compute_state(district=response_district)
    )
    response_result["city"] = city_slug

    created_alert: Alert | None = None
    if incident_entry is not None:
        district_label = _district_label(city_slug, edge_district, eng)
        inc_type = incident_entry["incident_type"]
        inc_info = next(
            (i for i in district_result["active_incidents"] if i["edge_id"] == payload.edge_id),
            None,
        )
        displaced_vph = int(round(inc_info["displaced_vph"])) if inc_info else 0
        gridlocked_list = district_result["gridlocked_streets"]
        top_gridlocked = [s["road_name"] for s in gridlocked_list[:3]]
        severity = (
            "critical"
            if (len(gridlocked_list) > 0 or inc_type == "closure")
            else "warning"
        )

        action_label = INCIDENT_LABELS_TR.get(inc_type, "Trafik Olayı")
        title = f"{district_label}: {edge_meta['road_name']} · {action_label}"[:200]

        cap_loss_pct = int(round((1.0 - incident_entry["capacity_factor"]) * 100.0))
        msg_parts = [
            f"{edge_meta['road_name']} üzerinde %{cap_loss_pct} kapasite kaybıyla {action_label.lower()}.",
            f"Saatte yaklaşık {_format_tr_int(displaced_vph)} araç alternatif güzergâhlara yönlendiriliyor.",
        ]
        if top_gridlocked:
            msg_parts.append(
                f"Kilitlenen / yoğunlaşan alternatif caddeler: {', '.join(top_gridlocked)}."
            )

        created_alert = Alert(
            city_slug=city_slug,
            severity=severity,
            domain="traffic",
            title=title,
            message=" ".join(msg_parts),
            district=district_label,
            affected_summary={
                "city": city_slug,
                "edge_id": payload.edge_id,
                "road_name": edge_meta["road_name"],
                "incident_type": inc_type,
                "capacity_factor": incident_entry["capacity_factor"],
                "displaced_vph": displaced_vph,
                "gridlocked_streets": top_gridlocked,
                "congestion_index": district_result["summary"]["congestion_index"],
            },
            acknowledged=False,
        )
        db.add(created_alert)

    await db.commit()
    if created_alert is not None:
        await db.refresh(created_alert)

    await eng.sync_state_to_redis()

    if created_alert is not None:
        await publish_event("alerts.new", {**_serialize_alert(created_alert), "city": city_slug}, domain="traffic")

    await publish_event(
        "sim.state",
        {
            "city": city_slug,
            "domain": "traffic",
            "action": "incident",
            "edge_id": payload.edge_id,
            "road_name": edge_meta["road_name"],
            "incident_type": payload.incident_type,
            "district": response_district,
            "summary": response_result["summary"],
        },
        domain="traffic",
    )

    return response_result


@router.post("/simulate/demand")
async def simulate_traffic_demand(
    payload: DemandSimulateRequest,
    city: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Adjust traffic demand multiplier (0.7..1.6), recompute BPR speeds, sync Redis, and broadcast."""
    city_slug, eng = await _get_engine(db, payload.city or city)
    response_district = _normalize_district(payload.district, eng)

    multiplier = eng.set_demand_multiplier(payload.demand_multiplier)
    await eng.sync_state_to_redis()

    result = dict(eng.compute_state(district=response_district))
    result["city"] = city_slug

    await publish_event(
        "sim.state",
        {
            "city": city_slug,
            "domain": "traffic",
            "action": "demand",
            "demand_multiplier": multiplier,
            "district": response_district,
            "summary": result["summary"],
        },
        domain="traffic",
    )

    return result


@router.post("/simulate/reset")
async def reset_traffic_simulation(
    payload: ResetSimulateRequest | None = Body(default=None),
    city: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Clear simulated traffic incidents and reset demand multiplier to 1.0."""
    city_slug, eng = await _get_engine(db, (payload.city if payload else None) or city)
    target_district = _normalize_district(payload.district if payload else None, eng)

    cleared_edge_ids = eng.reset_state(district=target_district)

    if cleared_edge_ids:
        edge_uuids = [uuid.UUID(eid) for eid in cleared_edge_ids]
        db_edges = (
            await db.scalars(select(InfraEdge).where(InfraEdge.id.in_(edge_uuids)))
        ).all()
        for edge in db_edges:
            edge.status = "operational"
            props = dict(edge.properties or {})
            props.pop("incident_type", None)
            props.pop("capacity_factor", None)
            edge.properties = props

    await db.commit()
    await eng.sync_state_to_redis()

    result = dict(eng.compute_state(district=target_district))
    result["city"] = city_slug

    await publish_event(
        "sim.state",
        {
            "city": city_slug,
            "domain": "traffic",
            "action": "reset",
            "district": target_district,
            "summary": result["summary"],
        },
        domain="traffic",
    )

    return result

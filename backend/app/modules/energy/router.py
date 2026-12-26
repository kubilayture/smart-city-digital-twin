"""REST API router for Istanbul Power Grid, Substation Outage & Load-Transfer Simulation (/api/v1/energy)."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Body, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.cities.registry import DEFAULT_CITY_SLUG, city_registry
from app.core.database import get_db
from app.core.models import Alert, InfraNode
from app.core.redis_ws import publish_event
from app.core.state_cache import parse_bbox, project_network_payload
from app.modules.energy.engine import (
    DISTRICT_DISPLAY_NAMES,
    MAX_LOAD_MULTIPLIER,
    MIN_LOAD_MULTIPLIER,
    EnergySimulationEngine,
    energy_engines,
)

router = APIRouter(tags=["energy"])


class FaultSimulateRequest(BaseModel):
    node_id: str = Field(..., min_length=1)
    faulted: bool = Field(default=True)
    district: str | None = Field(default=None)
    city: str | None = Field(default=None)


class PeakLoadSimulateRequest(BaseModel):
    load_multiplier: float = Field(
        ..., ge=MIN_LOAD_MULTIPLIER, le=MAX_LOAD_MULTIPLIER
    )
    auto_load_transfer: bool | None = Field(default=None)
    district: str | None = Field(default=None)
    city: str | None = Field(default=None)


class ResetSimulateRequest(BaseModel):
    district: str | None = Field(default=None)
    city: str | None = Field(default=None)


def _normalize_district(district: str | None, engine: EnergySimulationEngine) -> str:
    val = (district or "all").strip().lower()
    if val not in engine.valid_districts:
        return "all"
    return val


def _district_label(
    city_slug: str,
    district_slug: str,
    engine: EnergySimulationEngine | None = None,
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


def _format_tr_int(val: int | float) -> str:
    return f"{int(round(val)):,}".replace(",", ".")


async def _get_engine(db: AsyncSession, city: str | None = None) -> tuple[str, EnergySimulationEngine]:
    city_slug = city_registry.normalize_slug(city or DEFAULT_CITY_SLUG)
    eng = energy_engines.get(city_slug)
    if not eng.is_initialized:
        await eng.initialize(db)
    return city_slug, eng


@router.get("/network")
async def get_energy_network(
    district: str = Query(default="all"),
    city: str = Query(default=DEFAULT_CITY_SLUG),
    lod: int = Query(default=2, ge=0, le=2),
    bbox: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Return real-time power grid state, load transfers, generation mix, and outage impacts."""
    city_slug, eng = await _get_engine(db, city)
    district_filter = _normalize_district(district, eng)
    full_res = eng.compute_state(district_filter=district_filter)
    projected = project_network_payload(
        full_res,
        domain="energy",
        lod=lod,
        bbox=parse_bbox(bbox),
        state_version=eng.state_version,
    )
    projected["city"] = city_slug
    return projected


@router.post("/simulate/fault")
async def simulate_node_fault(
    payload: FaultSimulateRequest,
    city: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Trip or restore a 154kV substation or 34.5kV transformer, persist, alert, and broadcast."""
    city_slug, eng = await _get_engine(db, payload.city or city)
    response_district = _normalize_district(payload.district, eng)

    node_meta = eng.get_node(payload.node_id)
    if node_meta is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Energy node '{payload.node_id}' not found in '{city_slug}'.",
        )

    is_faulted = eng.set_node_fault(payload.node_id, payload.faulted)

    try:
        node_uuid = uuid.UUID(payload.node_id)
        db_node = await db.get(InfraNode, node_uuid)
        if db_node is not None:
            db_node.status = "fault" if is_faulted else "operational"
    except ValueError:
        pass

    node_district = node_meta["district_slug"]
    district_result = eng.compute_state(district_filter=node_district)
    response_result = (
        district_result
        if response_district == node_district
        else eng.compute_state(district_filter=response_district)
    )

    created_alert: Alert | None = None
    if is_faulted:
        d_summary = district_result["summary"]
        district_label = _district_label(city_slug, node_district, eng)
        blackout_nhs = [
            nh["name"]
            for nh in district_result["affected_neighborhoods"]
            if nh["impact_level"] == "blackout"
        ]
        rescued_nhs = [
            nh["name"]
            for nh in district_result["affected_neighborhoods"]
            if nh["impact_level"] == "backup_powered"
        ]
        gen_hospitals = [
            f["name"]
            for f in district_result["affected_facilities"]
            if f["generator_active"]
        ]
        severity = (
            "critical"
            if (len(blackout_nhs) > 0 or len(gen_hospitals) > 0)
            else "warning"
        )

        node_kind = (
            "154kV Trafo Merkezi"
            if node_meta["node_type"] == "main_substation"
            else "34.5kV Dağıtım Trafosu"
        )
        title = f"{district_label}: {node_meta['name']} Devre Dışı"[:200]

        msg_parts = [
            f"{node_meta['name']} ({node_kind}) arıza nedeniyle devre dışı kaldı.",
        ]
        if blackout_nhs:
            nh_preview = ", ".join(blackout_nhs[:4]) + (" vd." if len(blackout_nhs) > 4 else "")
            msg_parts.append(
                f"Enerji kesintisi yaşayan mahalleler ({len(blackout_nhs)}): {nh_preview} "
                f"({_format_tr_int(d_summary['affected_population'])} kişi, {d_summary['shed_mw']} MW kesinti)."
            )
        if rescued_nhs:
            msg_parts.append(
                f"Yedek fider (otomatik yük aktarımı) ile beslenen bölgeler: {', '.join(rescued_nhs)}."
            )
        if gen_hospitals:
            msg_parts.append(
                f"Acil jeneratöre geçen hastaneler: {', '.join(gen_hospitals)}."
            )

        created_alert = Alert(
            city_slug=city_slug,
            severity=severity,
            domain="energy",
            title=title,
            message=" ".join(msg_parts),
            district=district_label,
            affected_summary={
                "city": city_slug,
                "node_id": payload.node_id,
                "node_name": node_meta["name"],
                "node_type": node_meta["node_type"],
                "blackout_neighborhoods": blackout_nhs,
                "rescued_neighborhoods": rescued_nhs,
                "generator_hospitals": gen_hospitals,
                "affected_population": d_summary["affected_population"],
                "shed_mw": d_summary["shed_mw"],
                "active_transfers_count": d_summary["active_transfers_count"],
            },
            acknowledged=False,
        )
        db.add(created_alert)

    await db.commit()
    if created_alert is not None:
        await db.refresh(created_alert)

    await eng.sync_state_to_redis()

    if created_alert is not None:
        await publish_event("alerts.new", {**_serialize_alert(created_alert), "city": city_slug}, domain="energy")

    await publish_event(
        "sim.state",
        {
            "city": city_slug,
            "domain": "energy",
            "action": "fault",
            "node_id": payload.node_id,
            "node_name": node_meta["name"],
            "faulted": is_faulted,
            "district": response_district,
            "summary": response_result["summary"],
        },
        domain="energy",
    )

    return response_result


@router.post("/simulate/peak-load")
async def simulate_peak_load(
    payload: PeakLoadSimulateRequest,
    city: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Adjust peak load multiplier (0.7..1.6) and/or auto load transfer toggle, alert if stressed, broadcast."""
    city_slug, eng = await _get_engine(db, payload.city or city)
    response_district = _normalize_district(payload.district, eng)

    multiplier, auto_transfer = eng.set_peak_load(
        payload.load_multiplier,
        payload.auto_load_transfer,
    )
    await eng.sync_state_to_redis()

    result = eng.compute_state(district_filter=response_district)
    summary = result["summary"]

    created_alert: Alert | None = None
    has_blackout = summary["blackout_neighborhoods_count"] > 0
    has_overload = summary["overloaded_count"] > 0
    gen_hospitals = [
        f["name"] for f in result["affected_facilities"] if f["generator_active"]
    ]

    if has_blackout or has_overload:
        city_name = city_registry.get(city_slug).name
        district_label = (
            f"{city_name} Elektrik Şebekesi"
            if response_district == "all"
            else _district_label(city_slug, response_district, eng)
        )
        severity = "critical" if (has_blackout or len(gen_hospitals) > 0) else "warning"
        pct_label = int(round(multiplier * 100))

        if has_blackout:
            title = f"{district_label}: Pik Yük / Yedek Aktarım Kesintisi (%{pct_label})"[:200]
        else:
            title = f"{district_label}: Şebeke Aşırı Yüklenme Uyarısı (%{pct_label})"[:200]

        msg_parts = [
            f"Şebeke talep çarpanı {multiplier:.2f}x (otomatik yük aktarımı: {'Açık' if auto_transfer else 'Kapalı'}) olarak güncellendi.",
            f"Toplam yük {summary['total_load_mw']} MW, aşırı yüklü düğüm sayısı {summary['overloaded_count']}.",
        ]
        if has_blackout:
            msg_parts.append(
                f"{summary['blackout_neighborhoods_count']} mahallede enerji kesintisi "
                f"({_format_tr_int(summary['affected_population'])} kişi, {summary['shed_mw']} MW kesinti)."
            )
        if gen_hospitals:
            msg_parts.append(f"Jeneratör devrede hastaneler: {', '.join(gen_hospitals)}.")

        created_alert = Alert(
            city_slug=city_slug,
            severity=severity,
            domain="energy",
            title=title,
            message=" ".join(msg_parts),
            district=district_label,
            affected_summary={
                "city": city_slug,
                "load_multiplier": multiplier,
                "auto_load_transfer": auto_transfer,
                "overloaded_count": summary["overloaded_count"],
                "blackout_neighborhoods_count": summary["blackout_neighborhoods_count"],
                "affected_population": summary["affected_population"],
                "shed_mw": summary["shed_mw"],
                "generator_hospitals": gen_hospitals,
            },
            acknowledged=False,
        )
        db.add(created_alert)
        await db.commit()
        await db.refresh(created_alert)
        await publish_event("alerts.new", {**_serialize_alert(created_alert), "city": city_slug}, domain="energy")

    await publish_event(
        "sim.state",
        {
            "city": city_slug,
            "domain": "energy",
            "action": "peak_load",
            "load_multiplier": multiplier,
            "auto_load_transfer": auto_transfer,
            "district": response_district,
            "summary": summary,
        },
        domain="energy",
    )

    return result


@router.post("/simulate/reset")
async def reset_energy_simulation(
    payload: ResetSimulateRequest | None = Body(default=None),
    city: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Clear simulated faults, restore load_multiplier=1.0 and auto_load_transfer=True."""
    city_slug, eng = await _get_engine(db, (payload.city if payload else None) or city)
    target_district = _normalize_district(payload.district if payload else None, eng)

    cleared_node_ids = eng.reset_state(district=target_district)

    if cleared_node_ids:
        node_uuids = [uuid.UUID(nid) for nid in cleared_node_ids]
        db_nodes = (
            await db.scalars(select(InfraNode).where(InfraNode.id.in_(node_uuids)))
        ).all()
        for node in db_nodes:
            node.status = "operational"

    await db.commit()
    await eng.sync_state_to_redis()

    result = eng.compute_state(district_filter=target_district)

    await publish_event(
        "sim.state",
        {
            "city": city_slug,
            "domain": "energy",
            "action": "reset",
            "district": target_district,
            "summary": result["summary"],
        },
        domain="energy",
    )

    return result

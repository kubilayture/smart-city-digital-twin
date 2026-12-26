"""REST API router for Istanbul Health Digital Twin, Ambulance Isochrone & ER Surge Diversion (/api/v1/health)."""

from __future__ import annotations

import math
from typing import Any

from fastapi import APIRouter, Body, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.cities.registry import DEFAULT_CITY_SLUG, city_registry
from app.core.database import get_db
from app.core.models import Alert
from app.core.redis_ws import publish_event
from app.core.state_cache import parse_bbox, project_network_payload
from app.modules.health.engine import (
    DISTRICT_DISPLAY_NAMES,
    HealthSimulationEngine,
    health_engines,
)

router = APIRouter(tags=["health"])


class IsochroneSimulateRequest(BaseModel):
    lng: float = Field(..., ge=-180.0, le=180.0, description="Origin longitude")
    lat: float = Field(..., ge=-90.0, le=90.0, description="Origin latitude")
    origin_name: str | None = Field(default=None, max_length=160)
    district: str | None = Field(default=None)
    city: str | None = Field(default=None)


class SurgeSimulateRequest(BaseModel):
    hospital_id: str = Field(..., min_length=1)
    added_patients: int = Field(..., ge=0, le=150)
    district: str | None = Field(default=None)
    city: str | None = Field(default=None)


class ResetSimulateRequest(BaseModel):
    district: str | None = Field(default=None)
    city: str | None = Field(default=None)


def _normalize_district(district: str | None, engine: HealthSimulationEngine) -> str:
    val = (district or "all").strip().lower()
    if val not in engine.valid_districts:
        return "all"
    return val


def _district_label(
    city_slug: str,
    district_slug: str,
    fallback: str | None = None,
    engine: HealthSimulationEngine | None = None,
) -> str:
    if engine is not None and district_slug in engine.districts:
        return str(engine.districts[district_slug]["name"])
    pack = city_registry.get(city_slug)
    for p in pack.pilots:
        if p.slug == district_slug:
            return p.name
    return DISTRICT_DISPLAY_NAMES.get(district_slug, fallback or district_slug.title())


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


async def _get_engine(db: AsyncSession, city: str | None = None) -> tuple[str, HealthSimulationEngine]:
    city_slug = city_registry.normalize_slug(city or DEFAULT_CITY_SLUG)
    eng = health_engines.get(city_slug)
    if not eng.is_initialized:
        await eng.initialize(db)
    return city_slug, eng


@router.get("/network")
async def get_health_network(
    district: str = Query(default="all"),
    city: str = Query(default=DEFAULT_CITY_SLUG),
    lod: int = Query(default=2, ge=0, le=2),
    bbox: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Return real-time hospital ER/ICU state, diversion arcs, active 112 isochrone, and KPIs."""
    city_slug, eng = await _get_engine(db, city)
    district_filter = _normalize_district(district, eng)
    full_res = eng.compute_state(district_filter=district_filter)
    res = project_network_payload(
        full_res,
        domain="health",
        lod=lod,
        bbox=parse_bbox(bbox),
        state_version=eng.state_version,
    )
    res["city"] = city_slug
    return res


@router.post("/simulate/isochrone")
async def simulate_ambulance_isochrone(
    payload: IsochroneSimulateRequest,
    city: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Set active 112 ambulance isochrone origin, sync Redis, broadcast `sim.state`, and return network."""
    if not (math.isfinite(payload.lng) and math.isfinite(payload.lat)):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Origin coordinates must be finite numbers.",
        )

    city_slug, eng = await _get_engine(db, payload.city or city)
    response_district = _normalize_district(payload.district, eng)

    origin = eng.set_isochrone_origin(
        lng=payload.lng,
        lat=payload.lat,
        origin_name=payload.origin_name,
        district_slug=response_district if response_district != "all" else None,
    )
    await eng.sync_state_to_redis()

    result = dict(eng.compute_state(district_filter=response_district))
    result["city"] = city_slug

    await publish_event(
        "sim.state",
        {
            "city": city_slug,
            "domain": "health",
            "action": "isochrone",
            "origin": origin,
            "district": response_district,
            "traffic_speed_factor": result["traffic_speed_factor"],
            "summary": result["summary"],
        },
        domain="health",
    )

    return result


@router.post("/simulate/surge")
async def simulate_er_surge(
    payload: SurgeSimulateRequest,
    city: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Simulate an ER patient surge at a hospital, compute diversions, alert, sync Redis, and broadcast."""
    city_slug, eng = await _get_engine(db, payload.city or city)
    response_district = _normalize_district(payload.district, eng)

    fac_meta = eng.get_facility(payload.hospital_id)
    if fac_meta is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Health facility '{payload.hospital_id}' not found in '{city_slug}'.",
        )

    applied_surge = eng.set_surge(payload.hospital_id, payload.added_patients)

    city_state = eng.compute_state(district_filter="all")
    response_state = dict(
        city_state
        if response_district == "all"
        else eng.compute_state(district_filter=response_district)
    )
    response_state["city"] = city_slug

    hosp_state = next(
        (f for f in city_state["facilities"] if f["id"] == payload.hospital_id),
        None,
    )
    outgoing_arcs = [
        arc
        for arc in city_state["diversion_arcs"]
        if arc["from_hospital_id"] == payload.hospital_id
    ]

    created_alert: Alert | None = None
    if applied_surge > 0 and hosp_state is not None:
        is_diverting = hosp_state["status"] == "diverting"
        severity = "critical" if is_diverting else "warning"
        district_label = _district_label(
            city_slug,
            fac_meta["district_slug"],
            fac_meta.get("district_name"),
            eng,
        )

        if is_diverting:
            title = f"{district_label}: {fac_meta['short_name']} · Acil Hasta Yönlendirmesi Başlatıldı"[:200]
            target_names = [a["to_name"] for a in outgoing_arcs[:3]]
            diverted_total = sum(a["diverted_patients"] for a in outgoing_arcs)
            msg_parts = [
                f"{fac_meta['name']} acil servisine +{applied_surge} ek acil hasta başvurusuyla doluluk %{hosp_state['er_occupancy_pct']:.1f} seviyesine ulaştı.",
                f"Taşan {diverted_total} hasta 112 koordinasyonuyla en yakın uygun hastanelere otomatik yönlendiriliyor.",
            ]
            if target_names:
                msg_parts.append(f"Hedef hastaneler: {', '.join(target_names)}.")
        else:
            title = f"{district_label}: {fac_meta['short_name']} · Acil Servis Yoğunluk Artışı"[:200]
            msg_parts = [
                f"{fac_meta['name']} acil servisine +{applied_surge} ek hasta girişi simüle edildi.",
                f"Güncel acil doluluk oranı %{hosp_state['er_occupancy_pct']:.1f}, kalan boş acil yatak: {hosp_state['er_free_beds']}.",
            ]

        created_alert = Alert(
            city_slug=city_slug,
            severity=severity,
            domain="health",
            title=title,
            message=" ".join(msg_parts),
            district=district_label,
            affected_summary={
                "city": city_slug,
                "hospital_id": payload.hospital_id,
                "hospital_name": fac_meta["name"],
                "added_patients": applied_surge,
                "status": hosp_state["status"],
                "er_occupancy_pct": hosp_state["er_occupancy_pct"],
                "diverted_patients": sum(a["diverted_patients"] for a in outgoing_arcs),
                "diversion_targets": [a["to_name"] for a in outgoing_arcs],
            },
            acknowledged=False,
        )
        db.add(created_alert)
        await db.commit()
        await db.refresh(created_alert)

    await eng.sync_state_to_redis()

    if created_alert is not None:
        await publish_event("alerts.new", {**_serialize_alert(created_alert), "city": city_slug}, domain="health")

    await publish_event(
        "sim.state",
        {
            "city": city_slug,
            "domain": "health",
            "action": "surge",
            "hospital_id": payload.hospital_id,
            "hospital_name": fac_meta["name"],
            "added_patients": applied_surge,
            "district": response_district,
            "summary": response_state["summary"],
        },
        domain="health",
    )

    return response_state


@router.post("/simulate/reset")
async def reset_health_simulation(
    payload: ResetSimulateRequest | None = Body(default=None),
    city: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Clear simulated ER surges and active ambulance isochrone, sync Redis, and broadcast."""
    city_slug, eng = await _get_engine(db, (payload.city if payload else None) or city)
    target_district = _normalize_district(payload.district if payload else None, eng)

    eng.reset_state(district=target_district)
    await eng.sync_state_to_redis()

    result = dict(eng.compute_state(district_filter=target_district))
    result["city"] = city_slug

    await publish_event(
        "sim.state",
        {
            "city": city_slug,
            "domain": "health",
            "action": "reset",
            "district": target_district,
            "summary": result["summary"],
        },
        domain="health",
    )

    return result

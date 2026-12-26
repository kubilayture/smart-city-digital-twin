"""REST API router for Istanbul Education Digital Twin, Facility Placement & Rush-Hour Engine (/api/v1/education)."""

from __future__ import annotations

import math
from typing import Any, Literal

from fastapi import APIRouter, Body, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.cities.registry import DEFAULT_CITY_SLUG, city_registry
from app.core.database import get_db
from app.core.models import Alert
from app.core.redis_ws import publish_event
from app.core.state_cache import parse_bbox, project_network_payload
from app.modules.education.engine import (
    DISTRICT_DISPLAY_NAMES,
    FACILITY_TYPE_DEFAULTS,
    RUSH_HOUR_META,
    EducationSimulationEngine,
    education_engines,
)

router = APIRouter(tags=["education"])


class PlaceFacilityRequest(BaseModel):
    lng: float = Field(..., ge=-180.0, le=180.0, description="Facility longitude")
    lat: float = Field(..., ge=-90.0, le=90.0, description="Facility latitude")
    facility_type: Literal["primary_school", "high_school", "library"] = Field(
        ..., description="Type of new facility to place"
    )
    name: str | None = Field(default=None, max_length=160)
    capacity: int | None = Field(default=None, ge=120, le=3000)
    district: str | None = Field(default=None)
    city: str | None = Field(default=None)


class RushHourRequest(BaseModel):
    mode: Literal["normal", "morning_dropoff", "afternoon_pickup"] = Field(
        ..., description="School shuttle rush-hour mode"
    )
    district: str | None = Field(default=None)
    city: str | None = Field(default=None)


class ResetEducationRequest(BaseModel):
    district: str | None = Field(default=None)
    city: str | None = Field(default=None)


def _normalize_district(district: str | None, engine: EducationSimulationEngine) -> str:
    val = (district or "all").strip().lower()
    if val not in engine.valid_districts:
        return "all"
    return val


def _district_label(
    city_slug: str,
    district_slug: str,
    fallback: str | None = None,
    engine: EducationSimulationEngine | None = None,
) -> str:
    pack = city_registry.get(city_slug)
    if district_slug == "all":
        return f"{pack.name} Geneli"
    if engine is not None and district_slug in engine.districts:
        return str(engine.districts[district_slug]["name"])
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


async def _get_engine(db: AsyncSession, city: str | None = None) -> tuple[str, EducationSimulationEngine]:
    city_slug = city_registry.normalize_slug(city or DEFAULT_CITY_SLUG)
    eng = education_engines.get(city_slug)
    if not eng.is_initialized:
        await eng.initialize(db)
    return city_slug, eng


@router.get("/network")
async def get_education_network(
    district: str = Query(default="all"),
    city: str = Query(default=DEFAULT_CITY_SLUG),
    lod: int = Query(default=2, ge=0, le=2),
    bbox: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Return real-time education facilities, placed schools/libraries, relief arcs, and rush-hour zones."""
    city_slug, eng = await _get_engine(db, city)
    district_filter = _normalize_district(district, eng)
    full_res = eng.compute_state(district_filter=district_filter)
    return project_network_payload(
        full_res,
        domain="education",
        lod=lod,
        bbox=parse_bbox(bbox),
        state_version=eng.state_version,
    )


@router.post("/simulate/place")
async def simulate_place_facility(
    payload: PlaceFacilityRequest,
    city: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Place a new virtual school or library, relieve nearby crowding, alert, sync Redis, and broadcast."""
    if not (math.isfinite(payload.lng) and math.isfinite(payload.lat)):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Facility coordinates must be finite numbers.",
        )

    city_slug, eng = await _get_engine(db, payload.city or city)
    response_district = _normalize_district(payload.district, eng)

    try:
        placed_raw = eng.place_facility(
            lng=payload.lng,
            lat=payload.lat,
            facility_type=payload.facility_type,
            name=payload.name,
            capacity=payload.capacity,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    city_state = eng.compute_state(district_filter="all")
    response_state = (
        city_state
        if response_district == "all"
        else eng.compute_state(district_filter=response_district)
    )

    placed_full = next(
        (p for p in city_state["placed_facilities"] if p["id"] == placed_raw["id"]),
        placed_raw,
    )
    related_arcs = [
        arc for arc in city_state["relief_arcs"] if arc["to_placed_id"] == placed_raw["id"]
    ]

    district_label = _district_label(
        city_slug,
        placed_full["district_slug"],
        placed_full.get("district_name"),
        eng,
    )
    type_label = FACILITY_TYPE_DEFAULTS[payload.facility_type]["label_tr"]

    title = f"{district_label}: Yeni {type_label} Planlaması · {placed_full['name']}"[:200]
    relieved_students = int(placed_full.get("relieved_students") or 0)
    covered_pop = int(placed_full.get("covered_population") or 0)
    covered_students = int(placed_full.get("covered_students") or 0)

    if relieved_students > 0 and related_arcs:
        relieved_names = [a["from_short_name"] for a in related_arcs[:3]]
        msg = (
            f"{placed_full['neighborhood']} ({district_label}) bölgesine {placed_full['student_capacity']} "
            f"kapasiteli {placed_full['name']} yerleştirildi. Hizmet alanı içinde ~{covered_pop:,} nüfus "
            f"(~{covered_students:,} öğrenci) kapsandı ve {len(related_arcs)} yoğun okulun yükü toplam "
            f"{relieved_students} öğrenci azaltıldı ({', '.join(relieved_names)})."
        )
    else:
        target_group = "okuyucu" if payload.facility_type == "library" else "öğrenci"
        msg = (
            f"{placed_full['neighborhood']} ({district_label}) bölgesine {placed_full['student_capacity']} "
            f"kapasiteli {placed_full['name']} yerleştirildi. {placed_full['walk_radius_m']}m yürüme / "
            f"{placed_full['catchment_radius_m']}m hizmet halkasında ~{covered_pop:,} nüfus ve "
            f"~{covered_students:,} {target_group} kapsama alındı."
        )

    created_alert = Alert(
        city_slug=city_slug,
        severity="info",
        domain="education",
        title=title,
        message=msg,
        district=district_label,
        affected_summary={
            "city": city_slug,
            "placed_id": placed_full["id"],
            "name": placed_full["name"],
            "facility_type": payload.facility_type,
            "neighborhood": placed_full["neighborhood"],
            "student_capacity": placed_full["student_capacity"],
            "covered_population": covered_pop,
            "covered_students": covered_students,
            "relieved_students": relieved_students,
            "relieved_schools": [a["from_name"] for a in related_arcs],
        },
        acknowledged=False,
    )
    db.add(created_alert)
    await db.commit()
    await db.refresh(created_alert)

    await eng.sync_state_to_redis()

    await publish_event("alerts.new", {**_serialize_alert(created_alert), "city": city_slug}, domain="education")
    await publish_event(
        "sim.state",
        {
            "city": city_slug,
            "domain": "education",
            "action": "place",
            "placed_id": placed_full["id"],
            "name": placed_full["name"],
            "facility_type": payload.facility_type,
            "district": response_district,
            "summary": response_state["summary"],
        },
        domain="education",
    )

    return response_state


@router.post("/simulate/rush-hour")
async def simulate_school_rush_hour(
    payload: RushHourRequest,
    city: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Activate/deactivate school shuttle rush-hour mode, alert, sync Redis, and broadcast."""
    city_slug, eng = await _get_engine(db, payload.city or city)
    response_district = _normalize_district(payload.district, eng)

    try:
        mode = eng.set_rush_hour(payload.mode)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    response_state = eng.compute_state(district_filter=response_district)
    summary = response_state["summary"]
    meta = RUSH_HOUR_META[mode]
    district_label = _district_label(city_slug, response_district, engine=eng)

    is_rush = mode != "normal"
    severity = "warning" if is_rush else "info"
    if mode == "morning_dropoff":
        title = f"{district_label}: Okul Servisi Sabah Giriş Yoğunluğu (07:30–09:00)"[:200]
        msg = (
            f"Sabah okul giriş saati simülasyonu etkinleştirildi. {summary['active_shuttle_buses']} "
            f"okul servisi aktif durumda; {len(response_state['school_traffic_zones'])} okul çevresinde "
            f"ortalama +%{summary['school_zone_congestion_added_pct']:.1f} ek trafik yoğunluğu oluştu."
        )
    elif mode == "afternoon_pickup":
        title = f"{district_label}: Okul Servisi Akşam Çıkış Yoğunluğu (15:15–16:45)"[:200]
        msg = (
            f"Akşam okul çıkış saati simülasyonu etkinleştirildi. {summary['active_shuttle_buses']} "
            f"okul servisi bekleme kuyruklarıyla aktif; {len(response_state['school_traffic_zones'])} "
            f"okul bölgesinde ortalama +%{summary['school_zone_congestion_added_pct']:.1f} ek yoğunluk ölçülüyor."
        )
    else:
        title = f"{district_label}: Okul Bölgeleri Normal Trafik Akışına Döndü"[:200]
        msg = (
            f"Okul servis yoğunluğu normal seviyeye indirildi. Aktif servis sayısı "
            f"{summary['active_shuttle_buses']} olarak güncellendi."
        )

    created_alert = Alert(
        city_slug=city_slug,
        severity=severity,
        domain="education",
        title=title,
        message=msg,
        district=district_label,
        affected_summary={
            "city": city_slug,
            "mode": mode,
            "window": meta["window"],
            "active_shuttle_buses": summary["active_shuttle_buses"],
            "school_traffic_zones_count": len(response_state["school_traffic_zones"]),
            "school_zone_congestion_added_pct": summary["school_zone_congestion_added_pct"],
        },
        acknowledged=False,
    )
    db.add(created_alert)
    await db.commit()
    await db.refresh(created_alert)

    await eng.sync_state_to_redis()

    await publish_event("alerts.new", {**_serialize_alert(created_alert), "city": city_slug}, domain="education")
    await publish_event(
        "sim.state",
        {
            "city": city_slug,
            "domain": "education",
            "action": "rush_hour",
            "mode": mode,
            "district": response_district,
            "summary": summary,
        },
        domain="education",
    )

    return response_state


@router.post("/simulate/reset")
async def reset_education_simulation(
    payload: ResetEducationRequest | None = Body(default=None),
    city: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Clear placed virtual facilities and reset school rush-hour mode to normal."""
    city_slug, eng = await _get_engine(db, (payload.city if payload else None) or city)
    target_district = _normalize_district(payload.district if payload else None, eng)

    eng.reset_state(district=target_district)
    await eng.sync_state_to_redis()

    result = eng.compute_state(district_filter=target_district)

    await publish_event(
        "sim.state",
        {
            "city": city_slug,
            "domain": "education",
            "action": "reset",
            "district": target_district,
            "summary": result["summary"],
        },
        domain="education",
    )

    return result

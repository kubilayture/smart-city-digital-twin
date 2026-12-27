"""Application service layer for Education facility placement and school rush-hour operations."""

from __future__ import annotations

import math
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.messaging.alerts import AlertService, alert_service
from app.core.redis_ws import publish_event
from app.core.simulation.runtime import CityRuntime
from app.core.spatial.bbox import parse_bbox
from app.core.spatial.lod import project_network_payload
from app.modules.education.schemas import (
    FACILITY_TYPE_DEFAULTS,
    RUSH_HOUR_META,
    PlaceFacilityRequest,
    RushHourRequest,
)


def get_network(
    runtime: CityRuntime, *, district: str = "all", lod: int = 2, bbox: str | None = None
) -> dict[str, Any]:
    """Return real-time education facilities, placed schools/libraries, relief arcs, and rush-hour zones."""
    eng = runtime.education
    full_res = eng.compute_state(district_filter=runtime.normalize_district(eng, district))
    return project_network_payload(
        full_res, domain="education", lod=lod, bbox=parse_bbox(bbox), state_version=eng.state_version
    )


async def place_facility(
    runtime: CityRuntime, db: AsyncSession, payload: PlaceFacilityRequest, *, alerts: AlertService = alert_service
) -> dict[str, Any]:
    """Place a virtual school or library under per-city lock with RAM/DB rollback safety."""
    if not (math.isfinite(payload.lng) and math.isfinite(payload.lat)):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Facility coordinates must be finite numbers.")

    eng, city_slug = runtime.education, runtime.city_slug
    async with runtime.lock:
        response_district = runtime.normalize_district(eng, payload.district)
        snapshot = eng.export_mutable_state()
        try:
            try:
                placed_raw = eng.place_facility(
                    lng=payload.lng, lat=payload.lat, facility_type=payload.facility_type,
                    name=payload.name, capacity=payload.capacity,
                )
            except ValueError as exc:
                raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc

            city_state = eng.compute_state(district_filter="all")
            response_state = (
                city_state if response_district == "all" else eng.compute_state(district_filter=response_district)
            )
            placed_full = next((p for p in city_state["placed_facilities"] if p["id"] == placed_raw["id"]), placed_raw)
            related_arcs = [arc for arc in city_state["relief_arcs"] if arc["to_placed_id"] == placed_raw["id"]]

            district_label = runtime.district_label(
                eng, placed_full["district_slug"], fallback=placed_full.get("district_name")
            )
            type_label = FACILITY_TYPE_DEFAULTS[payload.facility_type]["label_tr"]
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

            await alerts.create_and_broadcast(
                db, city_slug=city_slug, domain="education", severity="info",
                title=f"{district_label}: Yeni {type_label} Planlaması · {placed_full['name']}"[:200],
                message=msg, district=district_label,
                affected_summary={
                    "city": city_slug, "placed_id": placed_full["id"], "name": placed_full["name"],
                    "facility_type": payload.facility_type, "neighborhood": placed_full["neighborhood"],
                    "student_capacity": placed_full["student_capacity"], "covered_population": covered_pop,
                    "covered_students": covered_students, "relieved_students": relieved_students,
                    "relieved_schools": [a["from_name"] for a in related_arcs],
                },
                commit=True, event_type="alerts.new",
            )
        except HTTPException:
            eng.import_mutable_state(snapshot)
            raise
        except Exception:
            eng.import_mutable_state(snapshot)
            await db.rollback()
            raise

        await eng.sync_state_to_redis()
        await publish_event(
            "sim.state",
            {
                "city": city_slug, "domain": "education", "action": "place",
                "placed_id": placed_full["id"], "name": placed_full["name"],
                "facility_type": payload.facility_type, "district": response_district,
                "summary": response_state["summary"],
            },
            domain="education",
        )
        return response_state


async def simulate_rush_hour(
    runtime: CityRuntime, db: AsyncSession, payload: RushHourRequest, *, alerts: AlertService = alert_service
) -> dict[str, Any]:
    """Activate/deactivate school shuttle rush-hour mode under per-city lock."""
    eng, city_slug = runtime.education, runtime.city_slug
    async with runtime.lock:
        response_district = runtime.normalize_district(eng, payload.district)
        snapshot = eng.export_mutable_state()
        try:
            try:
                mode = eng.set_rush_hour(payload.mode)
            except ValueError as exc:
                raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc

            response_state = eng.compute_state(district_filter=response_district)
            summary = response_state["summary"]
            meta = RUSH_HOUR_META[mode]
            district_label = runtime.district_label(eng, response_district)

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

            await alerts.create_and_broadcast(
                db, city_slug=city_slug, domain="education",
                severity="warning" if mode != "normal" else "info",
                title=title, message=msg, district=district_label,
                affected_summary={
                    "city": city_slug, "mode": mode, "window": meta["window"],
                    "active_shuttle_buses": summary["active_shuttle_buses"],
                    "school_traffic_zones_count": len(response_state["school_traffic_zones"]),
                    "school_zone_congestion_added_pct": summary["school_zone_congestion_added_pct"],
                },
                commit=True, event_type="alerts.new",
            )
        except HTTPException:
            eng.import_mutable_state(snapshot)
            raise
        except Exception:
            eng.import_mutable_state(snapshot)
            await db.rollback()
            raise

        await eng.sync_state_to_redis()
        await publish_event(
            "sim.state",
            {
                "city": city_slug, "domain": "education", "action": "rush_hour",
                "mode": mode, "district": response_district, "summary": summary,
            },
            domain="education",
        )
        return response_state


async def reset_education(runtime: CityRuntime, *, district: str | None = None) -> dict[str, Any]:
    """Clear placed virtual facilities and reset rush-hour mode under per-city lock."""
    eng, city_slug = runtime.education, runtime.city_slug
    async with runtime.lock:
        target_district = runtime.normalize_district(eng, district)
        snapshot = eng.export_mutable_state()
        try:
            eng.reset_state(district=target_district)
            result = eng.compute_state(district_filter=target_district)
        except Exception:
            eng.import_mutable_state(snapshot)
            raise

        await eng.sync_state_to_redis()
        await publish_event(
            "sim.state",
            {"city": city_slug, "domain": "education", "action": "reset", "district": target_district, "summary": result["summary"]},
            domain="education",
        )
        return result

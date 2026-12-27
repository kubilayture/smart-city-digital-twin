"""Application service layer for Health Digital Twin, 112 Isochrone & ER Surge operations."""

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
from app.modules.health.schemas import IsochroneSimulateRequest, SurgeSimulateRequest


def get_network(
    runtime: CityRuntime,
    *,
    district: str = "all",
    lod: int = 2,
    bbox: str | None = None,
) -> dict[str, Any]:
    """Return real-time hospital ER/ICU state, diversion arcs, active 112 isochrone, and KPIs."""
    eng = runtime.health
    district_filter = runtime.normalize_district(eng, district)
    full_res = eng.compute_state(district_filter=district_filter)
    projected = project_network_payload(
        full_res,
        domain="health",
        lod=lod,
        bbox=parse_bbox(bbox),
        state_version=eng.state_version,
    )
    projected["city"] = runtime.city_slug
    return projected


async def simulate_isochrone(
    runtime: CityRuntime,
    payload: IsochroneSimulateRequest,
) -> dict[str, Any]:
    """Set active 112 ambulance isochrone origin under per-city lock, sync Redis, and broadcast."""
    if not (math.isfinite(payload.lng) and math.isfinite(payload.lat)):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Origin coordinates must be finite numbers.",
        )

    eng = runtime.health
    city_slug = runtime.city_slug
    async with runtime.lock:
        response_district = runtime.normalize_district(eng, payload.district)
        snapshot = eng.export_mutable_state()
        try:
            origin = eng.set_isochrone_origin(
                lng=payload.lng,
                lat=payload.lat,
                origin_name=payload.origin_name,
                district_slug=response_district if response_district != "all" else None,
            )
            result = dict(eng.compute_state(district_filter=response_district))
            result["city"] = city_slug
        except Exception:
            eng.import_mutable_state(snapshot)
            raise

        await eng.sync_state_to_redis()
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


async def simulate_surge(
    runtime: CityRuntime,
    db: AsyncSession,
    payload: SurgeSimulateRequest,
    *,
    alerts: AlertService = alert_service,
) -> dict[str, Any]:
    """Simulate an ER patient surge under per-city lock with RAM/DB rollback safety."""
    eng = runtime.health
    city_slug = runtime.city_slug
    async with runtime.lock:
        response_district = runtime.normalize_district(eng, payload.district)
        fac_meta = eng.get_facility(payload.hospital_id)
        if fac_meta is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Health facility '{payload.hospital_id}' not found in '{city_slug}'.",
            )

        snapshot = eng.export_mutable_state()
        try:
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
                arc for arc in city_state["diversion_arcs"] if arc["from_hospital_id"] == payload.hospital_id
            ]

            if applied_surge > 0 and hosp_state is not None:
                is_diverting = hosp_state["status"] == "diverting"
                severity = "critical" if is_diverting else "warning"
                district_label = runtime.district_label(
                    eng,
                    fac_meta["district_slug"],
                    fallback=fac_meta.get("district_name"),
                )
                diverted_total = sum(a["diverted_patients"] for a in outgoing_arcs)

                if is_diverting:
                    title = f"{district_label}: {fac_meta['short_name']} · Acil Hasta Yönlendirmesi Başlatıldı"[:200]
                    target_names = [a["to_name"] for a in outgoing_arcs[:3]]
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

                await alerts.create_and_broadcast(
                    db,
                    city_slug=city_slug,
                    domain="health",
                    severity=severity,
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
                        "diverted_patients": diverted_total,
                        "diversion_targets": [a["to_name"] for a in outgoing_arcs],
                    },
                    commit=True,
                    event_type="alerts.new",
                )
        except Exception:
            eng.import_mutable_state(snapshot)
            await db.rollback()
            raise

        await eng.sync_state_to_redis()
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


async def reset_health(
    runtime: CityRuntime,
    *,
    district: str | None = None,
) -> dict[str, Any]:
    """Clear simulated ER surges and active ambulance isochrone under per-city lock."""
    eng = runtime.health
    city_slug = runtime.city_slug
    async with runtime.lock:
        target_district = runtime.normalize_district(eng, district)
        snapshot = eng.export_mutable_state()
        try:
            eng.reset_state(district=target_district)
            result = dict(eng.compute_state(district_filter=target_district))
            result["city"] = city_slug
        except Exception:
            eng.import_mutable_state(snapshot)
            raise

        await eng.sync_state_to_redis()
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

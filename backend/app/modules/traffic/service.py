"""Application service layer for Traffic BPR Flow & Roadwork Diversion operations."""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.messaging.alerts import AlertService, alert_service
from app.core.redis_ws import publish_event
from app.core.simulation.runtime import CityRuntime
from app.core.spatial.bbox import parse_bbox
from app.core.spatial.lod import project_network_payload
from app.core.text import format_tr_int
from app.modules.traffic.repository import persist_road_incident, persist_traffic_reset
from app.modules.traffic.schemas import DemandSimulateRequest, IncidentSimulateRequest

INCIDENT_LABELS_TR: dict[str, str] = {
    "closure": "Tamamen Kapatıldı",
    "roadwork": "Yol Çalışması Başlatıldı",
    "accident": "Trafik Kazası Bildirildi",
}


def get_network(
    runtime: CityRuntime,
    *,
    district: str = "all",
    lod: int = 2,
    bbox: str | None = None,
) -> dict[str, Any]:
    """Return real-time BPR traffic flow, diversions, gridlocked streets, and transit corridors."""
    eng = runtime.traffic
    district_filter = runtime.normalize_district(eng, district)
    full_res = eng.compute_state(district=district_filter)
    projected = project_network_payload(
        full_res,
        domain="traffic",
        lod=lod,
        bbox=parse_bbox(bbox),
        state_version=eng.state_version,
    )
    projected["city"] = runtime.city_slug
    return projected


async def simulate_incident(
    runtime: CityRuntime,
    db: AsyncSession,
    payload: IncidentSimulateRequest,
    *,
    alerts: AlertService = alert_service,
) -> dict[str, Any]:
    """Apply or clear a road incident under per-city lock with RAM/DB rollback safety."""
    eng = runtime.traffic
    city_slug = runtime.city_slug
    async with runtime.lock:
        response_district = runtime.normalize_district(eng, payload.district)
        edge_meta = eng.get_edge(payload.edge_id)
        if edge_meta is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Traffic road edge '{payload.edge_id}' not found in '{city_slug}'.",
            )

        snapshot = eng.export_mutable_state()
        try:
            incident_entry = eng.set_incident(
                payload.edge_id,
                payload.incident_type,
                payload.capacity_factor,
            )
            await persist_road_incident(db, payload.edge_id, incident_entry)

            edge_district = edge_meta["district_slug"]
            district_result = eng.compute_state(district=edge_district)
            response_result = dict(
                district_result
                if response_district == edge_district
                else eng.compute_state(district=response_district)
            )
            response_result["city"] = city_slug

            if incident_entry is not None:
                district_label = runtime.district_label(eng, edge_district)
                inc_type = incident_entry["incident_type"]
                inc_info = next(
                    (i for i in district_result["active_incidents"] if i["edge_id"] == payload.edge_id),
                    None,
                )
                displaced_vph = int(round(inc_info["displaced_vph"])) if inc_info else 0
                gridlocked_list = district_result["gridlocked_streets"]
                top_gridlocked = [s["road_name"] for s in gridlocked_list[:3]]
                severity = "critical" if (gridlocked_list or inc_type == "closure") else "warning"

                action_label = INCIDENT_LABELS_TR.get(inc_type, "Trafik Olayı")
                cap_loss_pct = int(round((1.0 - incident_entry["capacity_factor"]) * 100.0))
                msg_parts = [
                    f"{edge_meta['road_name']} üzerinde %{cap_loss_pct} kapasite kaybıyla {action_label.lower()}.",
                    f"Saatte yaklaşık {format_tr_int(displaced_vph)} araç alternatif güzergâhlara yönlendiriliyor.",
                ]
                if top_gridlocked:
                    msg_parts.append(
                        f"Kilitlenen / yoğunlaşan alternatif caddeler: {', '.join(top_gridlocked)}."
                    )

                await alerts.create_and_broadcast(
                    db,
                    city_slug=city_slug,
                    domain="traffic",
                    severity=severity,
                    title=f"{district_label}: {edge_meta['road_name']} · {action_label}"[:200],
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
                    commit=True,
                    event_type="alerts.new",
                )
            else:
                await db.commit()
        except Exception:
            eng.import_mutable_state(snapshot)
            await db.rollback()
            raise

        await eng.sync_state_to_redis()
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


async def simulate_demand(
    runtime: CityRuntime,
    payload: DemandSimulateRequest,
) -> dict[str, Any]:
    """Adjust traffic demand multiplier under per-city lock, sync Redis, and broadcast."""
    eng = runtime.traffic
    city_slug = runtime.city_slug
    async with runtime.lock:
        response_district = runtime.normalize_district(eng, payload.district)
        snapshot = eng.export_mutable_state()
        try:
            multiplier = eng.set_demand_multiplier(payload.demand_multiplier)
            result = dict(eng.compute_state(district=response_district))
            result["city"] = city_slug
        except Exception:
            eng.import_mutable_state(snapshot)
            raise

        await eng.sync_state_to_redis()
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


async def reset_traffic(
    runtime: CityRuntime,
    db: AsyncSession,
    *,
    district: str | None = None,
) -> dict[str, Any]:
    """Clear traffic incidents and reset demand multiplier under per-city lock."""
    eng = runtime.traffic
    city_slug = runtime.city_slug
    async with runtime.lock:
        target_district = runtime.normalize_district(eng, district)
        snapshot = eng.export_mutable_state()
        try:
            cleared_edge_ids = eng.reset_state(district=target_district)
            await persist_traffic_reset(db, cleared_edge_ids)
            await db.commit()
        except Exception:
            eng.import_mutable_state(snapshot)
            await db.rollback()
            raise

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

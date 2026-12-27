"""Application service layer for Water Digital Twin hydraulic operations."""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.cities.registry import city_registry
from app.core.messaging.alerts import AlertService, alert_service
from app.core.redis_ws import publish_event
from app.core.simulation.runtime import CityRuntime
from app.core.spatial.bbox import parse_bbox
from app.core.spatial.lod import project_network_payload
from app.core.text import format_tr_int
from app.modules.water.repository import (
    load_water_dams,
    persist_pipe_burst,
    persist_valve_ratio,
    persist_water_reset,
)
from app.modules.water.schemas import VALVE_NODE_TYPES, PipeBurstRequest, ValveSimulateRequest


def _affected_hospitals(district_result: dict[str, Any]) -> list[str]:
    return [
        f["name"]
        for f in district_result["affected_facilities"]
        if f["domain"] == "health" or "hospital" in f["facility_type"]
    ]


async def _publish_water_sim(city_slug: str, action: str, district: str, summary: dict[str, Any], **extra: Any) -> None:
    await publish_event(
        "sim.state",
        {"city": city_slug, "domain": "water", "action": action, "district": district, "summary": summary, **extra},
        domain="water",
    )


async def get_dams(city_slug: str, db: AsyncSession) -> dict[str, Any]:
    """Return major water dams for `city_slug` with weighted fill %, volumes, and supply."""
    pack = city_registry.get(city_slug)
    rows = await load_water_dams(db, city_slug)
    raw_items = (
        [(str(r.id), r.name, dict(r.properties or {}), float(r.lng), float(r.lat)) for r in rows]
        if rows
        else [(str(d["id"]), d["name"], dict(d), float(d["lng"]), float(d["lat"])) for d in pack.dams]
    )

    dams: list[dict[str, Any]] = []
    for dam_id, name, props, lng, lat in raw_items:
        cap, fill = float(props.get("capacity_mcm") or 0.0), float(props.get("fill_pct") or 0.0)
        cur = float(props.get("current_mcm") or round(cap * fill / 100.0, 2))
        dams.append(
            {
                "id": dam_id, "name": name, "side": str(props.get("side") or "merkez"),
                "fill_pct": round(fill, 1), "capacity_mcm": round(cap, 2), "current_mcm": round(cur, 2),
                "daily_supply_m3": int(props.get("daily_supply_m3") or 0),
                "status": "critical" if fill < 40.0 else ("warning" if fill < 60.0 else "normal"),
                "lng": round(lng, 5), "lat": round(lat, 5),
            }
        )

    dams.sort(key=lambda item: -item["capacity_mcm"])
    total_cap, total_cur = sum(d["capacity_mcm"] for d in dams), sum(d["current_mcm"] for d in dams)
    return {
        "city": city_slug,
        "weighted_fill_pct": round((total_cur / total_cap) * 100.0, 1) if total_cap > 0 else 0.0,
        "total_capacity_mcm": round(total_cap, 2), "current_volume_mcm": round(total_cur, 2),
        "daily_supply_m3": sum(d["daily_supply_m3"] for d in dams), "dams": dams,
    }


def get_network(
    runtime: CityRuntime, *, district: str = "all", lod: int = 2, bbox: str | None = None
) -> dict[str, Any]:
    """Return real-time hydraulic state of city water networks with LOD & BBox culling."""
    eng = runtime.water
    full_res = eng.compute_state(district=runtime.normalize_district(eng, district))
    projected = project_network_payload(
        full_res, domain="water", lod=lod, bbox=parse_bbox(bbox), state_version=eng.state_version
    )
    projected["city"] = runtime.city_slug
    return projected


async def simulate_valve(
    runtime: CityRuntime, db: AsyncSession, payload: ValveSimulateRequest, *, alerts: AlertService = alert_service
) -> dict[str, Any]:
    """Set a valve's open_ratio under per-city lock with atomic RAM/DB rollback safety."""
    eng, city_slug = runtime.water, runtime.city_slug
    async with runtime.lock:
        response_district = runtime.normalize_district(eng, payload.district)
        node_meta = eng.get_node(payload.valve_id)
        if node_meta is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, f"Water node '{payload.valve_id}' not found in '{city_slug}'.")
        if node_meta["node_type"] not in VALVE_NODE_TYPES:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                f"Node '{node_meta['name']}' (type={node_meta['node_type']}) is not a controllable valve.",
            )

        snapshot = eng.export_mutable_state()
        try:
            open_ratio = eng.set_valve_open_ratio(payload.valve_id, payload.open_ratio)
            await persist_valve_ratio(db, payload.valve_id, open_ratio)
            valve_district = node_meta["district_slug"]
            district_result = eng.compute_state(district=valve_district)
            response_result = (
                district_result if response_district == valve_district else eng.compute_state(district=response_district)
            )
            response_result["city"] = city_slug

            d_summary = district_result["summary"]
            if open_ratio < 0.99 and d_summary["affected_population"] > 0:
                has_no_water = any(nh["impact_level"] == "no_water" for nh in district_result["affected_neighborhoods"])
                hospitals = _affected_hospitals(district_result)
                nh_names = [nh["name"] for nh in district_result["affected_neighborhoods"]]
                district_label = runtime.district_label(eng, valve_district)
                pct = int(round(open_ratio * 100))
                action_tr = "Kapatıldı" if open_ratio <= 0.0 else f"%{pct} Kısıldı"
                nh_preview = ", ".join(nh_names[:4]) + (" vd." if len(nh_names) > 4 else "")
                msg_parts = [
                    f"{node_meta['name']} {'kapatıldı' if open_ratio <= 0.0 else f'%{pct} açıklığa kısıldı'}.",
                    f"Etkilenen mahalleler ({len(nh_names)}): {nh_preview}.",
                    f"Tahmini etkilenen nüfus: {format_tr_int(d_summary['affected_population'])} kişi.",
                ]
                if hospitals:
                    msg_parts.append(f"Etkilenen hastaneler: {', '.join(hospitals)}.")
                await alerts.create_and_broadcast(
                    db, city_slug=city_slug, domain="water",
                    severity="critical" if (has_no_water or hospitals) else "warning",
                    title=f"{district_label}: {node_meta['name']} {action_tr}"[:200],
                    message=" ".join(msg_parts), district=district_label,
                    affected_summary={
                        "city": city_slug, "valve_id": payload.valve_id, "valve_name": node_meta["name"],
                        "open_ratio": open_ratio, "affected_population": d_summary["affected_population"],
                        "affected_neighborhoods": nh_names, "affected_hospitals": hospitals,
                        "flow_loss_ls": d_summary["flow_loss_ls"],
                    },
                    commit=True, event_type="alerts.new",
                )
            else:
                await db.commit()
        except Exception:
            eng.import_mutable_state(snapshot)
            await db.rollback()
            raise

        await eng.sync_state_to_redis()
        await _publish_water_sim(
            city_slug, "valve", response_district, response_result["summary"],
            valve_id=payload.valve_id, valve_name=node_meta["name"], open_ratio=open_ratio,
        )
        return response_result


async def simulate_burst(
    runtime: CityRuntime, db: AsyncSession, payload: PipeBurstRequest, *, alerts: AlertService = alert_service
) -> dict[str, Any]:
    """Toggle a simulated pipe burst under per-city lock with atomic RAM/DB rollback safety."""
    eng, city_slug = runtime.water, runtime.city_slug
    async with runtime.lock:
        response_district = runtime.normalize_district(eng, payload.district)
        edge_meta = eng.get_edge(payload.edge_id)
        if edge_meta is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, f"Water pipe edge '{payload.edge_id}' not found in '{city_slug}'.")

        snapshot = eng.export_mutable_state()
        try:
            eng.set_burst_edge(payload.edge_id, payload.active)
            await persist_pipe_burst(db, payload.edge_id, payload.active)
            edge_district = edge_meta["district_slug"]
            district_result = eng.compute_state(district=edge_district)
            response_result = (
                district_result if response_district == edge_district else eng.compute_state(district=response_district)
            )
            response_result["city"] = city_slug

            if payload.active:
                d_summary = district_result["summary"]
                district_label = runtime.district_label(eng, edge_district)
                nh_names = [nh["name"] for nh in district_result["affected_neighborhoods"]]
                hospitals = _affected_hospitals(district_result)
                nh_preview = ", ".join(nh_names[:4]) + (" vd." if len(nh_names) > 4 else "")
                msg_parts = [
                    f"{edge_meta['street_name']} üzerindeki Ø{edge_meta['diameter_mm']}mm '{edge_meta['name']}' hattında ani boru patlaması simüle edildi.",
                    f"Tahmini su kaybı: {d_summary['flow_loss_ls']} L/sn.",
                ]
                if nh_names:
                    msg_parts.append(f"Etkilenen mahalleler: {nh_preview} ({format_tr_int(d_summary['affected_population'])} kişi).")
                if hospitals:
                    msg_parts.append(f"Kritik sağlık tesisleri etkilendi: {', '.join(hospitals)}.")
                await alerts.create_and_broadcast(
                    db, city_slug=city_slug, domain="water", severity="critical",
                    title=f"ACİL BORU PATLAMASI · {district_label} ({edge_meta['street_name']})"[:200],
                    message=" ".join(msg_parts), district=district_label,
                    affected_summary={
                        "city": city_slug, "edge_id": payload.edge_id, "edge_name": edge_meta["name"],
                        "street_name": edge_meta["street_name"], "diameter_mm": edge_meta["diameter_mm"],
                        "affected_population": d_summary["affected_population"],
                        "affected_neighborhoods": nh_names, "affected_hospitals": hospitals,
                        "flow_loss_ls": d_summary["flow_loss_ls"],
                    },
                    commit=True, event_type="alerts.new",
                )
            else:
                await db.commit()
        except Exception:
            eng.import_mutable_state(snapshot)
            await db.rollback()
            raise

        await eng.sync_state_to_redis()
        await _publish_water_sim(
            city_slug, "burst", response_district, response_result["summary"],
            edge_id=payload.edge_id, edge_name=edge_meta["name"], active=payload.active,
        )
        return response_result


async def reset_water(runtime: CityRuntime, db: AsyncSession, *, district: str | None = None) -> dict[str, Any]:
    """Reset valves and bursts under per-city lock with atomic RAM/DB rollback safety."""
    eng, city_slug = runtime.water, runtime.city_slug
    async with runtime.lock:
        target_district = runtime.normalize_district(eng, district)
        snapshot = eng.export_mutable_state()
        try:
            reset_valve_ids, cleared_burst_ids = eng.reset_state(district=target_district)
            await persist_water_reset(db, reset_valve_ids, cleared_burst_ids)
            await db.commit()
        except Exception:
            eng.import_mutable_state(snapshot)
            await db.rollback()
            raise

        await eng.sync_state_to_redis()
        result = eng.compute_state(district=target_district)
        result["city"] = city_slug
        await _publish_water_sim(city_slug, "reset", target_district, result["summary"])
        return result

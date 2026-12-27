"""Application service layer for Power Grid outage and load-transfer operations."""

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
from app.modules.energy.repository import persist_energy_reset, persist_substation_fault
from app.modules.energy.schemas import PeakLoadRequest, SubstationFaultRequest


def get_network(
    runtime: CityRuntime, *, district: str = "all", lod: int = 2, bbox: str | None = None
) -> dict[str, Any]:
    """Return real-time power grid state, load transfers, generation mix, and outage impacts."""
    eng = runtime.energy
    full_res = eng.compute_state(district_filter=runtime.normalize_district(eng, district))
    projected = project_network_payload(
        full_res, domain="energy", lod=lod, bbox=parse_bbox(bbox), state_version=eng.state_version
    )
    projected["city"] = runtime.city_slug
    return projected


async def simulate_fault(
    runtime: CityRuntime, db: AsyncSession, payload: SubstationFaultRequest, *, alerts: AlertService = alert_service
) -> dict[str, Any]:
    """Trip or restore a substation/transformer under per-city lock with rollback safety."""
    eng, city_slug = runtime.energy, runtime.city_slug
    async with runtime.lock:
        response_district = runtime.normalize_district(eng, payload.district)
        node_meta = eng.get_node(payload.node_id)
        if node_meta is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, f"Energy node '{payload.node_id}' not found in '{city_slug}'.")

        snapshot = eng.export_mutable_state()
        try:
            is_faulted = eng.set_node_fault(payload.node_id, payload.faulted)
            await persist_substation_fault(db, payload.node_id, is_faulted)

            node_district = node_meta["district_slug"]
            district_result = eng.compute_state(district_filter=node_district)
            response_result = (
                district_result
                if response_district == node_district
                else eng.compute_state(district_filter=response_district)
            )
            response_result["city"] = city_slug

            if is_faulted:
                d_summary = district_result["summary"]
                district_label = runtime.district_label(eng, node_district)
                blackout_nhs = [
                    nh["name"] for nh in district_result["affected_neighborhoods"] if nh["impact_level"] == "blackout"
                ]
                rescued_nhs = [
                    nh["name"] for nh in district_result["affected_neighborhoods"] if nh["impact_level"] == "backup_powered"
                ]
                gen_hospitals = [f["name"] for f in district_result["affected_facilities"] if f["generator_active"]]
                node_kind = "154kV Trafo Merkezi" if node_meta["node_type"] == "main_substation" else "34.5kV Dağıtım Trafosu"
                msg_parts = [f"{node_meta['name']} ({node_kind}) arıza nedeniyle devre dışı kaldı."]
                if blackout_nhs:
                    nh_preview = ", ".join(blackout_nhs[:4]) + (" vd." if len(blackout_nhs) > 4 else "")
                    msg_parts.append(
                        f"Enerji kesintisi yaşayan mahalleler ({len(blackout_nhs)}): {nh_preview} "
                        f"({format_tr_int(d_summary['affected_population'])} kişi, {d_summary['shed_mw']} MW kesinti)."
                    )
                if rescued_nhs:
                    msg_parts.append(f"Yedek fider (otomatik yük aktarımı) ile beslenen bölgeler: {', '.join(rescued_nhs)}.")
                if gen_hospitals:
                    msg_parts.append(f"Acil jeneratöre geçen hastaneler: {', '.join(gen_hospitals)}.")

                await alerts.create_and_broadcast(
                    db, city_slug=city_slug, domain="energy",
                    severity="critical" if (blackout_nhs or gen_hospitals) else "warning",
                    title=f"{district_label}: {node_meta['name']} Devre Dışı"[:200],
                    message=" ".join(msg_parts), district=district_label,
                    affected_summary={
                        "city": city_slug, "node_id": payload.node_id, "node_name": node_meta["name"],
                        "node_type": node_meta["node_type"], "blackout_neighborhoods": blackout_nhs,
                        "rescued_neighborhoods": rescued_nhs, "generator_hospitals": gen_hospitals,
                        "affected_population": d_summary["affected_population"], "shed_mw": d_summary["shed_mw"],
                        "active_transfers_count": d_summary["active_transfers_count"],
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
        await publish_event(
            "sim.state",
            {
                "city": city_slug, "domain": "energy", "action": "fault",
                "node_id": payload.node_id, "node_name": node_meta["name"],
                "faulted": is_faulted, "district": response_district, "summary": response_result["summary"],
            },
            domain="energy",
        )
        return response_result


async def simulate_peak_load(
    runtime: CityRuntime, db: AsyncSession, payload: PeakLoadRequest, *, alerts: AlertService = alert_service
) -> dict[str, Any]:
    """Adjust peak load multiplier and/or auto load transfer under per-city lock."""
    eng, city_slug = runtime.energy, runtime.city_slug
    async with runtime.lock:
        response_district = runtime.normalize_district(eng, payload.district)
        snapshot = eng.export_mutable_state()
        try:
            multiplier, auto_transfer = eng.set_peak_load(payload.load_multiplier, payload.auto_load_transfer)
            result = eng.compute_state(district_filter=response_district)
            result["city"] = city_slug
            summary = result["summary"]

            has_blackout = summary["blackout_neighborhoods_count"] > 0
            has_overload = summary["overloaded_count"] > 0
            gen_hospitals = [f["name"] for f in result["affected_facilities"] if f["generator_active"]]

            if has_blackout or has_overload:
                city_name = city_registry.get(city_slug).name
                district_label = runtime.district_label(
                    eng, response_district, all_label=f"{city_name} Elektrik Şebekesi"
                )
                pct_label = int(round(multiplier * 100))
                title = (
                    f"{district_label}: Pik Yük / Yedek Aktarım Kesintisi (%{pct_label})"
                    if has_blackout
                    else f"{district_label}: Şebeke Aşırı Yüklenme Uyarısı (%{pct_label})"
                )[:200]
                msg_parts = [
                    f"Şebeke talep çarpanı {multiplier:.2f}x (otomatik yük aktarımı: {'Açık' if auto_transfer else 'Kapalı'}) olarak güncellendi.",
                    f"Toplam yük {summary['total_load_mw']} MW, aşırı yüklü düğüm sayısı {summary['overloaded_count']}.",
                ]
                if has_blackout:
                    msg_parts.append(
                        f"{summary['blackout_neighborhoods_count']} mahallede enerji kesintisi "
                        f"({format_tr_int(summary['affected_population'])} kişi, {summary['shed_mw']} MW kesinti)."
                    )
                if gen_hospitals:
                    msg_parts.append(f"Jeneratör devrede hastaneler: {', '.join(gen_hospitals)}.")

                await alerts.create_and_broadcast(
                    db, city_slug=city_slug, domain="energy",
                    severity="critical" if (has_blackout or gen_hospitals) else "warning",
                    title=title, message=" ".join(msg_parts), district=district_label,
                    affected_summary={
                        "city": city_slug, "load_multiplier": multiplier, "auto_load_transfer": auto_transfer,
                        "overloaded_count": summary["overloaded_count"],
                        "blackout_neighborhoods_count": summary["blackout_neighborhoods_count"],
                        "affected_population": summary["affected_population"], "shed_mw": summary["shed_mw"],
                        "generator_hospitals": gen_hospitals,
                    },
                    commit=True, event_type="alerts.new",
                )
        except Exception:
            eng.import_mutable_state(snapshot)
            await db.rollback()
            raise

        await eng.sync_state_to_redis()
        await publish_event(
            "sim.state",
            {
                "city": city_slug, "domain": "energy", "action": "peak_load",
                "load_multiplier": multiplier, "auto_load_transfer": auto_transfer,
                "district": response_district, "summary": summary,
            },
            domain="energy",
        )
        return result


async def reset_energy(runtime: CityRuntime, db: AsyncSession, *, district: str | None = None) -> dict[str, Any]:
    """Clear simulated faults and restore baseline load under per-city lock."""
    eng, city_slug = runtime.energy, runtime.city_slug
    async with runtime.lock:
        target_district = runtime.normalize_district(eng, district)
        snapshot = eng.export_mutable_state()
        try:
            cleared_node_ids = eng.reset_state(district=target_district)
            await persist_energy_reset(db, cleared_node_ids)
            await db.commit()
        except Exception:
            eng.import_mutable_state(snapshot)
            await db.rollback()
            raise

        await eng.sync_state_to_redis()
        result = eng.compute_state(district_filter=target_district)
        result["city"] = city_slug
        await publish_event(
            "sim.state",
            {"city": city_slug, "domain": "energy", "action": "reset", "district": target_district, "summary": result["summary"]},
            domain="energy",
        )
        return result

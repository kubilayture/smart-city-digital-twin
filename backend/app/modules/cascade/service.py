"""Transactional application service for Cross-Module Cascade orchestration.

Acquires per-city `CityRuntime.lock`, delegates DB persistence to domain repositories,
syncs all 5 domain engines + cascade to Redis, emits canonical alerts, and broadcasts
single batched `sim.state` events.
"""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.cities.registry import city_registry
from app.core.messaging.alerts import alert_service
from app.core.redis_ws import publish_event
from app.core.simulation.runtime import CityRuntime
from app.core.text import format_tr_int
from app.modules.cascade.comparator import build_comparison_metrics, resolve_scenario_for_compare
from app.modules.cascade.engine import CascadeSimulationEngine, cascade_engines
from app.modules.energy.repository import persist_energy_reset, persist_substation_fault
from app.modules.traffic.repository import persist_road_incident, persist_traffic_reset
from app.modules.water.repository import (
    persist_pipe_burst,
    persist_valve_ratio,
    persist_water_reset,
)


async def _persist_reset_to_db(db: AsyncSession, reset_meta: dict[str, Any]) -> None:
    """Delegate cleared water/traffic/energy status restores to domain repositories."""
    await persist_water_reset(
        db,
        reset_meta.get("cleared_water_valves") or [],
        reset_meta.get("cleared_water_bursts") or [],
    )
    await persist_traffic_reset(db, reset_meta.get("cleared_traffic_edges") or [])
    await persist_energy_reset(db, reset_meta.get("cleared_energy_nodes") or [])


async def _persist_applied_to_db(db: AsyncSession, applied: dict[str, Any]) -> None:
    """Delegate applied preset mutations to each domain's repository."""
    await _persist_reset_to_db(db, applied.get("reset") or {})
    for nid in applied.get("energy_faulted_nodes") or []:
        await persist_substation_fault(db, nid, True)
    for vid, open_ratio in applied.get("water_valves") or []:
        await persist_valve_ratio(db, vid, float(open_ratio))
    for eid in applied.get("water_burst_edges") or []:
        await persist_pipe_burst(db, eid, True)
    for eid, inc_type, cap_factor in applied.get("traffic_incidents") or []:
        await persist_road_incident(
            db, eid, {"incident_type": str(inc_type), "capacity_factor": float(cap_factor)}
        )


async def _sync_all_engines_to_redis(runtime: CityRuntime, cascade: CascadeSimulationEngine) -> None:
    await runtime.water.sync_state_to_redis()
    await runtime.traffic.sync_state_to_redis()
    await runtime.energy.sync_state_to_redis()
    await runtime.health.sync_state_to_redis()
    await runtime.education.sync_state_to_redis()
    await cascade.sync_state_to_redis()


async def _broadcast_cascade_event(
    action: str,
    cascade_status: dict[str, Any],
    city_slug: str,
) -> None:
    active_preset = cascade_status.get("active_preset")
    await publish_event(
        "sim.state",
        {
            "city": city_slug,
            "domain": "crisis",
            "action": action,
            "preset_id": active_preset["id"] if active_preset else None,
            "overall_risk_score": cascade_status["overall_risk_score"],
            "risk_level": cascade_status["risk_level"],
            "totals": cascade_status["totals"],
            "refreshed_domains": ["water", "traffic", "energy", "health", "education"],
        },
        domain="crisis",
    )


def _snapshot_all(runtime: CityRuntime, cascade: CascadeSimulationEngine) -> dict[str, Any]:
    return {
        "water": runtime.water.export_mutable_state(),
        "traffic": runtime.traffic.export_mutable_state(),
        "energy": runtime.energy.export_mutable_state(),
        "health": runtime.health.export_mutable_state(),
        "education": runtime.education.export_mutable_state(),
        "preset_id": cascade.active_preset_id,
        "started_at": cascade.active_preset_started_at,
    }


def _restore_all(
    runtime: CityRuntime,
    cascade: CascadeSimulationEngine,
    snap: dict[str, Any],
) -> None:
    runtime.water.import_mutable_state(snap["water"])
    runtime.traffic.import_mutable_state(snap["traffic"])
    runtime.energy.import_mutable_state(snap["energy"])
    runtime.health.import_mutable_state(snap["health"])
    runtime.education.import_mutable_state(snap["education"])
    cascade.active_preset_id = snap["preset_id"]
    cascade.active_preset_started_at = snap["started_at"]
    cascade.bump_state_version()


class CascadeService:
    """Coordinates cross-domain preset drills, resets, and scenario comparisons."""

    def get_presets(self, city_slug: str) -> dict[str, Any]:
        norm = city_registry.normalize_slug(city_slug)
        return {"city": norm, "presets": cascade_engines.get(norm).get_presets()}

    def get_status(self, runtime: CityRuntime) -> dict[str, Any]:
        cascade = cascade_engines.get(runtime.city_slug)
        res = dict(cascade.compute_status())
        res["city"] = runtime.city_slug
        return res

    async def run_preset(
        self,
        runtime: CityRuntime,
        db: AsyncSession,
        preset_id: str,
        *,
        emit_alert: bool = True,
        action_name: str = "cascade_run",
    ) -> dict[str, Any]:
        city_slug = runtime.city_slug
        cascade = cascade_engines.get(city_slug)
        preset = cascade.presets_by_id().get(preset_id)
        if preset is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Cascade preset '{preset_id}' not found for city '{city_slug}'.",
            )

        async with runtime.lock:
            snap = _snapshot_all(runtime, cascade)
            try:
                applied = cascade.apply_preset(preset_id)
                await _persist_applied_to_db(db, applied)
                cascade_status = dict(cascade.compute_status())
                cascade_status["city"] = city_slug

                if emit_alert:
                    totals = cascade_status["totals"]
                    district_label = runtime.district_label(runtime.water, preset["district_focus"])
                    title = f"KRİZ ZİNCİRİ: {preset['short_title']}"[:200]
                    message = (
                        f"{preset['name']} senaryosu başlatıldı "
                        f"(Risk Skoru: {cascade_status['overall_risk_score']}/100). "
                        f"{format_tr_int(totals['total_affected_population'])} kişi etkilendi, "
                        f"{totals['total_shed_mw']} MW enerji kesintisi, {totals['blocked_roads']} kapalı arter, "
                        f"{totals['affected_hospitals']} etkilenen hastane ({totals['diverted_patients']} sevk)."
                    )
                    await alert_service.create_and_broadcast(
                        db,
                        city_slug=city_slug,
                        severity="critical",
                        domain="crisis",
                        title=title,
                        message=message,
                        district=district_label,
                        affected_summary={
                            "city": city_slug,
                            "preset_id": preset["id"],
                            "overall_risk_score": cascade_status["overall_risk_score"],
                            "risk_level": cascade_status["risk_level"],
                            "totals": totals,
                        },
                        commit=True,
                        event_type="alerts.new",
                    )
                else:
                    await db.commit()
            except Exception:
                await db.rollback()
                _restore_all(runtime, cascade, snap)
                raise

            await _sync_all_engines_to_redis(runtime, cascade)

        await _broadcast_cascade_event(action_name, cascade_status, city_slug)
        return cascade_status

    async def reset_all(
        self,
        runtime: CityRuntime,
        db: AsyncSession,
        *,
        action_name: str = "cascade_reset",
    ) -> dict[str, Any]:
        city_slug = runtime.city_slug
        cascade = cascade_engines.get(city_slug)

        async with runtime.lock:
            snap = _snapshot_all(runtime, cascade)
            try:
                reset_meta = cascade.reset_all_engines()
                await _persist_reset_to_db(db, reset_meta)
                await db.commit()
            except Exception:
                await db.rollback()
                _restore_all(runtime, cascade, snap)
                raise

            await _sync_all_engines_to_redis(runtime, cascade)
            cascade_status = dict(cascade.compute_status())
            cascade_status["city"] = city_slug

        await _broadcast_cascade_event(action_name, cascade_status, city_slug)
        return cascade_status

    async def compare_scenarios(
        self,
        runtime: CityRuntime,
        db: AsyncSession,
        scenario_a_id: str,
        scenario_b_id: str,
    ) -> dict[str, Any]:
        async def _live_provider() -> dict[str, Any]:
            return self.get_status(runtime)

        live_cache: dict[str, Any] | None = None
        scenario_a, metrics_a, live_cache = await resolve_scenario_for_compare(
            scenario_a_id, db, _live_provider, live_cache
        )
        scenario_b, metrics_b, live_cache = await resolve_scenario_for_compare(
            scenario_b_id, db, _live_provider, live_cache
        )
        return {
            "city": runtime.city_slug,
            "scenario_a": scenario_a,
            "scenario_b": scenario_b,
            "metrics": build_comparison_metrics(metrics_a, metrics_b),
        }


cascade_service = CascadeService()

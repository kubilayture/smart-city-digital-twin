"""REST API router for Cross-Module Cascade Engine & Scenario Comparison (/api/v1/cascade)."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.cities.registry import DEFAULT_CITY_SLUG, city_registry
from app.core.database import get_db
from app.core.models import Alert, InfraEdge, InfraNode, Scenario
from app.core.redis_ws import publish_event
from app.modules.cascade.engine import (
    DISTRICT_DISPLAY_NAMES,
    CascadeSimulationEngine,
    cascade_engines,
)
from app.modules.education.engine import education_engines
from app.modules.energy.engine import energy_engines
from app.modules.health.engine import health_engines
from app.modules.traffic.engine import INCIDENT_STATUS_MAP, traffic_engines
from app.modules.water.engine import water_engines

router = APIRouter(tags=["cascade"])


class CascadeRunRequest(BaseModel):
    preset_id: str = Field(..., min_length=1, max_length=128)
    city: str | None = Field(default=None)


class CascadeResetRequest(BaseModel):
    city: str | None = Field(default=None)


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


async def _ensure_all_engines_ready(db: AsyncSession, city_slug: str = DEFAULT_CITY_SLUG) -> CascadeSimulationEngine:
    norm = city_registry.normalize_slug(city_slug)
    for pool in (water_engines, traffic_engines, energy_engines, health_engines, education_engines):
        eng = pool.get(norm)
        if not eng.is_initialized:
            await eng.initialize(db)
    return cascade_engines.get(norm)


async def _sync_all_engines_to_redis(city_slug: str = DEFAULT_CITY_SLUG) -> None:
    norm = city_registry.normalize_slug(city_slug)
    await water_engines.get(norm).sync_state_to_redis()
    await traffic_engines.get(norm).sync_state_to_redis()
    await energy_engines.get(norm).sync_state_to_redis()
    await health_engines.get(norm).sync_state_to_redis()
    await education_engines.get(norm).sync_state_to_redis()
    await cascade_engines.get(norm).sync_state_to_redis()


async def _persist_reset_to_db(db: AsyncSession, reset_meta: dict[str, Any]) -> None:
    """Restore cleared water, traffic, and energy rows in PostgreSQL back to operational."""
    # Water valves
    valve_ids = reset_meta.get("cleared_water_valves") or []
    if valve_ids:
        uuids = [uuid.UUID(v) for v in valve_ids if _is_uuid(v)]
        if uuids:
            nodes = (await db.scalars(select(InfraNode).where(InfraNode.id.in_(uuids)))).all()
            for node in nodes:
                node.status = "operational"
                props = dict(node.properties or {})
                props["open_ratio"] = 1.0
                node.properties = props

    # Water burst pipes
    burst_ids = reset_meta.get("cleared_water_bursts") or []
    if burst_ids:
        uuids = [uuid.UUID(e) for e in burst_ids if _is_uuid(e)]
        if uuids:
            edges = (await db.scalars(select(InfraEdge).where(InfraEdge.id.in_(uuids)))).all()
            for edge in edges:
                edge.status = "operational"

    # Traffic incidents
    traffic_ids = reset_meta.get("cleared_traffic_edges") or []
    if traffic_ids:
        uuids = [uuid.UUID(e) for e in traffic_ids if _is_uuid(e)]
        if uuids:
            edges = (await db.scalars(select(InfraEdge).where(InfraEdge.id.in_(uuids)))).all()
            for edge in edges:
                edge.status = "operational"
                props = dict(edge.properties or {})
                props.pop("incident_type", None)
                props["capacity_factor"] = 1.0
                edge.properties = props

    # Energy faulted nodes
    energy_ids = reset_meta.get("cleared_energy_nodes") or []
    if energy_ids:
        uuids = [uuid.UUID(n) for n in energy_ids if _is_uuid(n)]
        if uuids:
            nodes = (await db.scalars(select(InfraNode).where(InfraNode.id.in_(uuids)))).all()
            for node in nodes:
                node.status = "operational"


async def _persist_applied_to_db(db: AsyncSession, applied: dict[str, Any]) -> None:
    """Persist preset mutations to PostGIS InfraNode/InfraEdge rows."""
    await _persist_reset_to_db(db, applied.get("reset") or {})

    # Energy faulted substations
    for nid in applied.get("energy_faulted_nodes") or []:
        if _is_uuid(nid):
            db_node = await db.get(InfraNode, uuid.UUID(nid))
            if db_node is not None:
                db_node.status = "fault"

    # Water valves
    for vid, open_ratio in applied.get("water_valves") or []:
        if _is_uuid(vid):
            db_node = await db.get(InfraNode, uuid.UUID(vid))
            if db_node is not None:
                db_node.status = (
                    "closed" if open_ratio <= 0.0 else ("throttled" if open_ratio < 0.99 else "operational")
                )
                props = dict(db_node.properties or {})
                props["open_ratio"] = open_ratio
                db_node.properties = props

    # Water burst pipes
    for eid in applied.get("water_burst_edges") or []:
        if _is_uuid(eid):
            db_edge = await db.get(InfraEdge, uuid.UUID(eid))
            if db_edge is not None:
                db_edge.status = "burst"

    # Traffic incidents
    for eid, inc_type, cap_factor in applied.get("traffic_incidents") or []:
        if _is_uuid(eid):
            db_edge = await db.get(InfraEdge, uuid.UUID(eid))
            if db_edge is not None:
                db_edge.status = INCIDENT_STATUS_MAP.get(inc_type, inc_type)
                props = dict(db_edge.properties or {})
                props["incident_type"] = inc_type
                props["capacity_factor"] = cap_factor
                db_edge.properties = props


def _is_uuid(val: str) -> bool:
    try:
        uuid.UUID(str(val))
        return True
    except (ValueError, TypeError):
        return False


async def _broadcast_domain_refreshes(
    action: str,
    cascade_status: dict[str, Any],
    city_slug: str = DEFAULT_CITY_SLUG,
) -> None:
    """Broadcast a single batched crisis sim.state event (avoids 6x client refetch storm)."""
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


def _num(val: Any, default: float = 0.0) -> float:
    try:
        v = float(val)
        return v if v == v else default  # NaN guard
    except (TypeError, ValueError):
        return default


def _extract_metrics_from_summary(result_summary: dict[str, Any] | None) -> dict[str, float]:
    """Extract comparable numeric KPIs from a saved Scenario.result_summary dict."""
    rs = result_summary if isinstance(result_summary, dict) else {}
    totals = rs.get("totals") if isinstance(rs.get("totals"), dict) else {}
    summary = rs.get("summary") if isinstance(rs.get("summary"), dict) else {}

    def pick(*keys: str, default: float = 0.0) -> float:
        for source in (rs, totals, summary):
            for k in keys:
                if k in source and source[k] is not None:
                    return _num(source[k], default)
        return default

    affected_population = pick(
        "affected_population",
        "total_affected_population",
        "population_affected",
    )
    shed_mw = pick("shed_mw", "total_shed_mw", "energy_shed_mw")
    diverted_vehicles_vph = pick("diverted_vehicles_vph", "displaced_vph")
    diverted_patients = pick("diverted_patients", "total_diverted_patients")
    affected_hospitals = pick(
        "affected_hospitals",
        "affected_hospitals_count",
        "diverting_hospitals_count",
    )
    affected_schools = pick(
        "affected_schools",
        "affected_schools_count",
        "overloaded_schools_count",
    )

    explicit_risk = None
    for source in (rs, totals, summary):
        for k in ("overall_risk_score", "risk_score"):
            if k in source and source[k] is not None:
                explicit_risk = _num(source[k], 0.0)
                break
        if explicit_risk is not None:
            break

    if explicit_risk is not None:
        risk_score = round(max(0.0, min(100.0, explicit_risk)), 1)
    else:
        # Derive comparable risk score if saved from a single-domain scenario
        cong = pick("congestion_index", default=0.0)
        er_occ = pick("avg_er_occupancy_pct", "er_occupancy_pct", default=0.0)
        derived = (
            min(30.0, (affected_population / 120000.0) * 30.0)
            + min(25.0, (shed_mw / 120.0) * 25.0)
            + min(20.0, (diverted_vehicles_vph / 4000.0) * 20.0)
            + min(20.0, (diverted_patients / 50.0) * 20.0)
            + min(15.0, affected_hospitals * 4.5 + affected_schools * 2.0)
            + max(0.0, (cong - 50.0) * 0.4)
            + max(0.0, (er_occ - 75.0) * 1.2)
        )
        risk_score = round(max(8.0, min(100.0, derived)), 1)

    return {
        "affected_population": round(affected_population, 0),
        "risk_score": risk_score,
        "shed_mw": round(shed_mw, 1),
        "diverted_vehicles_vph": round(diverted_vehicles_vph, 0),
        "diverted_patients": round(diverted_patients, 0),
        "affected_hospitals": round(affected_hospitals, 0),
        "affected_schools": round(affected_schools, 0),
    }


def _extract_metrics_from_live(live_status: dict[str, Any]) -> dict[str, float]:
    totals = live_status.get("totals") or {}
    return {
        "affected_population": float(totals.get("total_affected_population", 0)),
        "risk_score": round(float(live_status.get("overall_risk_score", 0.0)), 1),
        "shed_mw": round(float(totals.get("total_shed_mw", 0.0)), 1),
        "diverted_vehicles_vph": float(totals.get("diverted_vehicles_vph", 0)),
        "diverted_patients": float(totals.get("diverted_patients", 0)),
        "affected_hospitals": float(totals.get("affected_hospitals", 0)),
        "affected_schools": float(totals.get("affected_schools", 0)),
    }


COMPARISON_METRIC_SPECS: list[tuple[str, str, str, str]] = [
    ("affected_population", "Etkilenen Nüfus", "kişi", "lower"),
    ("risk_score", "Genel Risk Skoru", "/100", "lower"),
    ("shed_mw", "Enerji Kesintisi", "MW", "lower"),
    ("diverted_vehicles_vph", "Yönlendirilen Trafik", "araç/s", "lower"),
    ("diverted_patients", "Sevk Edilen Acil Hasta", "hasta", "lower"),
    ("affected_hospitals", "Etkilenen Hastane", "hastane", "lower"),
    ("affected_schools", "Etkilenen Okul", "okul", "lower"),
]


async def _resolve_scenario_for_compare(
    scenario_ref: str,
    db: AsyncSession,
    live_status_cache: dict[str, Any] | None,
    city_slug: str = DEFAULT_CITY_SLUG,
) -> tuple[dict[str, Any], dict[str, float], dict[str, Any] | None]:
    ref = (scenario_ref or "").strip()
    if ref.lower() == "live":
        if live_status_cache is None:
            c_eng = await _ensure_all_engines_ready(db, city_slug)
            live_status_cache = c_eng.compute_status()
        active_preset = live_status_cache.get("active_preset")
        live_name = (
            f"Canlı Durum — {active_preset['short_title']}"
            if active_preset
            else "Canlı Dijital İkiz Durumu"
        )
        meta = {
            "id": "live",
            "name": live_name,
            "description": (
                active_preset["description"]
                if active_preset
                else "Tüm 5 modülün anlık canlı simülasyon durumu"
            ),
            "domain": "crisis",
            "is_live": True,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "active_preset_id": active_preset["id"] if active_preset else None,
        }
        return meta, _extract_metrics_from_live(live_status_cache), live_status_cache

    try:
        scenario_uuid = uuid.UUID(ref)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid scenario identifier '{scenario_ref}'. Provide a valid UUID or 'live'.",
        ) from exc

    scenario = await db.get(Scenario, scenario_uuid)
    if scenario is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Scenario '{scenario_ref}' not found.",
        )

    meta = {
        "id": str(scenario.id),
        "name": scenario.name,
        "description": scenario.description,
        "domain": scenario.domain,
        "is_live": False,
        "created_at": scenario.created_at.isoformat() if scenario.created_at else None,
    }
    return meta, _extract_metrics_from_summary(scenario.result_summary), live_status_cache


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------
@router.get("/presets")
async def list_cascade_presets(
    city: str = Query(default=DEFAULT_CITY_SLUG),
) -> dict[str, Any]:
    """Return pre-built multi-domain crisis cascade presets for the selected city."""
    city_slug = city_registry.normalize_slug(city)
    return {"city": city_slug, "presets": cascade_engines.get(city_slug).get_presets()}


@router.get("/status")
async def get_cascade_status(
    city: str = Query(default=DEFAULT_CITY_SLUG),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Return live aggregated 5-domain risk scores, 3D cascade links, timeline, hotspots & totals."""
    city_slug = city_registry.normalize_slug(city)
    c_eng = await _ensure_all_engines_ready(db, city_slug)
    res = dict(c_eng.compute_status())
    res["city"] = city_slug
    return res


@router.post("/run")
async def run_cascade_preset(
    payload: CascadeRunRequest,
    city: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Reset all 5 engines for the city, execute a pre-built crisis preset, alert, and broadcast."""
    city_slug = city_registry.normalize_slug(payload.city or city or DEFAULT_CITY_SLUG)
    c_eng = await _ensure_all_engines_ready(db, city_slug)
    preset = c_eng.presets_by_id().get(payload.preset_id)
    if preset is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Cascade preset '{payload.preset_id}' not found for city '{city_slug}'.",
        )

    applied = c_eng.apply_preset(payload.preset_id)
    await _persist_applied_to_db(db, applied)

    cascade_status = dict(c_eng.compute_status())
    cascade_status["city"] = city_slug
    totals = cascade_status["totals"]
    district_label = DISTRICT_DISPLAY_NAMES.get(
        preset["district_focus"], preset["district_focus"].title()
    )

    alert_title = f"KRİZ ZİNCİRİ: {preset['short_title']}"[:200]
    alert_message = (
        f"{preset['name']} senaryosu başlatıldı (Risk Skoru: {cascade_status['overall_risk_score']}/100). "
        f"{_format_tr_int(totals['total_affected_population'])} kişi etkilendi, "
        f"{totals['total_shed_mw']} MW enerji kesintisi, {totals['blocked_roads']} kapalı arter, "
        f"{totals['affected_hospitals']} etkilenen hastane ({totals['diverted_patients']} sevk)."
    )

    created_alert = Alert(
        city_slug=city_slug,
        severity="critical",
        domain="crisis",
        title=alert_title,
        message=alert_message,
        district=district_label,
        affected_summary={
            "city": city_slug,
            "preset_id": preset["id"],
            "overall_risk_score": cascade_status["overall_risk_score"],
            "risk_level": cascade_status["risk_level"],
            "totals": totals,
        },
        acknowledged=False,
    )
    db.add(created_alert)
    await db.commit()
    await db.refresh(created_alert)

    await _sync_all_engines_to_redis(city_slug)

    await publish_event("alerts.new", {**_serialize_alert(created_alert), "city": city_slug}, domain="crisis")
    await _broadcast_domain_refreshes("cascade_run", cascade_status, city_slug)

    return cascade_status


@router.post("/reset")
async def reset_cascade_simulation(
    payload: CascadeResetRequest | None = None,
    city: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Reset ALL 5 domain simulation engines for the city cleanly and clear active crisis preset."""
    city_slug = city_registry.normalize_slug((payload.city if payload else None) or city or DEFAULT_CITY_SLUG)
    c_eng = await _ensure_all_engines_ready(db, city_slug)
    reset_meta = c_eng.reset_all_engines()
    await _persist_reset_to_db(db, reset_meta)
    await db.commit()

    await _sync_all_engines_to_redis(city_slug)
    cascade_status = dict(c_eng.compute_status())
    cascade_status["city"] = city_slug
    await _broadcast_domain_refreshes("cascade_reset", cascade_status, city_slug)

    return cascade_status


@router.get("/compare")
async def compare_scenarios(
    scenario_a_id: str = Query(..., min_length=1, description="Saved Scenario UUID (or 'live')"),
    scenario_b_id: str = Query(..., min_length=1, description="Saved Scenario UUID or 'live'"),
    city: str = Query(default=DEFAULT_CITY_SLUG),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Compare two saved scenarios side-by-side, or compare a saved scenario against 'live' state."""
    city_slug = city_registry.normalize_slug(city)
    live_cache: dict[str, Any] | None = None
    scenario_a, metrics_a, live_cache = await _resolve_scenario_for_compare(
        scenario_a_id, db, live_cache, city_slug
    )
    scenario_b, metrics_b, live_cache = await _resolve_scenario_for_compare(
        scenario_b_id, db, live_cache, city_slug
    )

    metrics_out: list[dict[str, Any]] = []
    for key, label, unit, better_direction in COMPARISON_METRIC_SPECS:
        val_a = metrics_a.get(key, 0.0)
        val_b = metrics_b.get(key, 0.0)
        metrics_out.append(
            {
                "key": key,
                "label": label,
                "unit": unit,
                "value_a": val_a,
                "value_b": val_b,
                "delta": round(val_b - val_a, 2),
                "better_direction": better_direction,
            }
        )

    return {
        "city": city_slug,
        "scenario_a": scenario_a,
        "scenario_b": scenario_b,
        "metrics": metrics_out,
    }

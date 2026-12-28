"""Side-by-side scenario KPI extraction and comparison helpers for Cascade."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models import Scenario
from app.core.text import finite_float

COMPARISON_METRIC_SPECS: tuple[tuple[str, str, str, str], ...] = (
    ("affected_population", "Etkilenen Nüfus", "kişi", "lower"),
    ("risk_score", "Genel Risk Skoru", "/100", "lower"),
    ("shed_mw", "Enerji Kesintisi", "MW", "lower"),
    ("diverted_vehicles_vph", "Yönlendirilen Trafik", "araç/s", "lower"),
    ("diverted_patients", "Sevk Edilen Acil Hasta", "hasta", "lower"),
    ("affected_hospitals", "Etkilenen Hastane", "hastane", "lower"),
    ("affected_schools", "Etkilenen Okul", "okul", "lower"),
)


def extract_metrics_from_summary(result_summary: dict[str, Any] | None) -> dict[str, float]:
    """Extract comparable numeric KPIs from a saved `Scenario.result_summary` dict."""
    rs = result_summary if isinstance(result_summary, dict) else {}
    totals = rs.get("totals") if isinstance(rs.get("totals"), dict) else {}
    summary = rs.get("summary") if isinstance(rs.get("summary"), dict) else {}

    def pick(*keys: str, default: float = 0.0) -> float:
        for source in (rs, totals, summary):
            for k in keys:
                if k in source and source[k] is not None:
                    return finite_float(source[k], default)
        return default

    affected_pop = pick("affected_population", "total_affected_population", "population_affected")
    shed_mw = pick("shed_mw", "total_shed_mw", "energy_shed_mw")
    diverted_vph = pick("diverted_vehicles_vph", "displaced_vph")
    diverted_pat = pick("diverted_patients", "total_diverted_patients")
    aff_hosps = pick("affected_hospitals", "affected_hospitals_count", "diverting_hospitals_count")
    aff_schools = pick("affected_schools", "affected_schools_count", "overloaded_schools_count")

    explicit_risk: float | None = None
    for source in (rs, totals, summary):
        for k in ("overall_risk_score", "risk_score"):
            if k in source and source[k] is not None:
                explicit_risk = finite_float(source[k], 0.0)
                break
        if explicit_risk is not None:
            break

    if explicit_risk is not None:
        risk_score = round(max(0.0, min(100.0, explicit_risk)), 1)
    else:
        cong = pick("congestion_index", default=0.0)
        er_occ = pick("avg_er_occupancy_pct", "er_occupancy_pct", default=0.0)
        derived = (
            min(30.0, (affected_pop / 120000.0) * 30.0)
            + min(25.0, (shed_mw / 120.0) * 25.0)
            + min(20.0, (diverted_vph / 4000.0) * 20.0)
            + min(20.0, (diverted_pat / 50.0) * 20.0)
            + min(15.0, aff_hosps * 4.5 + aff_schools * 2.0)
            + max(0.0, (cong - 50.0) * 0.4)
            + max(0.0, (er_occ - 75.0) * 1.2)
        )
        risk_score = round(max(8.0, min(100.0, derived)), 1)

    return {
        "affected_population": round(affected_pop, 0),
        "risk_score": risk_score,
        "shed_mw": round(shed_mw, 1),
        "diverted_vehicles_vph": round(diverted_vph, 0),
        "diverted_patients": round(diverted_pat, 0),
        "affected_hospitals": round(aff_hosps, 0),
        "affected_schools": round(aff_schools, 0),
    }


def extract_metrics_from_live(live_status: dict[str, Any]) -> dict[str, float]:
    """Extract comparable numeric KPIs from a live cascade status snapshot."""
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


def build_comparison_metrics(
    metrics_a: dict[str, float],
    metrics_b: dict[str, float],
) -> list[dict[str, Any]]:
    """Build standardized delta rows comparing scenario B against scenario A."""
    return [
        {
            "key": key,
            "label": label,
            "unit": unit,
            "value_a": metrics_a.get(key, 0.0),
            "value_b": metrics_b.get(key, 0.0),
            "delta": round(metrics_b.get(key, 0.0) - metrics_a.get(key, 0.0), 2),
            "better_direction": better_dir,
        }
        for key, label, unit, better_dir in COMPARISON_METRIC_SPECS
    ]


async def resolve_scenario_for_compare(
    scenario_ref: str,
    db: AsyncSession,
    live_status_provider: Any,
    live_status_cache: dict[str, Any] | None,
) -> tuple[dict[str, Any], dict[str, float], dict[str, Any] | None]:
    """Resolve `'live'` or a saved `Scenario` UUID into `(metadata, kpi_metrics, live_cache)`."""
    ref = (scenario_ref or "").strip()
    if ref.lower() == "live":
        if live_status_cache is None:
            live_status_cache = await live_status_provider()
        active_preset = live_status_cache.get("active_preset")
        meta = {
            "id": "live",
            "name": (
                f"Canlı Durum — {active_preset['short_title']}"
                if active_preset
                else "Canlı Dijital İkiz Durumu"
            ),
            "description": (
                active_preset["description"]
                if active_preset
                else "Tüm 5 modülün anlık canlı simülasyon durumu"
            ),
            "domain": "crisis",
            "is_live": True,
            "created_at": datetime.now(UTC).isoformat(),
            "active_preset_id": active_preset["id"] if active_preset else None,
        }
        return meta, extract_metrics_from_live(live_status_cache), live_status_cache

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
    return meta, extract_metrics_from_summary(scenario.result_summary), live_status_cache

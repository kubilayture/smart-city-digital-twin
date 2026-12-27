"""Overview KPI assembly service — Single Source of Truth for API & Worker."""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.cities.base import CityPack
from app.cities.registry import DEFAULT_CITY_SLUG, city_registry
from app.core.models import TelemetryTS
from app.core.redis_ws import KEY_LIVE_SNAPSHOT, get_redis


def get_city_kpi_profile(city_slug: str) -> dict[str, Any]:
    """Return city-accurate KPI baselines from `CityPack.kpi_profile` (zero hardcoding)."""
    pack = city_registry.get(city_slug)
    return pack.resolve_kpi_profile().to_dict()


def build_overview_modules(
    *,
    pack: CityPack,
    dam_fill_pct: float,
    water_flow_m3s: float,
    traffic_index: float,
    avg_speed_kmh: float,
    energy_load_mw: float,
    er_occupancy_pct: float,
    school_active_pct: float,
    trends: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Assemble the canonical 5-domain KPI overview payload for API and Telemetry Worker."""
    prof = pack.resolve_kpi_profile()
    tr = trends or {}
    daily_mcm = round(water_flow_m3s * 86400 / 1_000_000, 2)
    energy_cap_pct = round(
        min(99.5, (energy_load_mw / max(prof.peak_cap_mw, 1.0)) * 100.0), 1
    )
    water_agency = pack.branding.get("water_agency", "Su İdaresi")

    return {
        "water": {
            "label": f"Su & {water_agency}",
            "primary_metric": round(dam_fill_pct, 1),
            "unit": "%",
            "secondary": f"Baraj Doluluk · {daily_mcm:.2f}M m³/gün",
            "status": "warning" if dam_fill_pct < 55.0 else "normal",
            "trend": tr.get("water", -0.2),
        },
        "traffic": {
            "label": "Ulaşım & Trafik",
            "primary_metric": int(round(traffic_index)),
            "unit": "%",
            "secondary": f"Yoğunluk Endeksi · {avg_speed_kmh:.0f} km/s ort.",
            "status": (
                "critical"
                if traffic_index >= 80
                else ("warning" if traffic_index >= 60 else "normal")
            ),
            "trend": tr.get("traffic", 1.2),
        },
        "energy": {
            "label": "Enerji & Şebeke",
            "primary_metric": int(round(energy_load_mw)),
            "unit": "MW",
            "secondary": f"Anlık Yük · %{energy_cap_pct:.1f} kapasite",
            "status": "warning" if energy_cap_pct >= 85.0 else "normal",
            "trend": tr.get("energy", 0.9),
        },
        "health": {
            "label": "Sağlık & Acil",
            "primary_metric": round(er_occupancy_pct, 1),
            "unit": "%",
            "secondary": f"Acil Servis Doluluk · 112 ort. {prof.eta_str}",
            "status": "warning" if er_occupancy_pct >= 80.0 else "normal",
            "trend": tr.get("health", 0.5),
        },
        "education": {
            "label": "Eğitim & Kampüs",
            "primary_metric": round(school_active_pct, 1),
            "unit": "%",
            "secondary": prof.schools_secondary,
            "status": "normal",
            "trend": tr.get("education", 0.1),
        },
    }


def build_default_modules(
    latest_metrics: dict[tuple[str, str], float],
    city_slug: str = DEFAULT_CITY_SLUG,
) -> dict[str, Any]:
    """Assemble city-accurate 5-domain KPI overview payload from latest DB metric values."""
    pack = city_registry.get(city_slug)
    prof = pack.resolve_kpi_profile()

    dam_fill = round(latest_metrics.get(("water", "dam_fill_pct"), prof.default_dam_pct), 1)
    water_flow = round(latest_metrics.get(("water", "supply_flow_m3s"), prof.default_flow_m3s), 1)
    traffic_idx = round(
        latest_metrics.get(("traffic", "congestion_index"), prof.default_traffic_idx), 1
    )
    avg_speed = round(
        latest_metrics.get(("traffic", "avg_speed_kmh"), max(22.0, 64.0 - traffic_idx * 0.5)), 1
    )
    energy_mw = round(latest_metrics.get(("energy", "grid_load_mw"), prof.default_mw), 0)
    er_occ = round(latest_metrics.get(("health", "er_occupancy_pct"), prof.default_er_pct), 1)
    edu_active = round(
        latest_metrics.get(("education", "school_active_pct"), prof.default_edu_pct), 1
    )

    return build_overview_modules(
        pack=pack,
        dam_fill_pct=dam_fill,
        water_flow_m3s=water_flow,
        traffic_index=traffic_idx,
        avg_speed_kmh=avg_speed,
        energy_load_mw=energy_mw,
        er_occupancy_pct=er_occ,
        school_active_pct=edu_active,
    )


async def resolve_live_modules(city_slug: str, db: AsyncSession) -> dict[str, Any]:
    """Read live KPI modules from Redis cache or fall back to latest TimescaleDB metrics."""
    try:
        cached = await get_redis().get(f"twin:telemetry:latest:{city_slug}")
        if not cached and city_slug == DEFAULT_CITY_SLUG:
            cached = await get_redis().get(KEY_LIVE_SNAPSHOT)
        if cached:
            snap = json.loads(cached)
            if isinstance(snap.get("modules"), dict):
                return snap["modules"]
    except Exception:
        pass

    latest_stmt = (
        select(TelemetryTS.domain, TelemetryTS.metric, TelemetryTS.value)
        .distinct(TelemetryTS.domain, TelemetryTS.metric)
        .where(TelemetryTS.entity_id == city_slug)
        .order_by(TelemetryTS.domain, TelemetryTS.metric, desc(TelemetryTS.time))
    )
    rows = (await db.execute(latest_stmt)).all()
    latest_map = {(r[0], r[1]): float(r[2]) for r in rows}
    return build_default_modules(latest_map, city_slug=city_slug)

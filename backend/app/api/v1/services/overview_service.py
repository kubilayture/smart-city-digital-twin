"""Overview KPI assembly service (isolated per city_slug)."""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.cities.registry import DEFAULT_CITY_SLUG, city_registry
from app.core.models import TelemetryTS
from app.core.redis_ws import KEY_LIVE_SNAPSHOT, get_redis

CITY_KPI_PROFILES: dict[str, dict[str, Any]] = {
    "istanbul": {
        "peak_cap_mw": 8400.0,
        "default_mw": 6420.0,
        "default_flow_m3s": 36.1,
        "default_dam_pct": 68.4,
        "default_traffic_idx": 64.0,
        "default_er_pct": 74.2,
        "default_edu_pct": 96.8,
        "eta_str": "7.4 dk",
        "schools_secondary": "3.142 Okul Aktif · 2.86M öğrenci",
    },
    "ankara": {
        "peak_cap_mw": 3400.0,
        "default_mw": 2420.0,
        "default_flow_m3s": 17.1,
        "default_dam_pct": 54.8,
        "default_traffic_idx": 46.0,
        "default_er_pct": 70.5,
        "default_edu_pct": 97.4,
        "eta_str": "6.6 dk",
        "schools_secondary": "1.412 Okul Aktif · 1.04M öğrenci",
    },
}


def get_city_kpi_profile(city_slug: str) -> dict[str, Any]:
    """Return city-accurate KPI baselines, scaling proportionally for any new CityPack."""
    if city_slug in CITY_KPI_PROFILES:
        return CITY_KPI_PROFILES[city_slug]

    pack = city_registry.get(city_slug)
    pop_ratio = max(0.05, pack.population / 15_655_924.0)
    schools = max(120, int(round(3142 * pop_ratio)))
    students_m = round(2.86 * pop_ratio, 2)
    return {
        "peak_cap_mw": round(max(450.0, 8400.0 * pop_ratio), 0),
        "default_mw": round(max(320.0, 6400.0 * pop_ratio), 0),
        "default_flow_m3s": round(36.0 * pop_ratio, 1),
        "default_dam_pct": 61.5,
        "default_traffic_idx": round(min(68.0, 32.0 + 30.0 * pop_ratio), 1),
        "default_er_pct": 69.0,
        "default_edu_pct": 97.2,
        "eta_str": "6.9 dk",
        "schools_secondary": f"{schools:,} Okul Aktif · {students_m:.2f}M öğrenci".replace(",", "."),
    }


def build_default_modules(
    latest_metrics: dict[tuple[str, str], float],
    city_slug: str = DEFAULT_CITY_SLUG,
) -> dict[str, Any]:
    """Assemble city-accurate 5-domain KPI overview payload from latest metric values."""
    pack = city_registry.get(city_slug)
    prof = get_city_kpi_profile(city_slug)

    dam_fill = round(latest_metrics.get(("water", "dam_fill_pct"), prof["default_dam_pct"]), 1)
    water_flow = round(latest_metrics.get(("water", "supply_flow_m3s"), prof["default_flow_m3s"]), 1)
    daily_mcm = round(water_flow * 86400 / 1_000_000, 2)

    traffic_idx = round(
        latest_metrics.get(("traffic", "congestion_index"), prof["default_traffic_idx"]), 1
    )
    avg_speed = round(
        latest_metrics.get(("traffic", "avg_speed_kmh"), max(22.0, 64.0 - traffic_idx * 0.5)), 1
    )

    energy_mw = round(latest_metrics.get(("energy", "grid_load_mw"), prof["default_mw"]), 0)
    energy_cap_pct = round(min(99.5, (energy_mw / max(prof["peak_cap_mw"], 1.0)) * 100.0), 1)

    er_occ = round(latest_metrics.get(("health", "er_occupancy_pct"), prof["default_er_pct"]), 1)
    edu_active = round(
        latest_metrics.get(("education", "school_active_pct"), prof["default_edu_pct"]), 1
    )
    water_agency = pack.branding.get("water_agency", "Su İdaresi")

    return {
        "water": {
            "label": f"Su & {water_agency}",
            "primary_metric": dam_fill,
            "unit": "%",
            "secondary": f"Baraj Doluluk · {daily_mcm:.2f}M m³/gün",
            "status": "warning" if dam_fill < 55.0 else "normal",
            "trend": -0.2,
        },
        "traffic": {
            "label": "Ulaşım & Trafik",
            "primary_metric": int(round(traffic_idx)),
            "unit": "%",
            "secondary": f"Yoğunluk Endeksi · {avg_speed:.0f} km/s ort.",
            "status": (
                "critical"
                if traffic_idx >= 80
                else ("warning" if traffic_idx >= 60 else "normal")
            ),
            "trend": 1.2,
        },
        "energy": {
            "label": "Enerji & Şebeke",
            "primary_metric": int(energy_mw),
            "unit": "MW",
            "secondary": f"Anlık Yük · %{energy_cap_pct:.1f} kapasite",
            "status": "warning" if energy_cap_pct >= 85.0 else "normal",
            "trend": 0.9,
        },
        "health": {
            "label": "Sağlık & Acil",
            "primary_metric": er_occ,
            "unit": "%",
            "secondary": f"Acil Servis Doluluk · 112 ort. {prof['eta_str']}",
            "status": "warning" if er_occ >= 80.0 else "normal",
            "trend": 0.5,
        },
        "education": {
            "label": "Eğitim & Kampüs",
            "primary_metric": edu_active,
            "unit": "%",
            "secondary": prof["schools_secondary"],
            "status": "normal",
            "trend": 0.1,
        },
    }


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

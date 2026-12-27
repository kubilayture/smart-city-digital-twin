"""Pure telemetry deduplication and 4D Time-Machine diurnal frame builder."""

from __future__ import annotations

import math
from collections.abc import Iterable
from datetime import datetime, timedelta, timezone
from typing import Any

from app.api.v1.services.overview_service import get_city_kpi_profile
from app.cities.registry import city_registry

TZ_TR = timezone(timedelta(hours=3))

# Hourly Turkish metropolitan diurnal multipliers (index = local hour 0..23)
_TRAFFIC_DIURNAL: tuple[float, ...] = (
    0.42, 0.34, 0.28, 0.26, 0.30, 0.44, 0.68, 0.98, 1.24, 1.16, 0.96, 0.90,
    0.94, 0.96, 0.98, 1.04, 1.18, 1.32, 1.34, 1.20, 0.98, 0.80, 0.64, 0.52,
)
_ENERGY_DIURNAL: tuple[float, ...] = (
    0.80, 0.75, 0.72, 0.70, 0.71, 0.74, 0.82, 0.92, 1.00, 1.05, 1.08, 1.10,
    1.09, 1.10, 1.12, 1.11, 1.10, 1.13, 1.15, 1.14, 1.09, 1.02, 0.94, 0.86,
)
_ER_DIURNAL_DELTA: tuple[float, ...] = (
    -2.5, -4.0, -5.5, -6.5, -7.0, -6.5, -5.0, -3.0, -1.0, 1.0, 2.5, 3.5,
    3.0, 2.5, 2.0, 2.5, 3.5, 4.5, 5.5, 6.0, 5.0, 3.5, 1.5, -0.5,
)
_EDU_DIURNAL_DELTA: tuple[float, ...] = (
    -14.0, -15.0, -15.5, -15.5, -15.0, -13.0, -9.0, -3.0, 0.6, 1.2, 1.4, 1.2,
    0.8, 1.0, 1.2, 0.4, -2.5, -6.0, -8.5, -10.0, -11.5, -12.5, -13.2, -13.8,
)


def to_utc(dt: datetime) -> datetime:
    """Ensure a datetime instance is timezone-aware in UTC."""
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def deduplicate_telemetry_rows(
    rows: Iterable[Any],
    *,
    domain_filter: str | None = None,
) -> tuple[list[dict[str, Any]], dict[str, list[dict[str, Any]]]]:
    """Deduplicate same-second samples per ``(domain, metric)`` in ascending UTC order."""
    deduped: dict[tuple[str, str, datetime], tuple[datetime, str, str, str, float]] = {}
    for row in rows:
        if row.time is None:
            continue
        ts_sec = to_utc(row.time).replace(microsecond=0)
        dom_str, met_str = str(row.domain), str(row.metric)
        deduped[(dom_str, met_str, ts_sec)] = (
            ts_sec, dom_str, str(row.entity_id), met_str, round(float(row.value), 3),
        )

    ordered = sorted(deduped.values(), key=lambda rec: (rec[0], rec[1], rec[3]))
    points: list[dict[str, Any]] = []
    series: dict[str, list[dict[str, Any]]] = {}

    for ts_sec, dom_str, ent_id, met_str, val in ordered:
        ts_iso = ts_sec.isoformat()
        points.append(
            {"time": ts_iso, "domain": dom_str, "entity_id": ent_id, "metric": met_str, "value": val}
        )
        key = met_str if domain_filter else f"{dom_str}.{met_str}"
        series.setdefault(key, []).append({"time": ts_iso, "value": val})

    return points, series


def _diurnal_fallback_metrics(
    local_ts: datetime,
    prof: dict[str, Any],
    anchor: dict[tuple[str, str], float],
) -> dict[str, float]:
    """Generate smooth, realistic diurnal estimates for hours absent in TimescaleDB."""
    h = local_ts.hour
    peak_cap_mw = max(float(prof["peak_cap_mw"]), 1.0)
    base_dam = float(anchor.get(("water", "dam_fill_pct"), prof["default_dam_pct"]))
    base_traffic = float(anchor.get(("traffic", "congestion_index"), prof["default_traffic_idx"]))
    base_mw = float(anchor.get(("energy", "grid_load_mw"), prof["default_mw"]))
    base_er = float(anchor.get(("health", "er_occupancy_pct"), prof["default_er_pct"]))
    base_edu = float(anchor.get(("education", "school_active_pct"), prof["default_edu_pct"]))

    traffic_idx = round(max(12.0, min(96.0, base_traffic * _TRAFFIC_DIURNAL[h])), 1)
    return {
        "dam_fill": round(
            max(5.0, min(100.0, base_dam + 0.18 * math.cos(((h - 4) * math.pi) / 12.0))), 1
        ),
        "traffic_idx": traffic_idx,
        "avg_speed": round(max(14.0, min(68.0, 60.0 - traffic_idx * 0.44)), 1),
        "energy_mw": round(
            max(peak_cap_mw * 0.22, min(peak_cap_mw * 0.96, base_mw * _ENERGY_DIURNAL[h])), 0
        ),
        "er_occ": round(max(42.0, min(96.0, base_er + _ER_DIURNAL_DELTA[h])), 1),
        "edu_active": round(max(70.0, min(99.5, base_edu + _EDU_DIURNAL_DELTA[h])), 1),
    }


def _derive_diurnal_anchor(
    buckets: dict[datetime, dict[tuple[str, str], float]],
) -> dict[tuple[str, str], float]:
    """Derive diurnal anchor baselines from the latest observed TimescaleDB hourly bucket."""
    if not buckets:
        return {}
    latest_ts = max(buckets.keys())
    obs = buckets[latest_ts]
    h = latest_ts.astimezone(TZ_TR).hour
    anchor: dict[tuple[str, str], float] = {}

    if ("water", "dam_fill_pct") in obs:
        anchor[("water", "dam_fill_pct")] = obs[("water", "dam_fill_pct")]
    if ("traffic", "congestion_index") in obs and _TRAFFIC_DIURNAL[h] > 0.1:
        anchor[("traffic", "congestion_index")] = max(
            20.0, min(85.0, obs[("traffic", "congestion_index")] / _TRAFFIC_DIURNAL[h])
        )
    if ("energy", "grid_load_mw") in obs and _ENERGY_DIURNAL[h] > 0.1:
        anchor[("energy", "grid_load_mw")] = obs[("energy", "grid_load_mw")] / _ENERGY_DIURNAL[h]
    if ("health", "er_occupancy_pct") in obs:
        anchor[("health", "er_occupancy_pct")] = obs[("health", "er_occupancy_pct")] - _ER_DIURNAL_DELTA[h]
    if ("education", "school_active_pct") in obs:
        anchor[("education", "school_active_pct")] = (
            obs[("education", "school_active_pct")] - _EDU_DIURNAL_DELTA[h]
        )
    return anchor


def build_timeline_frames(
    city_slug: str,
    hours: int,
    observed_rows: Iterable[Any],
    *,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Build a complete ``hours``-length chronological 4D Time-Machine timeline payload."""
    normalized_slug = city_registry.normalize_slug(city_slug)
    pack = city_registry.get(normalized_slug)
    prof = get_city_kpi_profile(normalized_slug)

    now_h = to_utc(now or datetime.now(timezone.utc)).replace(minute=0, second=0, microsecond=0)
    sorted_times = [now_h - timedelta(hours=hours - 1 - i) for i in range(hours)]

    buckets: dict[datetime, dict[tuple[str, str], float]] = {}
    for row in observed_rows:
        if row.bucket is None:
            continue
        b_utc = to_utc(row.bucket).replace(minute=0, second=0, microsecond=0)
        buckets.setdefault(b_utc, {})[(str(row.domain), str(row.metric))] = float(row.avg_val)

    anchor = _derive_diurnal_anchor(buckets)
    peak_cap_mw = max(float(prof["peak_cap_mw"]), 1.0)
    frames: list[dict[str, Any]] = []

    for idx, ts in enumerate(sorted_times):
        local_ts = ts.astimezone(TZ_TR)
        obs = buckets.get(ts, {})
        fb = _diurnal_fallback_metrics(local_ts, prof, anchor)

        dam_fill = round(obs.get(("water", "dam_fill_pct"), fb["dam_fill"]), 1)
        traffic_idx = round(obs.get(("traffic", "congestion_index"), fb["traffic_idx"]), 1)
        avg_speed = round(
            obs.get(("traffic", "avg_speed_kmh"), max(14.0, min(68.0, 60.0 - traffic_idx * 0.44))), 1
        )
        energy_mw = round(obs.get(("energy", "grid_load_mw"), fb["energy_mw"]), 0)
        er_occ = round(obs.get(("health", "er_occupancy_pct"), fb["er_occ"]), 1)
        edu_active = round(obs.get(("education", "school_active_pct"), fb["edu_active"]), 1)

        frames.append(
            {
                "index": idx,
                "time": ts.isoformat(),
                "hour_label": local_ts.strftime("%H:%M"),
                "date_label": local_ts.strftime("%d.%m"),
                "is_observed": bool(obs),
                "metrics": {
                    "water_dam_pct": dam_fill,
                    "traffic_index": traffic_idx,
                    "traffic_speed_kmh": avg_speed,
                    "energy_mw": energy_mw,
                    "health_er_pct": er_occ,
                    "education_active_pct": edu_active,
                },
                "domain_scales": {
                    "overview": round(0.7 + (traffic_idx / 100.0) * 0.55, 3),
                    "water": round(0.65 + (dam_fill / 100.0) * 0.6, 3),
                    "traffic": round(0.55 + (traffic_idx / 100.0) * 0.85, 3),
                    "energy": round(0.6 + min(1.0, energy_mw / peak_cap_mw) * 0.75, 3),
                    "health": round(0.6 + (er_occ / 100.0) * 0.7, 3),
                    "education": round(0.7 + (edu_active / 100.0) * 0.45, 3),
                    "crisis": round(0.65 + (traffic_idx / 100.0) * 0.65, 3),
                },
            }
        )

    return {
        "city": normalized_slug,
        "city_name": pack.name,
        "hours": hours,
        "count": len(frames),
        "frames": frames,
    }

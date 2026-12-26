"""TimescaleDB telemetry history and 4D Time-Machine playback endpoints."""

from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.services.overview_service import get_city_kpi_profile
from app.cities.registry import DEFAULT_CITY_SLUG, city_registry
from app.core.database import get_db
from app.core.models import TelemetryTS

router = APIRouter(prefix="/telemetry", tags=["telemetry"])

TZ_TR = timezone(timedelta(hours=3))

# Hourly Turkish metropolitan diurnal multipliers (index = local hour 0..23)
_TRAFFIC_DIURNAL: tuple[float, ...] = (
    0.42, 0.34, 0.28, 0.26, 0.30, 0.44,  # 00:00 - 05:00
    0.68, 0.98, 1.24, 1.16, 0.96, 0.90,  # 06:00 - 11:00
    0.94, 0.96, 0.98, 1.04, 1.18, 1.32,  # 12:00 - 17:00
    1.34, 1.20, 0.98, 0.80, 0.64, 0.52,  # 18:00 - 23:00
)

_ENERGY_DIURNAL: tuple[float, ...] = (
    0.80, 0.75, 0.72, 0.70, 0.71, 0.74,  # 00:00 - 05:00
    0.82, 0.92, 1.00, 1.05, 1.08, 1.10,  # 06:00 - 11:00
    1.09, 1.10, 1.12, 1.11, 1.10, 1.13,  # 12:00 - 17:00
    1.15, 1.14, 1.09, 1.02, 0.94, 0.86,  # 18:00 - 23:00
)

_ER_DIURNAL_DELTA: tuple[float, ...] = (
    -2.5, -4.0, -5.5, -6.5, -7.0, -6.5,  # 00:00 - 05:00
    -5.0, -3.0, -1.0,  1.0,  2.5,  3.5,  # 06:00 - 11:00
     3.0,  2.5,  2.0,  2.5,  3.5,  4.5,  # 12:00 - 17:00
     5.5,  6.0,  5.0,  3.5,  1.5, -0.5,  # 18:00 - 23:00
)

_EDU_DIURNAL_DELTA: tuple[float, ...] = (
    -14.0, -15.0, -15.5, -15.5, -15.0, -13.0,  # 00:00 - 05:00
     -9.0,  -3.0,   0.6,   1.2,   1.4,   1.2,  # 06:00 - 11:00
      0.8,   1.0,   1.2,   0.4,  -2.5,  -6.0,  # 12:00 - 17:00
     -8.5, -10.0, -11.5, -12.5, -13.2, -13.8,  # 18:00 - 23:00
)


def _to_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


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

    # Subtle +/-0.18% diurnal reservoir oscillation
    dam_fill = round(
        max(5.0, min(100.0, base_dam + 0.18 * math.cos(((h - 4) * math.pi) / 12.0))),
        1,
    )
    traffic_idx = round(max(12.0, min(96.0, base_traffic * _TRAFFIC_DIURNAL[h])), 1)
    avg_speed = round(max(14.0, min(68.0, 60.0 - traffic_idx * 0.44)), 1)
    energy_mw = round(
        max(peak_cap_mw * 0.22, min(peak_cap_mw * 0.96, base_mw * _ENERGY_DIURNAL[h])),
        0,
    )
    er_occ = round(max(42.0, min(96.0, base_er + _ER_DIURNAL_DELTA[h])), 1)
    edu_active = round(max(70.0, min(99.5, base_edu + _EDU_DIURNAL_DELTA[h])), 1)

    return {
        "dam_fill": dam_fill,
        "traffic_idx": traffic_idx,
        "avg_speed": avg_speed,
        "energy_mw": energy_mw,
        "er_occ": er_occ,
        "edu_active": edu_active,
    }


@router.get("/history")
async def get_telemetry_history(
    domain: str | None = Query(
        default=None,
        description="Domain filter (water, traffic, energy, health, education)",
    ),
    hours: int = Query(default=24, ge=1, le=168),
    metric: str | None = Query(default=None, description="Optional metric name filter"),
    city: str = Query(default=DEFAULT_CITY_SLUG),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Return historical time-series telemetry from TimescaleDB scoped to city.

    Deduplicates same-second timestamps per `(domain, metric)` and enforces strict
    chronological ascending ordering so chart X-axis ticks are never duplicated or
    out of order.
    """
    city_slug = city_registry.normalize_slug(city)
    since = datetime.now(timezone.utc) - timedelta(hours=hours)
    stmt = (
        select(
            TelemetryTS.time,
            TelemetryTS.domain,
            TelemetryTS.entity_id,
            TelemetryTS.metric,
            TelemetryTS.value,
        )
        .where(TelemetryTS.time >= since, TelemetryTS.entity_id == city_slug)
        .order_by(TelemetryTS.time.asc())
    )
    if domain:
        stmt = stmt.where(TelemetryTS.domain == domain.strip().lower())
    if metric:
        stmt = stmt.where(TelemetryTS.metric == metric.strip())

    rows = (await db.execute(stmt)).all()

    # Deduplicate same-second points per (domain, metric), keeping the latest sample in that second
    deduped: dict[tuple[str, str, datetime], tuple[datetime, str, str, str, float]] = {}
    for row in rows:
        if row.time is None:
            continue
        ts_sec = _to_utc(row.time).replace(microsecond=0)
        dom_str = str(row.domain)
        met_str = str(row.metric)
        deduped[(dom_str, met_str, ts_sec)] = (
            ts_sec,
            dom_str,
            str(row.entity_id),
            met_str,
            round(float(row.value), 3),
        )

    # Strictly ascending chronological order by timestamp (tie-break by domain, metric)
    ordered_records = sorted(deduped.values(), key=lambda rec: (rec[0], rec[1], rec[3]))

    points: list[dict[str, Any]] = []
    series: dict[str, list[dict[str, Any]]] = {}

    for ts_sec, dom_str, ent_id, met_str, val in ordered_records:
        ts_iso = ts_sec.isoformat()
        points.append(
            {
                "time": ts_iso,
                "domain": dom_str,
                "entity_id": ent_id,
                "metric": met_str,
                "value": val,
            }
        )
        key = met_str if domain else f"{dom_str}.{met_str}"
        series.setdefault(key, []).append({"time": ts_iso, "value": val})

    return {
        "domain": domain or "all",
        "hours": hours,
        "count": len(points),
        "points": points,
        "series": series,
    }


@router.get("/timeline")
async def get_telemetry_timeline(
    hours: int = Query(default=24, ge=6, le=72),
    city: str = Query(default=DEFAULT_CITY_SLUG),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Return unified hourly 5-domain snapshots from TimescaleDB for 4D Time-Machine playback.

    Always returns a complete chronological `hours`-length hourly axis ending at the current
    hour, overlaying real TimescaleDB hourly averages where present and smooth diurnal
    interpolation for older missing hours so the scrubber always spans distinct hours.
    """
    city_slug = city_registry.normalize_slug(city)
    pack = city_registry.get(city_slug)
    prof = get_city_kpi_profile(city_slug)

    now_h = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    sorted_times = [now_h - timedelta(hours=hours - 1 - i) for i in range(hours)]
    since = sorted_times[0]

    stmt = (
        select(
            func.date_trunc("hour", TelemetryTS.time).label("bucket"),
            TelemetryTS.domain,
            TelemetryTS.metric,
            func.avg(TelemetryTS.value).label("avg_val"),
        )
        .where(TelemetryTS.time >= since, TelemetryTS.entity_id == city_slug)
        .group_by("bucket", TelemetryTS.domain, TelemetryTS.metric)
        .order_by("bucket")
    )
    rows = (await db.execute(stmt)).all()

    buckets: dict[datetime, dict[tuple[str, str], float]] = {}
    for row in rows:
        if row.bucket is None:
            continue
        b_utc = _to_utc(row.bucket).replace(minute=0, second=0, microsecond=0)
        buckets.setdefault(b_utc, {})[(str(row.domain), str(row.metric))] = float(row.avg_val)

    # Derive baseline diurnal anchor from profile defaults (adjusted gently if observed dam fill exists)
    anchor: dict[tuple[str, str], float] = {}
    if buckets:
        latest_obs_ts = max(buckets.keys())
        latest_obs = buckets[latest_obs_ts]
        if ("water", "dam_fill_pct") in latest_obs:
            anchor[("water", "dam_fill_pct")] = latest_obs[("water", "dam_fill_pct")]
        latest_local_h = latest_obs_ts.astimezone(TZ_TR).hour
        if ("traffic", "congestion_index") in latest_obs and _TRAFFIC_DIURNAL[latest_local_h] > 0.1:
            anchor[("traffic", "congestion_index")] = max(
                20.0,
                min(85.0, latest_obs[("traffic", "congestion_index")] / _TRAFFIC_DIURNAL[latest_local_h]),
            )
        if ("energy", "grid_load_mw") in latest_obs and _ENERGY_DIURNAL[latest_local_h] > 0.1:
            anchor[("energy", "grid_load_mw")] = (
                latest_obs[("energy", "grid_load_mw")] / _ENERGY_DIURNAL[latest_local_h]
            )
        if ("health", "er_occupancy_pct") in latest_obs:
            anchor[("health", "er_occupancy_pct")] = (
                latest_obs[("health", "er_occupancy_pct")] - _ER_DIURNAL_DELTA[latest_local_h]
            )
        if ("education", "school_active_pct") in latest_obs:
            anchor[("education", "school_active_pct")] = (
                latest_obs[("education", "school_active_pct")] - _EDU_DIURNAL_DELTA[latest_local_h]
            )

    peak_cap_mw = max(float(prof["peak_cap_mw"]), 1.0)
    frames: list[dict[str, Any]] = []
    for idx, ts in enumerate(sorted_times):
        local_ts = ts.astimezone(TZ_TR)
        metrics_map = buckets.get(ts, {})
        fallback = _diurnal_fallback_metrics(local_ts, prof, anchor)

        dam_fill = round(metrics_map.get(("water", "dam_fill_pct"), fallback["dam_fill"]), 1)
        traffic_idx = round(
            metrics_map.get(("traffic", "congestion_index"), fallback["traffic_idx"]), 1
        )
        avg_speed = round(
            metrics_map.get(
                ("traffic", "avg_speed_kmh"),
                max(14.0, min(68.0, 60.0 - traffic_idx * 0.44)),
            ),
            1,
        )
        energy_mw = round(metrics_map.get(("energy", "grid_load_mw"), fallback["energy_mw"]), 0)
        er_occ = round(metrics_map.get(("health", "er_occupancy_pct"), fallback["er_occ"]), 1)
        edu_active = round(
            metrics_map.get(("education", "school_active_pct"), fallback["edu_active"]), 1
        )

        frames.append(
            {
                "index": idx,
                "time": ts.isoformat(),
                "hour_label": local_ts.strftime("%H:%M"),
                "date_label": local_ts.strftime("%d.%m"),
                "is_observed": bool(metrics_map),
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
        "city": city_slug,
        "city_name": pack.name,
        "hours": hours,
        "count": len(frames),
        "frames": frames,
    }

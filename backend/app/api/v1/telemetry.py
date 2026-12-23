"""TimescaleDB telemetry history and 4D Time-Machine playback endpoints."""

from __future__ import annotations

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
    """Return historical time-series telemetry from TimescaleDB scoped to city."""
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

    points: list[dict[str, Any]] = []
    series: dict[str, list[dict[str, Any]]] = {}

    for row in rows:
        ts_iso = row.time.isoformat()
        val = round(float(row.value), 3)
        points.append(
            {
                "time": ts_iso,
                "domain": row.domain,
                "entity_id": row.entity_id,
                "metric": row.metric,
                "value": val,
            }
        )
        key = row.metric if domain else f"{row.domain}.{row.metric}"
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
    """Return unified hourly 5-domain snapshots from TimescaleDB for 4D Time-Machine playback."""
    city_slug = city_registry.normalize_slug(city)
    pack = city_registry.get(city_slug)
    prof = get_city_kpi_profile(city_slug)
    since = datetime.now(timezone.utc) - timedelta(hours=hours)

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
        buckets.setdefault(row.bucket, {})[(str(row.domain), str(row.metric))] = float(row.avg_val)

    sorted_times = sorted(buckets.keys())
    if not sorted_times:
        now_h = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
        sorted_times = [now_h - timedelta(hours=hours - 1 - i) for i in range(hours)]

    peak_cap_mw = max(float(prof["peak_cap_mw"]), 1.0)
    frames: list[dict[str, Any]] = []
    for idx, ts in enumerate(sorted_times):
        metrics_map = buckets.get(ts, {})
        dam_fill = round(metrics_map.get(("water", "dam_fill_pct"), prof["default_dam_pct"]), 1)
        traffic_idx = round(
            metrics_map.get(("traffic", "congestion_index"), prof["default_traffic_idx"]), 1
        )
        avg_speed = round(
            metrics_map.get(("traffic", "avg_speed_kmh"), max(14.0, 58.0 - traffic_idx * 0.42)), 1
        )
        energy_mw = round(metrics_map.get(("energy", "grid_load_mw"), prof["default_mw"]), 0)
        er_occ = round(metrics_map.get(("health", "er_occupancy_pct"), prof["default_er_pct"]), 1)
        edu_active = round(
            metrics_map.get(("education", "school_active_pct"), prof["default_edu_pct"]), 1
        )

        local_ts = ts.astimezone(TZ_TR)
        frames.append(
            {
                "index": idx,
                "time": ts.isoformat(),
                "hour_label": local_ts.strftime("%H:%M"),
                "date_label": local_ts.strftime("%d.%m"),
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

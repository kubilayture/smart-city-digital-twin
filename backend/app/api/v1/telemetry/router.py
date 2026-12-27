"""TimescaleDB telemetry history and 4D Time-Machine FastAPI routes."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.telemetry.service import build_timeline_frames, deduplicate_telemetry_rows
from app.cities.registry import DEFAULT_CITY_SLUG, city_registry
from app.core.database import get_db
from app.core.models import TelemetryTS

router = APIRouter(prefix="/telemetry", tags=["telemetry"])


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

    Deduplicates same-second timestamps per ``(domain, metric)`` and enforces strict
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
    points, series = deduplicate_telemetry_rows(rows, domain_filter=domain)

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

    Always returns a complete chronological ``hours``-length hourly axis ending at the current
    hour, overlaying real TimescaleDB hourly averages where present and smooth diurnal
    interpolation for older missing hours so the scrubber always spans distinct hours.
    """
    city_slug = city_registry.normalize_slug(city)
    now_h = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    since = now_h - timedelta(hours=hours - 1)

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

    return build_timeline_frames(city_slug, hours, rows, now=now_h)

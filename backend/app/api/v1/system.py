"""System health, City-Pack registry, and Overview KPIs endpoints."""

from __future__ import annotations

import time
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import case, desc, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.services.overview_service import resolve_live_modules
from app.cities.registry import DEFAULT_CITY_SLUG, city_registry
from app.core.database import get_db
from app.core.models import Alert, District, Scenario
from app.core.redis_ws import get_redis, ws_manager

router = APIRouter(tags=["system"])

# 10-second per-city in-memory cache for overview district & alert totals
TOTALS_CACHE_TTL_SEC = 10.0
_totals_cache: dict[str, tuple[float, dict[str, int]]] = {}


async def _get_city_totals_cached(city_slug: str, db: AsyncSession) -> dict[str, int]:
    """Fetch district, pilot district, and active alert counts in 1 SQL query with 10s TTL."""
    now_mono = time.monotonic()
    cached = _totals_cache.get(city_slug)
    if cached is not None and (now_mono - cached[0]) <= TOTALS_CACHE_TTL_SEC:
        return dict(cached[1])

    alerts_subq = (
        select(func.count(Alert.id))
        .where(Alert.city_slug == city_slug, Alert.acknowledged.is_(False))
        .scalar_subquery()
    )
    totals_stmt = select(
        func.count(District.id).label("districts"),
        func.coalesce(
            func.sum(case((District.is_pilot.is_(True), 1), else_=0)), 0
        ).label("pilot_districts"),
        func.coalesce(alerts_subq, 0).label("active_alerts"),
    ).where(District.city_slug == city_slug)

    row = (await db.execute(totals_stmt)).first()
    totals = {
        "districts": int(row.districts or 0) if row else 0,
        "pilot_districts": int(row.pilot_districts or 0) if row else 0,
        "active_alerts": int(row.active_alerts or 0) if row else 0,
    }
    _totals_cache[city_slug] = (now_mono, totals)
    return dict(totals)


@router.get("/cities")
async def list_registered_cities(db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """Return all auto-discovered modular CityPack manifests with live district counts."""
    manifests = city_registry.list_manifests()
    counts_rows = (
        await db.execute(
            select(District.city_slug, func.count(District.id)).group_by(District.city_slug)
        )
    ).all()
    counts_by_city = {str(r[0]): int(r[1]) for r in counts_rows}
    for manifest in manifests:
        manifest["districts_count"] = counts_by_city.get(manifest["slug"], 0)
    return {
        "default_city": DEFAULT_CITY_SLUG,
        "count": len(manifests),
        "cities": manifests,
    }


@router.get("/health")
async def health_check(db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """Verify PostgreSQL, PostGIS, TimescaleDB, and Redis health."""
    db_ok = False
    postgis_version: str | None = None
    timescaledb_version: str | None = None
    redis_ok = False

    try:
        await db.execute(text("SELECT 1"))
        db_ok = True
        pgis = await db.execute(text("SELECT PostGIS_Version()"))
        postgis_version = pgis.scalar()
        ts = await db.execute(
            text("SELECT extversion FROM pg_extension WHERE extname = 'timescaledb'")
        )
        timescaledb_version = ts.scalar()
    except Exception:
        db_ok = False

    try:
        redis_ok = bool(await get_redis().ping())
    except Exception:
        redis_ok = False

    overall = (
        "ok"
        if (db_ok and redis_ok and postgis_version and timescaledb_version)
        else "degraded"
    )
    return {
        "status": overall,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "services": {
            "database": "up" if db_ok else "down",
            "postgis": postgis_version or "unavailable",
            "timescaledb": timescaledb_version or "unavailable",
            "redis": "up" if redis_ok else "down",
            "websocket_clients": ws_manager.active_count,
        },
    }


@router.get("/overview/kpis")
async def get_overview_kpis(
    city: str = Query(default=DEFAULT_CITY_SLUG),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Return city 5-domain overview KPIs, active scenario, and totals."""
    city_slug = city_registry.normalize_slug(city)
    pack = city_registry.get(city_slug)

    totals = await _get_city_totals_cached(city_slug, db)

    active_scenario_row = await db.scalar(
        select(Scenario)
        .where(Scenario.city_slug == city_slug, Scenario.is_active.is_(True))
        .order_by(desc(Scenario.created_at))
        .limit(1)
    )
    active_scenario = (
        {
            "id": str(active_scenario_row.id),
            "name": active_scenario_row.name,
            "domain": active_scenario_row.domain,
        }
        if active_scenario_row
        else None
    )

    modules = await resolve_live_modules(city_slug, db)
    return {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "city": pack.name,
        "city_slug": city_slug,
        "active_scenario": active_scenario,
        "modules": modules,
        "totals": totals,
    }

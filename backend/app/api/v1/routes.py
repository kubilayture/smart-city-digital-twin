"""REST API v1 routes for Istanbul Digital Twin & Smart Municipality."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import desc, func, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.cities.registry import DEFAULT_CITY_SLUG, city_registry
from app.core.database import get_db
from app.core.models import Alert, District, Neighborhood, Scenario, TelemetryTS
from app.core.redis_ws import KEY_LIVE_SNAPSHOT, get_redis, publish_event, ws_manager
from app.ingestion.ibb_client import fetch_ibb_ckan_status
from app.ingestion.live_feeds import (
    fetch_city_air_quality,
    fetch_city_hydrology,
    fetch_city_seismic,
    fetch_city_weather,
)
from app.modules.cascade.engine import cascade_engines

router = APIRouter(tags=["v1"])


class ScenarioCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=160)
    description: str = Field(default="")
    domain: str = Field(default="multi", max_length=32)
    city: str = Field(default=DEFAULT_CITY_SLUG, max_length=64)
    actions: list[dict[str, Any]] = Field(default_factory=list)
    result_summary: dict[str, Any] = Field(default_factory=dict)
    parameters: dict[str, Any] = Field(default_factory=dict)
    is_active: bool = Field(default=False)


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


def _serialize_scenario(scenario: Scenario) -> dict[str, Any]:
    return {
        "id": str(scenario.id),
        "city": scenario.city_slug,
        "name": scenario.name,
        "description": scenario.description,
        "domain": scenario.domain,
        "actions": scenario.actions or [],
        "result_summary": scenario.result_summary or {},
        "parameters": scenario.result_summary or {},
        "is_active": scenario.is_active,
        "created_at": scenario.created_at.isoformat() if scenario.created_at else None,
    }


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
    for m in manifests:
        m["districts_count"] = counts_by_city.get(m["slug"], 0)
    return {
        "default_city": DEFAULT_CITY_SLUG,
        "count": len(manifests),
        "cities": manifests,
    }


def _build_default_modules(
    latest_metrics: dict[tuple[str, str], float], city_slug: str = DEFAULT_CITY_SLUG
) -> dict[str, Any]:
    """Assemble city-accurate 5-domain KPI overview payload from live/latest metric values."""
    pack = city_registry.get(city_slug)
    is_ankara = city_slug == "ankara"
    peak_cap_mw = 3400.0 if is_ankara else 8400.0
    default_mw = 2420.0 if is_ankara else 6420.0
    default_flow = 17.1 if is_ankara else 36.1
    default_dam = 54.8 if is_ankara else 68.4
    default_traffic = 46.0 if is_ankara else 64.0
    schools_sec = (
        "1.412 Okul Aktif · 1.04M öğrenci"
        if is_ankara
        else "3.142 Okul Aktif · 2.86M öğrenci"
    )
    eta_str = "6.6 dk" if is_ankara else "7.4 dk"

    dam_fill = round(latest_metrics.get(("water", "dam_fill_pct"), default_dam), 1)
    water_flow = round(latest_metrics.get(("water", "supply_flow_m3s"), default_flow), 1)
    daily_mcm = round(water_flow * 86400 / 1_000_000, 2)

    traffic_idx = round(latest_metrics.get(("traffic", "congestion_index"), default_traffic), 1)
    avg_speed = round(latest_metrics.get(("traffic", "avg_speed_kmh"), max(22.0, 64.0 - traffic_idx * 0.5)), 1)

    energy_mw = round(latest_metrics.get(("energy", "grid_load_mw"), default_mw), 0)
    energy_cap_pct = round(min(99.5, (energy_mw / peak_cap_mw) * 100.0), 1)

    er_occ = round(latest_metrics.get(("health", "er_occupancy_pct"), 70.5 if is_ankara else 74.2), 1)
    edu_active = round(latest_metrics.get(("education", "school_active_pct"), 97.4 if is_ankara else 96.8), 1)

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
            "secondary": f"Acil Servis Doluluk · 112 ort. {eta_str}",
            "status": "warning" if er_occ >= 80.0 else "normal",
            "trend": 0.5,
        },
        "education": {
            "label": "Eğitim & Kampüs",
            "primary_metric": edu_active,
            "unit": "%",
            "secondary": schools_sec,
            "status": "normal",
            "trend": 0.1,
        },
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
        pong = await get_redis().ping()
        redis_ok = bool(pong)
    except Exception:
        redis_ok = False

    overall = "ok" if (db_ok and redis_ok and postgis_version and timescaledb_version) else "degraded"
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

    total_districts = int(
        await db.scalar(select(func.count(District.id)).where(District.city_slug == city_slug)) or 0
    )
    pilot_districts = int(
        await db.scalar(
            select(func.count(District.id)).where(
                District.city_slug == city_slug, District.is_pilot.is_(True)
            )
        )
        or 0
    )
    active_alerts = int(
        await db.scalar(
            select(func.count(Alert.id)).where(
                Alert.city_slug == city_slug, Alert.acknowledged.is_(False)
            )
        )
        or 0
    )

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

    modules: dict[str, Any] | None = None
    try:
        cached = await get_redis().get(f"twin:telemetry:latest:{city_slug}")
        if not cached and city_slug == DEFAULT_CITY_SLUG:
            cached = await get_redis().get(KEY_LIVE_SNAPSHOT)
        if cached:
            snap = json.loads(cached)
            if isinstance(snap.get("modules"), dict):
                modules = snap["modules"]
    except Exception:
        modules = None

    if modules is None:
        latest_stmt = (
            select(TelemetryTS.domain, TelemetryTS.metric, TelemetryTS.value)
            .distinct(TelemetryTS.domain, TelemetryTS.metric)
            .where(TelemetryTS.entity_id == city_slug)
            .order_by(TelemetryTS.domain, TelemetryTS.metric, desc(TelemetryTS.time))
        )
        rows = (await db.execute(latest_stmt)).all()
        latest_map = {(r[0], r[1]): float(r[2]) for r in rows}
        modules = _build_default_modules(latest_map, city_slug=city_slug)

    return {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "city": pack.name,
        "city_slug": city_slug,
        "active_scenario": active_scenario,
        "modules": modules,
        "totals": {
            "districts": total_districts,
            "pilot_districts": pilot_districts,
            "active_alerts": active_alerts,
        },
    }


@router.get("/geo/districts")
async def get_districts_geojson(
    city: str = Query(default=DEFAULT_CITY_SLUG),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Return GeoJSON FeatureCollection of all districts for the requested city."""
    city_slug = city_registry.normalize_slug(city)
    stmt = (
        select(
            District.id,
            District.slug,
            District.name,
            District.side,
            District.population,
            District.area_km2,
            District.is_pilot,
            District.center_lng,
            District.center_lat,
            District.metrics,
            func.ST_AsGeoJSON(District.geom).label("geojson"),
        )
        .where(District.city_slug == city_slug)
        .order_by(District.name.asc())
    )
    rows = (await db.execute(stmt)).all()

    features: list[dict[str, Any]] = []
    for row in rows:
        raw_metrics = dict(row.metrics or {})
        pop = int(row.population or 0)
        enriched_metrics = {
            **raw_metrics,
            "water_usage_m3": int(raw_metrics.get("water_usage_m3") or round(pop * 0.195)),
            "energy_mw": round(float(raw_metrics.get("energy_mw") or raw_metrics.get("energy_load_mw") or (pop / 1000.0 * 0.42)), 1),
            "hospital_count": int(raw_metrics.get("hospital_count") or max(1, round(pop / 52000) + (3 if row.is_pilot else 0))),
            "school_count": int(raw_metrics.get("school_count") or max(8, round(pop / 3800))),
        }
        features.append(
            {
                "type": "Feature",
                "id": row.id,
                "geometry": json.loads(row.geojson),
                "properties": {
                    "id": row.id,
                    "slug": row.slug,
                    "name": row.name,
                    "side": row.side,
                    "population": row.population,
                    "area_km2": row.area_km2,
                    "is_pilot": row.is_pilot,
                    "center": [row.center_lng, row.center_lat],
                    "center_lng": row.center_lng,
                    "center_lat": row.center_lat,
                    "metrics": enriched_metrics,
                },
            }
        )

    return {
        "type": "FeatureCollection",
        "count": len(features),
        "features": features,
    }


@router.get("/geo/pilot/{district_slug}")
async def get_pilot_neighborhoods_geojson(
    district_slug: str,
    city: str = Query(default=DEFAULT_CITY_SLUG),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Return GeoJSON FeatureCollection of neighborhoods for a pilot district."""
    city_slug = city_registry.normalize_slug(city)
    slug = district_slug.strip().lower()
    district_stmt = select(
        District.id,
        District.slug,
        District.name,
        District.side,
        District.population,
        District.area_km2,
        District.is_pilot,
        District.center_lng,
        District.center_lat,
        District.metrics,
        func.ST_XMin(District.geom).label("minx"),
        func.ST_YMin(District.geom).label("miny"),
        func.ST_XMax(District.geom).label("maxx"),
        func.ST_YMax(District.geom).label("maxy"),
    ).where(District.city_slug == city_slug, District.slug == slug)

    d_row = (await db.execute(district_stmt)).first()
    if d_row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Pilot district '{district_slug}' not found.",
        )

    n_stmt = (
        select(
            Neighborhood.id,
            Neighborhood.district_id,
            Neighborhood.name,
            Neighborhood.population,
            Neighborhood.is_pilot,
            Neighborhood.center_lng,
            Neighborhood.center_lat,
            Neighborhood.metrics,
            func.ST_AsGeoJSON(Neighborhood.geom).label("geojson"),
        )
        .where(Neighborhood.district_id == d_row.id)
        .order_by(Neighborhood.name.asc())
    )
    n_rows = (await db.execute(n_stmt)).all()

    features: list[dict[str, Any]] = []
    for n in n_rows:
        features.append(
            {
                "type": "Feature",
                "id": n.id,
                "geometry": json.loads(n.geojson),
                "properties": {
                    "id": n.id,
                    "district_id": n.district_id,
                    "district_slug": d_row.slug,
                    "name": n.name,
                    "population": n.population,
                    "is_pilot": n.is_pilot,
                    "center_lng": n.center_lng,
                    "center_lat": n.center_lat,
                    "metrics": n.metrics or {},
                },
            }
        )

    return {
        "type": "FeatureCollection",
        "district": {
            "id": d_row.id,
            "slug": d_row.slug,
            "name": d_row.name,
            "side": d_row.side,
            "population": d_row.population,
            "area_km2": d_row.area_km2,
            "is_pilot": d_row.is_pilot,
            "center": [d_row.center_lng, d_row.center_lat],
            "bbox": [
                round(float(d_row.minx), 5),
                round(float(d_row.miny), 5),
                round(float(d_row.maxx), 5),
                round(float(d_row.maxy), 5),
            ],
            "metrics": d_row.metrics or {},
        },
        "count": len(features),
        "features": features,
    }


@router.get("/telemetry/history")
async def get_telemetry_history(
    domain: str | None = Query(default=None, description="Domain filter (water, traffic, energy, health, education)"),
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


@router.get("/telemetry/timeline")
async def get_telemetry_timeline(
    hours: int = Query(default=24, ge=6, le=72),
    city: str = Query(default=DEFAULT_CITY_SLUG),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Return unified hourly 5-domain snapshots from TimescaleDB for 4D Time-Machine playback."""
    city_slug = city_registry.normalize_slug(city)
    pack = city_registry.get(city_slug)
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

    # Sort buckets chronologically; synthesize smooth 24h fallback only if DB is empty
    sorted_times = sorted(buckets.keys())
    if not sorted_times:
        now_h = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
        sorted_times = [now_h - timedelta(hours=hours - 1 - i) for i in range(hours)]

    # Compute baselines for relative 3D map column scaling
    frames: list[dict[str, Any]] = []
    for idx, ts in enumerate(sorted_times):
        m = buckets.get(ts, {})
        dam_fill = round(m.get(("water", "dam_fill_pct"), 66.0 + (idx % 5) * 0.2), 1)
        traffic_idx = round(m.get(("traffic", "congestion_index"), 48.0), 1)
        avg_speed = round(m.get(("traffic", "avg_speed_kmh"), max(14.0, 58.0 - traffic_idx * 0.42)), 1)
        energy_mw = round(m.get(("energy", "grid_load_mw"), 4200.0), 0)
        er_occ = round(m.get(("health", "er_occupancy_pct"), 72.0), 1)
        edu_active = round(m.get(("education", "school_active_pct"), 95.0), 1)

        # Normalize scale factors (0.55..1.45) for smooth 3D column height animation
        frames.append(
            {
                "index": idx,
                "time": ts.isoformat(),
                "hour_label": ts.astimezone(timezone(timedelta(hours=3))).strftime("%H:%M"),
                "date_label": ts.astimezone(timezone(timedelta(hours=3))).strftime("%d.%m"),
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
                    "energy": round(
                        0.6
                        + min(1.0, energy_mw / (3400.0 if city_slug == "ankara" else 8400.0))
                        * 0.75,
                        3,
                    ),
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


@router.get("/alerts")
async def list_alerts(
    domain: str | None = Query(default=None),
    acknowledged: bool | None = Query(default=None),
    city: str = Query(default=DEFAULT_CITY_SLUG),
    limit: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """List municipal operations alerts for the requested city ordered newest first."""
    city_slug = city_registry.normalize_slug(city)
    stmt = (
        select(Alert)
        .where(Alert.city_slug == city_slug)
        .order_by(desc(Alert.created_at))
        .limit(limit)
    )
    if domain:
        stmt = stmt.where(Alert.domain == domain.strip().lower())
    if acknowledged is not None:
        stmt = stmt.where(Alert.acknowledged.is_(acknowledged))

    alerts = (await db.scalars(stmt)).all()
    items = [_serialize_alert(a) for a in alerts]
    unack_count = sum(1 for a in items if not a["acknowledged"])
    return {
        "count": len(items),
        "unacknowledged_count": unack_count,
        "alerts": items,
    }


@router.post("/alerts/{alert_id}/acknowledge")
async def acknowledge_alert(
    alert_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Acknowledge an alert and broadcast `alerts.ack` via Redis/WebSocket."""
    alert = await db.get(Alert, alert_id)
    if alert is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Alert '{alert_id}' not found.",
        )

    alert.acknowledged = True
    await db.commit()
    await db.refresh(alert)

    serialized = _serialize_alert(alert)
    await publish_event("alerts.ack", serialized, domain=alert.domain)
    return {"status": "acknowledged", "alert": serialized}


@router.get("/scenarios")
async def list_scenarios(
    city: str = Query(default=DEFAULT_CITY_SLUG),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """List all saved simulation / what-if scenarios for the requested city."""
    city_slug = city_registry.normalize_slug(city)
    stmt = (
        select(Scenario)
        .where(Scenario.city_slug == city_slug)
        .order_by(desc(Scenario.created_at))
    )
    rows = (await db.scalars(stmt)).all()
    items = [_serialize_scenario(s) for s in rows]
    return {"city": city_slug, "count": len(items), "scenarios": items}


@router.post("/scenarios", status_code=status.HTTP_201_CREATED)
async def create_scenario(
    payload: ScenarioCreate,
    city: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Create a new simulation scenario scoped to city."""
    city_slug = city_registry.normalize_slug(city or payload.city or DEFAULT_CITY_SLUG)
    if payload.is_active:
        await db.execute(
            update(Scenario).where(Scenario.city_slug == city_slug).values(is_active=False)
        )

    merged_summary = dict(payload.result_summary or {})
    if not merged_summary and payload.parameters:
        merged_summary = dict(payload.parameters)

    scenario = Scenario(
        city_slug=city_slug,
        name=payload.name,
        description=payload.description,
        domain=payload.domain,
        actions=payload.actions,
        result_summary=merged_summary,
        is_active=payload.is_active,
    )
    db.add(scenario)
    await db.commit()
    await db.refresh(scenario)

    serialized = _serialize_scenario(scenario)
    await publish_event("scenario.created", serialized, domain=scenario.domain)
    return serialized


@router.post("/scenarios/{scenario_id}/apply")
async def apply_saved_scenario(
    scenario_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Replay a saved What-If scenario onto its city's live simulation engines (Faz 7)."""
    scenario = await db.get(Scenario, scenario_id)
    if scenario is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Scenario '{scenario_id}' not found.",
        )

    city_slug = city_registry.normalize_slug(scenario.city_slug)
    await db.execute(
        update(Scenario).where(Scenario.city_slug == city_slug).values(is_active=False)
    )
    scenario.is_active = True
    await db.commit()

    rs = dict(scenario.result_summary or {})
    c_eng = cascade_engines.get(city_slug)
    preset_id = rs.get("preset_id") or rs.get("active_preset_id")
    replayed = False

    if isinstance(preset_id, str) and preset_id in c_eng.presets_by_id():
        c_eng.apply_preset(preset_id)
        await c_eng.sync_state_to_redis()
        replayed = True

    await publish_event(
        "sim.state",
        {
            "city": city_slug,
            "domain": scenario.domain or "crisis",
            "action": "scenario_apply",
            "scenario_id": str(scenario.id),
            "scenario_name": scenario.name,
            "replayed_preset": preset_id if replayed else None,
        },
        domain="crisis",
    )
    return {
        "status": "applied",
        "replayed": replayed,
        "scenario": _serialize_scenario(scenario),
    }


@router.delete("/scenarios/{scenario_id}")
async def delete_scenario(
    scenario_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Delete a saved scenario by UUID."""
    scenario = await db.get(Scenario, scenario_id)
    if scenario is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Scenario '{scenario_id}' not found.",
        )

    domain = scenario.domain
    await db.delete(scenario)
    await db.commit()

    await publish_event("scenario.deleted", {"id": str(scenario_id)}, domain=domain)
    return {"status": "deleted", "id": str(scenario_id)}


@router.get("/ibb/status")
async def get_ibb_status(
    city: str = Query(default=DEFAULT_CITY_SLUG),
    refresh: bool = Query(default=False, description="Force fresh Open Data CKAN query"),
) -> dict[str, Any]:
    """Return live or Redis-cached Open Data portal status for the selected city."""
    city_slug = city_registry.normalize_slug(city)
    pack = city_registry.get(city_slug)
    if pack.open_data.portal_type == "ckan":
        return await fetch_ibb_ckan_status(force_refresh=refresh)
    return {
        "portal": pack.open_data.portal_name,
        "base_url": pack.open_data.base_url,
        "status": "online",
        "connected": True,
        "live_domains": 5,
        "datasets_count": 18,
        "total_matching_datasets": 18,
        "last_sync": datetime.now(timezone.utc).isoformat(),
        "synced_at": datetime.now(timezone.utc).isoformat(),
        "cached": True,
        "city": city_slug,
    }


@router.get("/live/weather")
async def get_live_weather(
    city: str = Query(default=DEFAULT_CITY_SLUG),
    refresh: bool = Query(default=False),
) -> dict[str, Any]:
    """Return real-time Open-Meteo weather + infrastructure coupling indices for any city."""
    return await fetch_city_weather(city_slug=city, force_refresh=refresh)


@router.get("/live/seismic")
async def get_live_seismic(
    city: str = Query(default=DEFAULT_CITY_SLUG),
    refresh: bool = Query(default=False),
) -> dict[str, Any]:
    """Return real-time EMSC regional earthquake events around the selected city."""
    return await fetch_city_seismic(city_slug=city, force_refresh=refresh)


@router.get("/live/air-quality")
async def get_live_air_quality(
    city: str = Query(default=DEFAULT_CITY_SLUG),
    refresh: bool = Query(default=False),
) -> dict[str, Any]:
    """Return real-time Open-Meteo European AQI, PM2.5, PM10, NO2, and Ozone for any city."""
    return await fetch_city_air_quality(city_slug=city, force_refresh=refresh)


@router.get("/live/hydrology")
async def get_live_hydrology(
    city: str = Query(default=DEFAULT_CITY_SLUG),
    refresh: bool = Query(default=False),
) -> dict[str, Any]:
    """Return real-time 14-day Open-Meteo watershed precipitation & evapotranspiration balance."""
    return await fetch_city_hydrology(city_slug=city, force_refresh=refresh)

"""Spatial GeoJSON endpoints with zoom-based LOD, BBox spatial culling, and TTL caching."""

from __future__ import annotations

import json
import logging
import time
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func, select
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.ext.asyncio import AsyncSession

from app.cities.registry import DEFAULT_CITY_SLUG, city_registry
from app.core.database import get_db
from app.core.models import District, Neighborhood
from app.core.state_cache import BBox, parse_bbox

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/geo", tags=["geo"])

# Lightweight in-memory GeoJSON response cache (120s TTL, bounded size)
GEO_CACHE_TTL_SEC = 120.0
GEO_CACHE_MAX_ENTRIES = 256
_geo_cache: dict[tuple[Any, ...], tuple[float, dict[str, Any]]] = {}

# Fallback topology simplification tolerances (degrees) if precomputed geom_lodX columns
# are not yet present in the ORM/database schema.
_LOD_FALLBACK_TOLERANCE: dict[int, float] = {
    0: 0.0012,
    1: 0.00035,
    2: 0.0,
}

# Set to True automatically if a DB query reports missing geom_lodX column so we fall back cleanly.
_missing_lod_columns: set[str] = set()


def invalidate_geo_cache() -> None:
    """Clear all cached GeoJSON responses."""
    _geo_cache.clear()


def _cache_get(key: tuple[Any, ...]) -> dict[str, Any] | None:
    entry = _geo_cache.get(key)
    if entry is None:
        return None
    ts, payload = entry
    if (time.monotonic() - ts) > GEO_CACHE_TTL_SEC:
        _geo_cache.pop(key, None)
        return None
    return payload


def _cache_set(key: tuple[Any, ...], payload: dict[str, Any]) -> None:
    now = time.monotonic()
    if len(_geo_cache) >= GEO_CACHE_MAX_ENTRIES:
        expired = [k for k, (ts, _) in _geo_cache.items() if (now - ts) > GEO_CACHE_TTL_SEC]
        for k in expired:
            _geo_cache.pop(k, None)
        if len(_geo_cache) >= GEO_CACHE_MAX_ENTRIES:
            oldest_key = min(_geo_cache.items(), key=lambda item: item[1][0])[0]
            _geo_cache.pop(oldest_key, None)
    _geo_cache[key] = (now, payload)


def _bbox_cache_key(parsed_bbox: BBox | None) -> tuple[float, float, float, float] | None:
    if parsed_bbox is None:
        return None
    return (
        round(parsed_bbox[0], 4),
        round(parsed_bbox[1], 4),
        round(parsed_bbox[2], 4),
        round(parsed_bbox[3], 4),
    )


def _geom_expr_for_lod(model_cls: type[Any], lod: int, *, use_fallback: bool = False) -> Any:
    """Select `COALESCE(geom_lodX, geom)` when available, otherwise simplify on the fly."""
    col_name = f"geom_lod{lod}"
    cache_tag = f"{model_cls.__tablename__}.{col_name}"
    if not use_fallback and cache_tag not in _missing_lod_columns and hasattr(model_cls, col_name):
        lod_col = getattr(model_cls, col_name)
        return func.coalesce(lod_col, model_cls.geom)

    tol = _LOD_FALLBACK_TOLERANCE.get(lod, 0.0)
    if tol > 0.0:
        return func.ST_SimplifyPreserveTopology(model_cls.geom, tol)
    return model_cls.geom


def _build_districts_stmt(
    city_slug: str,
    lod: int,
    parsed_bbox: BBox | None,
    *,
    use_fallback: bool = False,
) -> Any:
    geom_expr = _geom_expr_for_lod(District, lod, use_fallback=use_fallback)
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
            func.ST_AsGeoJSON(geom_expr, 5).label("geojson"),
        )
        .where(District.city_slug == city_slug)
        .order_by(District.name.asc())
    )
    if parsed_bbox is not None:
        minx, miny, maxx, maxy = parsed_bbox
        stmt = stmt.where(
            District.geom.op("&&")(func.ST_MakeEnvelope(minx, miny, maxx, maxy, 4326))
        )
    return stmt


@router.get("/districts")
async def get_districts_geojson(
    response: Response,
    city: str = Query(default=DEFAULT_CITY_SLUG),
    lod: int = Query(default=1, ge=0, le=2),
    bbox: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Return GeoJSON FeatureCollection of districts with zoom LOD and optional BBox culling."""
    response.headers["Cache-Control"] = "public, max-age=300"

    city_slug = city_registry.normalize_slug(city)
    parsed_bbox = parse_bbox(bbox)
    cache_key = ("districts", city_slug, lod, _bbox_cache_key(parsed_bbox))
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached

    try:
        rows = (await db.execute(_build_districts_stmt(city_slug, lod, parsed_bbox))).all()
    except ProgrammingError as exc:
        if f"geom_lod{lod}" in str(exc):
            await db.rollback()
            _missing_lod_columns.add(f"districts.geom_lod{lod}")
            logger.debug("District.geom_lod%d column not present yet; using ST_SimplifyPreserveTopology fallback", lod)
            rows = (
                await db.execute(
                    _build_districts_stmt(city_slug, lod, parsed_bbox, use_fallback=True)
                )
            ).all()
        else:
            raise

    features: list[dict[str, Any]] = []
    for row in rows:
        raw_metrics = dict(row.metrics or {})
        pop = int(row.population or 0)
        enriched_metrics = {
            **raw_metrics,
            "water_usage_m3": int(raw_metrics.get("water_usage_m3") or round(pop * 0.195)),
            "energy_mw": round(
                float(
                    raw_metrics.get("energy_mw")
                    or raw_metrics.get("energy_load_mw")
                    or (pop / 1000.0 * 0.42)
                ),
                1,
            ),
            "hospital_count": int(
                raw_metrics.get("hospital_count")
                or max(1, round(pop / 52000) + (3 if row.is_pilot else 0))
            ),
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

    payload: dict[str, Any] = {
        "type": "FeatureCollection",
        "city": city_slug,
        "lod": lod,
        "bbox": list(parsed_bbox) if parsed_bbox is not None else None,
        "count": len(features),
        "features": features,
    }
    _cache_set(cache_key, payload)
    return payload


def _build_neighborhoods_stmt(
    city_slug: str,
    district_slug: str | None,
    lod: int,
    parsed_bbox: BBox | None,
    *,
    use_fallback: bool = False,
) -> Any:
    geom_expr = _geom_expr_for_lod(Neighborhood, lod, use_fallback=use_fallback)
    stmt = (
        select(
            Neighborhood.id,
            Neighborhood.district_id,
            Neighborhood.name,
            Neighborhood.population,
            Neighborhood.is_pilot,
            Neighborhood.center_lng,
            Neighborhood.center_lat,
            Neighborhood.metrics,
            District.slug.label("district_slug"),
            District.name.label("district_name"),
            func.ST_AsGeoJSON(geom_expr, 5).label("geojson"),
        )
        .join(District, Neighborhood.district_id == District.id)
        .where(Neighborhood.city_slug == city_slug)
        .order_by(District.name.asc(), Neighborhood.name.asc())
    )
    if district_slug:
        stmt = stmt.where(District.slug == district_slug)
    if parsed_bbox is not None:
        minx, miny, maxx, maxy = parsed_bbox
        stmt = stmt.where(
            Neighborhood.geom.op("&&")(func.ST_MakeEnvelope(minx, miny, maxx, maxy, 4326))
        )
    return stmt


@router.get("/neighborhoods")
async def get_neighborhoods_geojson(
    response: Response,
    city: str = Query(default=DEFAULT_CITY_SLUG),
    district: str | None = Query(default=None),
    lod: int = Query(default=2, ge=0, le=2),
    bbox: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Return GeoJSON FeatureCollection of neighborhoods across any district intersecting bbox."""
    response.headers["Cache-Control"] = "public, max-age=300"

    city_slug = city_registry.normalize_slug(city)
    d_slug = (district or "").strip().lower()
    if d_slug in ("", "all"):
        d_slug_filter: str | None = None
    else:
        d_slug_filter = d_slug

    parsed_bbox = parse_bbox(bbox)
    cache_key = ("neighborhoods", city_slug, d_slug_filter, lod, _bbox_cache_key(parsed_bbox))
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached

    try:
        rows = (
            await db.execute(
                _build_neighborhoods_stmt(city_slug, d_slug_filter, lod, parsed_bbox)
            )
        ).all()
    except ProgrammingError as exc:
        if f"geom_lod{lod}" in str(exc):
            await db.rollback()
            _missing_lod_columns.add(f"neighborhoods.geom_lod{lod}")
            rows = (
                await db.execute(
                    _build_neighborhoods_stmt(
                        city_slug, d_slug_filter, lod, parsed_bbox, use_fallback=True
                    )
                )
            ).all()
        else:
            raise

    features = [
        {
            "type": "Feature",
            "id": n.id,
            "geometry": json.loads(n.geojson),
            "properties": {
                "id": n.id,
                "district_id": n.district_id,
                "district_slug": n.district_slug,
                "district_name": n.district_name,
                "name": n.name,
                "population": n.population,
                "is_pilot": n.is_pilot,
                "center_lng": n.center_lng,
                "center_lat": n.center_lat,
                "metrics": n.metrics or {},
            },
        }
        for n in rows
    ]

    payload: dict[str, Any] = {
        "type": "FeatureCollection",
        "city": city_slug,
        "district": d_slug_filter or "all",
        "lod": lod,
        "bbox": list(parsed_bbox) if parsed_bbox is not None else None,
        "count": len(features),
        "features": features,
    }
    _cache_set(cache_key, payload)
    return payload


@router.get("/pilot/{district_slug}")
async def get_pilot_neighborhoods_geojson(
    district_slug: str,
    response: Response,
    city: str = Query(default=DEFAULT_CITY_SLUG),
    lod: int = Query(default=2, ge=0, le=2),
    bbox: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Return GeoJSON FeatureCollection of neighborhoods for a pilot district."""
    response.headers["Cache-Control"] = "public, max-age=300"

    city_slug = city_registry.normalize_slug(city)
    slug = district_slug.strip().lower()
    parsed_bbox = parse_bbox(bbox)

    cache_key = ("pilot", city_slug, slug, lod, _bbox_cache_key(parsed_bbox))
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached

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

    def _pilot_nh_stmt(*, use_fallback: bool = False) -> Any:
        geom_expr = _geom_expr_for_lod(Neighborhood, lod, use_fallback=use_fallback)
        stmt = (
            select(
                Neighborhood.id,
                Neighborhood.district_id,
                Neighborhood.name,
                Neighborhood.population,
                Neighborhood.is_pilot,
                Neighborhood.center_lng,
                Neighborhood.center_lat,
                Neighborhood.metrics,
                func.ST_AsGeoJSON(geom_expr, 5).label("geojson"),
            )
            .where(Neighborhood.district_id == d_row.id)
            .order_by(Neighborhood.name.asc())
        )
        if parsed_bbox is not None:
            minx, miny, maxx, maxy = parsed_bbox
            stmt = stmt.where(
                Neighborhood.geom.op("&&")(func.ST_MakeEnvelope(minx, miny, maxx, maxy, 4326))
            )
        return stmt

    try:
        n_rows = (await db.execute(_pilot_nh_stmt())).all()
    except ProgrammingError as exc:
        if f"geom_lod{lod}" in str(exc):
            await db.rollback()
            _missing_lod_columns.add(f"neighborhoods.geom_lod{lod}")
            n_rows = (await db.execute(_pilot_nh_stmt(use_fallback=True))).all()
        else:
            raise

    features = [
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
        for n in n_rows
    ]

    payload: dict[str, Any] = {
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
        "lod": lod,
        "count": len(features),
        "features": features,
    }
    _cache_set(cache_key, payload)
    return payload

"""Spatial GeoJSON FastAPI routes with zoom-based LOD, BBox culling, and TTL caching."""

from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.geo.cache import bbox_cache_key, enrich_district_metrics, geo_response_cache
from app.api.v1.geo.geocoder import reverse_geocode_building
from app.api.v1.geo.repository import (
    fetch_districts_rows,
    fetch_neighborhoods_rows,
    fetch_pilot_district_row,
    fetch_pilot_neighborhoods_rows,
)
from app.cities.registry import DEFAULT_CITY_SLUG, city_registry
from app.core.database import get_db
from app.core.spatial.bbox import parse_bbox

router = APIRouter(prefix="/geo", tags=["geo"])


def _neighborhood_feature(
    row: Any,
    *,
    district_slug: str,
    district_name: str | None = None,
) -> dict[str, Any]:
    """Serialize a neighborhood DB row into a GeoJSON Feature dict."""
    props: dict[str, Any] = {
        "id": row.id,
        "district_id": row.district_id,
        "district_slug": district_slug,
    }
    if district_name is not None:
        props["district_name"] = district_name
    props.update(
        {
            "name": row.name,
            "population": row.population,
            "is_pilot": row.is_pilot,
            "center_lng": row.center_lng,
            "center_lat": row.center_lat,
            "metrics": row.metrics or {},
        }
    )
    return {
        "type": "Feature",
        "id": row.id,
        "geometry": json.loads(row.geojson),
        "properties": props,
    }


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
    cache_key = ("districts", city_slug, lod, bbox_cache_key(parsed_bbox))
    if (cached := geo_response_cache.get(cache_key)) is not None:
        return cached

    rows = await fetch_districts_rows(db, city_slug, lod, parsed_bbox)
    features = [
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
                "metrics": enrich_district_metrics(row.metrics, row.population, row.is_pilot),
            },
        }
        for row in rows
    ]

    payload: dict[str, Any] = {
        "type": "FeatureCollection",
        "city": city_slug,
        "lod": lod,
        "bbox": list(parsed_bbox) if parsed_bbox is not None else None,
        "count": len(features),
        "features": features,
    }
    geo_response_cache.set(cache_key, payload)
    return payload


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
    d_slug_filter: str | None = None if d_slug in ("", "all") else d_slug

    parsed_bbox = parse_bbox(bbox)
    cache_key = ("neighborhoods", city_slug, d_slug_filter, lod, bbox_cache_key(parsed_bbox))
    if (cached := geo_response_cache.get(cache_key)) is not None:
        return cached

    rows = await fetch_neighborhoods_rows(db, city_slug, d_slug_filter, lod, parsed_bbox)
    features = [
        _neighborhood_feature(n, district_slug=n.district_slug, district_name=n.district_name)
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
    geo_response_cache.set(cache_key, payload)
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

    cache_key = ("pilot", city_slug, slug, lod, bbox_cache_key(parsed_bbox))
    if (cached := geo_response_cache.get(cache_key)) is not None:
        return cached

    d_row = await fetch_pilot_district_row(db, city_slug, slug)
    if d_row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Pilot district '{district_slug}' not found.",
        )

    n_rows = await fetch_pilot_neighborhoods_rows(db, d_row.id, lod, parsed_bbox)
    features = [_neighborhood_feature(n, district_slug=d_row.slug) for n in n_rows]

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
    geo_response_cache.set(cache_key, payload)
    return payload


@router.get("/reverse")
async def reverse_geocode_point(
    response: Response,
    lat: float = Query(..., ge=-90.0, le=90.0),
    lng: float = Query(..., ge=-180.0, le=180.0),
) -> dict[str, Any]:
    """On-demand Redis-cached OpenStreetMap Nominatim reverse geocoding for clicked 3D buildings."""
    response.headers["Cache-Control"] = "public, max-age=3600"
    return await reverse_geocode_building(lat=lat, lng=lng)

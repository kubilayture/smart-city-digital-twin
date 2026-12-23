"""Spatial GeoJSON endpoints for city districts and pilot neighborhoods."""

from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.cities.registry import DEFAULT_CITY_SLUG, city_registry
from app.core.database import get_db
from app.core.models import District, Neighborhood

router = APIRouter(prefix="/geo", tags=["geo"])


@router.get("/districts")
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

    return {
        "type": "FeatureCollection",
        "count": len(features),
        "features": features,
    }


@router.get("/pilot/{district_slug}")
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

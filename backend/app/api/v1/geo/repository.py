"""PostGIS spatial query builders with zoom-LOD selection and schema fallback."""

from __future__ import annotations

import logging
from collections.abc import Callable, Sequence
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models import District, Neighborhood
from app.core.spatial.bbox import BBox

logger = logging.getLogger(__name__)

# Fallback topology simplification tolerances (degrees) if precomputed geom_lodX columns
# are not yet present in the ORM/database schema.
_LOD_FALLBACK_TOLERANCE: dict[int, float] = {0: 0.0012, 1: 0.00035, 2: 0.0}

# Populated automatically when a DB query reports a missing geom_lodX column.
_missing_lod_columns: set[str] = set()


def _geom_expr_for_lod(model_cls: type[Any], lod: int, *, use_fallback: bool = False) -> Any:
    """Select ``COALESCE(geom_lodX, geom)`` when available, otherwise simplify on the fly."""
    col_name = f"geom_lod{lod}"
    cache_tag = f"{model_cls.__tablename__}.{col_name}"
    if not use_fallback and cache_tag not in _missing_lod_columns and hasattr(model_cls, col_name):
        return func.coalesce(getattr(model_cls, col_name), model_cls.geom)

    tol = _LOD_FALLBACK_TOLERANCE.get(lod, 0.0)
    return func.ST_SimplifyPreserveTopology(model_cls.geom, tol) if tol > 0.0 else model_cls.geom


def _apply_bbox_filter(stmt: Any, geom_col: Any, parsed_bbox: BBox | None) -> Any:
    """Apply PostGIS ``&&`` bounding-box envelope culling when ``parsed_bbox`` is set."""
    if parsed_bbox is None:
        return stmt
    minx, miny, maxx, maxy = parsed_bbox
    return stmt.where(geom_col.op("&&")(func.ST_MakeEnvelope(minx, miny, maxx, maxy, 4326)))


async def _execute_with_lod_fallback(
    db: AsyncSession,
    table_name: str,
    lod: int,
    stmt_factory: Callable[[bool], Any],
) -> Sequence[Any]:
    """Execute a LOD query, retrying with ST_SimplifyPreserveTopology if geom_lodX is absent."""
    try:
        return (await db.execute(stmt_factory(False))).all()
    except ProgrammingError as exc:
        if f"geom_lod{lod}" in str(exc):
            await db.rollback()
            _missing_lod_columns.add(f"{table_name}.geom_lod{lod}")
            logger.debug(
                "%s.geom_lod%d column not present yet; using ST_SimplifyPreserveTopology fallback",
                table_name,
                lod,
            )
            return (await db.execute(stmt_factory(True))).all()
        raise


def build_districts_stmt(
    city_slug: str,
    lod: int,
    parsed_bbox: BBox | None,
    *,
    use_fallback: bool = False,
) -> Any:
    """Build PostGIS SELECT statement for city districts at the requested LOD and BBox."""
    geom_expr = _geom_expr_for_lod(District, lod, use_fallback=use_fallback)
    stmt = (
        select(
            District.id, District.slug, District.name, District.side,
            District.population, District.area_km2, District.is_pilot,
            District.center_lng, District.center_lat, District.metrics,
            func.ST_AsGeoJSON(geom_expr, 5).label("geojson"),
        )
        .where(District.city_slug == city_slug)
        .order_by(District.name.asc())
    )
    return _apply_bbox_filter(stmt, District.geom, parsed_bbox)


async def fetch_districts_rows(
    db: AsyncSession,
    city_slug: str,
    lod: int,
    parsed_bbox: BBox | None,
) -> Sequence[Any]:
    """Fetch district rows with GeoJSON geometries for the given city, LOD, and BBox."""
    return await _execute_with_lod_fallback(
        db,
        "districts",
        lod,
        lambda fb: build_districts_stmt(city_slug, lod, parsed_bbox, use_fallback=fb),
    )


def build_neighborhoods_stmt(
    city_slug: str,
    district_slug: str | None,
    lod: int,
    parsed_bbox: BBox | None,
    *,
    use_fallback: bool = False,
) -> Any:
    """Build PostGIS SELECT statement for city neighborhoods with optional district/BBox filters."""
    geom_expr = _geom_expr_for_lod(Neighborhood, lod, use_fallback=use_fallback)
    stmt = (
        select(
            Neighborhood.id, Neighborhood.district_id, Neighborhood.name,
            Neighborhood.population, Neighborhood.is_pilot,
            Neighborhood.center_lng, Neighborhood.center_lat, Neighborhood.metrics,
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
    return _apply_bbox_filter(stmt, Neighborhood.geom, parsed_bbox)


async def fetch_neighborhoods_rows(
    db: AsyncSession,
    city_slug: str,
    district_slug: str | None,
    lod: int,
    parsed_bbox: BBox | None,
) -> Sequence[Any]:
    """Fetch neighborhood rows with GeoJSON geometries for the given filters and LOD."""
    return await _execute_with_lod_fallback(
        db,
        "neighborhoods",
        lod,
        lambda fb: build_neighborhoods_stmt(
            city_slug, district_slug, lod, parsed_bbox, use_fallback=fb
        ),
    )


async def fetch_pilot_district_row(
    db: AsyncSession,
    city_slug: str,
    district_slug: str,
) -> Any | None:
    """Fetch a single district row along with its PostGIS envelope bounds."""
    stmt = select(
        District.id, District.slug, District.name, District.side,
        District.population, District.area_km2, District.is_pilot,
        District.center_lng, District.center_lat, District.metrics,
        func.ST_XMin(District.geom).label("minx"),
        func.ST_YMin(District.geom).label("miny"),
        func.ST_XMax(District.geom).label("maxx"),
        func.ST_YMax(District.geom).label("maxy"),
    ).where(District.city_slug == city_slug, District.slug == district_slug)
    return (await db.execute(stmt)).first()


async def fetch_pilot_neighborhoods_rows(
    db: AsyncSession,
    district_id: int,
    lod: int,
    parsed_bbox: BBox | None,
) -> Sequence[Any]:
    """Fetch neighborhood rows belonging to a pilot district at the requested LOD and BBox."""

    def _stmt_factory(use_fallback: bool) -> Any:
        geom_expr = _geom_expr_for_lod(Neighborhood, lod, use_fallback=use_fallback)
        stmt = (
            select(
                Neighborhood.id, Neighborhood.district_id, Neighborhood.name,
                Neighborhood.population, Neighborhood.is_pilot,
                Neighborhood.center_lng, Neighborhood.center_lat, Neighborhood.metrics,
                func.ST_AsGeoJSON(geom_expr, 5).label("geojson"),
            )
            .where(Neighborhood.district_id == district_id)
            .order_by(Neighborhood.name.asc())
        )
        return _apply_bbox_filter(stmt, Neighborhood.geom, parsed_bbox)

    return await _execute_with_lod_fallback(db, "neighborhoods", lod, _stmt_factory)

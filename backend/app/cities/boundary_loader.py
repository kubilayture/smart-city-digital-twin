"""Real ADM2 GeoJSON boundary overlay, 3-tier PostGIS LOD generation, and neighborhood re-clipping."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.cities.base import CityPack

logger = logging.getLogger(__name__)

_LOD_TOLERANCES: tuple[tuple[str, float], ...] = (
    ("lod0", 0.0012),
    ("lod1", 0.00028),
    ("lod2", 0.00004),
)

_ALLOWED_LOD_TABLES = frozenset({"districts", "neighborhoods"})


async def _overlay_district_polygons(
    session: AsyncSession,
    city_slug: str,
    features: list[dict[str, Any]],
) -> int:
    """Update PostGIS `districts.geom` & surface centroids from ADM2 GeoJSON features."""
    updated = 0
    for feat in features:
        props = feat.get("properties") or {}
        slug = str(props.get("slug") or "").strip().lower()
        geom = feat.get("geometry")
        if not slug or not geom:
            continue
        res = await session.execute(
            text(
                """
                UPDATE districts
                SET geom = ST_Multi(
                        ST_CollectionExtract(
                            ST_MakeValid(ST_SetSRID(ST_GeomFromGeoJSON(:gj), 4326)),
                            3
                        )
                    ),
                    center_lng = ST_X(
                        ST_PointOnSurface(
                            ST_CollectionExtract(
                                ST_MakeValid(ST_SetSRID(ST_GeomFromGeoJSON(:gj), 4326)),
                                3
                            )
                        )
                    ),
                    center_lat = ST_Y(
                        ST_PointOnSurface(
                            ST_CollectionExtract(
                                ST_MakeValid(ST_SetSRID(ST_GeomFromGeoJSON(:gj), 4326)),
                                3
                            )
                        )
                    )
                WHERE city_slug = :city_slug AND slug = :slug
                """
            ),
            {"gj": json.dumps(geom), "city_slug": city_slug, "slug": slug},
        )
        if res.rowcount:
            updated += int(res.rowcount)
    return updated


def _build_lod_sql(table: str, *, use_coverage: bool, partition_by: str | None) -> str:
    """Build parameterized 3-tier PostGIS LOD simplification UPDATE statement."""
    if table not in _ALLOWED_LOD_TABLES:
        raise ValueError(f"Unsupported LOD table: {table!r}")
    over_clause = f"OVER (PARTITION BY {partition_by})" if partition_by else "OVER ()"
    select_cols: list[str] = []
    for alias, tol in _LOD_TOLERANCES:
        expr = (
            f"ST_CoverageSimplify(geom, {tol}) {over_clause}"
            if use_coverage
            else f"ST_SimplifyPreserveTopology(geom, {tol})"
        )
        select_cols.append(
            f"ST_Multi(ST_CollectionExtract(ST_MakeValid({expr}), 3)) AS {alias}"
        )
    cols_sql = ",\n                    ".join(select_cols)
    return f"""
        WITH lods AS (
            SELECT
                id,
                {cols_sql}
            FROM {table}
            WHERE city_slug = :city_slug
        )
        UPDATE {table} t
        SET geom_lod0 = CASE
                WHEN l.lod0 IS NOT NULL AND NOT ST_IsEmpty(l.lod0) THEN l.lod0
                ELSE t.geom
            END,
            geom_lod1 = CASE
                WHEN l.lod1 IS NOT NULL AND NOT ST_IsEmpty(l.lod1) THEN l.lod1
                ELSE t.geom
            END,
            geom_lod2 = CASE
                WHEN l.lod2 IS NOT NULL AND NOT ST_IsEmpty(l.lod2) THEN l.lod2
                ELSE t.geom
            END
        FROM lods l
        WHERE t.id = l.id
    """


async def _populate_table_lods(
    session: AsyncSession,
    table: str,
    city_slug: str,
    *,
    partition_by: str | None = None,
) -> str:
    """Populate `geom_lod0/1/2` preferring `ST_CoverageSimplify`, falling back cleanly."""
    try:
        async with session.begin_nested():
            await session.execute(
                text(_build_lod_sql(table, use_coverage=True, partition_by=partition_by)),
                {"city_slug": city_slug},
            )
        return "ST_CoverageSimplify"
    except Exception as cov_exc:
        logger.info(
            "ST_CoverageSimplify unavailable for %s/'%s' (%s); falling back to ST_SimplifyPreserveTopology.",
            table,
            city_slug,
            str(cov_exc).splitlines()[0],
        )
        await session.execute(
            text(_build_lod_sql(table, use_coverage=False, partition_by=partition_by)),
            {"city_slug": city_slug},
        )
        return "ST_SimplifyPreserveTopology"


async def _clip_neighborhoods_to_districts(session: AsyncSession, city_slug: str) -> int:
    """Re-clip all city neighborhoods against their parent district's `COALESCE(geom_lod2, geom)`."""
    clip_res = await session.execute(
        text(
            """
            WITH clipped AS (
                SELECT
                    n.id,
                    ST_Multi(
                        ST_CollectionExtract(
                            ST_MakeValid(
                                ST_Intersection(n.geom, COALESCE(d.geom_lod2, d.geom))
                            ),
                            3
                        )
                    ) AS clipped_geom
                FROM neighborhoods n
                JOIN districts d ON d.id = n.district_id
                WHERE n.city_slug = :city_slug
                  AND ST_Intersects(n.geom, COALESCE(d.geom_lod2, d.geom))
            )
            UPDATE neighborhoods n
            SET geom = c.clipped_geom,
                center_lng = ST_X(ST_PointOnSurface(c.clipped_geom)),
                center_lat = ST_Y(ST_PointOnSurface(c.clipped_geom))
            FROM clipped c
            WHERE n.id = c.id
              AND c.clipped_geom IS NOT NULL
              AND NOT ST_IsEmpty(c.clipped_geom)
            """
        ),
        {"city_slug": city_slug},
    )
    return int(clip_res.rowcount or 0)


async def apply_real_district_boundaries(session: AsyncSession, pack: CityPack) -> None:
    """Overlay real ADM2 GeoJSON administrative polygons, build 3-tier LODs, and clip neighborhoods."""
    geojson_path = Path(__file__).resolve().parent / pack.slug / "districts.geojson"
    if not geojson_path.exists():
        return

    try:
        raw = json.loads(geojson_path.read_text(encoding="utf-8"))
        features = raw.get("features") or []
        updated = await _overlay_district_polygons(session, pack.slug, features)
        district_lod_method = await _populate_table_lods(session, "districts", pack.slug)
        clipped_neighborhoods = await _clip_neighborhoods_to_districts(session, pack.slug)
        await _populate_table_lods(
            session, "neighborhoods", pack.slug, partition_by="district_id"
        )
        await session.commit()
        logger.info(
            "Applied %d real ADM2 PostGIS district polygons (%s LODs) and clipped %d neighborhoods for city '%s'",
            updated,
            district_lod_method,
            clipped_neighborhoods,
            pack.slug,
        )
    except Exception as exc:
        logger.warning(
            "Could not apply real district boundaries for '%s': %s",
            pack.slug,
            exc,
        )
        await session.rollback()

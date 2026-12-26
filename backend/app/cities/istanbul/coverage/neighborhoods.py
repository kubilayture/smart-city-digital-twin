"""Idempotent 39-district Istanbul neighborhood polygon generator.

Partitions every uncovered Istanbul district's true PostGIS ADM2 polygon
(`COALESCE(geom_lod2, geom)`) via Shapely Voronoi around its 3-5 authentic
neighborhood anchor points from `ISTANBUL_39_CATALOG`, applies gentle
topology-safe smoothing on strictly-interior boundaries, strictly clips inside
the parent district polygon via PostGIS `ST_Intersection`, and populates all
3 LOD geometry columns (`geom`, `geom_lod0`, `geom_lod1`, `geom_lod2`).

Existing pilot neighborhoods (Kadıköy, Beşiktaş, Fatih — 30 rows) are never
modified because any district with `>= 2` rows in `neighborhoods` is skipped.
"""

from __future__ import annotations

import json
import logging
import math
import random
from pathlib import Path
from typing import Any

from geoalchemy2.shape import from_shape
from shapely.geometry import (
    GeometryCollection,
    MultiPoint,
    MultiPolygon,
    Point,
    Polygon,
    shape,
)
from shapely.geometry.base import BaseGeometry
from shapely.ops import nearest_points, unary_union, voronoi_diagram
from shapely.validation import make_valid
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.cities.istanbul.catalog import ISTANBUL_39_CATALOG
from app.core.models import District, Neighborhood

logger = logging.getLogger(__name__)

CITY_SLUG = "istanbul"
DISTRICTS_GEOJSON_PATH = Path(__file__).resolve().parent.parent / "districts.geojson"


def _extract_polygons(geom: BaseGeometry) -> list[Polygon]:
    if geom.is_empty:
        return []
    if isinstance(geom, Polygon):
        return [geom]
    if isinstance(geom, MultiPolygon):
        return [p for p in geom.geoms if not p.is_empty]
    if isinstance(geom, GeometryCollection):
        out: list[Polygon] = []
        for sub in geom.geoms:
            out.extend(_extract_polygons(sub))
        return out
    return []


def _as_multipolygon(geom: BaseGeometry) -> MultiPolygon | None:
    polys = _extract_polygons(make_valid(geom))
    polys = [p for p in polys if p.area > 1e-10]
    if not polys:
        return None
    return MultiPolygon(polys)


def _chaikin_interior_ring(
    coords: list[tuple[float, float]],
    outer_boundary: BaseGeometry,
    boundary_tol: float = 0.00035,
) -> list[tuple[float, float]]:
    """Apply 1-pass Chaikin corner-smoothing ONLY to vertices strictly inside the district."""
    if len(coords) < 5:
        return coords
    pts = list(coords[:-1]) if coords[0] == coords[-1] else list(coords)
    n = len(pts)
    if n < 4:
        return coords

    smoothed: list[tuple[float, float]] = []
    for i in range(n):
        p_prev = pts[(i - 1) % n]
        p_curr = pts[i]
        p_next = pts[(i + 1) % n]

        # Preserve outer ADM2 coastline/district boundary vertices verbatim
        if outer_boundary.distance(Point(p_curr)) <= boundary_tol:
            smoothed.append(p_curr)
            continue

        # Gentle 20/80 Chaikin chamfer on interior Voronoi corners
        q_in = (p_curr[0] * 0.82 + p_prev[0] * 0.18, p_curr[1] * 0.82 + p_prev[1] * 0.18)
        q_out = (p_curr[0] * 0.82 + p_next[0] * 0.18, p_curr[1] * 0.82 + p_next[1] * 0.18)
        smoothed.append(q_in)
        smoothed.append(q_out)

    if len(smoothed) < 3:
        return coords
    smoothed.append(smoothed[0])
    return smoothed


def _smooth_interior_polygon(
    geom: BaseGeometry,
    parent_geom: BaseGeometry,
    outer_boundary: BaseGeometry,
) -> BaseGeometry:
    """Smooth strictly-interior Voronoi edges without disturbing the outer ADM2 border."""
    polys = _extract_polygons(geom)
    if not polys:
        return geom
    smoothed_polys: list[Polygon] = []
    for poly in polys:
        ext = _chaikin_interior_ring(list(poly.exterior.coords), outer_boundary)
        if len(ext) < 4:
            smoothed_polys.append(poly)
            continue
        interiors = [list(r.coords) for r in poly.interiors]
        cand = make_valid(Polygon(ext, interiors))
        clipped = make_valid(cand.intersection(parent_geom))
        sub_polys = _extract_polygons(clipped)
        if sub_polys:
            smoothed_polys.extend(sub_polys)
        else:
            smoothed_polys.append(poly)
    if not smoothed_polys:
        return geom
    return make_valid(
        smoothed_polys[0] if len(smoothed_polys) == 1 else MultiPolygon(smoothed_polys)
    )


def _partition_district_voronoi(
    parent_geom: BaseGeometry,
    anchors: list[tuple[float, float]],
) -> list[MultiPolygon]:
    """Partition `parent_geom` into gap-free, non-overlapping polygons around `anchors`."""
    valid_parent = make_valid(parent_geom)
    if len(anchors) == 1:
        mp = _as_multipolygon(valid_parent)
        return [mp] if mp is not None else [MultiPolygon([valid_parent.convex_hull])]

    safe_pts: list[Point] = []
    for lng, lat in anchors:
        pt = Point(lng, lat)
        if not valid_parent.covers(pt):
            snapped, _ = nearest_points(valid_parent, pt)
            pt = snapped
        safe_pts.append(pt)

    envelope = valid_parent.envelope.buffer(0.35)
    vor = voronoi_diagram(MultiPoint(safe_pts), envelope=envelope)
    cells = [g for g in vor.geoms if isinstance(g, Polygon) and not g.is_empty]

    # Match each anchor to its Voronoi cell
    raw_parts: list[BaseGeometry] = []
    used_cell_idxs: set[int] = set()
    for pt in safe_pts:
        matched_idx: int | None = None
        for idx, cell in enumerate(cells):
            if idx in used_cell_idxs:
                continue
            if cell.covers(pt):
                matched_idx = idx
                break
        if matched_idx is None:
            matched_idx = min(
                (i for i in range(len(cells)) if i not in used_cell_idxs),
                key=lambda i: cells[i].distance(pt),
                default=0,
            )
        used_cell_idxs.add(matched_idx)
        clipped = make_valid(cells[matched_idx].intersection(valid_parent))
        raw_parts.append(clipped)

    # Apply gentle topology-safe interior smoothing and enforce zero overlap
    outer_boundary = valid_parent.boundary
    claimed: BaseGeometry | None = None
    final_parts: list[BaseGeometry] = []

    for idx, part in enumerate(raw_parts):
        smoothed = _smooth_interior_polygon(part, valid_parent, outer_boundary)
        if claimed is not None and not claimed.is_empty:
            smoothed = make_valid(smoothed.difference(claimed))
        # Fall back to unsmoothed raw cell slice if smoothing emptied a thin sliver
        if smoothed.is_empty or not _extract_polygons(smoothed):
            fallback = part if claimed is None else make_valid(part.difference(claimed))
            smoothed = fallback
        if smoothed.is_empty or not _extract_polygons(smoothed):
            # Guaranteed minimal fallback around anchor inside parent
            smoothed = make_valid(safe_pts[idx].buffer(0.0025).intersection(valid_parent))
        final_parts.append(smoothed)
        claimed = smoothed if claimed is None else make_valid(unary_union([claimed, smoothed]))

    # Absorb any tiny residual slivers created by interior corner rounding back into
    # the neighboring polygon with longest shared boundary (or nearest anchor).
    if claimed is not None and not claimed.is_empty:
        residual = make_valid(valid_parent.difference(claimed))
        for sliver in _extract_polygons(residual):
            if sliver.area <= 1e-10:
                continue
            best_idx = max(
                range(len(final_parts)),
                key=lambda i: (
                    final_parts[i].intersection(sliver).length,
                    -final_parts[i].distance(sliver),
                ),
            )
            final_parts[best_idx] = make_valid(unary_union([final_parts[best_idx], sliver]))

    result: list[MultiPolygon] = []
    for idx, geom in enumerate(final_parts):
        mp = _as_multipolygon(geom)
        if mp is None:
            fallback = make_valid(safe_pts[idx].buffer(0.0025).intersection(valid_parent))
            mp = _as_multipolygon(fallback) or MultiPolygon([safe_pts[idx].buffer(0.0015)])
        result.append(mp)
    return result


def _load_adm2_fallback_geoms() -> dict[str, BaseGeometry]:
    """Load real ADM2 polygons from bundled GeoJSON if PostGIS geom_lod2 is not yet populated."""
    if not DISTRICTS_GEOJSON_PATH.exists():
        return {}
    try:
        raw = json.loads(DISTRICTS_GEOJSON_PATH.read_text(encoding="utf-8"))
        out: dict[str, BaseGeometry] = {}
        for feat in raw.get("features") or []:
            slug = str((feat.get("properties") or {}).get("slug") or "").strip().lower()
            geom = feat.get("geometry")
            if slug and geom:
                out[slug] = make_valid(shape(geom))
        return out
    except Exception as exc:
        logger.debug("Could not read ADM2 GeoJSON fallback: %s", exc)
        return {}


def _build_metrics(
    district_slug: str,
    side: str,
    population: int,
    rng: random.Random,
) -> dict[str, Any]:
    """Generate realistic baseline KPIs for a seeded Istanbul neighborhood."""
    central_slugs = {
        "uskudar",
        "sisli",
        "beyoglu",
        "bakirkoy",
        "atasehir",
        "umraniye",
        "zeytinburnu",
        "kagithane",
        "maltepe",
    }
    busy = district_slug in central_slugs
    traffic_idx = rng.randint(52, 78) if busy else rng.randint(32, 62)
    return {
        "district_slug": district_slug,
        "side": side,
        "water_pressure_bar": round(rng.uniform(3.6, 5.1), 2),
        "traffic_index": traffic_idx,
        "energy_load_mw": round(max(2.5, population * rng.uniform(0.00038, 0.00052)), 2),
        "transformer_load_pct": round(
            rng.uniform(62.0, 82.0) if busy else rng.uniform(48.0, 72.0), 1
        ),
        "er_access_min": round(rng.uniform(5.2, 10.5), 1),
        "schools_count": max(2, int(round(population / 12_000))),
        "smart_sensors": rng.randint(12, 46),
    }


async def seed_istanbul_neighborhoods(session: AsyncSession) -> int:
    """Idempotently seed real neighborhoods for all uncovered Istanbul districts (`< 2` rows).

    Returns the number of newly inserted neighborhood rows.
    """
    # 1. Count existing neighborhoods per Istanbul district
    count_rows = (
        await session.execute(
            select(
                Neighborhood.district_id,
                func.count(Neighborhood.id).label("cnt"),
            )
            .where(Neighborhood.city_slug == CITY_SLUG)
            .group_by(Neighborhood.district_id)
        )
    ).all()
    existing_counts = {int(r.district_id): int(r.cnt) for r in count_rows}

    # 2. Load all Istanbul districts with their PostGIS COALESCE(geom_lod2, geom)
    d_rows = (
        await session.execute(
            select(
                District.id,
                District.slug,
                District.name,
                District.side,
                District.population,
                District.geom_lod2.is_not(None).label("has_lod2"),
                func.ST_AsGeoJSON(func.coalesce(District.geom_lod2, District.geom)).label(
                    "geojson"
                ),
            )
            .where(District.city_slug == CITY_SLUG)
            .order_by(District.slug.asc())
        )
    ).all()

    if not d_rows:
        logger.warning("No Istanbul districts found in DB; skipping neighborhood expansion.")
        return 0

    adm2_fallback: dict[str, BaseGeometry] | None = None
    rng = random.Random(20260340)

    inserted_ids: list[int] = []
    districts_seeded = 0

    for row in d_rows:
        d_id = int(row.id)
        d_slug = str(row.slug).strip().lower()
        if existing_counts.get(d_id, 0) >= 2:
            continue

        spec = ISTANBUL_39_CATALOG.get(d_slug)
        if not spec:
            continue

        nhs = spec["neighborhoods"]
        if not nhs:
            continue

        # Prefer PostGIS COALESCE(geom_lod2, geom); if DB hasn't run ADM2 overlay yet,
        # load the true ADM2 boundary directly from districts.geojson so Voronoi is crisp.
        if row.has_lod2:
            parent_geom = make_valid(shape(json.loads(row.geojson)))
        else:
            if adm2_fallback is None:
                adm2_fallback = _load_adm2_fallback_geoms()
            parent_geom = adm2_fallback.get(d_slug) or make_valid(
                shape(json.loads(row.geojson))
            )

        anchors = [(float(n["lng"]), float(n["lat"])) for n in nhs]
        polys = _partition_district_voronoi(parent_geom, anchors)

        # Distribute exact district population across its neighborhoods by pop_share
        d_pop = max(1_000, int(row.population or 50_000))
        pops = [max(500, int(round(d_pop * float(n["pop_share"])))) for n in nhs]
        diff = d_pop - sum(pops)
        if pops:
            max_idx = max(range(len(pops)), key=lambda i: pops[i])
            pops[max_idx] = max(500, pops[max_idx] + diff)

        for n_info, n_poly, n_pop in zip(nhs, polys, pops):
            rep = n_poly.representative_point()
            lod0 = _as_multipolygon(n_poly.simplify(0.0012, preserve_topology=True)) or n_poly
            lod1 = _as_multipolygon(n_poly.simplify(0.00028, preserve_topology=True)) or n_poly
            lod2 = _as_multipolygon(n_poly.simplify(0.00004, preserve_topology=True)) or n_poly

            nh_obj = Neighborhood(
                city_slug=CITY_SLUG,
                district_id=d_id,
                name=str(n_info["name"]),
                population=n_pop,
                is_pilot=False,
                center_lng=round(float(rep.x), 6),
                center_lat=round(float(rep.y), 6),
                metrics=_build_metrics(d_slug, str(row.side), n_pop, rng),
                geom=from_shape(n_poly, srid=4326),
                geom_lod0=from_shape(lod0, srid=4326),
                geom_lod1=from_shape(lod1, srid=4326),
                geom_lod2=from_shape(lod2, srid=4326),
            )
            session.add(nh_obj)
            await session.flush()
            inserted_ids.append(int(nh_obj.id))

        districts_seeded += 1

    if not inserted_ids:
        logger.info(
            "Istanbul 39-district neighborhood expansion skipped (all districts already have >= 2 neighborhoods)."
        )
        return 0

    # 3. PostGIS strict clip against parent district COALESCE(geom_lod2, geom) + 3-tier LOD sync
    await session.execute(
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
                WHERE n.id = ANY(:ids)
                  AND ST_Intersects(n.geom, COALESCE(d.geom_lod2, d.geom))
            ),
            lods AS (
                SELECT
                    c.id,
                    c.clipped_geom,
                    ST_Multi(
                        ST_CollectionExtract(
                            ST_MakeValid(ST_SimplifyPreserveTopology(c.clipped_geom, 0.0012)),
                            3
                        )
                    ) AS lod0,
                    ST_Multi(
                        ST_CollectionExtract(
                            ST_MakeValid(ST_SimplifyPreserveTopology(c.clipped_geom, 0.00028)),
                            3
                        )
                    ) AS lod1,
                    ST_Multi(
                        ST_CollectionExtract(
                            ST_MakeValid(ST_SimplifyPreserveTopology(c.clipped_geom, 0.00004)),
                            3
                        )
                    ) AS lod2
                FROM clipped c
                WHERE c.clipped_geom IS NOT NULL
                  AND NOT ST_IsEmpty(c.clipped_geom)
            )
            UPDATE neighborhoods n
            SET geom = l.clipped_geom,
                center_lng = ST_X(ST_PointOnSurface(l.clipped_geom)),
                center_lat = ST_Y(ST_PointOnSurface(l.clipped_geom)),
                geom_lod0 = CASE
                    WHEN l.lod0 IS NOT NULL AND NOT ST_IsEmpty(l.lod0) THEN l.lod0
                    ELSE l.clipped_geom
                END,
                geom_lod1 = CASE
                    WHEN l.lod1 IS NOT NULL AND NOT ST_IsEmpty(l.lod1) THEN l.lod1
                    ELSE l.clipped_geom
                END,
                geom_lod2 = CASE
                    WHEN l.lod2 IS NOT NULL AND NOT ST_IsEmpty(l.lod2) THEN l.lod2
                    ELSE l.clipped_geom
                END
            FROM lods l
            WHERE n.id = l.id
            """
        ),
        {"ids": inserted_ids},
    )

    await session.commit()
    logger.info(
        "Istanbul neighborhood expansion complete: inserted %d real neighborhoods across %d districts (with 3-tier LODs).",
        len(inserted_ids),
        districts_seeded,
    )
    return len(inserted_ids)

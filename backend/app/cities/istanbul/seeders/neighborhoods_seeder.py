"""Idempotent 39-district Istanbul neighborhood polygon generator using shared geometry ops."""

from __future__ import annotations

import logging
import random
from pathlib import Path
from typing import Any

from geoalchemy2.shape import from_shape
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.cities.istanbul.data.districts_catalog import CITY_SLUG
from app.cities.istanbul.data.neighborhoods_catalog import ISTANBUL_39_CATALOG
from app.cities.seeding_helpers import load_city_district_geoms
from app.core.models import Neighborhood
from app.core.spatial.geometry_ops import as_multipolygon, partition_voronoi

logger = logging.getLogger(__name__)

DISTRICTS_GEOJSON_PATH = Path(__file__).resolve().parent.parent / "districts.geojson"

_CENTRAL_SLUGS = frozenset(
    {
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
)


def _build_metrics(
    district_slug: str, side: str, population: int, rng: random.Random
) -> dict[str, Any]:
    busy = district_slug in _CENTRAL_SLUGS
    return {
        "district_slug": district_slug,
        "side": side,
        "water_pressure_bar": round(rng.uniform(3.6, 5.1), 2),
        "traffic_index": rng.randint(52, 78) if busy else rng.randint(32, 62),
        "energy_load_mw": round(max(2.5, population * rng.uniform(0.00038, 0.00052)), 2),
        "transformer_load_pct": round(
            rng.uniform(62.0, 82.0) if busy else rng.uniform(48.0, 72.0), 1
        ),
        "er_access_min": round(rng.uniform(5.2, 10.5), 1),
        "schools_count": max(2, int(round(population / 12_000))),
        "smart_sensors": rng.randint(12, 46),
    }


async def _sync_clipped_lods(session: AsyncSession, inserted_ids: list[int]) -> None:
    """Strictly clip newly inserted neighborhoods against parent district & sync 3-tier LODs."""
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
                    ST_Multi(ST_CollectionExtract(ST_MakeValid(ST_SimplifyPreserveTopology(c.clipped_geom, 0.0012)), 3)) AS lod0,
                    ST_Multi(ST_CollectionExtract(ST_MakeValid(ST_SimplifyPreserveTopology(c.clipped_geom, 0.00028)), 3)) AS lod1,
                    ST_Multi(ST_CollectionExtract(ST_MakeValid(ST_SimplifyPreserveTopology(c.clipped_geom, 0.00004)), 3)) AS lod2
                FROM clipped c
                WHERE c.clipped_geom IS NOT NULL AND NOT ST_IsEmpty(c.clipped_geom)
            )
            UPDATE neighborhoods n
            SET geom = l.clipped_geom,
                center_lng = ST_X(ST_PointOnSurface(l.clipped_geom)),
                center_lat = ST_Y(ST_PointOnSurface(l.clipped_geom)),
                geom_lod0 = CASE WHEN l.lod0 IS NOT NULL AND NOT ST_IsEmpty(l.lod0) THEN l.lod0 ELSE l.clipped_geom END,
                geom_lod1 = CASE WHEN l.lod1 IS NOT NULL AND NOT ST_IsEmpty(l.lod1) THEN l.lod1 ELSE l.clipped_geom END,
                geom_lod2 = CASE WHEN l.lod2 IS NOT NULL AND NOT ST_IsEmpty(l.lod2) THEN l.lod2 ELSE l.clipped_geom END
            FROM lods l
            WHERE n.id = l.id
            """
        ),
        {"ids": inserted_ids},
    )


async def seed_istanbul_neighborhoods(session: AsyncSession) -> int:
    """Idempotently seed real neighborhoods for all uncovered Istanbul districts (`< 2` rows)."""
    count_rows = (
        await session.execute(
            select(Neighborhood.district_id, func.count(Neighborhood.id).label("cnt"))
            .where(Neighborhood.city_slug == CITY_SLUG)
            .group_by(Neighborhood.district_id)
        )
    ).all()
    existing_counts = {int(r.district_id): int(r.cnt) for r in count_rows}

    districts_by_slug, _, district_geoms = await load_city_district_geoms(
        session, CITY_SLUG, DISTRICTS_GEOJSON_PATH
    )
    if not districts_by_slug:
        logger.warning("No Istanbul districts found in DB; skipping neighborhood expansion.")
        return 0

    rng = random.Random(20260340)
    inserted_ids: list[int] = []
    districts_seeded = 0

    for d_slug, row in sorted(districts_by_slug.items()):
        d_id = int(row.id)
        if existing_counts.get(d_id, 0) >= 2:
            continue
        spec = ISTANBUL_39_CATALOG.get(d_slug)
        nhs = spec["neighborhoods"] if spec else []
        if not nhs:
            continue

        anchors = [(float(n["lng"]), float(n["lat"])) for n in nhs]
        polys = partition_voronoi(district_geoms[d_slug], anchors, smooth_interior=True)

        d_pop = max(1_000, int(row.population or 50_000))
        pops = [max(500, int(round(d_pop * float(n["pop_share"])))) for n in nhs]
        diff = d_pop - sum(pops)
        if pops:
            max_idx = max(range(len(pops)), key=lambda i: pops[i])
            pops[max_idx] = max(500, pops[max_idx] + diff)

        for n_info, n_poly, n_pop in zip(nhs, polys, pops, strict=False):
            rep = n_poly.representative_point()
            lod0 = as_multipolygon(n_poly.simplify(0.0012, preserve_topology=True)) or n_poly
            lod1 = as_multipolygon(n_poly.simplify(0.00028, preserve_topology=True)) or n_poly
            lod2 = as_multipolygon(n_poly.simplify(0.00004, preserve_topology=True)) or n_poly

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
        logger.info("Istanbul 39-district neighborhood expansion skipped (already covered).")
        return 0

    await _sync_clipped_lods(session, inserted_ids)
    await session.commit()
    logger.info(
        "Istanbul neighborhood expansion complete: +%d neighborhoods across %d districts.",
        len(inserted_ids),
        districts_seeded,
    )
    return len(inserted_ids)

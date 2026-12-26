"""Auto-discovering CityPack Registry.

Scans `app/cities/*/pack.py` so adding a brand new province module requires
ZERO modifications to core routers, engines, or existing city packs.
"""

from __future__ import annotations

import importlib
import json
import logging
from pathlib import Path
from typing import Any

from sqlalchemy import text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.cities.base import CityPack
from app.core.models import City

logger = logging.getLogger(__name__)

DEFAULT_CITY_SLUG = "istanbul"


class CityRegistry:
    def __init__(self) -> None:
        self._packs: dict[str, CityPack] = {}
        self._discovered = False

    def discover(self) -> None:
        if self._discovered:
            return
        cities_dir = Path(__file__).resolve().parent
        for entry in sorted(cities_dir.iterdir()):
            if not entry.is_dir() or entry.name.startswith("_"):
                continue
            pack_file = entry / "pack.py"
            if not pack_file.exists():
                continue
            module_name = f"app.cities.{entry.name}.pack"
            try:
                mod = importlib.import_module(module_name)
                pack = getattr(mod, "CITY_PACK", None)
                if isinstance(pack, CityPack) and pack.enabled:
                    self._packs[pack.slug] = pack
                    logger.info(
                        "Registered city pack: %s (%s - %s, %d pilots)",
                        pack.slug,
                        pack.plate_code,
                        pack.name,
                        len(pack.pilots),
                    )
            except Exception as exc:
                logger.exception("Failed to load city pack '%s': %s", module_name, exc)
        self._discovered = True

    def list_packs(self) -> list[CityPack]:
        self.discover()
        # Keep Istanbul first as flagship default, then sorted by plate_code
        return sorted(
            self._packs.values(),
            key=lambda p: (0 if p.slug == DEFAULT_CITY_SLUG else 1, p.plate_code),
        )

    def list_manifests(self) -> list[dict[str, Any]]:
        return [p.to_manifest() for p in self.list_packs()]

    def slugs(self) -> list[str]:
        return [p.slug for p in self.list_packs()]

    def get(self, slug: str | None) -> CityPack:
        self.discover()
        norm = (slug or DEFAULT_CITY_SLUG).strip().lower()
        if norm in self._packs:
            return self._packs[norm]
        if DEFAULT_CITY_SLUG in self._packs:
            return self._packs[DEFAULT_CITY_SLUG]
        if self._packs:
            return next(iter(self._packs.values()))
        raise RuntimeError("No CityPack modules registered in app/cities/.")

    def has(self, slug: str | None) -> bool:
        self.discover()
        return (slug or "").strip().lower() in self._packs

    def normalize_slug(self, slug: str | None) -> str:
        return self.get(slug).slug

    async def sync_and_seed_all(self, session: AsyncSession) -> None:
        """Upsert all discovered CityPack manifests into `cities` and run each pack's seeder."""
        packs = self.list_packs()
        for pack in packs:
            stmt = (
                pg_insert(City)
                .values(
                    slug=pack.slug,
                    name=pack.name,
                    plate_code=pack.plate_code,
                    region=pack.region,
                    population=pack.population,
                    center_lng=pack.camera.lng,
                    center_lat=pack.camera.lat,
                    default_zoom=pack.camera.zoom,
                    default_pitch=pack.camera.pitch,
                    default_bearing=pack.camera.bearing,
                    bbox=pack.bbox,
                    branding=pack.branding,
                    pilot_districts=[p.to_dict() for p in pack.pilots],
                    open_data_config=pack.open_data.to_dict(),
                    enabled=pack.enabled,
                )
                .on_conflict_do_update(
                    index_elements=[City.slug],
                    set_={
                        "name": pack.name,
                        "plate_code": pack.plate_code,
                        "region": pack.region,
                        "population": pack.population,
                        "center_lng": pack.camera.lng,
                        "center_lat": pack.camera.lat,
                        "default_zoom": pack.camera.zoom,
                        "default_pitch": pack.camera.pitch,
                        "default_bearing": pack.camera.bearing,
                        "bbox": pack.bbox,
                        "branding": pack.branding,
                        "pilot_districts": [p.to_dict() for p in pack.pilots],
                        "open_data_config": pack.open_data.to_dict(),
                        "enabled": pack.enabled,
                    },
                )
            )
            await session.execute(stmt)
        await session.commit()

        for pack in packs:
            if pack.seed_fn is not None:
                try:
                    await pack.seed_fn(session)
                except Exception as exc:
                    logger.exception("CityPack '%s' seed failed: %s", pack.slug, exc)
                    await session.rollback()
            await self._apply_real_district_boundaries(session, pack)

    async def _apply_real_district_boundaries(
        self, session: AsyncSession, pack: CityPack
    ) -> None:
        """Overlay real ADM2 GeoJSON administrative polygons, build 3-tier LODs, and clip neighborhoods."""
        geojson_path = Path(__file__).resolve().parent / pack.slug / "districts.geojson"
        if not geojson_path.exists():
            return
        try:
            raw = json.loads(geojson_path.read_text(encoding="utf-8"))
            features = raw.get("features") or []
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
                    {
                        "gj": json.dumps(geom),
                        "city_slug": pack.slug,
                        "slug": slug,
                    },
                )
                if res.rowcount:
                    updated += int(res.rowcount)

            # Build 3-tier LODs (0.0012 deg / 0.00028 deg / 0.00004 deg)
            # Prefer topology-preserving ST_CoverageSimplify(...) OVER (), falling back
            # to ST_SimplifyPreserveTopology if GEOS < 3.12 or coverage validation fails.
            district_lod_method = "ST_CoverageSimplify"
            try:
                async with session.begin_nested():
                    await session.execute(
                        text(
                            """
                            WITH lods AS (
                                SELECT
                                    id,
                                    ST_Multi(
                                        ST_CollectionExtract(
                                            ST_MakeValid(ST_CoverageSimplify(geom, 0.0012) OVER ()),
                                            3
                                        )
                                    ) AS lod0,
                                    ST_Multi(
                                        ST_CollectionExtract(
                                            ST_MakeValid(ST_CoverageSimplify(geom, 0.00028) OVER ()),
                                            3
                                        )
                                    ) AS lod1,
                                    ST_Multi(
                                        ST_CollectionExtract(
                                            ST_MakeValid(ST_CoverageSimplify(geom, 0.00004) OVER ()),
                                            3
                                        )
                                    ) AS lod2
                                FROM districts
                                WHERE city_slug = :city_slug
                            )
                            UPDATE districts d
                            SET geom_lod0 = CASE
                                    WHEN l.lod0 IS NOT NULL AND NOT ST_IsEmpty(l.lod0) THEN l.lod0
                                    ELSE d.geom
                                END,
                                geom_lod1 = CASE
                                    WHEN l.lod1 IS NOT NULL AND NOT ST_IsEmpty(l.lod1) THEN l.lod1
                                    ELSE d.geom
                                END,
                                geom_lod2 = CASE
                                    WHEN l.lod2 IS NOT NULL AND NOT ST_IsEmpty(l.lod2) THEN l.lod2
                                    ELSE d.geom
                                END
                            FROM lods l
                            WHERE d.id = l.id
                            """
                        ),
                        {"city_slug": pack.slug},
                    )
            except Exception as cov_exc:
                district_lod_method = "ST_SimplifyPreserveTopology"
                logger.info(
                    "ST_CoverageSimplify unavailable for '%s' (%s); falling back to ST_SimplifyPreserveTopology.",
                    pack.slug,
                    str(cov_exc).splitlines()[0],
                )
                await session.execute(
                    text(
                        """
                        WITH simp AS (
                            SELECT
                                id,
                                ST_Multi(
                                    ST_CollectionExtract(
                                        ST_MakeValid(ST_SimplifyPreserveTopology(geom, 0.0012)),
                                        3
                                    )
                                ) AS lod0,
                                ST_Multi(
                                    ST_CollectionExtract(
                                        ST_MakeValid(ST_SimplifyPreserveTopology(geom, 0.00028)),
                                        3
                                    )
                                ) AS lod1,
                                ST_Multi(
                                    ST_CollectionExtract(
                                        ST_MakeValid(ST_SimplifyPreserveTopology(geom, 0.00004)),
                                        3
                                    )
                                ) AS lod2
                            FROM districts
                            WHERE city_slug = :city_slug
                        )
                        UPDATE districts d
                        SET geom_lod0 = CASE
                                WHEN s.lod0 IS NOT NULL AND NOT ST_IsEmpty(s.lod0) THEN s.lod0
                                ELSE d.geom
                            END,
                            geom_lod1 = CASE
                                WHEN s.lod1 IS NOT NULL AND NOT ST_IsEmpty(s.lod1) THEN s.lod1
                                ELSE d.geom
                            END,
                            geom_lod2 = CASE
                                WHEN s.lod2 IS NOT NULL AND NOT ST_IsEmpty(s.lod2) THEN s.lod2
                                ELSE d.geom
                            END
                        FROM simp s
                        WHERE d.id = s.id
                        """
                    ),
                    {"city_slug": pack.slug},
                )

            # Re-clip existing neighborhoods against their parent district's geom_lod2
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
                {"city_slug": pack.slug},
            )
            clipped_neighborhoods = int(clip_res.rowcount or 0)

            # Populate 3-tier LODs for neighborhoods
            try:
                async with session.begin_nested():
                    await session.execute(
                        text(
                            """
                            WITH lods AS (
                                SELECT
                                    id,
                                    ST_Multi(
                                        ST_CollectionExtract(
                                            ST_MakeValid(
                                                ST_CoverageSimplify(geom, 0.0012) OVER (PARTITION BY district_id)
                                            ),
                                            3
                                        )
                                    ) AS lod0,
                                    ST_Multi(
                                        ST_CollectionExtract(
                                            ST_MakeValid(
                                                ST_CoverageSimplify(geom, 0.00028) OVER (PARTITION BY district_id)
                                            ),
                                            3
                                        )
                                    ) AS lod1,
                                    ST_Multi(
                                        ST_CollectionExtract(
                                            ST_MakeValid(
                                                ST_CoverageSimplify(geom, 0.00004) OVER (PARTITION BY district_id)
                                            ),
                                            3
                                        )
                                    ) AS lod2
                                FROM neighborhoods
                                WHERE city_slug = :city_slug
                            )
                            UPDATE neighborhoods n
                            SET geom_lod0 = CASE
                                    WHEN l.lod0 IS NOT NULL AND NOT ST_IsEmpty(l.lod0) THEN l.lod0
                                    ELSE n.geom
                                END,
                                geom_lod1 = CASE
                                    WHEN l.lod1 IS NOT NULL AND NOT ST_IsEmpty(l.lod1) THEN l.lod1
                                    ELSE n.geom
                                END,
                                geom_lod2 = CASE
                                    WHEN l.lod2 IS NOT NULL AND NOT ST_IsEmpty(l.lod2) THEN l.lod2
                                    ELSE n.geom
                                END
                            FROM lods l
                            WHERE n.id = l.id
                            """
                        ),
                        {"city_slug": pack.slug},
                    )
            except Exception:
                await session.execute(
                    text(
                        """
                        WITH simp AS (
                            SELECT
                                id,
                                ST_Multi(
                                    ST_CollectionExtract(
                                        ST_MakeValid(ST_SimplifyPreserveTopology(geom, 0.0012)),
                                        3
                                    )
                                ) AS lod0,
                                ST_Multi(
                                    ST_CollectionExtract(
                                        ST_MakeValid(ST_SimplifyPreserveTopology(geom, 0.00028)),
                                        3
                                    )
                                ) AS lod1,
                                ST_Multi(
                                    ST_CollectionExtract(
                                        ST_MakeValid(ST_SimplifyPreserveTopology(geom, 0.00004)),
                                        3
                                    )
                                ) AS lod2
                            FROM neighborhoods
                            WHERE city_slug = :city_slug
                        )
                        UPDATE neighborhoods n
                        SET geom_lod0 = CASE
                                WHEN s.lod0 IS NOT NULL AND NOT ST_IsEmpty(s.lod0) THEN s.lod0
                                ELSE n.geom
                            END,
                            geom_lod1 = CASE
                                WHEN s.lod1 IS NOT NULL AND NOT ST_IsEmpty(s.lod1) THEN s.lod1
                                ELSE n.geom
                            END,
                            geom_lod2 = CASE
                                WHEN s.lod2 IS NOT NULL AND NOT ST_IsEmpty(s.lod2) THEN s.lod2
                                ELSE n.geom
                            END
                        FROM simp s
                        WHERE n.id = s.id
                        """
                    ),
                    {"city_slug": pack.slug},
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


city_registry = CityRegistry()

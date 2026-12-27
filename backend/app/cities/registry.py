"""Auto-discovering CityPack Registry.

Scans `app/cities/*/pack.py` so adding a brand new province module requires
ZERO modifications to core routers, engines, or existing city packs.
"""

from __future__ import annotations

import importlib
import logging
from pathlib import Path
from typing import Any

from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.cities.base import CityPack
from app.cities.boundary_loader import apply_real_district_boundaries
from app.core.models import City

logger = logging.getLogger(__name__)

DEFAULT_CITY_SLUG = "istanbul"


class CityRegistry:
    """Plugin auto-discovery, lookup, manifest listing, and city-pack DB sync."""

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
            payload = {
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
            }
            stmt = (
                pg_insert(City)
                .values(slug=pack.slug, **payload)
                .on_conflict_do_update(index_elements=[City.slug], set_=payload)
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
            await apply_real_district_boundaries(session, pack)


city_registry = CityRegistry()

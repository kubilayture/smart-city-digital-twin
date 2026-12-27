"""Thin EducationSimulationEngine facade composing repository, placement solver, rush-hour, and presenter."""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Sequence
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.cities.registry import DEFAULT_CITY_SLUG, city_registry
from app.core.city_pool import CityEnginePool
from app.core.simulation.cache import StateCacheMixin
from app.core.simulation.protocols import EntityRef, ResetResult
from app.core.spatial.index import CitySpatialIndex
from app.core.text import normalize_tr
from app.modules.education.lod import EducationLodPolicy, education_lod_policy
from app.modules.education.placement_solver import (
    create_placed_facility_record,
    solve_placements_and_relief,
)
from app.modules.education.presenter import assemble_education_state
from app.modules.education.repository import (
    decode_education_state,
    education_redis_key,
    load_education_redis_state,
    load_education_topology,
    save_education_redis_state,
)
from app.modules.education.rush_hour import compute_school_zone_pressure
from app.modules.education.schemas import (
    FACILITY_TYPE_DEFAULTS,
    MAX_PLACED_FACILITIES,
    RUSH_HOUR_META,
    SCHOOL_TYPES,
    VALID_PLACED_TYPES,
    VALID_RUSH_MODES,
    EducationTopology,
)

logger = logging.getLogger(__name__)

DISTRICT_DISPLAY_NAMES: dict[str, str] = {
    "all": "Şehir Geneli",
    "citywide": "Şehir Geneli",
    **{p.slug: p.name for pack in city_registry.list_packs() for p in pack.pilots},
}


class EducationSimulationEngine(StateCacheMixin):
    """Facade for Education coverage, virtual facility placement, and school rush-hour simulation."""

    def __init__(self, city_slug: str = DEFAULT_CITY_SLUG) -> None:
        self.city_slug: str = city_slug
        self.redis_state_key: str = education_redis_key(city_slug)
        self.facilities: dict[str, dict[str, Any]] = {}
        self.neighborhoods: list[dict[str, Any]] = []
        self.districts: dict[str, dict[str, Any]] = {}
        self.placed_facilities: list[dict[str, Any]] = []
        self.rush_hour_mode: str = "normal"

        pack = city_registry.get(city_slug)
        self._pilot_slugs: tuple[str, ...] = tuple(p.slug for p in pack.pilots)
        self._default_center: tuple[float, float] = (float(pack.camera.lng), float(pack.camera.lat))
        self._spatial_index = CitySpatialIndex(default_city_name=pack.name)
        self._initialized: bool = False
        self._init_lock = asyncio.Lock()

    @property
    def valid_districts(self) -> tuple[str, ...]:
        return ("all", *sorted(self.districts.keys())) if self.districts else ("all", *self._pilot_slugs)

    @property
    def pilot_slugs(self) -> tuple[str, ...]:
        return self._pilot_slugs

    @property
    def is_initialized(self) -> bool:
        return self._initialized

    @property
    def spatial_index(self) -> CitySpatialIndex:
        return self._spatial_index

    def load_topology(self, topology: EducationTopology) -> None:
        """Populate in-memory topology and rebuild shared STRtree index (DB init & offline tests)."""
        self.districts = dict(topology.districts)
        self.neighborhoods = list(topology.neighborhoods)
        self.facilities = dict(topology.facilities)
        if topology.pilot_slugs:
            self._pilot_slugs = tuple(topology.pilot_slugs)
        if topology.default_center != (0.0, 0.0):
            self._default_center = topology.default_center
        self._spatial_index.rebuild(self.neighborhoods, self.districts)
        self.placed_facilities = []
        self.rush_hour_mode = "normal"
        self._initialized = True
        self.bump_state_version()

    async def initialize(self, session: AsyncSession, force: bool = False) -> None:
        """Load city education topology from PostGIS and restore mutable state from Redis."""
        async with self._init_lock:
            if self._initialized and not force:
                return
            t0 = time.perf_counter()
            self.load_topology(await load_education_topology(session, self.city_slug))
            restored = await load_education_redis_state(
                self.city_slug, districts=self.districts, pilot_slugs=self._pilot_slugs,
                spatial_index=self._spatial_index, facilities=self.facilities,
            )
            if restored is not None:
                self.placed_facilities, self.rush_hour_mode = restored
                self.bump_state_version()
            else:
                await self.sync_state_to_redis()
            logger.info(
                "EducationSimulationEngine(%s) ready in %.1fms (%d facilities, %d neighborhoods).",
                self.city_slug, (time.perf_counter() - t0) * 1000.0, len(self.facilities), len(self.neighborhoods),
            )

    async def sync_state_to_redis(self) -> None:
        await save_education_redis_state(self.city_slug, self.placed_facilities, self.rush_hour_mode)

    def export_mutable_state(self) -> dict[str, Any]:
        return {"placed_facilities": [dict(p) for p in self.placed_facilities], "rush_hour_mode": self.rush_hour_mode}

    def import_mutable_state(self, payload: dict[str, Any]) -> None:
        self.placed_facilities, self.rush_hour_mode = decode_education_state(
            payload, districts=self.districts, pilot_slugs=self._pilot_slugs,
            spatial_index=self._spatial_index, facilities=self.facilities,
        )
        self.bump_state_version()

    def place_facility(
        self, lng: float, lat: float, facility_type: str, name: str | None = None, capacity: int | None = None,
    ) -> dict[str, Any]:
        """Add a virtual new school or library (up to 10) at `(lng, lat)`."""
        placed = create_placed_facility_record(
            lng=lng, lat=lat, facility_type=facility_type, existing_placed_count=len(self.placed_facilities),
            spatial_index=self._spatial_index, districts=self.districts, facilities=self.facilities,
            pilot_slugs=self._pilot_slugs, name=name, capacity=capacity,
            district_display_names=DISTRICT_DISPLAY_NAMES,
        )
        self.placed_facilities.append(placed)
        self.bump_state_version()
        return dict(placed)

    def remove_placed_facility(self, placed_id: str) -> dict[str, Any] | None:
        """Remove one virtual placed facility by ID, returning the removed record if found."""
        for idx, item in enumerate(self.placed_facilities):
            if item["id"] == placed_id:
                removed = self.placed_facilities.pop(idx)
                self.bump_state_version()
                return dict(removed)
        return None

    def set_rush_hour(self, mode: str) -> str:
        """Switch school shuttle rush-hour simulation mode."""
        m = (mode or "normal").strip().lower()
        if m not in VALID_RUSH_MODES:
            raise ValueError(f"Invalid rush-hour mode '{mode}'. Expected one of: {', '.join(VALID_RUSH_MODES)}.")
        self.rush_hour_mode = m
        self.bump_state_version()
        return m

    def set_rush_hour_mode(self, mode: str) -> str:
        """Alias for `set_rush_hour` preserving interface consistency."""
        return self.set_rush_hour(mode)

    def reset_state(self, district: str | None = None) -> ResetResult:
        """Clear placed facilities (all or for one district) and reset rush-hour mode to normal."""
        target = (district or "all").strip().lower()
        before_count = len(self.placed_facilities)
        if target == "all":
            self.placed_facilities.clear()
        else:
            self.placed_facilities = [p for p in self.placed_facilities if p["district_slug"] != target]
        self.rush_hour_mode = "normal"
        self.bump_state_version()
        return ResetResult(
            domain="education", city_slug=self.city_slug, district=target,
            cleared_items=before_count - len(self.placed_facilities),
        )

    # -- EducationRushPort ---------------------------------------------------

    def get_rush_hour_mode(self) -> str:
        return self.rush_hour_mode

    def get_school_zone_pressure(self) -> dict[str, float]:
        if not self._initialized or self.rush_hour_mode == "normal":
            return {}
        return compute_school_zone_pressure(self.compute_state("all").get("school_traffic_zones", []))

    def get_state_version(self) -> int:
        return int(self.state_version)

    # -- EntityQueryPort -----------------------------------------------------

    def _to_entity_ref(self, item: dict[str, Any], *, is_placed: bool = False) -> EntityRef:
        return EntityRef(
            id=str(item["id"]), domain="education", entity_type=str(item.get("facility_type") or "school"),
            name=str(item["name"]), district_slug=str(item.get("district_slug") or ""),
            neighborhood=str(item.get("neighborhood") or ""),
            lng=float(item["lng"]) if item.get("lng") is not None else None,
            lat=float(item["lat"]) if item.get("lat") is not None else None,
            metadata={"short_name": item.get("short_name") or item["name"],
                      "student_capacity": int(item.get("student_capacity") or 0), "is_placed": is_placed},
        )

    def get_entity(self, entity_id: str) -> EntityRef | None:
        if entity_id in self.facilities:
            return self._to_entity_ref(self.facilities[entity_id], is_placed=False)
        return next((self._to_entity_ref(p, is_placed=True) for p in self.placed_facilities if p["id"] == entity_id), None)

    def find_entities(
        self, *, entity_type: str | None = None, district: str | None = None,
        name_contains: str | None = None, kind: str | None = None,
        district_slug: str | None = None, name_hints: Sequence[str] | None = None,
    ) -> list[EntityRef]:
        """Query existing & placed education facilities without exposing internal dicts."""
        eff_type = (entity_type or kind or "").strip().lower()
        eff_district = (district or district_slug or "").strip().lower()
        norm_sub = normalize_tr(name_contains or "")
        norm_hints = [normalize_tr(h) for h in (name_hints or ()) if normalize_tr(h)]

        records = [(f, False) for f in self.facilities.values()] + [(p, True) for p in self.placed_facilities]
        matched: list[tuple[int, int, EntityRef]] = []
        for rec, is_placed in records:
            r_type = str(rec.get("facility_type") or "").lower()
            if eff_type and eff_type not in ("all", "facility"):
                if (eff_type == "placed" and not is_placed) or (eff_type == "school" and r_type not in SCHOOL_TYPES) or (
                    eff_type not in ("placed", "school") and r_type != eff_type
                ):
                    continue
            if eff_district and eff_district != "all" and rec.get("district_slug") != eff_district:
                continue
            hay = normalize_tr(f"{rec.get('name', '')} {rec.get('short_name', '')} {rec.get('neighborhood', '')}")
            if norm_sub and norm_sub not in hay:
                continue
            hint_rank = 0
            if norm_hints:
                found = next((i for i, h in enumerate(norm_hints) if h in hay), None)
                if found is None:
                    continue
                hint_rank = found
            matched.append((hint_rank, -int(rec.get("student_capacity") or 0), self._to_entity_ref(rec, is_placed=is_placed)))

        matched.sort(key=lambda item: (item[0], item[1], item[2].name))
        return [ref for _, _, ref in matched]

    # -- State Computation ---------------------------------------------------

    def _compute_for_district(self, d_filter: str) -> dict[str, Any]:
        placement = solve_placements_and_relief(
            facilities=self.facilities, placed_facilities=self.placed_facilities,
            spatial_index=self._spatial_index, default_center=self._default_center,
        )
        return assemble_education_state(
            city_slug=self.city_slug, district_filter=d_filter, rush_hour_mode=self.rush_hour_mode,
            placement=placement, districts=self.districts, pilot_slugs=self._pilot_slugs,
            default_center=self._default_center, district_display_names=DISTRICT_DISPLAY_NAMES,
        )

    def compute_state(self, district: str = "all", district_filter: str | None = None) -> dict[str, Any]:
        """Return version-cached Education Digital Twin state for citywide or one district."""
        raw_filter = district_filter if district_filter is not None else district
        d_filter = (raw_filter or "all").strip().lower()
        if d_filter not in self.valid_districts:
            d_filter = "all"
        if d_filter == "all":
            return self.get_or_compute_full_state((), lambda: self._compute_for_district("all"))
        return self.get_or_compute_district_state(d_filter, (), lambda: self._compute_for_district(d_filter))


education_engines = CityEnginePool(EducationSimulationEngine)
education_engine = education_engines.get(DEFAULT_CITY_SLUG)

__all__ = [
    "DISTRICT_DISPLAY_NAMES", "EducationLodPolicy", "EducationSimulationEngine",
    "FACILITY_TYPE_DEFAULTS", "MAX_PLACED_FACILITIES", "RUSH_HOUR_META",
    "SCHOOL_TYPES", "VALID_PLACED_TYPES", "VALID_RUSH_MODES",
    "education_engine", "education_engines", "education_lod_policy",
]

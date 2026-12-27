"""Thin facade for the Traffic-Aware Ambulance Isochrone & ER Surge Diversion Engine."""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Sequence
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.cities.base import CityGeographyPolicy
from app.cities.registry import DEFAULT_CITY_SLUG, city_registry
from app.core.city_pool import CityEnginePool
from app.core.simulation.cache import StateCacheMixin
from app.core.simulation.protocols import EntityRef, ResetResult, TrafficSpeedContext, TrafficSpeedPort
from app.core.spatial.index import CitySpatialIndex
from app.core.text import finite_float
from app.modules.health.isochrone import ambulance_speed_kmh, build_ambulance_isochrone
from app.modules.health.repository import (
    LiveTrafficSpeedAdapter,
    load_health_redis_state,
    load_health_topology,
    parse_health_mutable_state,
    save_health_redis_state,
    serialize_health_mutable_state,
)
from app.modules.health.schemas import (
    DISTRICT_DISPLAY_NAMES,
    ISOCHRONE_BANDS,
    ISOCHRONE_BANDS_MIN,
    ISOCHRONE_STYLE,
    MAX_SURGE_PATIENTS,
    HealthTopology,
    IsochroneRequest,
    facility_to_entity_ref,
    query_health_facilities,
)
from app.modules.health.surge_solver import (
    build_health_summary,
    filter_health_view_by_district,
    solve_er_surge_and_diversions,
)

logger = logging.getLogger(__name__)


class HealthSimulationEngine(StateCacheMixin):
    """Per-city Health Digital Twin facade implementing `DomainSimulator` & `EntityQueryPort`."""

    def __init__(
        self,
        city_slug: str = DEFAULT_CITY_SLUG,
        traffic_speed_port: TrafficSpeedPort | None = None,
    ) -> None:
        self.city_slug: str = city_slug
        self.redis_state_key: str = f"twin:sim:{city_slug}:health:state"
        self._traffic_speed_port: TrafficSpeedPort = (
            traffic_speed_port if traffic_speed_port is not None else LiveTrafficSpeedAdapter(city_slug)
        )
        self.facilities: dict[str, dict[str, Any]] = {}
        self.neighborhoods: list[dict[str, Any]] = []
        self.districts: dict[str, dict[str, Any]] = {}
        self.spatial_index = CitySpatialIndex(default_city_name=city_registry.get(city_slug).name)
        self.surge_patients: dict[str, int] = {}
        self.active_isochrone_origin: dict[str, Any] | None = None
        self._initialized: bool = False
        self._init_lock = asyncio.Lock()

    @property
    def geography_policy(self) -> CityGeographyPolicy:
        return city_registry.get(self.city_slug).geography_policy

    @property
    def valid_districts(self) -> tuple[str, ...]:
        if self.districts:
            return ("all", *sorted(self.districts.keys()))
        return ("all", *[p.slug for p in city_registry.get(self.city_slug).pilots])

    @property
    def is_initialized(self) -> bool:
        return self._initialized

    @property
    def active_isochrone_req(self) -> IsochroneRequest | None:
        orig = self.active_isochrone_origin
        if orig is None:
            return None
        return IsochroneRequest(
            lng=finite_float(orig.get("lng")),
            lat=finite_float(orig.get("lat")),
            origin_name=str(orig.get("origin_name") or "112 Olay Noktası"),
            district_slug=str(orig.get("district_slug") or "all"),
        )

    @active_isochrone_req.setter
    def active_isochrone_req(self, value: IsochroneRequest | dict[str, Any] | None) -> None:
        if value is None:
            self.active_isochrone_origin = None
        else:
            self.active_isochrone_origin = value.to_dict() if isinstance(value, IsochroneRequest) else dict(value)
        self.bump_state_version()

    def _default_coords(self) -> tuple[float, float]:
        cam = city_registry.get(self.city_slug).camera
        return (cam.lng, cam.lat)

    def load_topology(self, topology: HealthTopology) -> None:
        """Hydrate in-memory topology and rebuild STRtree indexes (sync, IO-free for tests)."""
        self.districts = dict(topology.districts)
        self.neighborhoods = list(topology.neighborhoods)
        self.facilities = dict(topology.facilities)
        self.spatial_index.rebuild(self.neighborhoods, self.districts)
        self.surge_patients = {}
        self.active_isochrone_origin = None
        self._initialized = True
        self.bump_state_version()

    async def initialize(self, session: AsyncSession, force: bool = False) -> None:
        """Load PostGIS topology into memory and restore persisted Redis simulation state."""
        async with self._init_lock:
            if self._initialized and not force:
                return
            t0 = time.perf_counter()
            self.load_topology(await load_health_topology(session, self.city_slug))
            restored = await load_health_redis_state(self.redis_state_key, self.facilities)
            if restored is not None:
                self.surge_patients, self.active_isochrone_origin = restored
                self.bump_state_version()
            else:
                await self.sync_state_to_redis()
            logger.info(
                "HealthSimulationEngine(%s) initialized in %.1fms (%d facilities, %d neighborhoods, %d districts).",
                self.city_slug, (time.perf_counter() - t0) * 1000.0,
                len(self.facilities), len(self.neighborhoods), len(self.districts),
            )

    async def sync_state_to_redis(self) -> None:
        await save_health_redis_state(self.redis_state_key, self.surge_patients, self.active_isochrone_origin)

    def export_mutable_state(self) -> dict[str, Any]:
        return serialize_health_mutable_state(self.surge_patients, self.active_isochrone_origin)

    def import_mutable_state(self, payload: dict[str, Any]) -> None:
        self.surge_patients, self.active_isochrone_origin = parse_health_mutable_state(payload, self.facilities)
        self.bump_state_version()

    def get_facility(self, hospital_id: str) -> dict[str, Any] | None:
        fac = self.facilities.get(hospital_id)
        return dict(fac) if fac is not None else None

    def set_surge(self, hospital_id: str, added_patients: int) -> int:
        clamped = max(0, min(MAX_SURGE_PATIENTS, int(added_patients)))
        if clamped == 0:
            self.surge_patients.pop(hospital_id, None)
        else:
            self.surge_patients[hospital_id] = clamped
        self.bump_state_version()
        return clamped

    set_hospital_surge = set_surge

    def set_isochrone_origin(
        self, lng: float, lat: float, origin_name: str | None = None, district_slug: str | None = None
    ) -> dict[str, Any]:
        d_lng, d_lat = self._default_coords()
        o_lng, o_lat = round(finite_float(lng, d_lng), 6), round(finite_float(lat, d_lat), 6)
        resolved_district, auto_name = self.spatial_index.resolve_location_context(
            o_lng, o_lat, preferred_district=district_slug, label_mode="origin",
            fallback_facilities=self.facilities.values(),
        )
        origin = {
            "lng": o_lng, "lat": o_lat,
            "origin_name": (origin_name or "").strip() or auto_name,
            "district_slug": resolved_district,
        }
        self.active_isochrone_origin = origin
        self.bump_state_version()
        return origin

    set_isochrone = set_isochrone_origin

    def clear_isochrone(self) -> None:
        self.active_isochrone_origin = None
        self.bump_state_version()

    def reset_state(self, district: str | None = None) -> ResetResult:
        target = (district or "all").strip().lower()
        cleared_surges = 0
        if target == "all":
            cleared_surges = len(self.surge_patients)
            self.surge_patients.clear()
        else:
            for fid in list(self.surge_patients.keys()):
                fac = self.facilities.get(fid)
                if fac is None or fac["district_slug"] == target:
                    self.surge_patients.pop(fid, None)
                    cleared_surges += 1
        had_iso = self.active_isochrone_origin is not None
        self.active_isochrone_origin = None
        self.bump_state_version()
        return ResetResult(
            domain="health", city_slug=self.city_slug, district=target,
            cleared_items=cleared_surges + (1 if had_iso else 0),
            details={"cleared_surges": cleared_surges, "cleared_isochrone": had_iso},
        )

    def get_entity(self, entity_id: str) -> EntityRef | None:
        fac = self.facilities.get(entity_id)
        return facility_to_entity_ref(fac) if fac is not None else None

    def find_entities(
        self,
        *,
        entity_type: str | None = None,
        district: str | None = None,
        name_contains: str | None = None,
        kind: str | None = None,
        district_slug: str | None = None,
        name_hints: Sequence[str] | None = None,
    ) -> list[EntityRef]:
        """Search health facilities via `EntityQueryPort` (supports protocol & hint kwargs)."""
        return query_health_facilities(
            self.facilities, entity_type=entity_type, district=district,
            name_contains=name_contains, kind=kind, district_slug=district_slug, name_hints=name_hints,
        )

    def _get_traffic_context(self, district_slug: str) -> TrafficSpeedContext:
        d_key = district_slug if district_slug in self.valid_districts else "all"
        return self._traffic_speed_port.get_speed_context(d_key)

    def compute_isochrone(
        self,
        lng: float,
        lat: float,
        origin_name: str | None = None,
        district_slug: str | None = None,
        facility_states: dict[str, dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        default_coords = self._default_coords()
        o_lng, o_lat = round(finite_float(lng, default_coords[0]), 6), round(finite_float(lat, default_coords[1]), 6)
        resolved_district, _ = self.spatial_index.resolve_location_context(
            o_lng, o_lat, preferred_district=district_slug, label_mode="origin",
            fallback_facilities=self.facilities.values(),
        )
        traffic_ctx = self._get_traffic_context(resolved_district)
        geo_policy = self.geography_policy
        if facility_states is None:
            amb_speed = ambulance_speed_kmh(traffic_ctx.speed_factor)
            facility_states, _ = solve_er_surge_and_diversions(
                self.facilities, self.surge_patients, traffic_ctx.speed_factor, amb_speed, geo_policy
            )
        return build_ambulance_isochrone(
            lng=o_lng, lat=o_lat, facilities=self.facilities, facility_states=facility_states,
            spatial_index=self.spatial_index, geography_policy=geo_policy,
            traffic_context=traffic_ctx, origin_name=origin_name,
            district_slug=district_slug, default_coords=default_coords,
        )

    def _compute_state_uncached(self, d_filter: str) -> dict[str, Any]:
        traffic_ctx = self._get_traffic_context(d_filter)
        amb_speed = ambulance_speed_kmh(traffic_ctx.speed_factor)
        all_states, all_arcs = solve_er_surge_and_diversions(
            self.facilities, self.surge_patients, traffic_ctx.speed_factor, amb_speed, self.geography_policy
        )
        active_iso: dict[str, Any] | None = None
        if self.active_isochrone_origin is not None:
            orig = self.active_isochrone_origin
            active_iso = self.compute_isochrone(
                lng=orig["lng"], lat=orig["lat"], origin_name=orig.get("origin_name"),
                district_slug=orig.get("district_slug"), facility_states=all_states,
            )

        facilities_out, arcs_out = filter_health_view_by_district(all_states, all_arcs, d_filter)
        return {
            "city": self.city_slug, "district": d_filter,
            "traffic_speed_factor": traffic_ctx.speed_factor,
            "ambulance_speed_kmh": amb_speed,
            "congestion_index": traffic_ctx.congestion_index,
            "traffic_avg_speed_kmh": traffic_ctx.avg_speed_kmh,
            "traffic_baseline_speed_kmh": traffic_ctx.baseline_speed_kmh,
            "facilities": facilities_out,
            "active_isochrone": active_iso,
            "diversion_arcs": arcs_out,
            "summary": build_health_summary(facilities_out, arcs_out, active_iso, traffic_ctx.speed_factor),
        }

    def compute_state(self, district: str = "all", district_filter: str | None = None) -> dict[str, Any]:
        """Return version-cached Health Digital Twin state (keyed on health + traffic versions)."""
        raw_district = district_filter if district_filter is not None else district
        d_filter = (raw_district or "all").strip().lower()
        if d_filter not in self.valid_districts:
            d_filter = "all"

        dep_versions = (int(self._traffic_speed_port.get_state_version()),)
        if d_filter == "all":
            return self.get_or_compute_full_state(dep_versions, lambda: self._compute_state_uncached("all"))
        return self.get_or_compute_district_state(
            d_filter, dep_versions, lambda: self._compute_state_uncached(d_filter)
        )


health_engines = CityEnginePool(HealthSimulationEngine)
health_engine = health_engines.get(DEFAULT_CITY_SLUG)

__all__ = [
    "DISTRICT_DISPLAY_NAMES", "ISOCHRONE_BANDS", "ISOCHRONE_BANDS_MIN", "ISOCHRONE_STYLE",
    "HealthSimulationEngine", "health_engine", "health_engines",
]

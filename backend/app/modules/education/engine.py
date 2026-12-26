"""In-memory Istanbul Education Coverage, New Facility Placement & School Rush-Hour Engine.

Features:
- Loads all Istanbul education facilities (`facilities`, domain='education'), pilot
  neighborhoods, and district geometries from PostGIS into memory for <20ms interactive
  simulation.
- Supports placing up to 10 virtual new schools/libraries (`primary_school`, `high_school`,
  `library`) with 24-vertex GeoJSON walking & service-catchment rings, spatial population/
  student coverage estimation, and proportional overcrowding relief (`relief_arcs`) for
  nearby congested schools (<= 2.6 km, occupancy > 90%).
- Models school rush-hour shuttle traffic (`normal`, `morning_dropoff`, `afternoon_pickup`),
  activating school shuttle fleets and generating localized `school_traffic_zones` around
  primary and high schools.
- Syncs mutable simulation state (`placed_facilities`, `rush_hour_mode`) to Redis key
  `istanbul:sim:education:state`.
"""

from __future__ import annotations

import asyncio
import json
import logging
import math
import time
import uuid
from typing import Any

from shapely import STRtree
from shapely.geometry import Point, Polygon, shape
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.cities.registry import DEFAULT_CITY_SLUG, city_registry
from app.core.city_pool import CityEnginePool
from app.core.models import District, Facility, Neighborhood
from app.core.redis_ws import get_redis
from app.core.state_cache import StateCacheMixin

logger = logging.getLogger(__name__)

KEY_EDUCATION_SIM_STATE = "istanbul:sim:education:state"

VALID_DISTRICTS = ("all", "kadikoy", "besiktas", "fatih")
PILOT_DISTRICTS = ("kadikoy", "besiktas", "fatih")
PILOT_DISTRICT_SET = set(PILOT_DISTRICTS)

VALID_PLACED_TYPES = ("primary_school", "high_school", "library")
VALID_RUSH_MODES = ("normal", "morning_dropoff", "afternoon_pickup")
SCHOOL_TYPES = {"primary_school", "high_school"}

MAX_PLACED_FACILITIES = 10
RELIEF_RADIUS_KM = 2.6
RELIEF_TRIGGER_OCC_PCT = 90.0
RELIEF_TARGET_OCC_PCT = 84.0
RING_VERTICES = 64
CATCHMENT_MULTIPLIER = 2.2

SCHOOL_AGE_POP_SHARE = 0.16
LIBRARY_READER_POP_SHARE = 0.28

DISTRICT_DISPLAY_NAMES: dict[str, str] = {
    "all": "Şehir Geneli",
    "citywide": "Şehir Geneli",
    "kadikoy": "Kadıköy",
    "besiktas": "Beşiktaş",
    "fatih": "Fatih",
    "sariyer": "Sarıyer",
    "esenler": "Esenler",
    "eyupsultan": "Eyüpsultan",
    "beyoglu": "Beyoğlu",
    "uskudar": "Üsküdar",
    "cankaya": "Çankaya",
    "yenimahalle": "Yenimahalle",
    "kecioren": "Keçiören",
    "altindag": "Altındağ",
    "mamak": "Mamak",
    "etimesgut": "Etimesgut",
    "sincan": "Sincan",
    "golbasi": "Gölbaşı",
}

FACILITY_TYPE_DEFAULTS: dict[str, dict[str, Any]] = {
    "primary_school": {
        "capacity": 840,
        "classrooms": 28,
        "walk_radius_m": 800,
        "shuttle_buses": 14,
        "label_tr": "İlkokul",
        "pop_share": SCHOOL_AGE_POP_SHARE,
        "walk_color": "#10b981",
        "catchment_color": "#38bdf8",
    },
    "high_school": {
        "capacity": 960,
        "classrooms": 32,
        "walk_radius_m": 1100,
        "shuttle_buses": 18,
        "label_tr": "Anadolu Lisesi",
        "pop_share": SCHOOL_AGE_POP_SHARE,
        "walk_color": "#6366f1",
        "catchment_color": "#38bdf8",
    },
    "library": {
        "capacity": 450,
        "classrooms": 0,
        "walk_radius_m": 900,
        "shuttle_buses": 0,
        "label_tr": "İBB Kütüphanesi",
        "pop_share": LIBRARY_READER_POP_SHARE,
        "walk_color": "#a855f7",
        "catchment_color": "#c084fc",
    },
}

RUSH_HOUR_META: dict[str, dict[str, Any]] = {
    "normal": {
        "label_tr": "Normal Akış",
        "window": "Gün İçi Normal",
        "shuttle_active_ratio": 0.12,
    },
    "morning_dropoff": {
        "label_tr": "Sabah Giriş (07:30–09:00)",
        "window": "07:30–09:00",
        "shuttle_active_ratio": 1.00,
    },
    "afternoon_pickup": {
        "label_tr": "Akşam Çıkış (15:15–16:45)",
        "window": "15:15–16:45",
        "shuttle_active_ratio": 0.90,
    },
}


def _finite_float(val: Any, fallback: float = 0.0) -> float:
    try:
        num = float(val)
        return num if math.isfinite(num) else fallback
    except (TypeError, ValueError):
        return fallback


def _haversine_km(p1: tuple[float, float], p2: tuple[float, float]) -> float:
    lng1, lat1 = math.radians(p1[0]), math.radians(p1[1])
    lng2, lat2 = math.radians(p2[0]), math.radians(p2[1])
    dlat = lat2 - lat1
    dlng = lng2 - lng1
    a = (
        math.sin(dlat / 2.0) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin(dlng / 2.0) ** 2
    )
    return 6371.0 * 2.0 * math.asin(min(1.0, math.sqrt(a)))


def _make_ring_coords(lng: float, lat: float, radius_m: float, vertices: int = RING_VERTICES) -> list[list[float]]:
    """Build a closed 24-vertex GeoJSON ring around `(lng, lat)` with given radius in meters."""
    o_lng = _finite_float(lng, 28.9784)
    o_lat = _finite_float(lat, 41.0082)
    r_km = max(0.05, _finite_float(radius_m, 500.0) / 1000.0)

    km_per_lat = 111.32
    km_per_lng = max(20.0, 111.32 * math.cos(math.radians(o_lat)))

    ring: list[list[float]] = []
    for i in range(vertices):
        theta = (2.0 * math.pi * i) / vertices
        v_lng = round(o_lng + (r_km * math.cos(theta)) / km_per_lng, 6)
        v_lat = round(o_lat + (r_km * math.sin(theta)) / km_per_lat, 6)
        ring.append([v_lng, v_lat])
    ring.append(list(ring[0]))
    return ring


def _polygon_area_km2(ring: list[list[float]], ref_lat: float) -> float:
    if len(ring) < 4:
        return 0.0
    km_per_lat = 111.32
    km_per_lng = max(20.0, 111.32 * math.cos(math.radians(ref_lat)))
    area2 = 0.0
    for i in range(len(ring) - 1):
        x1 = ring[i][0] * km_per_lng
        y1 = ring[i][1] * km_per_lat
        x2 = ring[i + 1][0] * km_per_lng
        y2 = ring[i + 1][1] * km_per_lat
        area2 += x1 * y2 - x2 * y1
    return abs(area2) * 0.5


def _classify_facility_status(facility_type: str, occupancy_pct: float) -> str:
    """Return UI-aligned facility status (`overloaded` | `crowded` | `optimal`)."""
    if facility_type in SCHOOL_TYPES:
        if occupancy_pct > 100.0:
            return "overloaded"
        if occupancy_pct >= 88.0:
            return "crowded"
        return "optimal"
    if occupancy_pct >= 96.0:
        return "crowded"
    return "optimal"


class EducationSimulationEngine(StateCacheMixin):
    """Fast in-memory Education Coverage, Facility Placement & School Shuttle Traffic Engine."""

    def __init__(self, city_slug: str = DEFAULT_CITY_SLUG) -> None:
        self.city_slug: str = city_slug
        self.redis_state_key: str = f"twin:sim:{city_slug}:education:state"
        self.facilities: dict[str, dict[str, Any]] = {}
        self.neighborhoods: list[dict[str, Any]] = []
        self.districts: dict[str, dict[str, Any]] = {}

        # Shapely STRtree spatial indexes for O(log N) ring coverage & location queries
        self._nh_tree: STRtree | None = None
        self._districts_list: list[dict[str, Any]] = []
        self._district_tree: STRtree | None = None
        self._non_nh_districts_list: list[dict[str, Any]] = []
        self._non_nh_district_tree: STRtree | None = None

        # Mutable simulation state (synced to Redis)
        self.placed_facilities: list[dict[str, Any]] = []
        self.rush_hour_mode: str = "normal"

        # Version-keyed cache state
        self._state_version: int = 0
        self._cached_dep_key: tuple[int, ...] | None = None
        self._cached_full_state: dict[str, Any] | None = None
        self._cached_district_version: int = -1
        self._cached_district_views: dict[str, dict[str, Any]] = {}

        self._initialized: bool = False
        self._init_lock = asyncio.Lock()

    def bump_state_version(self) -> int:
        self._cached_district_views.clear()
        self._cached_district_version = -1
        return super().bump_state_version()

    @property
    def valid_districts(self) -> tuple[str, ...]:
        if self.districts:
            return ("all", *sorted(self.districts.keys()))
        pack = city_registry.get(self.city_slug)
        return ("all", *[p.slug for p in pack.pilots])

    @property
    def pilot_slugs(self) -> tuple[str, ...]:
        pack = city_registry.get(self.city_slug)
        return tuple(p.slug for p in pack.pilots)

    @property
    def is_initialized(self) -> bool:
        return self._initialized

    def _rebuild_spatial_indexes(self) -> None:
        """Build O(log N) Shapely STRtree spatial indexes for neighborhoods & districts."""
        if self.neighborhoods:
            self._nh_tree = STRtree([nh["polygon"] for nh in self.neighborhoods])
        else:
            self._nh_tree = None

        self._districts_list = list(self.districts.values())
        if self._districts_list:
            self._district_tree = STRtree([d["polygon"] for d in self._districts_list])
        else:
            self._district_tree = None

        covered_nh_districts = {nh["district_slug"] for nh in self.neighborhoods}
        self._non_nh_districts_list = [
            d for slug, d in self.districts.items() if slug not in covered_nh_districts
        ]
        if self._non_nh_districts_list:
            self._non_nh_district_tree = STRtree(
                [d["polygon"] for d in self._non_nh_districts_list]
            )
        else:
            self._non_nh_district_tree = None

    async def initialize(self, session: AsyncSession, force: bool = False) -> None:
        """Load education facilities, neighborhoods, and districts from PostGIS & sync Redis."""
        async with self._init_lock:
            if self._initialized and not force:
                return

            t0 = time.perf_counter()

            # 1. Load ALL city districts using simplified LOD1 geometry when available
            d_stmt = select(
                District.id,
                District.slug,
                District.name,
                District.side,
                District.population,
                District.is_pilot,
                District.center_lng,
                District.center_lat,
                func.ST_AsGeoJSON(func.coalesce(District.geom_lod1, District.geom)).label("geojson"),
            ).where(District.city_slug == self.city_slug)
            d_rows = (await session.execute(d_stmt)).all()
            districts_by_id: dict[int, dict[str, Any]] = {}
            districts_by_slug: dict[str, dict[str, Any]] = {}
            for row in d_rows:
                poly = shape(json.loads(row.geojson))
                if not poly.is_valid:
                    poly = poly.buffer(0)
                entry = {
                    "id": int(row.id),
                    "slug": str(row.slug),
                    "name": str(row.name),
                    "side": str(row.side),
                    "population": int(row.population or 0),
                    "is_pilot": bool(row.is_pilot),
                    "center_lng": _finite_float(row.center_lng, 28.9784),
                    "center_lat": _finite_float(row.center_lat, 41.0082),
                    "polygon": poly,
                    "poly_area": max(1e-12, float(poly.area)),
                }
                districts_by_id[entry["id"]] = entry
                districts_by_slug[entry["slug"]] = entry

            # 2. Load ALL city neighborhoods using simplified LOD1 geometry for STRtree overlap
            n_stmt = select(
                Neighborhood.id,
                Neighborhood.district_id,
                Neighborhood.name,
                Neighborhood.population,
                Neighborhood.center_lng,
                Neighborhood.center_lat,
                func.ST_AsGeoJSON(func.coalesce(Neighborhood.geom_lod1, Neighborhood.geom)).label("geojson"),
            ).where(Neighborhood.city_slug == self.city_slug)
            n_rows = (await session.execute(n_stmt)).all()
            neighborhoods_list: list[dict[str, Any]] = []
            for row in n_rows:
                d_info = districts_by_id.get(int(row.district_id))
                poly = shape(json.loads(row.geojson))
                if not poly.is_valid:
                    poly = poly.buffer(0)
                neighborhoods_list.append(
                    {
                        "id": int(row.id),
                        "district_slug": d_info["slug"] if d_info else "unknown",
                        "district_name": d_info["name"] if d_info else "",
                        "name": str(row.name),
                        "population": int(row.population or 0),
                        "center_lng": _finite_float(row.center_lng, 28.9784),
                        "center_lat": _finite_float(row.center_lat, 41.0082),
                        "polygon": poly,
                        "poly_area": max(1e-12, float(poly.area)),
                    }
                )

            # 3. Load education facilities
            f_stmt = select(
                Facility.id,
                Facility.facility_type,
                Facility.name,
                Facility.district_id,
                Facility.capacity,
                Facility.current_occupancy,
                Facility.water_node_id,
                Facility.energy_node_id,
                Facility.properties,
                func.ST_X(Facility.geom).label("lng"),
                func.ST_Y(Facility.geom).label("lat"),
            ).where(
                Facility.city_slug == self.city_slug,
                Facility.domain == "education",
            )
            f_rows = (await session.execute(f_stmt)).all()

            facilities_map: dict[str, dict[str, Any]] = {}
            for row in f_rows:
                fid = str(row.id)
                props = dict(row.properties or {})
                d_info = districts_by_id.get(int(row.district_id)) if row.district_id else None
                d_slug = str(props.get("district_slug") or (d_info["slug"] if d_info else "unknown"))
                f_type = str(props.get("facility_type") or row.facility_type or "high_school")
                lng = round(_finite_float(row.lng, 28.9784), 6)
                lat = round(_finite_float(row.lat, 41.0082), 6)

                student_capacity = max(
                    50,
                    int(props.get("student_capacity") or row.capacity or 800),
                )
                enrolled_students = max(
                    0,
                    int(
                        props.get("enrolled_students")
                        if props.get("enrolled_students") is not None
                        else (row.current_occupancy or int(student_capacity * 0.92))
                    ),
                )
                default_classrooms = (
                    0 if f_type == "library" else max(12, int(round(student_capacity / 32.0)))
                )
                classrooms = max(
                    0,
                    int(
                        props.get("classrooms")
                        if props.get("classrooms") is not None
                        else default_classrooms
                    ),
                )
                default_shuttles = 0 if f_type == "library" else (16 if f_type in SCHOOL_TYPES else 12)
                shuttle_buses = max(
                    0,
                    int(
                        props.get("shuttle_buses")
                        if props.get("shuttle_buses") is not None
                        else default_shuttles
                    ),
                )

                facilities_map[fid] = {
                    "id": fid,
                    "name": str(row.name),
                    "short_name": str(props.get("short_name") or row.name),
                    "facility_type": f_type,
                    "district_slug": d_slug,
                    "district_name": d_info["name"] if d_info else DISTRICT_DISPLAY_NAMES.get(d_slug, d_slug.title()),
                    "neighborhood": str(props.get("neighborhood") or ""),
                    "side": str(props.get("side") or (d_info["side"] if d_info else "europe")),
                    "is_pilot_district": bool(props.get("is_pilot_district", d_slug in self.pilot_slugs)),
                    "lng": lng,
                    "lat": lat,
                    "student_capacity": student_capacity,
                    "base_enrolled_students": enrolled_students,
                    "classrooms": classrooms,
                    "shuttle_buses": shuttle_buses,
                    "water_node_id": str(row.water_node_id) if row.water_node_id else None,
                    "energy_node_id": str(row.energy_node_id) if row.energy_node_id else None,
                }

            self.districts = districts_by_slug
            self.neighborhoods = neighborhoods_list
            self._rebuild_spatial_indexes()
            self.facilities = facilities_map
            self.placed_facilities = []
            self.rush_hour_mode = "normal"

            await self._load_or_sync_redis_state()

            self._initialized = True
            self.bump_state_version()
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            logger.info(
                "EducationSimulationEngine initialized in %.1fms (%d facilities, %d neighborhoods, %d districts, STRtree ready).",
                elapsed_ms,
                len(self.facilities),
                len(self.neighborhoods),
                len(self.districts),
            )

    async def _load_or_sync_redis_state(self) -> None:
        """Restore valid education simulation state from Redis, or initialize Redis."""
        try:
            raw = await get_redis().get(self.redis_state_key)
            if raw:
                saved = json.loads(raw)
                saved_mode = str(saved.get("rush_hour_mode") or "normal").strip().lower()
                self.rush_hour_mode = saved_mode if saved_mode in VALID_RUSH_MODES else "normal"

                saved_placed = saved.get("placed_facilities")
                if isinstance(saved_placed, list):
                    restored: list[dict[str, Any]] = []
                    for item in saved_placed[:MAX_PLACED_FACILITIES]:
                        if not isinstance(item, dict):
                            continue
                        lng = _finite_float(item.get("lng"), float("nan"))
                        lat = _finite_float(item.get("lat"), float("nan"))
                        f_type = str(item.get("facility_type") or "primary_school")
                        if not (math.isfinite(lng) and math.isfinite(lat)):
                            continue
                        if f_type not in VALID_PLACED_TYPES:
                            continue
                        defaults = FACILITY_TYPE_DEFAULTS[f_type]
                        cap = max(120, min(3000, int(item.get("student_capacity") or defaults["capacity"])))
                        cls_count = (
                            0
                            if f_type == "library"
                            else max(6, int(item.get("classrooms") or round(cap / 30.0)))
                        )
                        walk_r = int(item.get("walk_radius_m") or defaults["walk_radius_m"])
                        shuttles = (
                            0
                            if f_type == "library"
                            else max(4, int(item.get("shuttle_buses") or defaults["shuttle_buses"]))
                        )
                        d_slug = str(item.get("district_slug") or "")
                        nh_name = str(item.get("neighborhood") or "")
                        if not d_slug or not nh_name:
                            res_d, res_nh = self._resolve_location_context(lng, lat)
                            d_slug = d_slug or res_d
                            nh_name = nh_name or res_nh
                        restored.append(
                            {
                                "id": str(item.get("id") or f"placed_{uuid.uuid4().hex[:8]}"),
                                "name": str(item.get("name") or f"Yeni {nh_name} {defaults['label_tr']}"),
                                "facility_type": f_type,
                                "district_slug": d_slug,
                                "district_name": self.districts.get(d_slug, {}).get("name")
                                or DISTRICT_DISPLAY_NAMES.get(d_slug, d_slug.title()),
                                "neighborhood": nh_name,
                                "is_pilot_district": d_slug in self.pilot_slugs,
                                "lng": round(lng, 6),
                                "lat": round(lat, 6),
                                "student_capacity": cap,
                                "classrooms": cls_count,
                                "walk_radius_m": walk_r,
                                "catchment_radius_m": int(round(walk_r * CATCHMENT_MULTIPLIER)),
                                "shuttle_buses": shuttles,
                            }
                        )
                    self.placed_facilities = restored
                self.bump_state_version()
                return
        except Exception as exc:
            logger.debug("Could not read education sim state from Redis: %s", exc)

        await self.sync_state_to_redis()

    async def sync_state_to_redis(self) -> None:
        """Persist `placed_facilities` & `rush_hour_mode` to Redis `istanbul:sim:education:state`."""
        payload = {
            "placed_facilities": self.placed_facilities,
            "rush_hour_mode": self.rush_hour_mode,
        }
        try:
            await get_redis().set(self.redis_state_key, json.dumps(payload))
        except Exception as exc:
            logger.warning("Failed to sync education simulation state to Redis: %s", exc)

    def _resolve_location_context(self, lng: float, lat: float) -> tuple[str, str]:
        """Resolve `(district_slug, neighborhood_name)` via O(log N) STRtree lookup."""
        pt = Point(lng, lat)

        # 1. Exact containment in a neighborhood via STRtree
        if self._nh_tree is not None:
            for idx in self._nh_tree.query(pt, predicate="intersects"):
                nh = self.neighborhoods[int(idx)]
                poly = nh.get("polygon")
                if poly is not None and poly.covers(pt):
                    return nh["district_slug"], nh["name"]
        else:
            for nh in self.neighborhoods:
                poly = nh.get("polygon")
                if poly is not None and poly.covers(pt):
                    return nh["district_slug"], nh["name"]

        # 2. Exact containment in any district via STRtree
        if self._district_tree is not None:
            for idx in self._district_tree.query(pt, predicate="intersects"):
                d_info = self._districts_list[int(idx)]
                poly = d_info.get("polygon")
                if poly is not None and poly.covers(pt):
                    slug = d_info["slug"]
                    same_nh = [n for n in self.neighborhoods if n["district_slug"] == slug]
                    if same_nh:
                        nearest_nh = min(
                            same_nh,
                            key=lambda n: _haversine_km((lng, lat), (n["center_lng"], n["center_lat"])),
                        )
                        return slug, nearest_nh["name"]
                    return slug, d_info["name"]
        else:
            for slug, d_info in self.districts.items():
                poly = d_info.get("polygon")
                if poly is not None and poly.covers(pt):
                    same_nh = [n for n in self.neighborhoods if n["district_slug"] == slug]
                    if same_nh:
                        nearest_nh = min(
                            same_nh,
                            key=lambda n: _haversine_km((lng, lat), (n["center_lng"], n["center_lat"])),
                        )
                        return slug, nearest_nh["name"]
                    return slug, d_info["name"]

        # 3. Nearest neighborhood within 2.5 km
        if self.neighborhoods:
            nearest_nh = min(
                self.neighborhoods,
                key=lambda n: _haversine_km((lng, lat), (n["center_lng"], n["center_lat"])),
            )
            if _haversine_km((lng, lat), (nearest_nh["center_lng"], nearest_nh["center_lat"])) <= 2.5:
                return nearest_nh["district_slug"], nearest_nh["name"]

        # 4. Nearest district centroid
        if self.districts:
            nearest_d = min(
                self.districts.values(),
                key=lambda d: _haversine_km((lng, lat), (d["center_lng"], d["center_lat"])),
            )
            return nearest_d["slug"], nearest_d["name"]

        # 5. Offline geometric fallback against nearest existing education facility
        if self.facilities:
            nearest_fac = min(
                self.facilities.values(),
                key=lambda f: _haversine_km((lng, lat), (f["lng"], f["lat"])),
            )
            return nearest_fac["district_slug"], nearest_fac["neighborhood"] or nearest_fac["district_name"]

        return "kadikoy", "Merkez"

    def _estimate_covered_population(
        self,
        ring_coords: list[list[float]],
        center_lng: float,
        center_lat: float,
        radius_m: float,
    ) -> int:
        """Compute covered population via O(log N) STRtree spatial intersection."""
        ring_poly = Polygon(ring_coords)
        area_km2 = _polygon_area_km2(ring_coords, center_lat)

        if not self.neighborhoods and not self.districts:
            # Offline fallback using typical central Istanbul density (~18,500 people/km^2)
            return max(1200, int(round(area_km2 * 18500.0)))

        total_pop = 0.0

        # 1. Intersect neighborhoods via STRtree
        if self._nh_tree is not None:
            for idx in self._nh_tree.query(ring_poly, predicate="intersects"):
                nh = self.neighborhoods[int(idx)]
                poly = nh.get("polygon")
                if poly is None:
                    continue
                inter = ring_poly.intersection(poly)
                if not inter.is_empty:
                    ratio = min(1.0, float(inter.area) / nh["poly_area"])
                    total_pop += nh["population"] * ratio
        elif self.neighborhoods:
            for nh in self.neighborhoods:
                poly = nh.get("polygon")
                if poly is None or not ring_poly.intersects(poly):
                    continue
                inter = ring_poly.intersection(poly)
                if not inter.is_empty:
                    ratio = min(1.0, float(inter.area) / nh["poly_area"])
                    total_pop += nh["population"] * ratio

        # 2. Intersect districts lacking neighborhood polygons via STRtree
        if self._non_nh_district_tree is not None:
            for idx in self._non_nh_district_tree.query(ring_poly, predicate="intersects"):
                d_info = self._non_nh_districts_list[int(idx)]
                poly = d_info.get("polygon")
                if poly is None:
                    continue
                inter = ring_poly.intersection(poly)
                if not inter.is_empty:
                    ratio = min(1.0, float(inter.area) / d_info["poly_area"])
                    total_pop += d_info["population"] * ratio
        elif self.districts and not self._nh_tree:
            covered_nh_districts = {nh["district_slug"] for nh in self.neighborhoods}
            for slug, d_info in self.districts.items():
                if slug in covered_nh_districts:
                    continue
                poly = d_info.get("polygon")
                if poly is None or not ring_poly.intersects(poly):
                    continue
                inter = ring_poly.intersection(poly)
                if not inter.is_empty:
                    ratio = min(1.0, float(inter.area) / d_info["poly_area"])
                    total_pop += d_info["population"] * ratio

        if total_pop < 1000.0:
            # Safety floor near shoreline edge
            r_km = max(0.4, radius_m / 1000.0)
            total_pop = max(total_pop, 4800.0 * r_km)

        return int(round(total_pop))

    def place_facility(
        self,
        lng: float,
        lat: float,
        facility_type: str,
        name: str | None = None,
        capacity: int | None = None,
    ) -> dict[str, Any]:
        """Add a virtual new school or library (up to 10) at `(lng, lat)`."""
        f_type = (facility_type or "").strip().lower()
        if f_type not in VALID_PLACED_TYPES:
            raise ValueError(
                f"Invalid facility_type '{facility_type}'. Expected one of: {', '.join(VALID_PLACED_TYPES)}."
            )
        if len(self.placed_facilities) >= MAX_PLACED_FACILITIES:
            raise ValueError(
                f"En fazla {MAX_PLACED_FACILITIES} yeni eğitim tesisi yerleştirilebilir. Önce sıfırlayın."
            )

        o_lng = round(_finite_float(lng, float("nan")), 6)
        o_lat = round(_finite_float(lat, float("nan")), 6)
        if not (math.isfinite(o_lng) and math.isfinite(o_lat)):
            raise ValueError("Coordinates must be finite numbers.")

        defaults = FACILITY_TYPE_DEFAULTS[f_type]
        d_slug, nh_name = self._resolve_location_context(o_lng, o_lat)

        resolved_cap = (
            max(120, min(3000, int(capacity)))
            if capacity is not None
            else int(defaults["capacity"])
        )
        if f_type == "library":
            resolved_classrooms = 0
            resolved_shuttles = 0
        else:
            if capacity is not None:
                resolved_classrooms = max(8, int(round(resolved_cap / 30.0)))
                resolved_shuttles = max(6, int(round(resolved_cap / 58.0)))
            else:
                resolved_classrooms = int(defaults["classrooms"])
                resolved_shuttles = int(defaults["shuttle_buses"])

        walk_r = int(defaults["walk_radius_m"])
        catchment_r = int(round(walk_r * CATCHMENT_MULTIPLIER))

        clean_name = (name or "").strip()
        if not clean_name:
            idx = len(self.placed_facilities) + 1
            clean_name = f"Yeni {nh_name} {defaults['label_tr']} #{idx}"

        placed = {
            "id": f"placed_{uuid.uuid4().hex[:8]}",
            "name": clean_name,
            "facility_type": f_type,
            "district_slug": d_slug,
            "district_name": self.districts.get(d_slug, {}).get("name")
            or DISTRICT_DISPLAY_NAMES.get(d_slug, d_slug.title()),
            "neighborhood": nh_name,
            "is_pilot_district": d_slug in self.pilot_slugs,
            "lng": o_lng,
            "lat": o_lat,
            "student_capacity": resolved_cap,
            "classrooms": resolved_classrooms,
            "walk_radius_m": walk_r,
            "catchment_radius_m": catchment_r,
            "shuttle_buses": resolved_shuttles,
        }
        self.placed_facilities.append(placed)
        self.bump_state_version()
        return dict(placed)

    def set_rush_hour(self, mode: str) -> str:
        """Switch school shuttle rush-hour simulation mode."""
        m = (mode or "normal").strip().lower()
        if m not in VALID_RUSH_MODES:
            raise ValueError(
                f"Invalid rush-hour mode '{mode}'. Expected one of: {', '.join(VALID_RUSH_MODES)}."
            )
        self.rush_hour_mode = m
        self.bump_state_version()
        return m

    def reset_state(self, district: str | None = None) -> None:
        """Clear placed facilities (all or for a district) and reset rush-hour mode to normal."""
        target = (district or "all").strip().lower()
        if target == "all":
            self.placed_facilities.clear()
        else:
            self.placed_facilities = [
                p for p in self.placed_facilities if p["district_slug"] != target
            ]
        self.rush_hour_mode = "normal"
        self.bump_state_version()

    def _compute_placement_and_relief(
        self,
    ) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
        """Apply all placed facilities sequentially, generating coverage rings & relief arcs."""
        # Mutable live copy of existing facilities' enrollment
        live_enrolled: dict[str, int] = {
            fid: int(fac["base_enrolled_students"]) for fid, fac in self.facilities.items()
        }
        relieved_by_school: dict[str, int] = {fid: 0 for fid in self.facilities}

        placed_out: list[dict[str, Any]] = []
        relief_arcs: list[dict[str, Any]] = []

        for placed in self.placed_facilities:
            p_id = placed["id"]
            p_type = placed["facility_type"]
            p_lng = round(_finite_float(placed["lng"], 28.9784), 6)
            p_lat = round(_finite_float(placed["lat"], 41.0082), 6)
            p_cap = int(placed["student_capacity"])
            p_cls = int(placed["classrooms"])
            walk_r = int(placed["walk_radius_m"])
            catchment_r = int(placed["catchment_radius_m"])
            defaults = FACILITY_TYPE_DEFAULTS[p_type]

            # Build crisp 24-vertex walking ring & service catchment ring GeoJSON polygons
            walk_ring_coords = _make_ring_coords(p_lng, p_lat, walk_r, RING_VERTICES)
            catchment_ring_coords = _make_ring_coords(p_lng, p_lat, catchment_r, RING_VERTICES)

            walk_pop = self._estimate_covered_population(walk_ring_coords, p_lng, p_lat, walk_r)
            catchment_pop = max(
                walk_pop,
                self._estimate_covered_population(catchment_ring_coords, p_lng, p_lat, catchment_r),
            )
            pop_share = float(defaults["pop_share"])
            covered_students = int(round(catchment_pop * pop_share))
            walk_covered_students = int(round(walk_pop * pop_share))

            placed_relieved_total = 0
            placed_relieved_schools = 0

            # Relieve nearby overcrowded schools (<= 2.6 km, occupancy > 90%) for new schools
            if p_type in SCHOOL_TYPES:
                candidates: list[dict[str, Any]] = []
                for fid, fac in self.facilities.items():
                    if fac["facility_type"] not in SCHOOL_TYPES:
                        continue
                    dist_km = _haversine_km((p_lng, p_lat), (fac["lng"], fac["lat"]))
                    if dist_km > RELIEF_RADIUS_KM:
                        continue

                    curr_enr = live_enrolled[fid]
                    s_cap = max(1, int(fac["student_capacity"]))
                    occ_pct = (curr_enr / s_cap) * 100.0
                    if occ_pct <= RELIEF_TRIGGER_OCC_PCT:
                        continue

                    target_enr = int(round(s_cap * (RELIEF_TARGET_OCC_PCT / 100.0)))
                    max_relief = max(1, curr_enr - target_enr)
                    level_weight = 1.25 if fac["facility_type"] == p_type else 0.85
                    dist_weight = max(0.35, 1.0 - (dist_km / (RELIEF_RADIUS_KM + 0.6)))
                    weighted_need = max_relief * level_weight * dist_weight

                    candidates.append(
                        {
                            "fid": fid,
                            "fac": fac,
                            "dist_km": dist_km,
                            "curr_enr": curr_enr,
                            "occ_pct": occ_pct,
                            "max_relief": max_relief,
                            "weighted_need": weighted_need,
                        }
                    )

                if candidates:
                    # Sort closest & most congested first for deterministic rounding
                    candidates.sort(key=lambda c: (-c["occ_pct"], c["dist_km"], c["fid"]))
                    total_max_relief = sum(c["max_relief"] for c in candidates)
                    usable_capacity = int(round(p_cap * 0.92))
                    budget = min(usable_capacity, total_max_relief)
                    total_weight = sum(c["weighted_need"] for c in candidates) or 1.0

                    allocations: dict[str, int] = {}
                    allocated_sum = 0
                    for c in candidates:
                        if budget >= total_max_relief:
                            share = c["max_relief"]
                        else:
                            share = int(round(budget * (c["weighted_need"] / total_weight)))
                            share = max(1, min(c["max_relief"], share))
                        allocations[c["fid"]] = share
                        allocated_sum += share

                    # Clamp strictly to budget if rounding pushed slightly above
                    if allocated_sum > budget:
                        excess = allocated_sum - budget
                        for c in reversed(candidates):
                            if excess <= 0:
                                break
                            fid = c["fid"]
                            reducible = max(0, allocations[fid] - 1)
                            cut = min(reducible, excess)
                            allocations[fid] -= cut
                            excess -= cut

                    for c in candidates:
                        fid = c["fid"]
                        relieved_n = allocations.get(fid, 0)
                        if relieved_n <= 0:
                            continue
                        fac = c["fac"]
                        s_cap = max(1, int(fac["student_capacity"]))
                        s_cls = max(1, int(fac["classrooms"]))

                        old_enr = live_enrolled[fid]
                        new_enr = max(1, old_enr - relieved_n)
                        old_class_size = round(old_enr / s_cls, 1)
                        new_class_size = round(new_enr / s_cls, 1)
                        old_occ = round((old_enr / s_cap) * 100.0, 1)
                        new_occ = round((new_enr / s_cap) * 100.0, 1)

                        live_enrolled[fid] = new_enr
                        relieved_by_school[fid] += relieved_n
                        placed_relieved_total += relieved_n
                        placed_relieved_schools += 1

                        relief_arcs.append(
                            {
                                "id": f"rel_{fid[:8]}_{p_id}",
                                "from_school_id": fid,
                                "from_name": fac["name"],
                                "from_short_name": fac["short_name"],
                                "from_district_slug": fac["district_slug"],
                                "to_placed_id": p_id,
                                "to_name": placed["name"],
                                "to_district_slug": placed["district_slug"],
                                "relieved_students": int(relieved_n),
                                "old_class_size": old_class_size,
                                "new_class_size": new_class_size,
                                "old_occupancy_pct": old_occ,
                                "new_occupancy_pct": new_occ,
                                "distance_km": round(c["dist_km"], 2),
                                "from_lng": round(_finite_float(fac["lng"], 28.9784), 6),
                                "from_lat": round(_finite_float(fac["lat"], 41.0082), 6),
                                "to_lng": p_lng,
                                "to_lat": p_lat,
                            }
                        )

            # Determine realistic initial enrollment at the newly placed facility
            if p_type == "library":
                new_enrolled = min(p_cap, int(round(min(p_cap * 0.78, covered_students * 0.08))))
                new_class_size = 0.0
            else:
                organic_intake = int(round(min(p_cap * 0.35, walk_covered_students * 0.14)))
                new_enrolled = min(p_cap, max(placed_relieved_total, min(int(p_cap * 0.88), placed_relieved_total + organic_intake)))
                new_class_size = round(new_enrolled / max(1, p_cls), 1)
            new_occ_pct = round((new_enrolled / max(1, p_cap)) * 100.0, 1)

            walk_ring_geojson = {
                "type": "Polygon",
                "coordinates": [walk_ring_coords],
            }
            catchment_ring_geojson = {
                "type": "Polygon",
                "coordinates": [catchment_ring_coords],
            }
            coverage_features = [
                {
                    "type": "Feature",
                    "properties": {
                        "placed_id": p_id,
                        "name": placed["name"],
                        "facility_type": p_type,
                        "ring_type": "catchment",
                        "label": f"Hizmet Alanı ({catchment_r}m)",
                        "radius_m": catchment_r,
                        "color": defaults["catchment_color"],
                        "fill_opacity": 0.12,
                        "covered_population": catchment_pop,
                        "covered_students": covered_students,
                    },
                    "geometry": catchment_ring_geojson,
                },
                {
                    "type": "Feature",
                    "properties": {
                        "placed_id": p_id,
                        "name": placed["name"],
                        "facility_type": p_type,
                        "ring_type": "walk",
                        "label": f"Yürüme Mesafesi ({walk_r}m)",
                        "radius_m": walk_r,
                        "color": defaults["walk_color"],
                        "fill_opacity": 0.24,
                        "covered_population": walk_pop,
                        "covered_students": walk_covered_students,
                    },
                    "geometry": walk_ring_geojson,
                },
            ]

            placed_out.append(
                {
                    "id": p_id,
                    "name": placed["name"],
                    "facility_type": p_type,
                    "district_slug": placed["district_slug"],
                    "district_name": placed["district_name"],
                    "neighborhood": placed["neighborhood"],
                    "is_pilot_district": placed["is_pilot_district"],
                    "lng": p_lng,
                    "lat": p_lat,
                    "student_capacity": p_cap,
                    "capacity": p_cap,
                    "enrolled_students": new_enrolled,
                    "classrooms": p_cls,
                    "students_per_classroom": new_class_size,
                    "occupancy_pct": new_occ_pct,
                    "shuttle_buses": int(placed["shuttle_buses"]),
                    "walk_radius_m": walk_r,
                    "catchment_radius_m": catchment_r,
                    "covered_population": catchment_pop,
                    "walk_covered_population": walk_pop,
                    "covered_students": covered_students,
                    "relieved_students": placed_relieved_total,
                    "relieved_schools_count": placed_relieved_schools,
                    "avg_class_size_drop": round(
                        sum(
                            max(0.0, float(a.get("old_class_size", 0)) - float(a.get("new_class_size", 0)))
                            for a in relief_arcs
                            if a.get("to_placed_id") == placed["id"]
                        )
                        / max(1, placed_relieved_schools),
                        1,
                    )
                    if placed_relieved_schools > 0
                    else 0.0,
                    "walk_ring_geojson": walk_ring_geojson,
                    "catchment_ring_geojson": catchment_ring_geojson,
                    "coverage_geojson": {
                        "type": "FeatureCollection",
                        "features": coverage_features,
                    },
                }
            )

        # Build live existing facility states
        facility_states: dict[str, dict[str, Any]] = {}
        for fid, fac in self.facilities.items():
            s_cap = max(1, int(fac["student_capacity"]))
            base_enr = int(fac["base_enrolled_students"])
            curr_enr = int(live_enrolled[fid])
            s_cls = int(fac["classrooms"])

            base_occ_pct = round((base_enr / s_cap) * 100.0, 1)
            occ_pct = round((curr_enr / s_cap) * 100.0, 1)
            students_per_cls = round(curr_enr / s_cls, 1) if s_cls > 0 else 0.0
            base_students_per_cls = round(base_enr / s_cls, 1) if s_cls > 0 else 0.0
            status = _classify_facility_status(fac["facility_type"], occ_pct)

            facility_states[fid] = {
                "id": fid,
                "name": fac["name"],
                "short_name": fac["short_name"],
                "facility_type": fac["facility_type"],
                "district_slug": fac["district_slug"],
                "district_name": fac["district_name"],
                "neighborhood": fac["neighborhood"],
                "side": fac["side"],
                "is_pilot_district": fac["is_pilot_district"],
                "lng": round(_finite_float(fac["lng"], 28.9784), 6),
                "lat": round(_finite_float(fac["lat"], 41.0082), 6),
                "student_capacity": s_cap,
                "enrolled_students": curr_enr,
                "base_enrolled_students": base_enr,
                "relieved_students": int(relieved_by_school[fid]),
                "classrooms": s_cls,
                "students_per_classroom": students_per_cls,
                "base_students_per_classroom": base_students_per_cls,
                "occupancy_pct": occ_pct,
                "base_occupancy_pct": base_occ_pct,
                "shuttle_buses": int(fac["shuttle_buses"]),
                "status": status,
                "water_node_id": fac["water_node_id"],
                "energy_node_id": fac["energy_node_id"],
            }

        return facility_states, placed_out, relief_arcs

    def _compute_rush_hour_zones(
        self,
        facilities_list: list[dict[str, Any]],
        placed_list: list[dict[str, Any]],
    ) -> tuple[int, float, list[dict[str, Any]]]:
        """Compute active school shuttle buses and localized school rush-hour traffic zones."""
        mode = self.rush_hour_mode
        meta = RUSH_HOUR_META[mode]
        ratio = float(meta["shuttle_active_ratio"])

        all_items: list[tuple[dict[str, Any], bool]] = [
            (f, False) for f in facilities_list
        ] + [
            (p, True) for p in placed_list
        ]

        active_buses_total = 0
        traffic_zones: list[dict[str, Any]] = []

        for item, is_placed in all_items:
            buses = max(0, int(item.get("shuttle_buses") or 0))
            f_type = item["facility_type"]

            if mode == "normal":
                active_buses = int(round(buses * ratio))
            elif mode == "morning_dropoff":
                # 100% of pilot schools' shuttle buses active; universities ~70%
                if f_type in SCHOOL_TYPES:
                    active_buses = buses
                else:
                    active_buses = int(round(buses * 0.70))
            else:  # afternoon_pickup
                if f_type in SCHOOL_TYPES:
                    active_buses = int(round(buses * 0.90))
                else:
                    active_buses = int(round(buses * 0.65))

            active_buses_total += active_buses

            if mode != "normal" and f_type in SCHOOL_TYPES and active_buses > 0:
                occ = _finite_float(item.get("occupancy_pct"), 100.0)
                load_factor = max(0.0, min(1.0, (active_buses - 10) / 16.0))
                crowd_factor = max(0.0, min(1.0, (occ - 85.0) / 40.0))

                if mode == "morning_dropoff":
                    # radius_m: 320..520, congestion_added_pct: 14..32% (avg ~22%)
                    radius_m = int(round(320 + load_factor * 135 + crowd_factor * 65))
                    radius_m = max(320, min(520, radius_m))
                    cong_added = round(14.0 + load_factor * 11.5 + crowd_factor * 6.5, 1)
                    cong_added = max(14.0, min(32.0, cong_added))
                else:
                    # afternoon_pickup: slightly wider pickup queues, congestion_added_pct: 12..26%
                    radius_m = int(round(350 + load_factor * 145 + crowd_factor * 65))
                    radius_m = max(350, min(560, radius_m))
                    cong_added = round(12.0 + load_factor * 9.0 + crowd_factor * 5.0, 1)
                    cong_added = max(12.0, min(26.0, cong_added))

                z_lng = round(_finite_float(item["lng"], 28.9784), 6)
                z_lat = round(_finite_float(item["lat"], 41.0082), 6)
                ring_coords = _make_ring_coords(z_lng, z_lat, radius_m, RING_VERTICES)

                traffic_zones.append(
                    {
                        "id": f"stz_{item['id'][:10]}",
                        "school_id": item["id"],
                        "name": item["name"],
                        "short_name": item.get("short_name") or item["name"],
                        "facility_type": f_type,
                        "district_slug": item["district_slug"],
                        "neighborhood": item.get("neighborhood") or "",
                        "is_placed": is_placed,
                        "lng": z_lng,
                        "lat": z_lat,
                        "radius_m": radius_m,
                        "shuttle_buses": buses,
                        "active_shuttle_buses": active_buses,
                        "congestion_added_pct": cong_added,
                        "peak_window": meta["window"],
                        "mode": mode,
                        "severity": "critical" if cong_added >= 24.0 else "warning",
                        "geojson": {
                            "type": "Polygon",
                            "coordinates": [ring_coords],
                        },
                    }
                )

        if traffic_zones:
            avg_congestion_added = round(
                sum(z["congestion_added_pct"] for z in traffic_zones) / len(traffic_zones),
                1,
            )
            traffic_zones.sort(key=lambda z: (-z["congestion_added_pct"], z["name"]))
        else:
            avg_congestion_added = 0.0

        return active_buses_total, avg_congestion_added, traffic_zones

    def _build_district_stat(
        self,
        slug: str,
        existing_subset: list[dict[str, Any]],
        placed_subset: list[dict[str, Any]],
    ) -> dict[str, Any]:
        combined = existing_subset + placed_subset
        schools = [f for f in combined if f["facility_type"] in SCHOOL_TYPES]
        universities = [f for f in combined if f["facility_type"] == "university"]
        libraries = [f for f in combined if f["facility_type"] == "library"]

        total_school_enrolled = sum(f["enrolled_students"] for f in schools)
        total_school_capacity = sum(f["student_capacity"] for f in schools)
        total_school_classrooms = sum(f["classrooms"] for f in schools)

        avg_class_size = (
            round(total_school_enrolled / total_school_classrooms, 1)
            if total_school_classrooms > 0
            else 0.0
        )
        occ_pct = (
            round((total_school_enrolled / total_school_capacity) * 100.0, 1)
            if total_school_capacity > 0
            else 0.0
        )
        overloaded = sum(1 for f in schools if f["occupancy_pct"] > 100.0)

        # Deficit score (0-100): blends overcrowding above 95%, class size above 30, and library coverage
        occ_pressure = max(0.0, (occ_pct - 92.0) * 1.9)
        class_pressure = max(0.0, (avg_class_size - 29.0) * 3.8)
        overloaded_share = (overloaded / len(schools)) * 28.0 if schools else 0.0
        lib_bonus = min(10.0, len(libraries) * 2.5)
        deficit_score = round(
            max(8.0, min(98.0, occ_pressure + class_pressure + overloaded_share - lib_bonus)),
            1,
        )

        district_name = (
            "Şehir Geneli"
            if slug == "citywide"
            else (
                self.districts.get(slug, {}).get("name")
                or DISTRICT_DISPLAY_NAMES.get(slug, slug.title())
            )
        )

        return {
            "district_slug": slug,
            "district_name": district_name,
            "schools_count": len(schools),
            "universities_count": len(universities),
            "libraries_count": len(libraries),
            "placed_count": len(placed_subset),
            "avg_class_size": avg_class_size,
            "occupancy_pct": occ_pct,
            "overloaded_schools_count": overloaded,
            "total_enrolled_students": sum(f["enrolled_students"] for f in combined),
            "deficit_score": deficit_score,
        }

    def _compute_state_uncached(self, d_filter: str) -> dict[str, Any]:
        """Compute full Education Digital Twin state, coverage, relief arcs, and rush-hour zones."""
        all_facility_states, all_placed, all_relief_arcs = self._compute_placement_and_relief()
        all_facilities_list = list(all_facility_states.values())

        # District-level stats covering ALL districts with facilities:
        # ordered with pilots first, followed by top-stressed districts, then citywide summary
        existing_by_dist: dict[str, list[dict[str, Any]]] = {}
        placed_by_dist: dict[str, list[dict[str, Any]]] = {}
        for f in all_facilities_list:
            existing_by_dist.setdefault(f["district_slug"], []).append(f)
        for p in all_placed:
            placed_by_dist.setdefault(p["district_slug"], []).append(p)

        active_slugs = set(existing_by_dist.keys()) | set(placed_by_dist.keys())
        pilot_set = set(self.pilot_slugs)

        pilot_stats: list[dict[str, Any]] = []
        for p_slug in self.pilot_slugs:
            pilot_stats.append(
                self._build_district_stat(
                    p_slug,
                    existing_by_dist.get(p_slug, []),
                    placed_by_dist.get(p_slug, []),
                )
            )

        other_stats: list[dict[str, Any]] = []
        for slug in active_slugs:
            if slug in pilot_set or not slug or slug == "unknown":
                continue
            other_stats.append(
                self._build_district_stat(
                    slug,
                    existing_by_dist.get(slug, []),
                    placed_by_dist.get(slug, []),
                )
            )
        other_stats.sort(
            key=lambda s: (
                -s["deficit_score"],
                -s["overloaded_schools_count"],
                s["district_name"],
            )
        )

        citywide_stat = self._build_district_stat(
            "citywide",
            all_facilities_list,
            all_placed,
        )
        district_stats_ordered = [*pilot_stats, *other_stats, citywide_stat]

        # Apply district filter for returned arrays & KPIs
        facilities_out = [
            f
            for f in all_facilities_list
            if d_filter == "all" or f["district_slug"] == d_filter
        ]
        status_order = {"overloaded": 0, "crowded": 1, "optimal": 2}
        facilities_out.sort(
            key=lambda f: (
                status_order.get(f["status"], 4),
                -f["occupancy_pct"],
                -f["enrolled_students"],
                f["name"],
            )
        )

        placed_out = [
            p
            for p in all_placed
            if d_filter == "all" or p["district_slug"] == d_filter
        ]

        if d_filter == "all":
            relief_arcs_out = all_relief_arcs
        else:
            relief_arcs_out = [
                arc
                for arc in all_relief_arcs
                if arc["from_district_slug"] == d_filter or arc["to_district_slug"] == d_filter
            ]

        active_shuttles, school_zone_congestion_added, school_traffic_zones = (
            self._compute_rush_hour_zones(facilities_out, placed_out)
        )

        # Combined coverage FeatureCollection for map overlay
        coverage_features: list[dict[str, Any]] = []
        for p in placed_out:
            coverage_features.extend(p["coverage_geojson"]["features"])

        # Combined traffic-zone FeatureCollection for map overlay
        traffic_zone_features: list[dict[str, Any]] = [
            {
                "type": "Feature",
                "properties": {
                    "id": z["id"],
                    "school_id": z["school_id"],
                    "name": z["name"],
                    "district_slug": z["district_slug"],
                    "radius_m": z["radius_m"],
                    "active_shuttle_buses": z["active_shuttle_buses"],
                    "congestion_added_pct": z["congestion_added_pct"],
                    "peak_window": z["peak_window"],
                    "severity": z["severity"],
                },
                "geometry": z["geojson"],
            }
            for z in school_traffic_zones
        ]

        # Summary KPIs
        combined_out = facilities_out + placed_out
        schools_out = [f for f in combined_out if f["facility_type"] in SCHOOL_TYPES]
        universities_out = [f for f in combined_out if f["facility_type"] == "university"]
        libraries_out = [f for f in combined_out if f["facility_type"] == "library"]

        total_school_enrolled = sum(f["enrolled_students"] for f in schools_out)
        total_school_classrooms = sum(f["classrooms"] for f in schools_out)
        avg_students_per_classroom = (
            round(total_school_enrolled / total_school_classrooms, 1)
            if total_school_classrooms > 0
            else 0.0
        )

        overloaded_schools_count = sum(
            1 for f in schools_out if f["occupancy_pct"] > 100.0
        )
        total_relieved_students = sum(arc["relieved_students"] for arc in relief_arcs_out)
        total_enrolled_students = sum(f["enrolled_students"] for f in combined_out)

        summary = {
            "total_facilities": len(combined_out),
            "schools_count": len(schools_out),
            "universities_count": len(universities_out),
            "libraries_count": len(libraries_out),
            "total_enrolled_students": total_enrolled_students,
            "avg_students_per_classroom": avg_students_per_classroom,
            "overloaded_schools_count": overloaded_schools_count,
            "placed_facilities_count": len(placed_out),
            "total_relieved_students": total_relieved_students,
            "active_shuttle_buses": active_shuttles,
            "school_zone_congestion_added_pct": school_zone_congestion_added,
        }

        coverage_fc = {
            "type": "FeatureCollection",
            "features": coverage_features,
        }
        rush_meta = RUSH_HOUR_META[self.rush_hour_mode]
        return {
            "city": self.city_slug,
            "district": d_filter,
            "rush_hour_mode": self.rush_hour_mode,
            "rush_hour_label": rush_meta["label_tr"],
            "rush_hour_window": rush_meta["window"],
            "facilities": facilities_out,
            "placed_facilities": placed_out,
            "relief_arcs": relief_arcs_out,
            "school_traffic_zones": school_traffic_zones,
            "coverage_geojson": coverage_fc,
            "placement_coverage_geojson": coverage_fc,
            "school_traffic_zones_geojson": {
                "type": "FeatureCollection",
                "features": traffic_zone_features,
            },
            "district_stats": district_stats_ordered,
            "summary": summary,
        }

    def compute_state(self, district_filter: str = "all") -> dict[str, Any]:
        """Return version-cached Education Digital Twin state across all districts."""
        d_filter = (district_filter or "all").strip().lower()
        if d_filter not in self.valid_districts:
            d_filter = "all"

        if d_filter == "all":
            return self.get_or_compute_full_state(
                (), lambda: self._compute_state_uncached("all")
            )

        cur_ver = int(self._state_version)
        if self._cached_district_version != cur_ver:
            self._cached_district_views.clear()
            self._cached_district_version = cur_ver

        cached = self._cached_district_views.get(d_filter)
        if cached is not None:
            return cached

        computed = self._compute_state_uncached(d_filter)
        self._cached_district_views[d_filter] = computed
        return computed


education_engines = CityEnginePool(EducationSimulationEngine)
education_engine = education_engines.get(DEFAULT_CITY_SLUG)

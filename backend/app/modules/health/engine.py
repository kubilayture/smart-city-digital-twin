"""In-memory Traffic-Aware Ambulance Isochrone & ER Surge Diversion Engine for Istanbul.

Features:
- Loads all Istanbul health facilities (`facilities`, domain='health'), pilot neighborhoods,
  and district geometries from PostGIS into memory for <25ms interactive computation.
- Reads live traffic speed factor & congestion index from `traffic_engine` so active
  road closures/congestion shrink 5/10/15-min ambulance isochrones and increase ETAs.
- Computes organic 24-vertex anisotropic ambulance reachability polygons (15, 10, 5 min)
  with spatial population coverage and top-6 traffic-adjusted nearest hospitals.
- Models ER surge overflow (>96% ER capacity) with automatic patient diversion to the
  nearest healthy hospitals (within 15 km, preferring trauma level 1-2 & same Istanbul side).
- Syncs mutable simulation state (`surge_patients`, `active_isochrone_origin`) to Redis
  key `istanbul:sim:health:state`.
"""

from __future__ import annotations

import asyncio
import json
import logging
import math
import time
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

try:
    from app.modules.traffic.engine import traffic_engine as _traffic_engine
except Exception:  # pragma: no cover
    _traffic_engine = None

logger = logging.getLogger(__name__)

KEY_HEALTH_SIM_STATE = "istanbul:sim:health:state"

VALID_DISTRICTS = ("all", "kadikoy", "besiktas", "fatih")
PILOT_DISTRICTS = {"kadikoy", "besiktas", "fatih"}
DISTRICT_DISPLAY_NAMES: dict[str, str] = {
    "all": "İstanbul Geneli",
    "kadikoy": "Kadıköy",
    "besiktas": "Beşiktaş",
    "fatih": "Fatih",
    "basaksehir": "Başakşehir",
    "kartal": "Kartal",
    "sisli": "Şişli",
    "beyoglu": "Beyoğlu",
    "pendik": "Pendik",
    "umraniye": "Ümraniye",
}

ASIAN_SIDE_DISTRICTS = {
    "adalar",
    "atasehir",
    "beykoz",
    "cekmekoy",
    "kadikoy",
    "kartal",
    "maltepe",
    "pendik",
    "sancaktepe",
    "sultanbeyli",
    "sile",
    "tuzla",
    "umraniye",
    "uskudar",
}

BASE_AMBULANCE_SPEED_KMH = 44.0
ROAD_DETOUR_FACTOR = 1.32
CROSS_BOSPHORUS_DETOUR_FACTOR = 1.48
CROSS_BOSPHORUS_EXTRA_KM = 3.2
CROSS_BOSPHORUS_OVERHEAD_MIN = 4.5
AMBULANCE_TURNOUT_MIN = 1.2
MAX_DIVERSION_DISTANCE_KM = 15.0
OVERFLOW_TRIGGER_RATIO = 0.96
OVERFLOW_TARGET_RATIO = 0.95
RECEIVER_MAX_OCCUPANCY_RATIO = 0.92
ISOCHRONE_VERTICES = 64
ISOCHRONE_BANDS_MIN = (15, 10, 5)  # Outer -> inner for clean map layering

ISOCHRONE_STYLE: dict[int, dict[str, Any]] = {
    15: {"color": "#f59e0b", "fill_opacity": 0.14, "stroke_opacity": 0.55},
    10: {"color": "#38bdf8", "fill_opacity": 0.22, "stroke_opacity": 0.72},
    5: {"color": "#10b981", "fill_opacity": 0.34, "stroke_opacity": 0.90},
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


def _infer_side(lng: float, lat: float, district_slug: str | None = None) -> str:
    """Classify a coordinate or district as 'asia' or 'europe' relative to the Bosphorus."""
    if district_slug and district_slug in ASIAN_SIDE_DISTRICTS:
        return "asia"
    if district_slug and district_slug not in ("all", "unknown") and district_slug in DISTRICT_DISPLAY_NAMES:
        return "europe"
    # Piecewise linear approximation of Bosphorus axis from Kadıköy/Sarayburnu north to Rumeli/Anadolu Feneri
    bosphorus_lng = 29.005 + max(0.0, (lat - 41.005) * 0.52)
    return "asia" if lng >= bosphorus_lng else "europe"


def _polygon_area_km2(ring: list[list[float]], ref_lat: float) -> float:
    """Compute polygon area in km^2 from a closed lon/lat ring using local metric projection."""
    if len(ring) < 4:
        return 0.0
    km_per_lat = 111.32
    km_per_lng = 111.32 * math.cos(math.radians(ref_lat))
    area2 = 0.0
    for i in range(len(ring) - 1):
        x1 = ring[i][0] * km_per_lng
        y1 = ring[i][1] * km_per_lat
        x2 = ring[i + 1][0] * km_per_lng
        y2 = ring[i + 1][1] * km_per_lat
        area2 += x1 * y2 - x2 * y1
    return abs(area2) * 0.5


def _get_live_traffic_context(
    district_slug: str = "all",
    city_slug: str = DEFAULT_CITY_SLUG,
) -> tuple[float, float, float, float]:
    """Safely read live speed factor and congestion index from that city's traffic engine."""
    try:
        from app.modules.traffic.engine import traffic_engines

        t_eng = traffic_engines.get(city_slug)
        d_key = district_slug if district_slug in t_eng.valid_districts else "all"
        if t_eng is not None and t_eng.is_initialized:
            state = t_eng.compute_state(district=d_key)
            summary = state.get("summary") or {}
            avg_speed = _finite_float(summary.get("avg_speed_kmh"), 0.0)
            base_speed = _finite_float(summary.get("baseline_avg_speed_kmh"), 0.0)
            congestion = _finite_float(summary.get("congestion_index"), 45.0)
            if avg_speed > 0.0 and base_speed > 0.0:
                factor = max(0.45, min(1.15, avg_speed / base_speed))
                return round(factor, 3), round(congestion, 1), round(avg_speed, 1), round(base_speed, 1)
    except Exception as exc:
        logger.debug("Traffic engine lookup unavailable, using baseline fallback: %s", exc)

    return 0.94, 46.0, 32.8, 34.9


def _ambulance_speed_kmh(traffic_speed_factor: float) -> float:
    clamped = max(0.45, min(1.15, _finite_float(traffic_speed_factor, 1.0)))
    return round(BASE_AMBULANCE_SPEED_KMH * clamped, 2)


def _estimate_ambulance_trip(
    origin_lng: float,
    origin_lat: float,
    origin_side: str,
    dest_lng: float,
    dest_lat: float,
    dest_side: str,
    ambulance_speed_kmh: float,
    traffic_speed_factor: float,
    turnout_min: float = AMBULANCE_TURNOUT_MIN,
) -> tuple[float, float]:
    """Return `(road_distance_km, eta_min)` accounting for road detour and Bosphorus crossing."""
    straight_km = _haversine_km((origin_lng, origin_lat), (dest_lng, dest_lat))
    cross_side = origin_side != dest_side

    if cross_side:
        road_km = max(1.2, straight_km * CROSS_BOSPHORUS_DETOUR_FACTOR + CROSS_BOSPHORUS_EXTRA_KM)
        bridge_delay = CROSS_BOSPHORUS_OVERHEAD_MIN / max(0.45, traffic_speed_factor)
    else:
        road_km = max(0.3, straight_km * ROAD_DETOUR_FACTOR)
        bridge_delay = 0.0

    drive_min = (road_km / max(10.0, ambulance_speed_kmh)) * 60.0
    eta_min = turnout_min + drive_min + bridge_delay
    return round(road_km, 2), round(eta_min, 1)


def _classify_er_status(er_occupancy_pct: float, is_diverting: bool) -> str:
    if is_diverting:
        return "diverting"
    if er_occupancy_pct >= 90.0:
        return "critical"
    if er_occupancy_pct >= 78.0:
        return "busy"
    return "normal"


class HealthSimulationEngine(StateCacheMixin):
    """Fast in-memory Health Digital Twin, Ambulance Isochrone & ER Diversion Engine."""

    def __init__(self, city_slug: str = DEFAULT_CITY_SLUG) -> None:
        self.city_slug: str = city_slug
        self.redis_state_key: str = f"twin:sim:{city_slug}:health:state"
        self.facilities: dict[str, dict[str, Any]] = {}
        self.neighborhoods: list[dict[str, Any]] = []
        self.districts: dict[str, dict[str, Any]] = {}

        # Shapely STRtree spatial indexes for O(log N) isochrone & location queries
        self._nh_tree: STRtree | None = None
        self._districts_list: list[dict[str, Any]] = []
        self._district_tree: STRtree | None = None
        self._non_nh_districts_list: list[dict[str, Any]] = []
        self._non_nh_district_tree: STRtree | None = None

        # Mutable simulation state (synced to Redis)
        self.surge_patients: dict[str, int] = {}
        self.active_isochrone_origin: dict[str, Any] | None = None

        # Version-keyed cache state
        self._state_version: int = 0
        self._cached_dep_key: tuple[int, ...] | None = None
        self._cached_full_state: dict[str, Any] | None = None
        self._cached_district_dep_key: tuple[int, ...] | None = None
        self._cached_district_views: dict[str, dict[str, Any]] = {}

        self._initialized: bool = False
        self._init_lock = asyncio.Lock()

    def bump_state_version(self) -> int:
        self._cached_district_views.clear()
        self._cached_district_dep_key = None
        return super().bump_state_version()

    @property
    def valid_districts(self) -> tuple[str, ...]:
        if self.districts:
            return ("all", *sorted(self.districts.keys()))
        pack = city_registry.get(self.city_slug)
        return ("all", *[p.slug for p in pack.pilots])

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
        """Load health facilities, neighborhoods, and districts from PostGIS & restore Redis state."""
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

            # 2. Load ALL city neighborhoods using simplified LOD1 geometry for fast STRtree overlap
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

            # 3. Load health facilities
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
                Facility.domain == "health",
            )
            f_rows = (await session.execute(f_stmt)).all()

            facilities_map: dict[str, dict[str, Any]] = {}
            for row in f_rows:
                fid = str(row.id)
                props = dict(row.properties or {})
                d_info = districts_by_id.get(int(row.district_id)) if row.district_id else None
                d_slug = str(props.get("district_slug") or (d_info["slug"] if d_info else "unknown"))
                lng = round(_finite_float(row.lng, 28.9784), 6)
                lat = round(_finite_float(row.lat, 41.0082), 6)
                side = str(props.get("side") or (d_info["side"] if d_info else _infer_side(lng, lat, d_slug)))

                bed_capacity = int(props.get("bed_capacity") or row.capacity or 120)
                er_beds = max(4, int(props.get("er_beds") or max(12, round(bed_capacity * 0.11))))
                icu_beds = max(0, int(props.get("icu_beds") if props.get("icu_beds") is not None else round(bed_capacity * 0.1)))
                base_er_occ = _finite_float(props.get("base_er_occupancy_pct"), 72.0)
                base_icu_occ = _finite_float(props.get("base_icu_occupancy_pct"), 74.0)
                ambulances = max(1, int(props.get("ambulances_available") or 3))
                trauma_level = int(props.get("trauma_level") or (3 if row.facility_type == "asm" else 2))

                facilities_map[fid] = {
                    "id": fid,
                    "name": str(row.name),
                    "short_name": str(props.get("short_name") or row.name),
                    "facility_type": str(row.facility_type),
                    "district_slug": d_slug,
                    "district_name": d_info["name"] if d_info else DISTRICT_DISPLAY_NAMES.get(d_slug, d_slug.title()),
                    "neighborhood": str(props.get("neighborhood") or ""),
                    "side": side,
                    "is_pilot_district": bool(props.get("is_pilot_district", d_slug in PILOT_DISTRICTS)),
                    "lng": lng,
                    "lat": lat,
                    "bed_capacity": bed_capacity,
                    "er_beds": er_beds,
                    "icu_beds": icu_beds,
                    "base_er_occupancy_pct": round(max(20.0, min(95.0, base_er_occ)), 1),
                    "base_icu_occupancy_pct": round(max(20.0, min(95.0, base_icu_occ)), 1),
                    "ambulances_available": ambulances,
                    "trauma_level": trauma_level,
                    "water_node_id": str(row.water_node_id) if row.water_node_id else None,
                    "energy_node_id": str(row.energy_node_id) if row.energy_node_id else None,
                }

            self.districts = districts_by_slug
            self.neighborhoods = neighborhoods_list
            self._rebuild_spatial_indexes()
            self.facilities = facilities_map
            self.surge_patients = {}
            self.active_isochrone_origin = None

            await self._load_or_sync_redis_state()

            self._initialized = True
            self.bump_state_version()
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            logger.info(
                "HealthSimulationEngine initialized in %.1fms (%d facilities, %d neighborhoods, %d districts, STRtree ready).",
                elapsed_ms,
                len(self.facilities),
                len(self.neighborhoods),
                len(self.districts),
            )

    async def _load_or_sync_redis_state(self) -> None:
        """Restore valid health simulation state from Redis, or initialize Redis."""
        try:
            raw = await get_redis().get(self.redis_state_key)
            if raw:
                saved = json.loads(raw)
                saved_surge = saved.get("surge_patients")
                if isinstance(saved_surge, dict):
                    restored_surge: dict[str, int] = {}
                    for fid, count in saved_surge.items():
                        fid_s = str(fid)
                        if fid_s not in self.facilities:
                            continue
                        val = max(0, min(150, int(count)))
                        if val > 0:
                            restored_surge[fid_s] = val
                    self.surge_patients = restored_surge

                saved_iso = saved.get("active_isochrone_origin")
                if isinstance(saved_iso, dict) and "lng" in saved_iso and "lat" in saved_iso:
                    lng = _finite_float(saved_iso.get("lng"), float("nan"))
                    lat = _finite_float(saved_iso.get("lat"), float("nan"))
                    if math.isfinite(lng) and math.isfinite(lat):
                        self.active_isochrone_origin = {
                            "lng": round(lng, 6),
                            "lat": round(lat, 6),
                            "origin_name": str(saved_iso.get("origin_name") or "112 Olay Noktası"),
                            "district_slug": str(saved_iso.get("district_slug") or "all"),
                        }
                self.bump_state_version()
                return
        except Exception as exc:
            logger.debug("Could not read health sim state from Redis: %s", exc)

        await self.sync_state_to_redis()

    async def sync_state_to_redis(self) -> None:
        """Persist surge_patients & active_isochrone_origin to Redis `istanbul:sim:health:state`."""
        payload = {
            "surge_patients": self.surge_patients,
            "active_isochrone_origin": self.active_isochrone_origin,
        }
        try:
            await get_redis().set(self.redis_state_key, json.dumps(payload))
        except Exception as exc:
            logger.warning("Failed to sync health simulation state to Redis: %s", exc)

    def get_facility(self, hospital_id: str) -> dict[str, Any] | None:
        fac = self.facilities.get(hospital_id)
        return dict(fac) if fac is not None else None

    def set_surge(self, hospital_id: str, added_patients: int) -> int:
        clamped = max(0, min(150, int(added_patients)))
        if clamped == 0:
            self.surge_patients.pop(hospital_id, None)
        else:
            self.surge_patients[hospital_id] = clamped
        self.bump_state_version()
        return clamped

    def set_isochrone_origin(
        self,
        lng: float,
        lat: float,
        origin_name: str | None = None,
        district_slug: str | None = None,
    ) -> dict[str, Any]:
        resolved_district, auto_name = self._resolve_location_context(lng, lat, district_slug)
        origin = {
            "lng": round(_finite_float(lng, 28.9784), 6),
            "lat": round(_finite_float(lat, 41.0082), 6),
            "origin_name": (origin_name or "").strip() or auto_name,
            "district_slug": resolved_district,
        }
        self.active_isochrone_origin = origin
        self.bump_state_version()
        return origin

    def reset_state(self, district: str | None = None) -> None:
        target = (district or "all").strip().lower()
        if target == "all":
            self.surge_patients.clear()
        else:
            for fid in list(self.surge_patients.keys()):
                fac = self.facilities.get(fid)
                if fac is None or fac["district_slug"] == target:
                    self.surge_patients.pop(fid, None)
        self.active_isochrone_origin = None
        self.bump_state_version()

    def _resolve_location_context(
        self, lng: float, lat: float, preferred_district: str | None = None
    ) -> tuple[str, str]:
        """Resolve `(district_slug, default_origin_name)` via O(log N) STRtree spatial lookup."""
        pt = Point(lng, lat)

        # 1. Exact neighborhood containment via STRtree
        if self._nh_tree is not None:
            for idx in self._nh_tree.query(pt, predicate="intersects"):
                nh = self.neighborhoods[int(idx)]
                poly = nh.get("polygon")
                if poly is not None and poly.covers(pt):
                    d_label = nh.get("district_name") or self.districts.get(
                        nh["district_slug"], {}
                    ).get("name") or DISTRICT_DISPLAY_NAMES.get(nh["district_slug"], "")
                    return nh["district_slug"], f"{nh['name']} ({d_label})"
        else:
            for nh in self.neighborhoods:
                poly = nh.get("polygon")
                if poly is not None and poly.covers(pt):
                    d_label = nh.get("district_name") or DISTRICT_DISPLAY_NAMES.get(nh["district_slug"], "")
                    return nh["district_slug"], f"{nh['name']} ({d_label})"

        # 2. Exact district containment via STRtree
        if self._district_tree is not None:
            for idx in self._district_tree.query(pt, predicate="intersects"):
                d_info = self._districts_list[int(idx)]
                poly = d_info.get("polygon")
                if poly is not None and poly.covers(pt):
                    return d_info["slug"], f"{d_info['name']} 112 Noktası"
        else:
            for slug, d_info in self.districts.items():
                poly = d_info.get("polygon")
                if poly is not None and poly.covers(pt):
                    return slug, f"{d_info['name']} 112 Noktası"

        # 3. Nearest neighborhood within 2.5 km
        if self.neighborhoods:
            nearest_nh = min(
                self.neighborhoods,
                key=lambda n: _haversine_km((lng, lat), (n["center_lng"], n["center_lat"])),
            )
            if _haversine_km((lng, lat), (nearest_nh["center_lng"], nearest_nh["center_lat"])) <= 2.5:
                d_label = nearest_nh.get("district_name") or self.districts.get(
                    nearest_nh["district_slug"], {}
                ).get("name") or DISTRICT_DISPLAY_NAMES.get(nearest_nh["district_slug"], "")
                return nearest_nh["district_slug"], f"{nearest_nh['name']} ({d_label})"

        # 4. Fallback to preferred or nearest district centroid
        if preferred_district and preferred_district in self.valid_districts and preferred_district != "all":
            d_label = self.districts.get(preferred_district, {}).get("name") or DISTRICT_DISPLAY_NAMES.get(
                preferred_district, preferred_district.title()
            )
            return preferred_district, f"{d_label} 112 Noktası"

        if self.districts:
            nearest_d = min(
                self.districts.values(),
                key=lambda d: _haversine_km((lng, lat), (d["center_lng"], d["center_lat"])),
            )
            return nearest_d["slug"], f"{nearest_d['name']} 112 Noktası"

        return "all", "İstanbul 112 Olay Noktası"

    def _directional_anisotropy(
        self,
        lng: float,
        lat: float,
        side: str,
        theta: float,
        minutes: int,
    ) -> float:
        """Compute Istanbul road-network & coastline/Bosphorus directional shaping factor."""
        # Arterial corridors (D-100 WNW-ESE ~18 deg, Bosphorus NNE-SSW ~70 deg)
        arterial = (
            1.0
            + 0.13 * math.cos(2.0 * (theta - 0.30))
            + 0.07 * math.cos(4.0 * (theta - 0.14))
            + 0.05 * math.sin(3.0 * theta + 0.55)
        )

        # Deterministic micro-variation per origin so polygons look organic like road meshes
        phase = ((lng * 137.5) + (lat * 251.3)) % (2.0 * math.pi)
        grid_jitter = 0.04 * math.sin(5.0 * theta + phase)

        # Coastline & Bosphorus strait directional attenuation (Istanbul geography only)
        dx_unit = math.cos(theta)
        dy_unit = math.sin(theta)
        coast_atten = 1.0

        if self.city_slug == "istanbul":
            # Marmara Sea lies south of central Istanbul (lat < 41.03)
            if lat < 41.03 and dy_unit < -0.25:
                marmara_proximity = max(0.0, min(1.0, (41.03 - lat) / 0.06))
                coast_atten *= 1.0 - (0.34 * marmara_proximity * abs(dy_unit))

            # Bosphorus strait attenuation (east from European Bosphorus shore, west from Asian shore)
            bosphorus_lng = 29.005 + max(0.0, (lat - 41.005) * 0.52)
            dist_to_strait_deg = abs(lng - bosphorus_lng)
            if dist_to_strait_deg < 0.06:
                strait_prox = 1.0 - (dist_to_strait_deg / 0.06)
                # Bridge crossing becomes somewhat reachable on the 15-min band
                bridge_relief = 0.12 if minutes >= 15 else 0.0
                if side == "europe" and dx_unit > 0.25:
                    coast_atten *= 1.0 - max(0.08, (0.32 - bridge_relief)) * strait_prox * dx_unit
                elif side == "asia" and dx_unit < -0.25:
                    coast_atten *= 1.0 - max(0.08, (0.32 - bridge_relief)) * strait_prox * abs(dx_unit)

        return max(0.56, min(1.22, (arterial + grid_jitter) * coast_atten))

    def _estimate_covered_population(
        self, iso_poly: Polygon, origin_lng: float, origin_lat: float, radius_km: float
    ) -> int:
        """Compute covered population via O(log N) STRtree spatial overlap with neighborhoods & districts."""
        if not self.neighborhoods and not self.districts:
            # Offline fallback using typical central Istanbul density (~16,500 people/km^2)
            area_km2 = _polygon_area_km2(
                [[float(x), float(y)] for x, y in iso_poly.exterior.coords],
                origin_lat,
            )
            return int(round(area_km2 * 16500.0))

        total_pop = 0.0

        # 1. High-resolution spatial intersection against neighborhoods via STRtree
        if self._nh_tree is not None:
            for idx in self._nh_tree.query(iso_poly, predicate="intersects"):
                nh = self.neighborhoods[int(idx)]
                poly = nh.get("polygon")
                if poly is None:
                    continue
                inter = iso_poly.intersection(poly)
                if not inter.is_empty:
                    ratio = min(1.0, float(inter.area) / nh["poly_area"])
                    total_pop += nh["population"] * ratio
        elif self.neighborhoods:
            for nh in self.neighborhoods:
                poly = nh.get("polygon")
                if poly is None or not iso_poly.intersects(poly):
                    continue
                inter = iso_poly.intersection(poly)
                if not inter.is_empty:
                    ratio = min(1.0, float(inter.area) / nh["poly_area"])
                    total_pop += nh["population"] * ratio

        # 2. Spatial intersection against remaining districts without neighborhood polygons
        if self._non_nh_district_tree is not None:
            for idx in self._non_nh_district_tree.query(iso_poly, predicate="intersects"):
                d_info = self._non_nh_districts_list[int(idx)]
                poly = d_info.get("polygon")
                if poly is None:
                    continue
                inter = iso_poly.intersection(poly)
                if not inter.is_empty:
                    ratio = min(1.0, float(inter.area) / d_info["poly_area"])
                    total_pop += d_info["population"] * ratio
        elif self.districts and not self._nh_tree:
            covered_nh_districts = {nh["district_slug"] for nh in self.neighborhoods}
            for slug, d_info in self.districts.items():
                if slug in covered_nh_districts:
                    continue
                poly = d_info.get("polygon")
                if poly is None or not iso_poly.intersects(poly):
                    continue
                inter = iso_poly.intersection(poly)
                if not inter.is_empty:
                    ratio = min(1.0, float(inter.area) / d_info["poly_area"])
                    total_pop += d_info["population"] * ratio

        if total_pop < 500.0:
            # Safety floor if clicked near coastline edge
            dist_factor = max(0.4, min(1.0, radius_km / 4.0))
            total_pop = max(total_pop, 4200.0 * dist_factor)

        return int(round(total_pop))

    def compute_isochrone(
        self,
        lng: float,
        lat: float,
        origin_name: str | None = None,
        district_slug: str | None = None,
        facility_states: dict[str, dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """Compute traffic-aware 5/10/15-min ambulance isochrone GeoJSON & top-6 nearest hospitals."""
        o_lng = round(_finite_float(lng, 28.9784), 6)
        o_lat = round(_finite_float(lat, 41.0082), 6)

        resolved_district, auto_name = self._resolve_location_context(o_lng, o_lat, district_slug)
        resolved_name = (origin_name or "").strip() or auto_name
        origin_side = _infer_side(o_lng, o_lat, resolved_district)

        # Read live traffic for this city's pilot district (or citywide)
        traffic_key = resolved_district if resolved_district in self.valid_districts else "all"
        traffic_factor, congestion_idx, _, _ = _get_live_traffic_context(traffic_key, self.city_slug)
        amb_speed = _ambulance_speed_kmh(traffic_factor)

        # If hospital ER states weren't passed in, compute them so nearest_hospitals has live occupancy/status
        if facility_states is None:
            facility_states, _ = self._compute_er_and_diversions(traffic_factor, amb_speed)

        # Rank all emergency-capable hospitals (excluding small ASM clinics unless needed)
        hospital_candidates: list[dict[str, Any]] = []
        fallback_candidates: list[dict[str, Any]] = []
        for fid, fac in self.facilities.items():
            f_state = facility_states[fid]
            road_km, eta_min = _estimate_ambulance_trip(
                o_lng,
                o_lat,
                origin_side,
                fac["lng"],
                fac["lat"],
                fac["side"],
                amb_speed,
                traffic_factor,
            )
            entry = {
                "hospital_id": fid,
                "name": fac["name"],
                "short_name": fac["short_name"],
                "facility_type": fac["facility_type"],
                "district_slug": fac["district_slug"],
                "neighborhood": fac["neighborhood"],
                "trauma_level": fac["trauma_level"],
                "eta_min": eta_min,
                "distance_km": road_km,
                "er_free_beds": f_state["er_free_beds"],
                "er_beds": f_state["er_beds"],
                "er_occupancy_pct": f_state["er_occupancy_pct"],
                "status": f_state["status"],
                "lng": fac["lng"],
                "lat": fac["lat"],
            }
            if fac["facility_type"] != "asm":
                hospital_candidates.append(entry)
            else:
                fallback_candidates.append(entry)

        ranked_pool = hospital_candidates if len(hospital_candidates) >= 6 else (hospital_candidates + fallback_candidates)
        ranked_pool.sort(key=lambda h: (h["eta_min"], h["distance_km"], h["trauma_level"]))

        nearest_hospitals: list[dict[str, Any]] = []
        for rank, h in enumerate(ranked_pool[:6], start=1):
            nearest_hospitals.append({**h, "priority_rank": rank})

        # Build 24-vertex anisotropic polygons ordered [15 min, 10 min, 5 min]
        km_per_lat = 111.32
        km_per_lng = 111.32 * math.cos(math.radians(o_lat))

        features: list[dict[str, Any]] = []
        bands_summary: list[dict[str, Any]] = []

        for mins in ISOCHRONE_BANDS_MIN:
            drive_mins = max(1.0, float(mins) - AMBULANCE_TURNOUT_MIN)
            base_radius_km = (amb_speed * (drive_mins / 60.0)) / ROAD_DETOUR_FACTOR
            ring: list[list[float]] = []
            for i in range(ISOCHRONE_VERTICES):
                theta = (2.0 * math.pi * i) / ISOCHRONE_VERTICES
                shape_mult = self._directional_anisotropy(o_lng, o_lat, origin_side, theta, mins)
                r_km = max(0.35, base_radius_km * shape_mult)
                v_lng = round(o_lng + (r_km * math.cos(theta)) / km_per_lng, 6)
                v_lat = round(o_lat + (r_km * math.sin(theta)) / km_per_lat, 6)
                ring.append([v_lng, v_lat])
            ring.append(list(ring[0]))

            iso_poly = Polygon(ring)
            area_km2 = round(_polygon_area_km2(ring, o_lat), 2)
            covered_pop = self._estimate_covered_population(iso_poly, o_lng, o_lat, base_radius_km)

            reachable_count = sum(
                1
                for h in hospital_candidates
                if h["eta_min"] <= float(mins) or iso_poly.covers(Point(h["lng"], h["lat"]))
            )

            style = ISOCHRONE_STYLE[mins]
            features.append(
                {
                    "type": "Feature",
                    "properties": {
                        "minutes": mins,
                        "label": f"{mins} dk",
                        "band": f"{mins}min",
                        "color": style["color"],
                        "fill_opacity": style["fill_opacity"],
                        "stroke_opacity": style["stroke_opacity"],
                        "radius_km": round(base_radius_km, 2),
                        "area_km2": area_km2,
                        "covered_population": covered_pop,
                        "reachable_hospitals": reachable_count,
                        "ambulance_speed_kmh": amb_speed,
                    },
                    "geometry": {
                        "type": "Polygon",
                        "coordinates": [ring],
                    },
                }
            )
            bands_summary.append(
                {
                    "minutes": mins,
                    "label": f"{mins} dk",
                    "radius_km": round(base_radius_km, 2),
                    "area_km2": area_km2,
                    "covered_population": covered_pop,
                    "reachable_hospitals": reachable_count,
                    "reachable_hospitals_count": reachable_count,
                }
            )

        bands_summary.sort(key=lambda b: b["minutes"])

        return {
            "origin": {
                "lng": o_lng,
                "lat": o_lat,
                "origin_name": resolved_name,
                "district_slug": resolved_district,
                "side": origin_side,
            },
            "lng": o_lng,
            "lat": o_lat,
            "origin_name": resolved_name,
            "district_slug": resolved_district,
            "traffic_congestion_pct": congestion_idx,
            "ambulance_speed_kmh": amb_speed,
            "traffic_speed_factor": traffic_factor,
            "congestion_index": congestion_idx,
            "geojson": {
                "type": "FeatureCollection",
                "features": features,  # Ordered [15 min, 10 min, 5 min]
            },
            "bands": bands_summary,
            "nearest_hospitals": nearest_hospitals,
        }

    def _compute_er_and_diversions(
        self,
        traffic_speed_factor: float,
        ambulance_speed_kmh: float,
    ) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]]]:
        """Compute ER occupancy, surge overflow, and automatic diversion arcs across all facilities."""
        # Pass 1: initial ER demand & overflow detection
        working: dict[str, dict[str, Any]] = {}
        overflowing_ids: list[tuple[int, str]] = []

        for fid, fac in self.facilities.items():
            er_beds = max(1, int(fac["er_beds"]))
            base_occupied = int(round(er_beds * fac["base_er_occupancy_pct"] / 100.0))
            surge = max(0, int(self.surge_patients.get(fid, 0)))
            total_demand = base_occupied + surge

            overflow_threshold = int(round(er_beds * OVERFLOW_TRIGGER_RATIO))
            target_after_divert = int(round(er_beds * OVERFLOW_TARGET_RATIO))

            if total_demand > overflow_threshold:
                is_diverting = True
                overflow = max(1, total_demand - target_after_divert)
                # Internal ER occupancy clamped at 98-100% while diverting overflow
                divert_pct = round(
                    min(100.0, 98.0 + min(2.0, (overflow / max(er_beds * 0.4, 1.0)) * 2.0)),
                    1,
                )
                internal_occ = min(er_beds, max(int(round(er_beds * 0.98)), er_beds - 1))
                if divert_pct >= 99.6:
                    internal_occ = er_beds
                overflowing_ids.append((overflow, fid))
            else:
                is_diverting = False
                overflow = 0
                internal_occ = min(er_beds, total_demand)
                divert_pct = round(min(100.0, (internal_occ / er_beds) * 100.0), 1)

            working[fid] = {
                "er_beds": er_beds,
                "base_occupied": base_occupied,
                "surge_patients": surge,
                "total_demand": total_demand,
                "current_occupied": internal_occ,
                "is_diverting": is_diverting,
                "overflow": overflow,
                "er_occupancy_pct": divert_pct,
                "diverted_out": 0,
                "diverted_in": 0,
            }

        # Pass 2: distribute overflow patients to nearest healthy hospitals (<92% ER occupancy, <=15 km)
        overflowing_ids.sort(key=lambda item: (-item[0], item[1]))
        diversion_arcs: list[dict[str, Any]] = []

        for overflow, src_id in overflowing_ids:
            src_fac = self.facilities[src_id]
            remaining = overflow

            candidates: list[tuple[int, int, float, str]] = []
            for cand_id, cand_fac in self.facilities.items():
                if cand_id == src_id:
                    continue
                if cand_fac["facility_type"] == "asm":
                    continue
                cand_w = working[cand_id]
                if cand_w["is_diverting"]:
                    continue

                dist_km = _haversine_km(
                    (src_fac["lng"], src_fac["lat"]),
                    (cand_fac["lng"], cand_fac["lat"]),
                )
                if dist_km > MAX_DIVERSION_DISTANCE_KM:
                    continue

                cand_occ_pct = (cand_w["current_occupied"] / cand_w["er_beds"]) * 100.0
                if cand_occ_pct >= RECEIVER_MAX_OCCUPANCY_RATIO * 100.0:
                    continue

                same_side_rank = 0 if cand_fac["side"] == src_fac["side"] else 1
                trauma_rank = 0 if cand_fac["trauma_level"] in (1, 2) else 1
                candidates.append((same_side_rank, trauma_rank, dist_km, cand_id))

            candidates.sort(key=lambda item: (item[0], item[1], item[2]))

            for _, _, _, cand_id in candidates:
                if remaining <= 0:
                    break
                cand_fac = self.facilities[cand_id]
                cand_w = working[cand_id]
                max_safe_occ = int(math.floor(cand_w["er_beds"] * RECEIVER_MAX_OCCUPANCY_RATIO - 1e-6))
                headroom = max(0, max_safe_occ - cand_w["current_occupied"])
                if headroom <= 0:
                    continue

                diverted_n = min(remaining, headroom)
                cand_w["current_occupied"] += diverted_n
                cand_w["diverted_in"] += diverted_n
                working[src_id]["diverted_out"] += diverted_n
                remaining -= diverted_n

                road_km, eta_min = _estimate_ambulance_trip(
                    src_fac["lng"],
                    src_fac["lat"],
                    src_fac["side"],
                    cand_fac["lng"],
                    cand_fac["lat"],
                    cand_fac["side"],
                    ambulance_speed_kmh,
                    traffic_speed_factor,
                    turnout_min=1.0,
                )

                diversion_arcs.append(
                    {
                        "id": f"div_{src_id[:8]}_{cand_id[:8]}",
                        "from_hospital_id": src_id,
                        "from_name": src_fac["name"],
                        "from_district_slug": src_fac["district_slug"],
                        "to_hospital_id": cand_id,
                        "to_name": cand_fac["name"],
                        "to_district_slug": cand_fac["district_slug"],
                        "diverted_patients": int(diverted_n),
                        "distance_km": road_km,
                        "eta_min": eta_min,
                        "from_lng": round(_finite_float(src_fac["lng"], 28.9784), 6),
                        "from_lat": round(_finite_float(src_fac["lat"], 41.0082), 6),
                        "to_lng": round(_finite_float(cand_fac["lng"], 28.9784), 6),
                        "to_lat": round(_finite_float(cand_fac["lat"], 41.0082), 6),
                    }
                )

        # Pass 3: finalize statuses, free beds, ICU occupancy, and wait time
        facility_states: dict[str, dict[str, Any]] = {}
        for fid, fac in self.facilities.items():
            w = working[fid]
            er_beds = w["er_beds"]
            if w["is_diverting"]:
                er_occ_pct = w["er_occupancy_pct"]
                er_free_beds = max(0, er_beds - w["current_occupied"])
            else:
                er_occ_pct = round(min(100.0, (w["current_occupied"] / er_beds) * 100.0), 1)
                er_free_beds = max(0, er_beds - w["current_occupied"])

            status = _classify_er_status(er_occ_pct, w["is_diverting"])

            # ICU load rises modestly with local ER surge + incoming diversions
            icu_beds = int(fac["icu_beds"])
            extra_icu_pressure = (w["surge_patients"] + w["diverted_in"]) * 0.16
            if icu_beds > 0:
                icu_occ_pct = round(
                    min(100.0, fac["base_icu_occupancy_pct"] + (extra_icu_pressure / icu_beds) * 100.0),
                    1,
                )
            else:
                icu_occ_pct = fac["base_icu_occupancy_pct"]

            # Estimated ER wait time scales nonlinearly with occupancy
            if status == "diverting":
                er_wait_min = 42
            elif er_occ_pct >= 90.0:
                er_wait_min = int(round(26 + (er_occ_pct - 90.0) * 1.4))
            elif er_occ_pct >= 78.0:
                er_wait_min = int(round(15 + (er_occ_pct - 78.0) * 0.9))
            else:
                er_wait_min = int(round(6 + max(0.0, er_occ_pct - 55.0) * 0.35))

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
                "bed_capacity": fac["bed_capacity"],
                "er_beds": er_beds,
                "er_occupied_beds": w["current_occupied"],
                "er_free_beds": er_free_beds,
                "er_occupancy_pct": er_occ_pct,
                "base_er_occupancy_pct": fac["base_er_occupancy_pct"],
                "icu_beds": icu_beds,
                "icu_occupancy_pct": icu_occ_pct,
                "ambulances_available": fac["ambulances_available"],
                "trauma_level": fac["trauma_level"],
                "surge_patients": w["surge_patients"],
                "surge_added_patients": w["surge_patients"],
                "diverted_out": w["diverted_out"],
                "diverted_in": w["diverted_in"],
                "overflow_patients": w["overflow"],
                "er_wait_min": er_wait_min,
                "status": status,
                "water_node_id": fac["water_node_id"],
                "energy_node_id": fac["energy_node_id"],
            }

        return facility_states, diversion_arcs

    def _traffic_dep_versions(self) -> tuple[int, int]:
        t_ver = 0
        ed_ver = 0
        try:
            from app.modules.traffic.engine import traffic_engines

            t_eng = traffic_engines.get(self.city_slug)
            if t_eng.is_initialized:
                t_ver = int(getattr(t_eng, "state_version", 0))
        except Exception:
            pass
        try:
            from app.modules.education.engine import education_engines

            ed_eng = education_engines.get(self.city_slug)
            if ed_eng.is_initialized:
                ed_ver = int(getattr(ed_eng, "state_version", 0))
        except Exception:
            pass
        return (t_ver, ed_ver)

    def _compute_state_uncached(self, d_filter: str) -> dict[str, Any]:
        """Compute full Health Digital Twin state, ER diversions, active isochrone, and KPIs."""
        traffic_factor, congestion_idx, avg_traffic_speed, baseline_traffic_speed = _get_live_traffic_context(
            d_filter, self.city_slug
        )
        amb_speed = _ambulance_speed_kmh(traffic_factor)

        # Always compute ER overflow & diversions citywide so cross-district diversion works accurately
        all_facility_states, all_diversion_arcs = self._compute_er_and_diversions(
            traffic_factor, amb_speed
        )

        # Recompute active isochrone against live hospital states & live traffic
        active_isochrone: dict[str, Any] | None = None
        if self.active_isochrone_origin is not None:
            orig = self.active_isochrone_origin
            active_isochrone = self.compute_isochrone(
                lng=orig["lng"],
                lat=orig["lat"],
                origin_name=orig.get("origin_name"),
                district_slug=orig.get("district_slug"),
                facility_states=all_facility_states,
            )

        # Filter facilities & diversion arcs for the requested district view
        facilities_out = [
            f
            for f in all_facility_states.values()
            if d_filter == "all" or f["district_slug"] == d_filter
        ]
        status_order = {"diverting": 0, "critical": 1, "busy": 2, "normal": 3}
        facilities_out.sort(
            key=lambda f: (
                status_order.get(f["status"], 4),
                -f["er_occupancy_pct"],
                -f["er_beds"],
                f["name"],
            )
        )

        if d_filter == "all":
            diversion_arcs_out = all_diversion_arcs
        else:
            diversion_arcs_out = [
                arc
                for arc in all_diversion_arcs
                if arc["from_district_slug"] == d_filter or arc["to_district_slug"] == d_filter
            ]

        # Compute summary KPIs
        total_facilities = len(facilities_out)
        hospitals_only = [f for f in facilities_out if f["facility_type"] != "asm"]
        total_hospitals = len(hospitals_only)
        total_er_beds = sum(f["er_beds"] for f in facilities_out)
        free_er_beds = sum(f["er_free_beds"] for f in facilities_out)

        if total_er_beds > 0:
            weighted_er = sum(f["er_occupancy_pct"] * f["er_beds"] for f in facilities_out)
            avg_er_occ_pct = round(weighted_er / total_er_beds, 1)
        else:
            avg_er_occ_pct = 0.0

        icu_hospitals = [f for f in facilities_out if f["icu_beds"] > 0]
        total_icu_beds = sum(f["icu_beds"] for f in icu_hospitals)
        if total_icu_beds > 0:
            weighted_icu = sum(f["icu_occupancy_pct"] * f["icu_beds"] for f in icu_hospitals)
            avg_icu_occ_pct = round(weighted_icu / total_icu_beds, 1)
        else:
            avg_icu_occ_pct = 0.0

        diverting_count = sum(1 for f in facilities_out if f["status"] == "diverting")
        critical_count = sum(1 for f in facilities_out if f["status"] == "critical")

        if active_isochrone and active_isochrone.get("nearest_hospitals"):
            top_nearest = active_isochrone["nearest_hospitals"][:3]
            avg_amb_eta = round(
                sum(h["eta_min"] for h in top_nearest) / len(top_nearest),
                1,
            )
        else:
            # Baseline ~6.8 min citywide, scaled inversely by live traffic_speed_factor
            avg_amb_eta = round(6.8 / max(0.45, traffic_factor), 1)

        total_diverted_patients = sum(a["diverted_patients"] for a in diversion_arcs_out)

        summary = {
            "total_facilities": total_facilities,
            "total_hospitals": total_hospitals,
            "total_er_beds": total_er_beds,
            "free_er_beds": free_er_beds,
            "avg_er_occupancy_pct": avg_er_occ_pct,
            "avg_icu_occupancy_pct": avg_icu_occ_pct,
            "diverting_hospitals_count": diverting_count,
            "critical_hospitals_count": critical_count,
            "avg_ambulance_eta_min": avg_amb_eta,
            "active_diversions_count": len(diversion_arcs_out),
            "total_diverted_patients": total_diverted_patients,
        }

        return {
            "city": self.city_slug,
            "district": d_filter,
            "traffic_speed_factor": traffic_factor,
            "ambulance_speed_kmh": amb_speed,
            "congestion_index": congestion_idx,
            "traffic_avg_speed_kmh": avg_traffic_speed,
            "traffic_baseline_speed_kmh": baseline_traffic_speed,
            "facilities": facilities_out,
            "active_isochrone": active_isochrone,
            "diversion_arcs": diversion_arcs_out,
            "summary": summary,
        }

    def compute_state(self, district_filter: str = "all") -> dict[str, Any]:
        """Return version-cached Health Digital Twin state (keyed on health + traffic versions)."""
        d_filter = (district_filter or "all").strip().lower()
        if d_filter not in self.valid_districts:
            d_filter = "all"

        dep_versions = self._traffic_dep_versions()
        if d_filter == "all":
            return self.get_or_compute_full_state(
                dep_versions, lambda: self._compute_state_uncached("all")
            )

        dep_key = (int(self._state_version), *dep_versions)
        if self._cached_district_dep_key != dep_key:
            self._cached_district_views.clear()
            self._cached_district_dep_key = dep_key

        cached = self._cached_district_views.get(d_filter)
        if cached is not None:
            return cached

        computed = self._compute_state_uncached(d_filter)
        self._cached_district_views[d_filter] = computed
        return computed


health_engines = CityEnginePool(HealthSimulationEngine)
health_engine = health_engines.get(DEFAULT_CITY_SLUG)

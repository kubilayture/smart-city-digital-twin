"""PostGIS topology loader, Redis state codec, and live traffic fallback adapter."""

from __future__ import annotations

import json
import logging
import math
from collections.abc import Container
from typing import Any

from shapely.geometry import shape
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.cities.registry import city_registry
from app.core.models import District, Facility, Neighborhood
from app.core.redis_ws import get_redis
from app.core.simulation.protocols import TrafficSpeedContext, TrafficSpeedPort
from app.core.text import finite_float
from app.modules.health.schemas import (
    DEFAULT_TRAFFIC_CONTEXT,
    DISTRICT_DISPLAY_NAMES,
    MAX_SURGE_PATIENTS,
    HealthTopology,
)

logger = logging.getLogger(__name__)


def _parse_valid_polygon(geojson_str: str) -> Any:
    poly = shape(json.loads(geojson_str))
    return poly if poly.is_valid else poly.buffer(0)


async def load_health_topology(session: AsyncSession, city_slug: str) -> HealthTopology:
    """Load districts, neighborhoods, and health facilities for one city from PostGIS."""
    pack = city_registry.get(city_slug)
    geo_policy = pack.geography_policy
    fallback_lng, fallback_lat = pack.camera.lng, pack.camera.lat
    pilot_slugs = {p.slug for p in pack.pilots}

    d_stmt = select(
        District.id, District.slug, District.name, District.side,
        District.population, District.is_pilot, District.center_lng, District.center_lat,
        func.ST_AsGeoJSON(func.coalesce(District.geom_lod1, District.geom)).label("geojson"),
    ).where(District.city_slug == city_slug)
    districts_by_id: dict[int, dict[str, Any]] = {}
    districts_by_slug: dict[str, dict[str, Any]] = {}
    for row in (await session.execute(d_stmt)).all():
        poly = _parse_valid_polygon(row.geojson)
        entry = {
            "id": int(row.id), "slug": str(row.slug), "name": str(row.name),
            "side": str(row.side), "population": int(row.population or 0),
            "is_pilot": bool(row.is_pilot),
            "center_lng": finite_float(row.center_lng, fallback_lng),
            "center_lat": finite_float(row.center_lat, fallback_lat),
            "polygon": poly, "poly_area": max(1e-12, float(poly.area)),
        }
        districts_by_id[entry["id"]] = entry
        districts_by_slug[entry["slug"]] = entry

    n_stmt = select(
        Neighborhood.id, Neighborhood.district_id, Neighborhood.name,
        Neighborhood.population, Neighborhood.center_lng, Neighborhood.center_lat,
        func.ST_AsGeoJSON(func.coalesce(Neighborhood.geom_lod1, Neighborhood.geom)).label("geojson"),
    ).where(Neighborhood.city_slug == city_slug)
    neighborhoods_list: list[dict[str, Any]] = []
    for row in (await session.execute(n_stmt)).all():
        d_info = districts_by_id.get(int(row.district_id))
        poly = _parse_valid_polygon(row.geojson)
        neighborhoods_list.append({
            "id": int(row.id),
            "district_slug": d_info["slug"] if d_info else "unknown",
            "district_name": d_info["name"] if d_info else "",
            "name": str(row.name),
            "population": int(row.population or 0),
            "center_lng": finite_float(row.center_lng, fallback_lng),
            "center_lat": finite_float(row.center_lat, fallback_lat),
            "polygon": poly, "poly_area": max(1e-12, float(poly.area)),
        })

    f_stmt = select(
        Facility.id, Facility.facility_type, Facility.name, Facility.district_id,
        Facility.capacity, Facility.current_occupancy,
        Facility.water_node_id, Facility.energy_node_id, Facility.properties,
        func.ST_X(Facility.geom).label("lng"), func.ST_Y(Facility.geom).label("lat"),
    ).where(Facility.city_slug == city_slug, Facility.domain == "health")

    facilities_map: dict[str, dict[str, Any]] = {}
    for row in (await session.execute(f_stmt)).all():
        fid = str(row.id)
        props = dict(row.properties or {})
        d_info = districts_by_id.get(int(row.district_id)) if row.district_id else None
        d_slug = str(props.get("district_slug") or (d_info["slug"] if d_info else "unknown"))
        lng = round(finite_float(row.lng, fallback_lng), 6)
        lat = round(finite_float(row.lat, fallback_lat), 6)
        side = str(props.get("side") or (d_info["side"] if d_info else geo_policy.classify_side(lng, lat, d_slug)))

        bed_capacity = int(props.get("bed_capacity") or row.capacity or 120)
        er_beds = max(4, int(props.get("er_beds") or max(12, round(bed_capacity * 0.11))))
        icu_raw = props.get("icu_beds")
        icu_beds = max(0, int(icu_raw if icu_raw is not None else round(bed_capacity * 0.1)))
        base_er_occ = finite_float(props.get("base_er_occupancy_pct"), 72.0)
        base_icu_occ = finite_float(props.get("base_icu_occupancy_pct"), 74.0)
        default_pilot = d_info["is_pilot"] if d_info else (d_slug in pilot_slugs)

        facilities_map[fid] = {
            "id": fid,
            "name": str(row.name),
            "short_name": str(props.get("short_name") or row.name),
            "facility_type": str(row.facility_type),
            "district_slug": d_slug,
            "district_name": d_info["name"] if d_info else DISTRICT_DISPLAY_NAMES.get(d_slug, d_slug.title()),
            "neighborhood": str(props.get("neighborhood") or ""),
            "side": side,
            "is_pilot_district": bool(props.get("is_pilot_district", default_pilot)),
            "lng": lng,
            "lat": lat,
            "bed_capacity": bed_capacity,
            "er_beds": er_beds,
            "icu_beds": icu_beds,
            "base_er_occupancy_pct": round(max(20.0, min(95.0, base_er_occ)), 1),
            "base_icu_occupancy_pct": round(max(20.0, min(95.0, base_icu_occ)), 1),
            "ambulances_available": max(1, int(props.get("ambulances_available") or 3)),
            "trauma_level": int(props.get("trauma_level") or (3 if row.facility_type == "asm" else 2)),
            "water_node_id": str(row.water_node_id) if row.water_node_id else None,
            "energy_node_id": str(row.energy_node_id) if row.energy_node_id else None,
        }

    return HealthTopology(
        city_slug=city_slug, districts=districts_by_slug,
        neighborhoods=neighborhoods_list, facilities=facilities_map,
    )


def parse_health_mutable_state(
    raw_state: dict[str, Any],
    valid_facility_ids: Container[str],
) -> tuple[dict[str, int], dict[str, Any] | None]:
    """Validate and sanitize persisted mutable health state (`surge_patients` & isochrone)."""
    restored_surge: dict[str, int] = {}
    saved_surge = raw_state.get("surge_patients")
    if isinstance(saved_surge, dict):
        for fid, count in saved_surge.items():
            fid_s = str(fid)
            if fid_s not in valid_facility_ids:
                continue
            try:
                val = max(0, min(MAX_SURGE_PATIENTS, int(count)))
            except (TypeError, ValueError):
                continue
            if val > 0:
                restored_surge[fid_s] = val

    restored_iso: dict[str, Any] | None = None
    saved_iso = raw_state.get("active_isochrone_origin")
    if isinstance(saved_iso, dict) and "lng" in saved_iso and "lat" in saved_iso:
        lng = finite_float(saved_iso.get("lng"), float("nan"))
        lat = finite_float(saved_iso.get("lat"), float("nan"))
        if math.isfinite(lng) and math.isfinite(lat):
            restored_iso = {
                "lng": round(lng, 6), "lat": round(lat, 6),
                "origin_name": str(saved_iso.get("origin_name") or "112 Olay Noktası"),
                "district_slug": str(saved_iso.get("district_slug") or "all"),
            }
    return restored_surge, restored_iso


def serialize_health_mutable_state(
    surge_patients: dict[str, int],
    active_isochrone_origin: dict[str, Any] | None,
) -> dict[str, Any]:
    """Serialize mutable health state into a Redis/snapshot-safe dictionary."""
    return {
        "surge_patients": dict(surge_patients),
        "active_isochrone_origin": (
            dict(active_isochrone_origin) if active_isochrone_origin is not None else None
        ),
    }


async def load_health_redis_state(
    redis_key: str,
    valid_facility_ids: Container[str],
) -> tuple[dict[str, int], dict[str, Any] | None] | None:
    """Read and parse health simulation state from Redis, returning `None` if absent/unavailable."""
    try:
        raw = await get_redis().get(redis_key)
        if not raw:
            return None
        saved = json.loads(raw)
        return parse_health_mutable_state(saved, valid_facility_ids) if isinstance(saved, dict) else None
    except Exception as exc:
        logger.debug("Could not read health sim state from Redis (%s): %s", redis_key, exc)
        return None


async def save_health_redis_state(
    redis_key: str,
    surge_patients: dict[str, int],
    active_isochrone_origin: dict[str, Any] | None,
) -> None:
    """Persist mutable health simulation state to Redis."""
    payload = serialize_health_mutable_state(surge_patients, active_isochrone_origin)
    try:
        await get_redis().set(redis_key, json.dumps(payload))
    except Exception as exc:
        logger.warning("Failed to sync health simulation state to Redis (%s): %s", redis_key, exc)


class LiveTrafficSpeedAdapter:
    """Fallback `TrafficSpeedPort` reading live traffic engine until `CityRuntime` wires DI."""

    def __init__(self, city_slug: str) -> None:
        self._city_slug = city_slug

    def get_speed_context(self, district: str = "all") -> TrafficSpeedContext:
        try:
            from app.modules.traffic.engine import traffic_engines

            t_eng = traffic_engines.get(self._city_slug)
            if t_eng is not None and t_eng.is_initialized:
                d_key = district if district in t_eng.valid_districts else "all"
                if isinstance(t_eng, TrafficSpeedPort):
                    return t_eng.get_speed_context(d_key)
                summary = (t_eng.compute_state(district=d_key) or {}).get("summary") or {}
                avg_spd = finite_float(summary.get("avg_speed_kmh"), 0.0)
                base_spd = finite_float(summary.get("baseline_avg_speed_kmh"), 0.0)
                if avg_spd > 0.0 and base_spd > 0.0:
                    factor = max(0.45, min(1.15, avg_spd / base_spd))
                    cong = finite_float(summary.get("congestion_index"), 45.0)
                    return TrafficSpeedContext(
                        round(factor, 3), round(cong, 1), round(avg_spd, 1), round(base_spd, 1)
                    )
        except Exception as exc:
            logger.debug("Traffic engine lookup unavailable, using baseline fallback: %s", exc)
        return DEFAULT_TRAFFIC_CONTEXT

    def get_state_version(self) -> int:
        t_ver = ed_ver = 0
        try:
            from app.modules.traffic.engine import traffic_engines

            t_eng = traffic_engines.get(self._city_slug)
            if t_eng.is_initialized:
                t_ver = (
                    int(t_eng.get_state_version())
                    if isinstance(t_eng, TrafficSpeedPort)
                    else int(getattr(t_eng, "state_version", 0))
                )
        except Exception:
            pass
        try:
            from app.modules.education.engine import education_engines

            ed_eng = education_engines.get(self._city_slug)
            if ed_eng.is_initialized:
                ed_ver = int(getattr(ed_eng, "state_version", 0))
        except Exception:
            pass
        return t_ver * 1_000_000 + ed_ver

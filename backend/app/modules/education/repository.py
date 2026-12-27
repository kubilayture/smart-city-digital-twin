"""PostGIS topology loader and Redis state codec for the Education domain."""

from __future__ import annotations

import json
import logging
import math
import uuid
from typing import Any

from shapely.geometry import shape
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.cities.registry import city_registry
from app.core.models import District, Facility, Neighborhood
from app.core.redis_ws import get_redis
from app.core.spatial.index import CitySpatialIndex
from app.core.text import finite_float
from app.modules.education.schemas import (
    CATCHMENT_MULTIPLIER,
    FACILITY_TYPE_DEFAULTS,
    MAX_PLACED_FACILITIES,
    SCHOOL_TYPES,
    VALID_PLACED_TYPES,
    VALID_RUSH_MODES,
    EducationTopology,
)

logger = logging.getLogger(__name__)


def education_redis_key(city_slug: str) -> str:
    """Return the city-scoped Redis key storing mutable education simulation state."""
    return f"twin:sim:{city_slug}:education:state"


async def load_education_topology(session: AsyncSession, city_slug: str) -> EducationTopology:
    """Load districts, neighborhoods, and education facilities for `city_slug` from PostGIS."""
    pack = city_registry.get(city_slug)
    pilot_slugs = tuple(p.slug for p in pack.pilots)
    default_lng = float(pack.camera.lng)
    default_lat = float(pack.camera.lat)
    default_side = pack.geography_policy.classify_side(default_lng, default_lat)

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
    ).where(District.city_slug == city_slug)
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
            "center_lng": finite_float(row.center_lng, default_lng),
            "center_lat": finite_float(row.center_lat, default_lat),
            "polygon": poly,
            "poly_area": max(1e-12, float(poly.area)),
        }
        districts_by_id[entry["id"]] = entry
        districts_by_slug[entry["slug"]] = entry

    n_stmt = select(
        Neighborhood.id,
        Neighborhood.district_id,
        Neighborhood.name,
        Neighborhood.population,
        Neighborhood.center_lng,
        Neighborhood.center_lat,
        func.ST_AsGeoJSON(func.coalesce(Neighborhood.geom_lod1, Neighborhood.geom)).label("geojson"),
    ).where(Neighborhood.city_slug == city_slug)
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
                "center_lng": finite_float(row.center_lng, default_lng),
                "center_lat": finite_float(row.center_lat, default_lat),
                "polygon": poly,
                "poly_area": max(1e-12, float(poly.area)),
            }
        )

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
    ).where(Facility.city_slug == city_slug, Facility.domain == "education")
    f_rows = (await session.execute(f_stmt)).all()

    facilities_map: dict[str, dict[str, Any]] = {}
    for row in f_rows:
        fid = str(row.id)
        props = dict(row.properties or {})
        d_info = districts_by_id.get(int(row.district_id)) if row.district_id else None
        d_slug = str(props.get("district_slug") or (d_info["slug"] if d_info else "unknown"))
        f_type = str(props.get("facility_type") or row.facility_type or "high_school")
        lng = round(finite_float(row.lng, default_lng), 6)
        lat = round(finite_float(row.lat, default_lat), 6)

        student_capacity = max(50, int(props.get("student_capacity") or row.capacity or 800))
        enrolled_students = max(
            0,
            int(
                props["enrolled_students"]
                if props.get("enrolled_students") is not None
                else (row.current_occupancy or int(student_capacity * 0.92))
            ),
        )
        default_classrooms = 0 if f_type == "library" else max(12, int(round(student_capacity / 32.0)))
        classrooms = max(
            0,
            int(props["classrooms"] if props.get("classrooms") is not None else default_classrooms),
        )
        default_shuttles = 0 if f_type == "library" else (16 if f_type in SCHOOL_TYPES else 12)
        shuttle_buses = max(
            0,
            int(props["shuttle_buses"] if props.get("shuttle_buses") is not None else default_shuttles),
        )

        facilities_map[fid] = {
            "id": fid,
            "name": str(row.name),
            "short_name": str(props.get("short_name") or row.name),
            "facility_type": f_type,
            "district_slug": d_slug,
            "district_name": d_info["name"] if d_info else d_slug.title(),
            "neighborhood": str(props.get("neighborhood") or ""),
            "side": str(props.get("side") or (d_info["side"] if d_info else default_side)),
            "is_pilot_district": bool(props.get("is_pilot_district", d_slug in pilot_slugs)),
            "lng": lng,
            "lat": lat,
            "student_capacity": student_capacity,
            "base_enrolled_students": enrolled_students,
            "classrooms": classrooms,
            "shuttle_buses": shuttle_buses,
            "water_node_id": str(row.water_node_id) if row.water_node_id else None,
            "energy_node_id": str(row.energy_node_id) if row.energy_node_id else None,
        }

    return EducationTopology(
        city_slug=city_slug,
        districts=districts_by_slug,
        neighborhoods=neighborhoods_list,
        facilities=facilities_map,
        pilot_slugs=pilot_slugs,
        default_center=(default_lng, default_lat),
    )


def encode_education_state(
    placed_facilities: list[dict[str, Any]],
    rush_hour_mode: str,
) -> str:
    """Serialize mutable education simulation state to JSON."""
    return json.dumps({"placed_facilities": placed_facilities, "rush_hour_mode": rush_hour_mode})


def decode_education_state(
    payload: dict[str, Any],
    *,
    districts: dict[str, dict[str, Any]],
    pilot_slugs: tuple[str, ...],
    spatial_index: CitySpatialIndex,
    facilities: dict[str, dict[str, Any]],
) -> tuple[list[dict[str, Any]], str]:
    """Sanitize a deserialized education state dict into `(placed_facilities, rush_hour_mode)`."""
    raw_mode = str(payload.get("rush_hour_mode") or "normal").strip().lower()
    rush_mode = raw_mode if raw_mode in VALID_RUSH_MODES else "normal"

    restored: list[dict[str, Any]] = []
    saved_placed = payload.get("placed_facilities")
    if isinstance(saved_placed, list):
        for item in saved_placed[:MAX_PLACED_FACILITIES]:
            if not isinstance(item, dict):
                continue
            lng = finite_float(item.get("lng"), float("nan"))
            lat = finite_float(item.get("lat"), float("nan"))
            f_type = str(item.get("facility_type") or "primary_school").strip().lower()
            if not (math.isfinite(lng) and math.isfinite(lat)) or f_type not in VALID_PLACED_TYPES:
                continue

            defaults = FACILITY_TYPE_DEFAULTS[f_type]
            cap = max(120, min(3000, int(item.get("student_capacity") or defaults["capacity"])))
            cls_count = 0 if f_type == "library" else max(6, int(item.get("classrooms") or round(cap / 30.0)))
            walk_r = int(item.get("walk_radius_m") or defaults["walk_radius_m"])
            shuttles = 0 if f_type == "library" else max(4, int(item.get("shuttle_buses") or defaults["shuttle_buses"]))

            d_slug = str(item.get("district_slug") or "")
            nh_name = str(item.get("neighborhood") or "")
            if not d_slug or not nh_name:
                res_d, res_nh = spatial_index.resolve_location_context(
                    lng, lat, label_mode="neighborhood", fallback_facilities=facilities.values()
                )
                d_slug = d_slug or res_d
                nh_name = nh_name or res_nh

            d_name = str(districts.get(d_slug, {}).get("name") or (d_slug.title() if d_slug != "all" else "Şehir Geneli"))
            restored.append(
                {
                    "id": str(item.get("id") or f"placed_{uuid.uuid4().hex[:8]}"),
                    "name": str(item.get("name") or f"Yeni {nh_name} {defaults['label_tr']}"),
                    "facility_type": f_type,
                    "district_slug": d_slug,
                    "district_name": d_name,
                    "neighborhood": nh_name,
                    "is_pilot_district": d_slug in pilot_slugs,
                    "lng": round(lng, 6),
                    "lat": round(lat, 6),
                    "student_capacity": cap,
                    "classrooms": cls_count,
                    "walk_radius_m": walk_r,
                    "catchment_radius_m": int(round(walk_r * CATCHMENT_MULTIPLIER)),
                    "shuttle_buses": shuttles,
                }
            )
    return restored, rush_mode


async def load_education_redis_state(
    city_slug: str,
    *,
    districts: dict[str, dict[str, Any]],
    pilot_slugs: tuple[str, ...],
    spatial_index: CitySpatialIndex,
    facilities: dict[str, dict[str, Any]],
) -> tuple[list[dict[str, Any]], str] | None:
    """Fetch and decode persisted education simulation state from Redis if present."""
    try:
        raw = await get_redis().get(education_redis_key(city_slug))
        if not raw:
            return None
        saved = json.loads(raw)
        if not isinstance(saved, dict):
            return None
        return decode_education_state(
            saved,
            districts=districts,
            pilot_slugs=pilot_slugs,
            spatial_index=spatial_index,
            facilities=facilities,
        )
    except Exception as exc:
        logger.debug("Could not read education sim state from Redis: %s", exc)
        return None


async def save_education_redis_state(
    city_slug: str,
    placed_facilities: list[dict[str, Any]],
    rush_hour_mode: str,
) -> None:
    """Persist mutable education simulation state to Redis."""
    try:
        await get_redis().set(
            education_redis_key(city_slug),
            encode_education_state(placed_facilities, rush_hour_mode),
        )
    except Exception as exc:
        logger.warning("Failed to sync education simulation state to Redis: %s", exc)

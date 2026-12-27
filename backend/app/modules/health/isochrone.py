"""Pure, IO-free ambulance ETA estimator and 64-vertex anisotropic isochrone builder."""

from __future__ import annotations

import math
from typing import Any

from shapely.geometry import Point, Polygon

from app.cities.base import CityGeographyPolicy
from app.core.simulation.protocols import TrafficSpeedContext
from app.core.spatial.geo_math import KM_PER_LAT_DEG, haversine_km, polygon_area_km2
from app.core.spatial.index import CitySpatialIndex
from app.core.text import finite_float
from app.modules.health.schemas import (
    AMBULANCE_TURNOUT_MIN,
    BASE_AMBULANCE_SPEED_KMH,
    ISOCHRONE_BANDS_MIN,
    ISOCHRONE_STYLE,
    ISOCHRONE_VERTICES,
    ROAD_DETOUR_FACTOR,
    AmbulanceTrip,
)


def ambulance_speed_kmh(traffic_speed_factor: float) -> float:
    """Compute effective emergency ambulance speed from live traffic speed factor."""
    clamped = max(0.45, min(1.15, finite_float(traffic_speed_factor, 1.0)))
    return round(BASE_AMBULANCE_SPEED_KMH * clamped, 2)


def estimate_ambulance_trip(
    origin_lng: float,
    origin_lat: float,
    origin_side: str,
    dest_lng: float,
    dest_lat: float,
    dest_side: str,
    ambulance_speed_kmh_val: float,
    traffic_speed_factor: float,
    geography_policy: CityGeographyPolicy,
    *,
    turnout_min: float = AMBULANCE_TURNOUT_MIN,
) -> AmbulanceTrip:
    """Estimate `(road_distance_km, eta_min, crossed_strait)` using `CityGeographyPolicy`.

    Strait crossing detours and bridge overheads are applied ONLY when
    `geography_policy.crosses_strait(origin_side, dest_side)` is True, preventing
    Istanbul's Bosphorus crossing penalty from leaking into landlocked cities like Ankara.
    """
    straight_km = haversine_km((origin_lng, origin_lat), (dest_lng, dest_lat))
    crossed_strait = geography_policy.crosses_strait(origin_side, dest_side)
    clamped_factor = max(0.45, finite_float(traffic_speed_factor, 1.0))

    if crossed_strait:
        strait_detour = (
            geography_policy.strait_detour_factor
            if geography_policy.strait_detour_factor > 1.0
            else ROAD_DETOUR_FACTOR
        )
        road_km = max(1.2, straight_km * strait_detour + geography_policy.strait_extra_km)
        strait_delay = geography_policy.strait_overhead_min / clamped_factor
    else:
        road_km = max(0.3, straight_km * ROAD_DETOUR_FACTOR)
        strait_delay = 0.0

    eff_speed = max(10.0, finite_float(ambulance_speed_kmh_val, BASE_AMBULANCE_SPEED_KMH))
    drive_min = (road_km / eff_speed) * 60.0
    eta_min = turnout_min + drive_min + strait_delay
    return AmbulanceTrip(
        road_distance_km=round(road_km, 2),
        eta_min=round(eta_min, 1),
        crossed_strait=crossed_strait,
    )


def resolve_origin_side(
    lng: float,
    lat: float,
    district_slug: str,
    spatial_index: CitySpatialIndex,
    geography_policy: CityGeographyPolicy,
) -> str:
    """Resolve geographic side from loaded district metadata or `CityGeographyPolicy`."""
    d_info = spatial_index.districts.get(district_slug)
    if d_info and d_info.get("side"):
        return str(d_info["side"])
    return geography_policy.classify_side(lng, lat, district_slug)


def _rank_nearest_hospitals(
    o_lng: float,
    o_lat: float,
    origin_side: str,
    facilities: dict[str, dict[str, Any]],
    facility_states: dict[str, dict[str, Any]],
    amb_speed: float,
    traffic_factor: float,
    geography_policy: CityGeographyPolicy,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    hospital_candidates: list[dict[str, Any]] = []
    fallback_candidates: list[dict[str, Any]] = []

    for fid, fac in facilities.items():
        f_state = facility_states[fid]
        trip = estimate_ambulance_trip(
            o_lng,
            o_lat,
            origin_side,
            fac["lng"],
            fac["lat"],
            fac["side"],
            amb_speed,
            traffic_factor,
            geography_policy,
        )
        entry = {
            "hospital_id": fid,
            "name": fac["name"],
            "short_name": fac["short_name"],
            "facility_type": fac["facility_type"],
            "district_slug": fac["district_slug"],
            "neighborhood": fac["neighborhood"],
            "trauma_level": fac["trauma_level"],
            "eta_min": trip.eta_min,
            "distance_km": trip.road_distance_km,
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

    ranked_pool = (
        hospital_candidates
        if len(hospital_candidates) >= 6
        else (hospital_candidates + fallback_candidates)
    )
    ranked_pool.sort(key=lambda h: (h["eta_min"], h["distance_km"], h["trauma_level"]))
    nearest_hospitals = [{**h, "priority_rank": rank} for rank, h in enumerate(ranked_pool[:6], 1)]
    return hospital_candidates, nearest_hospitals


def build_ambulance_isochrone(
    *,
    lng: float,
    lat: float,
    facilities: dict[str, dict[str, Any]],
    facility_states: dict[str, dict[str, Any]],
    spatial_index: CitySpatialIndex,
    geography_policy: CityGeographyPolicy,
    traffic_context: TrafficSpeedContext,
    origin_name: str | None = None,
    district_slug: str | None = None,
    default_coords: tuple[float, float] = (28.9784, 41.0082),
) -> dict[str, Any]:
    """Build 64-vertex anisotropic 15/10/5-min ambulance isochrone GeoJSON & top-6 hospitals."""
    o_lng = round(finite_float(lng, default_coords[0]), 6)
    o_lat = round(finite_float(lat, default_coords[1]), 6)

    resolved_district, auto_name = spatial_index.resolve_location_context(
        o_lng,
        o_lat,
        preferred_district=district_slug,
        label_mode="origin",
        fallback_facilities=facilities.values(),
    )
    resolved_name = (origin_name or "").strip() or auto_name
    origin_side = resolve_origin_side(
        o_lng, o_lat, resolved_district, spatial_index, geography_policy
    )

    traffic_factor = traffic_context.speed_factor
    congestion_idx = traffic_context.congestion_index
    amb_speed = ambulance_speed_kmh(traffic_factor)

    hospital_candidates, nearest_hospitals = _rank_nearest_hospitals(
        o_lng,
        o_lat,
        origin_side,
        facilities,
        facility_states,
        amb_speed,
        traffic_factor,
        geography_policy,
    )

    km_per_lat = KM_PER_LAT_DEG
    km_per_lng = max(20.0, KM_PER_LAT_DEG * math.cos(math.radians(o_lat)))

    features: list[dict[str, Any]] = []
    bands_summary: list[dict[str, Any]] = []

    for mins in ISOCHRONE_BANDS_MIN:
        drive_mins = max(1.0, float(mins) - AMBULANCE_TURNOUT_MIN)
        base_radius_km = (amb_speed * (drive_mins / 60.0)) / ROAD_DETOUR_FACTOR

        ring: list[list[float]] = []
        for i in range(ISOCHRONE_VERTICES):
            theta = (2.0 * math.pi * i) / ISOCHRONE_VERTICES
            shape_mult = geography_policy.directional_anisotropy(
                o_lng, o_lat, origin_side, theta, mins
            )
            r_km = max(0.35, base_radius_km * shape_mult)
            v_lng = round(o_lng + (r_km * math.cos(theta)) / km_per_lng, 6)
            v_lat = round(o_lat + (r_km * math.sin(theta)) / km_per_lat, 6)
            ring.append([v_lng, v_lat])
        ring.append(list(ring[0]))

        iso_poly = Polygon(ring)
        area_km2 = round(polygon_area_km2(ring, o_lat), 2)
        dist_factor = max(0.4, min(1.0, base_radius_km / 4.0))
        covered_pop = spatial_index.estimate_covered_population(
            iso_poly,
            ref_lat=o_lat,
            fallback_density_per_km2=16500.0,
            safety_floor=4200.0 * dist_factor,
        )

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

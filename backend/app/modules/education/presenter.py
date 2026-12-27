"""Pure presenter assembling Education district stats, GeoJSON overlays, and KPIs."""

from __future__ import annotations

from typing import Any

from app.modules.education.rush_hour import (
    build_traffic_zones_geojson,
    compute_rush_hour_zones,
)
from app.modules.education.schemas import (
    RUSH_HOUR_META,
    SCHOOL_TYPES,
    PlacementResult,
)

_STATUS_SORT_ORDER: dict[str, int] = {"overloaded": 0, "crowded": 1, "optimal": 2}


def build_district_stat(
    slug: str,
    existing_subset: list[dict[str, Any]],
    placed_subset: list[dict[str, Any]],
    districts: dict[str, dict[str, Any]],
    district_display_names: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Compute overcrowding & deficit score metrics for one district (or `'citywide'`)."""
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

    occ_pressure = max(0.0, (occ_pct - 92.0) * 1.9)
    class_pressure = max(0.0, (avg_class_size - 29.0) * 3.8)
    overloaded_share = (overloaded / len(schools)) * 28.0 if schools else 0.0
    lib_bonus = min(10.0, len(libraries) * 2.5)
    deficit_score = round(
        max(8.0, min(98.0, occ_pressure + class_pressure + overloaded_share - lib_bonus)),
        1,
    )

    display_map = district_display_names or {}
    if slug == "citywide":
        district_name = "Şehir Geneli"
    elif slug in districts and districts[slug].get("name"):
        district_name = str(districts[slug]["name"])
    else:
        district_name = display_map.get(slug, slug.title())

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


def compute_district_stats(
    all_facilities_list: list[dict[str, Any]],
    all_placed: list[dict[str, Any]],
    pilot_slugs: tuple[str, ...],
    districts: dict[str, dict[str, Any]],
    district_display_names: dict[str, str] | None = None,
) -> list[dict[str, Any]]:
    """Order district stats with pilots first, stressed districts next, and citywide last."""
    existing_by_dist: dict[str, list[dict[str, Any]]] = {}
    placed_by_dist: dict[str, list[dict[str, Any]]] = {}
    for fac in all_facilities_list:
        existing_by_dist.setdefault(fac["district_slug"], []).append(fac)
    for placed in all_placed:
        placed_by_dist.setdefault(placed["district_slug"], []).append(placed)

    active_slugs = set(existing_by_dist.keys()) | set(placed_by_dist.keys())
    pilot_set = set(pilot_slugs)

    pilot_stats = [
        build_district_stat(
            p_slug,
            existing_by_dist.get(p_slug, []),
            placed_by_dist.get(p_slug, []),
            districts,
            district_display_names,
        )
        for p_slug in pilot_slugs
    ]

    other_stats = [
        build_district_stat(
            slug,
            existing_by_dist.get(slug, []),
            placed_by_dist.get(slug, []),
            districts,
            district_display_names,
        )
        for slug in active_slugs
        if slug not in pilot_set and slug and slug != "unknown"
    ]
    other_stats.sort(
        key=lambda s: (-s["deficit_score"], -s["overloaded_schools_count"], s["district_name"])
    )

    citywide_stat = build_district_stat(
        "citywide",
        all_facilities_list,
        all_placed,
        districts,
        district_display_names,
    )
    return [*pilot_stats, *other_stats, citywide_stat]


def assemble_education_state(
    *,
    city_slug: str,
    district_filter: str,
    rush_hour_mode: str,
    placement: PlacementResult,
    districts: dict[str, dict[str, Any]],
    pilot_slugs: tuple[str, ...],
    default_center: tuple[float, float] = (0.0, 0.0),
    district_display_names: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Assemble full or district-filtered Education Digital Twin payload with GeoJSON & KPIs."""
    all_facilities_list = list(placement.facility_states.values())
    all_placed = placement.placed_facilities
    all_relief_arcs = placement.relief_arcs

    district_stats_ordered = compute_district_stats(
        all_facilities_list,
        all_placed,
        pilot_slugs,
        districts,
        district_display_names,
    )

    facilities_out = [
        f for f in all_facilities_list if district_filter == "all" or f["district_slug"] == district_filter
    ]
    facilities_out.sort(
        key=lambda f: (
            _STATUS_SORT_ORDER.get(f["status"], 4),
            -f["occupancy_pct"],
            -f["enrolled_students"],
            f["name"],
        )
    )

    placed_out = [
        p for p in all_placed if district_filter == "all" or p["district_slug"] == district_filter
    ]
    relief_arcs_out = (
        list(all_relief_arcs)
        if district_filter == "all"
        else [
            arc
            for arc in all_relief_arcs
            if arc["from_district_slug"] == district_filter or arc["to_district_slug"] == district_filter
        ]
    )

    rush_res = compute_rush_hour_zones(
        rush_hour_mode=rush_hour_mode,
        facilities_list=facilities_out,
        placed_list=placed_out,
        default_center=default_center,
    )

    coverage_features: list[dict[str, Any]] = []
    for placed in placed_out:
        coverage_features.extend(placed["coverage_geojson"]["features"])
    coverage_fc = {"type": "FeatureCollection", "features": coverage_features}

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

    summary = {
        "total_facilities": len(combined_out),
        "schools_count": len(schools_out),
        "universities_count": len(universities_out),
        "libraries_count": len(libraries_out),
        "total_enrolled_students": sum(f["enrolled_students"] for f in combined_out),
        "avg_students_per_classroom": avg_students_per_classroom,
        "overloaded_schools_count": sum(1 for f in schools_out if f["occupancy_pct"] > 100.0),
        "placed_facilities_count": len(placed_out),
        "total_relieved_students": sum(arc["relieved_students"] for arc in relief_arcs_out),
        "active_shuttle_buses": rush_res.active_shuttle_buses,
        "school_zone_congestion_added_pct": rush_res.avg_congestion_added_pct,
    }

    rush_meta = RUSH_HOUR_META[rush_res.mode]
    return {
        "city": city_slug,
        "district": district_filter,
        "rush_hour_mode": rush_res.mode,
        "rush_hour_label": rush_meta["label_tr"],
        "rush_hour_window": rush_meta["window"],
        "facilities": facilities_out,
        "placed_facilities": placed_out,
        "relief_arcs": relief_arcs_out,
        "school_traffic_zones": rush_res.school_traffic_zones,
        "coverage_geojson": coverage_fc,
        "placement_coverage_geojson": coverage_fc,
        "school_traffic_zones_geojson": build_traffic_zones_geojson(rush_res.school_traffic_zones),
        "district_stats": district_stats_ordered,
        "summary": summary,
    }

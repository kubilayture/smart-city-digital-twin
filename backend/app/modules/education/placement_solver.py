"""Pure, IO-free virtual school/library placement and overcrowding relief solver."""

from __future__ import annotations

import math
import uuid
from typing import Any

from app.core.spatial.geo_math import haversine_km, make_ring_coords
from app.core.spatial.index import CitySpatialIndex
from app.core.text import finite_float
from app.modules.education.schemas import (
    CATCHMENT_MULTIPLIER,
    FACILITY_TYPE_DEFAULTS,
    MAX_PLACED_FACILITIES,
    RELIEF_RADIUS_KM,
    RELIEF_TARGET_OCC_PCT,
    RELIEF_TRIGGER_OCC_PCT,
    RING_VERTICES,
    SCHOOL_TYPES,
    VALID_PLACED_TYPES,
    PlacementResult,
)


def classify_facility_status(facility_type: str, occupancy_pct: float) -> str:
    """Return UI-aligned facility status (`overloaded` | `crowded` | `optimal`)."""
    if facility_type in SCHOOL_TYPES:
        if occupancy_pct > 100.0:
            return "overloaded"
        return "crowded" if occupancy_pct >= 88.0 else "optimal"
    return "crowded" if occupancy_pct >= 96.0 else "optimal"


def create_placed_facility_record(
    *, lng: float, lat: float, facility_type: str, existing_placed_count: int,
    spatial_index: CitySpatialIndex, districts: dict[str, dict[str, Any]],
    facilities: dict[str, dict[str, Any]], pilot_slugs: tuple[str, ...],
    name: str | None = None, capacity: int | None = None,
    district_display_names: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Validate and construct a new virtual placed school or library record."""
    f_type = (facility_type or "").strip().lower()
    if f_type not in VALID_PLACED_TYPES:
        raise ValueError(
            f"Invalid facility_type '{facility_type}'. Expected one of: {', '.join(VALID_PLACED_TYPES)}."
        )
    if existing_placed_count >= MAX_PLACED_FACILITIES:
        raise ValueError(
            f"En fazla {MAX_PLACED_FACILITIES} yeni eğitim tesisi yerleştirilebilir. Önce sıfırlayın."
        )
    o_lng = round(finite_float(lng, float("nan")), 6)
    o_lat = round(finite_float(lat, float("nan")), 6)
    if not (math.isfinite(o_lng) and math.isfinite(o_lat)):
        raise ValueError("Coordinates must be finite numbers.")

    defaults = FACILITY_TYPE_DEFAULTS[f_type]
    d_slug, nh_name = spatial_index.resolve_location_context(
        o_lng, o_lat, label_mode="neighborhood", fallback_facilities=facilities.values()
    )
    resolved_cap = (
        max(120, min(3000, int(capacity))) if capacity is not None else int(defaults["capacity"])
    )
    if f_type == "library":
        resolved_classrooms, resolved_shuttles = 0, 0
    elif capacity is not None:
        resolved_classrooms = max(8, int(round(resolved_cap / 30.0)))
        resolved_shuttles = max(6, int(round(resolved_cap / 58.0)))
    else:
        resolved_classrooms, resolved_shuttles = int(defaults["classrooms"]), int(defaults["shuttle_buses"])

    walk_r = int(defaults["walk_radius_m"])
    catchment_r = int(round(walk_r * CATCHMENT_MULTIPLIER))
    clean_name = (name or "").strip() or f"Yeni {nh_name} {defaults['label_tr']} #{existing_placed_count + 1}"
    display_map = district_display_names or {}
    district_name = (
        str(districts[d_slug]["name"])
        if d_slug in districts and districts[d_slug].get("name")
        else display_map.get(d_slug, "Şehir Geneli" if d_slug == "all" else d_slug.title())
    )
    return {
        "id": f"placed_{uuid.uuid4().hex[:8]}", "name": clean_name, "facility_type": f_type,
        "district_slug": d_slug, "district_name": district_name, "neighborhood": nh_name,
        "is_pilot_district": d_slug in pilot_slugs, "lng": o_lng, "lat": o_lat,
        "student_capacity": resolved_cap, "classrooms": resolved_classrooms,
        "walk_radius_m": walk_r, "catchment_radius_m": catchment_r, "shuttle_buses": resolved_shuttles,
    }


def _estimate_ring_population(
    spatial_index: CitySpatialIndex, ring_coords: list[list[float]], center_lat: float, radius_m: float,
) -> int:
    has_polygons = bool(spatial_index.neighborhoods or spatial_index.districts)
    pop = spatial_index.estimate_covered_population(
        ring_coords, ref_lat=center_lat, fallback_density_per_km2=18500.0,
        min_floor=0 if has_polygons else 1200, safety_floor=0.0,
    )
    if has_polygons and pop < 1000:
        pop = max(pop, int(round(4800.0 * max(0.4, radius_m / 1000.0))))
    return pop


def _allocate_school_relief(
    *, placed: dict[str, Any], p_lng: float, p_lat: float, p_cap: int,
    facilities: dict[str, dict[str, Any]], live_enrolled: dict[str, int],
    relieved_by_school: dict[str, int], default_center: tuple[float, float],
) -> tuple[int, int, list[dict[str, Any]]]:
    """Proportionally relieve nearby overloaded schools (`<= 2.6 km`, `occupancy > 90%`)."""
    p_id, p_type = placed["id"], placed["facility_type"]
    candidates: list[dict[str, Any]] = []
    for fid, fac in facilities.items():
        if fac["facility_type"] not in SCHOOL_TYPES:
            continue
        dist_km = haversine_km((p_lng, p_lat), (fac["lng"], fac["lat"]))
        if dist_km > RELIEF_RADIUS_KM:
            continue
        curr_enr, s_cap = live_enrolled[fid], max(1, int(fac["student_capacity"]))
        occ_pct = (curr_enr / s_cap) * 100.0
        if occ_pct <= RELIEF_TRIGGER_OCC_PCT:
            continue
        max_relief = max(1, curr_enr - int(round(s_cap * (RELIEF_TARGET_OCC_PCT / 100.0))))
        level_w = 1.25 if fac["facility_type"] == p_type else 0.85
        dist_w = max(0.35, 1.0 - (dist_km / (RELIEF_RADIUS_KM + 0.6)))
        candidates.append({
            "fid": fid, "fac": fac, "dist_km": dist_km, "occ_pct": occ_pct,
            "max_relief": max_relief, "weighted_need": max_relief * level_w * dist_w,
        })
    if not candidates:
        return 0, 0, []

    candidates.sort(key=lambda c: (-c["occ_pct"], c["dist_km"], c["fid"]))
    total_max = sum(c["max_relief"] for c in candidates)
    budget = min(int(round(p_cap * 0.92)), total_max)
    total_w = sum(c["weighted_need"] for c in candidates) or 1.0

    allocations: dict[str, int] = {}
    allocated_sum = 0
    for c in candidates:
        share = (
            c["max_relief"] if budget >= total_max
            else max(1, min(c["max_relief"], int(round(budget * (c["weighted_need"] / total_w)))))
        )
        allocations[c["fid"]] = share
        allocated_sum += share
    if allocated_sum > budget:
        excess = allocated_sum - budget
        for c in reversed(candidates):
            if excess <= 0:
                break
            cut = min(max(0, allocations[c["fid"]] - 1), excess)
            allocations[c["fid"]] -= cut
            excess -= cut

    relieved_total = relieved_schools = 0
    arcs: list[dict[str, Any]] = []
    for c in candidates:
        fid, relieved_n = c["fid"], allocations.get(c["fid"], 0)
        if relieved_n <= 0:
            continue
        fac = c["fac"]
        s_cap, s_cls = max(1, int(fac["student_capacity"])), max(1, int(fac["classrooms"]))
        old_enr = live_enrolled[fid]
        new_enr = max(1, old_enr - relieved_n)
        live_enrolled[fid] = new_enr
        relieved_by_school[fid] += relieved_n
        relieved_total += relieved_n
        relieved_schools += 1
        arcs.append({
            "id": f"rel_{fid[:8]}_{p_id}", "from_school_id": fid, "from_name": fac["name"],
            "from_short_name": fac["short_name"], "from_district_slug": fac["district_slug"],
            "to_placed_id": p_id, "to_name": placed["name"], "to_district_slug": placed["district_slug"],
            "relieved_students": int(relieved_n),
            "old_class_size": round(old_enr / s_cls, 1), "new_class_size": round(new_enr / s_cls, 1),
            "old_occupancy_pct": round((old_enr / s_cap) * 100.0, 1),
            "new_occupancy_pct": round((new_enr / s_cap) * 100.0, 1),
            "distance_km": round(c["dist_km"], 2),
            "from_lng": round(finite_float(fac["lng"], default_center[0]), 6),
            "from_lat": round(finite_float(fac["lat"], default_center[1]), 6),
            "to_lng": p_lng, "to_lat": p_lat,
        })
    return relieved_total, relieved_schools, arcs


def _ring_feature(
    placed: dict[str, Any], ring_type: str, label: str, radius_m: int,
    color: str, fill_opacity: float, pop: int, students: int, geom: dict[str, Any],
) -> dict[str, Any]:
    return {
        "type": "Feature",
        "properties": {
            "placed_id": placed["id"], "name": placed["name"], "facility_type": placed["facility_type"],
            "ring_type": ring_type, "label": label, "radius_m": radius_m, "color": color,
            "fill_opacity": fill_opacity, "covered_population": pop, "covered_students": students,
        },
        "geometry": geom,
    }


def solve_placements_and_relief(
    *, facilities: dict[str, dict[str, Any]], placed_facilities: list[dict[str, Any]],
    spatial_index: CitySpatialIndex, default_center: tuple[float, float] = (0.0, 0.0),
) -> PlacementResult:
    """Apply all placed facilities sequentially, generating coverage rings, relief arcs, and live loads."""
    live_enrolled = {fid: int(fac["base_enrolled_students"]) for fid, fac in facilities.items()}
    relieved_by_school = {fid: 0 for fid in facilities}
    placed_out: list[dict[str, Any]] = []
    relief_arcs: list[dict[str, Any]] = []

    for placed in placed_facilities:
        p_type = placed["facility_type"]
        p_lng = round(finite_float(placed["lng"], default_center[0]), 6)
        p_lat = round(finite_float(placed["lat"], default_center[1]), 6)
        p_cap, p_cls = int(placed["student_capacity"]), int(placed["classrooms"])
        walk_r, catchment_r = int(placed["walk_radius_m"]), int(placed["catchment_radius_m"])
        defaults = FACILITY_TYPE_DEFAULTS[p_type]

        walk_ring = make_ring_coords(p_lng, p_lat, walk_r, RING_VERTICES)
        catchment_ring = make_ring_coords(p_lng, p_lat, catchment_r, RING_VERTICES)
        walk_pop = _estimate_ring_population(spatial_index, walk_ring, p_lat, walk_r)
        catchment_pop = max(walk_pop, _estimate_ring_population(spatial_index, catchment_ring, p_lat, catchment_r))
        pop_share = float(defaults["pop_share"])
        covered_students, walk_students = int(round(catchment_pop * pop_share)), int(round(walk_pop * pop_share))

        relieved_total = relieved_schools = 0
        placed_arcs: list[dict[str, Any]] = []
        if p_type in SCHOOL_TYPES:
            relieved_total, relieved_schools, placed_arcs = _allocate_school_relief(
                placed=placed, p_lng=p_lng, p_lat=p_lat, p_cap=p_cap, facilities=facilities,
                live_enrolled=live_enrolled, relieved_by_school=relieved_by_school, default_center=default_center,
            )
            relief_arcs.extend(placed_arcs)

        if p_type == "library":
            new_enrolled = min(p_cap, int(round(min(p_cap * 0.78, covered_students * 0.08))))
            new_class_size = 0.0
        else:
            organic = int(round(min(p_cap * 0.35, walk_students * 0.14)))
            new_enrolled = min(p_cap, max(relieved_total, min(int(p_cap * 0.88), relieved_total + organic)))
            new_class_size = round(new_enrolled / max(1, p_cls), 1)

        walk_geom = {"type": "Polygon", "coordinates": [walk_ring]}
        catchment_geom = {"type": "Polygon", "coordinates": [catchment_ring]}
        features = [
            _ring_feature(placed, "catchment", f"Hizmet Alanı ({catchment_r}m)", catchment_r,
                          defaults["catchment_color"], 0.12, catchment_pop, covered_students, catchment_geom),
            _ring_feature(placed, "walk", f"Yürüme Mesafesi ({walk_r}m)", walk_r,
                          defaults["walk_color"], 0.24, walk_pop, walk_students, walk_geom),
        ]
        avg_drop = (
            round(sum(max(0.0, float(a["old_class_size"]) - float(a["new_class_size"])) for a in placed_arcs)
                  / max(1, relieved_schools), 1)
            if relieved_schools > 0 else 0.0
        )
        placed_out.append({
            "id": placed["id"], "name": placed["name"], "facility_type": p_type,
            "district_slug": placed["district_slug"], "district_name": placed["district_name"],
            "neighborhood": placed["neighborhood"], "is_pilot_district": placed["is_pilot_district"],
            "lng": p_lng, "lat": p_lat, "student_capacity": p_cap, "capacity": p_cap,
            "enrolled_students": new_enrolled, "classrooms": p_cls, "students_per_classroom": new_class_size,
            "occupancy_pct": round((new_enrolled / max(1, p_cap)) * 100.0, 1),
            "shuttle_buses": int(placed["shuttle_buses"]), "walk_radius_m": walk_r,
            "catchment_radius_m": catchment_r, "covered_population": catchment_pop,
            "walk_covered_population": walk_pop, "covered_students": covered_students,
            "relieved_students": relieved_total, "relieved_schools_count": relieved_schools,
            "avg_class_size_drop": avg_drop, "walk_ring_geojson": walk_geom,
            "catchment_ring_geojson": catchment_geom,
            "coverage_geojson": {"type": "FeatureCollection", "features": features},
        })

    facility_states: dict[str, dict[str, Any]] = {}
    for fid, fac in facilities.items():
        s_cap, base_enr, curr_enr, s_cls = (
            max(1, int(fac["student_capacity"])), int(fac["base_enrolled_students"]),
            int(live_enrolled[fid]), int(fac["classrooms"]),
        )
        occ_pct = round((curr_enr / s_cap) * 100.0, 1)
        facility_states[fid] = {
            "id": fid, "name": fac["name"], "short_name": fac["short_name"],
            "facility_type": fac["facility_type"], "district_slug": fac["district_slug"],
            "district_name": fac["district_name"], "neighborhood": fac["neighborhood"],
            "side": fac["side"], "is_pilot_district": fac["is_pilot_district"],
            "lng": round(finite_float(fac["lng"], default_center[0]), 6),
            "lat": round(finite_float(fac["lat"], default_center[1]), 6),
            "student_capacity": s_cap, "enrolled_students": curr_enr, "base_enrolled_students": base_enr,
            "relieved_students": int(relieved_by_school[fid]), "classrooms": s_cls,
            "students_per_classroom": round(curr_enr / s_cls, 1) if s_cls > 0 else 0.0,
            "base_students_per_classroom": round(base_enr / s_cls, 1) if s_cls > 0 else 0.0,
            "occupancy_pct": occ_pct, "base_occupancy_pct": round((base_enr / s_cap) * 100.0, 1),
            "shuttle_buses": int(fac["shuttle_buses"]),
            "status": classify_facility_status(fac["facility_type"], occ_pct),
            "water_node_id": fac["water_node_id"], "energy_node_id": fac["energy_node_id"],
        }

    return PlacementResult(facility_states=facility_states, placed_facilities=placed_out, relief_arcs=relief_arcs)

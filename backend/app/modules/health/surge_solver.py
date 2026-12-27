"""Pure, IO-free ER surge overflow, trauma-aware diversion solver, and KPI aggregator."""

from __future__ import annotations

import math
from typing import Any

from app.cities.base import CityGeographyPolicy
from app.core.spatial.geo_math import haversine_km
from app.core.text import finite_float
from app.modules.health.isochrone import estimate_ambulance_trip
from app.modules.health.schemas import (
    MAX_DIVERSION_DISTANCE_KM,
    OVERFLOW_TARGET_RATIO,
    OVERFLOW_TRIGGER_RATIO,
    RECEIVER_MAX_OCCUPANCY_RATIO,
)

STATUS_SORT_ORDER: dict[str, int] = {
    "diverting": 0,
    "critical": 1,
    "busy": 2,
    "normal": 3,
}


def classify_er_status(er_occupancy_pct: float, is_diverting: bool) -> str:
    """Map ER occupancy percentage and diversion flag to semantic status tier."""
    if is_diverting:
        return "diverting"
    if er_occupancy_pct >= 90.0:
        return "critical"
    if er_occupancy_pct >= 78.0:
        return "busy"
    return "normal"


def _estimate_er_wait_min(status: str, er_occupancy_pct: float) -> int:
    if status == "diverting":
        return 42
    if er_occupancy_pct >= 90.0:
        return int(round(26 + (er_occupancy_pct - 90.0) * 1.4))
    if er_occupancy_pct >= 78.0:
        return int(round(15 + (er_occupancy_pct - 78.0) * 0.9))
    return int(round(6 + max(0.0, er_occupancy_pct - 55.0) * 0.35))


def _initial_er_demand(
    facilities: dict[str, dict[str, Any]],
    surge_patients: dict[str, int],
) -> tuple[dict[str, dict[str, Any]], list[tuple[int, str]]]:
    working: dict[str, dict[str, Any]] = {}
    overflowing_ids: list[tuple[int, str]] = []

    for fid, fac in facilities.items():
        er_beds = max(1, int(fac["er_beds"]))
        base_occ = int(round(er_beds * fac["base_er_occupancy_pct"] / 100.0))
        surge = max(0, int(surge_patients.get(fid, 0)))
        total_demand = base_occ + surge

        if total_demand > int(round(er_beds * OVERFLOW_TRIGGER_RATIO)):
            is_diverting = True
            overflow = max(1, total_demand - int(round(er_beds * OVERFLOW_TARGET_RATIO)))
            divert_pct = round(min(100.0, 98.0 + min(2.0, (overflow / max(er_beds * 0.4, 1.0)) * 2.0)), 1)
            internal_occ = er_beds if divert_pct >= 99.6 else min(er_beds, max(int(round(er_beds * 0.98)), er_beds - 1))
            overflowing_ids.append((overflow, fid))
        else:
            is_diverting = False
            overflow = 0
            internal_occ = min(er_beds, total_demand)
            divert_pct = round(min(100.0, (internal_occ / er_beds) * 100.0), 1)

        working[fid] = {
            "er_beds": er_beds,
            "base_occupied": base_occ,
            "surge_patients": surge,
            "total_demand": total_demand,
            "current_occupied": internal_occ,
            "is_diverting": is_diverting,
            "overflow": overflow,
            "er_occupancy_pct": divert_pct,
            "diverted_out": 0,
            "diverted_in": 0,
        }
    return working, overflowing_ids


def _allocate_diversions(
    facilities: dict[str, dict[str, Any]],
    working: dict[str, dict[str, Any]],
    overflowing_ids: list[tuple[int, str]],
    traffic_speed_factor: float,
    ambulance_speed_kmh_val: float,
    geography_policy: CityGeographyPolicy,
) -> list[dict[str, Any]]:
    overflowing_ids.sort(key=lambda item: (-item[0], item[1]))
    diversion_arcs: list[dict[str, Any]] = []

    for overflow, src_id in overflowing_ids:
        src_fac = facilities[src_id]
        remaining = overflow
        candidates: list[tuple[int, int, float, str]] = []

        for cand_id, cand_fac in facilities.items():
            if cand_id == src_id or cand_fac["facility_type"] == "asm":
                continue
            cand_w = working[cand_id]
            if cand_w["is_diverting"]:
                continue
            dist_km = haversine_km((src_fac["lng"], src_fac["lat"]), (cand_fac["lng"], cand_fac["lat"]))
            if dist_km > MAX_DIVERSION_DISTANCE_KM:
                continue
            if (cand_w["current_occupied"] / cand_w["er_beds"]) >= RECEIVER_MAX_OCCUPANCY_RATIO:
                continue

            strait_rank = 1 if geography_policy.crosses_strait(src_fac["side"], cand_fac["side"]) else 0
            trauma_rank = 0 if cand_fac["trauma_level"] in (1, 2) else 1
            candidates.append((strait_rank, trauma_rank, dist_km, cand_id))

        candidates.sort(key=lambda item: (item[0], item[1], item[2]))
        for _, _, _, cand_id in candidates:
            if remaining <= 0:
                break
            cand_fac = facilities[cand_id]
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

            trip = estimate_ambulance_trip(
                src_fac["lng"], src_fac["lat"], src_fac["side"],
                cand_fac["lng"], cand_fac["lat"], cand_fac["side"],
                ambulance_speed_kmh_val, traffic_speed_factor, geography_policy,
                turnout_min=1.0,
            )
            diversion_arcs.append({
                "id": f"div_{src_id[:8]}_{cand_id[:8]}",
                "from_hospital_id": src_id,
                "from_name": src_fac["name"],
                "from_district_slug": src_fac["district_slug"],
                "to_hospital_id": cand_id,
                "to_name": cand_fac["name"],
                "to_district_slug": cand_fac["district_slug"],
                "diverted_patients": int(diverted_n),
                "distance_km": trip.road_distance_km,
                "eta_min": trip.eta_min,
                "from_lng": round(finite_float(src_fac["lng"]), 6),
                "from_lat": round(finite_float(src_fac["lat"]), 6),
                "to_lng": round(finite_float(cand_fac["lng"]), 6),
                "to_lat": round(finite_float(cand_fac["lat"]), 6),
            })

    return diversion_arcs


def solve_er_surge_and_diversions(
    facilities: dict[str, dict[str, Any]],
    surge_patients: dict[str, int],
    traffic_speed_factor: float,
    ambulance_speed_kmh_val: float,
    geography_policy: CityGeographyPolicy,
) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]]]:
    """Compute ER occupancy, surge overflow, and trauma-aware diversion arcs citywide."""
    working, overflowing_ids = _initial_er_demand(facilities, surge_patients)
    diversion_arcs = _allocate_diversions(
        facilities, working, overflowing_ids,
        traffic_speed_factor, ambulance_speed_kmh_val, geography_policy,
    )

    facility_states: dict[str, dict[str, Any]] = {}
    for fid, fac in facilities.items():
        w = working[fid]
        er_beds = w["er_beds"]
        er_occ_pct = (
            w["er_occupancy_pct"]
            if w["is_diverting"]
            else round(min(100.0, (w["current_occupied"] / er_beds) * 100.0), 1)
        )
        status = classify_er_status(er_occ_pct, w["is_diverting"])

        icu_beds = int(fac["icu_beds"])
        extra_icu = (w["surge_patients"] + w["diverted_in"]) * 0.16
        icu_occ_pct = (
            round(min(100.0, fac["base_icu_occupancy_pct"] + (extra_icu / icu_beds) * 100.0), 1)
            if icu_beds > 0
            else fac["base_icu_occupancy_pct"]
        )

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
            "lng": round(finite_float(fac["lng"]), 6),
            "lat": round(finite_float(fac["lat"]), 6),
            "bed_capacity": fac["bed_capacity"],
            "er_beds": er_beds,
            "er_occupied_beds": w["current_occupied"],
            "er_free_beds": max(0, er_beds - w["current_occupied"]),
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
            "er_wait_min": _estimate_er_wait_min(status, er_occ_pct),
            "status": status,
            "water_node_id": fac["water_node_id"],
            "energy_node_id": fac["energy_node_id"],
        }

    return facility_states, diversion_arcs


def filter_health_view_by_district(
    all_facility_states: dict[str, dict[str, Any]],
    all_diversion_arcs: list[dict[str, Any]],
    district_filter: str,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Filter and sort facility states and diversion arcs for a requested district view."""
    facilities_out = [
        f for f in all_facility_states.values()
        if district_filter == "all" or f["district_slug"] == district_filter
    ]
    facilities_out.sort(
        key=lambda f: (STATUS_SORT_ORDER.get(f["status"], 4), -f["er_occupancy_pct"], -f["er_beds"], f["name"])
    )

    if district_filter == "all":
        diversion_arcs_out = list(all_diversion_arcs)
    else:
        diversion_arcs_out = [
            arc for arc in all_diversion_arcs
            if arc["from_district_slug"] == district_filter or arc["to_district_slug"] == district_filter
        ]
    return facilities_out, diversion_arcs_out


def build_health_summary(
    facilities_out: list[dict[str, Any]],
    diversion_arcs_out: list[dict[str, Any]],
    active_isochrone: dict[str, Any] | None,
    traffic_speed_factor: float,
) -> dict[str, Any]:
    """Compute Health Digital Twin summary KPIs for a facility view."""
    total_er_beds = sum(f["er_beds"] for f in facilities_out)
    avg_er_occ_pct = (
        round(sum(f["er_occupancy_pct"] * f["er_beds"] for f in facilities_out) / total_er_beds, 1)
        if total_er_beds > 0
        else 0.0
    )

    icu_hospitals = [f for f in facilities_out if f["icu_beds"] > 0]
    total_icu_beds = sum(f["icu_beds"] for f in icu_hospitals)
    avg_icu_occ_pct = (
        round(sum(f["icu_occupancy_pct"] * f["icu_beds"] for f in icu_hospitals) / total_icu_beds, 1)
        if total_icu_beds > 0
        else 0.0
    )

    if active_isochrone and active_isochrone.get("nearest_hospitals"):
        top_nearest = active_isochrone["nearest_hospitals"][:3]
        avg_amb_eta = round(sum(h["eta_min"] for h in top_nearest) / len(top_nearest), 1)
    else:
        avg_amb_eta = round(6.8 / max(0.45, finite_float(traffic_speed_factor, 1.0)), 1)

    return {
        "total_facilities": len(facilities_out),
        "total_hospitals": sum(1 for f in facilities_out if f["facility_type"] != "asm"),
        "total_er_beds": total_er_beds,
        "free_er_beds": sum(f["er_free_beds"] for f in facilities_out),
        "avg_er_occupancy_pct": avg_er_occ_pct,
        "avg_icu_occupancy_pct": avg_icu_occ_pct,
        "diverting_hospitals_count": sum(1 for f in facilities_out if f["status"] == "diverting"),
        "critical_hospitals_count": sum(1 for f in facilities_out if f["status"] == "critical"),
        "avg_ambulance_eta_min": avg_amb_eta,
        "active_diversions_count": len(diversion_arcs_out),
        "total_diverted_patients": sum(a["diverted_patients"] for a in diversion_arcs_out),
    }

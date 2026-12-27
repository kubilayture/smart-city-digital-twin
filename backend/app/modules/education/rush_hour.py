"""Pure school shuttle activation and rush-hour congestion zone GeoJSON builder."""

from __future__ import annotations

from typing import Any

from app.core.spatial.geo_math import make_ring_coords
from app.core.text import finite_float
from app.modules.education.schemas import (
    RING_VERTICES,
    RUSH_HOUR_META,
    SCHOOL_TYPES,
    RushHourResult,
)


def compute_rush_hour_zones(
    *,
    rush_hour_mode: str,
    facilities_list: list[dict[str, Any]],
    placed_list: list[dict[str, Any]],
    default_center: tuple[float, float] = (0.0, 0.0),
) -> RushHourResult:
    """Compute active school shuttle fleet counts and localized rush-hour congestion zones."""
    mode = rush_hour_mode if rush_hour_mode in RUSH_HOUR_META else "normal"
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
        f_type = str(item.get("facility_type") or "")

        if mode == "normal":
            active_buses = int(round(buses * ratio))
        elif mode == "morning_dropoff":
            active_buses = buses if f_type in SCHOOL_TYPES else int(round(buses * 0.70))
        else:
            active_buses = (
                int(round(buses * 0.90))
                if f_type in SCHOOL_TYPES
                else int(round(buses * 0.65))
            )

        active_buses_total += active_buses

        if mode != "normal" and f_type in SCHOOL_TYPES and active_buses > 0:
            occ = finite_float(item.get("occupancy_pct"), 100.0)
            load_factor = max(0.0, min(1.0, (active_buses - 10) / 16.0))
            crowd_factor = max(0.0, min(1.0, (occ - 85.0) / 40.0))

            if mode == "morning_dropoff":
                radius_m = max(320, min(520, int(round(320 + load_factor * 135 + crowd_factor * 65))))
                cong_added = max(14.0, min(32.0, round(14.0 + load_factor * 11.5 + crowd_factor * 6.5, 1)))
            else:
                radius_m = max(350, min(560, int(round(350 + load_factor * 145 + crowd_factor * 65))))
                cong_added = max(12.0, min(26.0, round(12.0 + load_factor * 9.0 + crowd_factor * 5.0, 1)))

            z_lng = round(finite_float(item.get("lng"), default_center[0]), 6)
            z_lat = round(finite_float(item.get("lat"), default_center[1]), 6)
            ring_coords = make_ring_coords(z_lng, z_lat, radius_m, RING_VERTICES)

            traffic_zones.append(
                {
                    "id": f"stz_{str(item['id'])[:10]}",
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
                    "geojson": {"type": "Polygon", "coordinates": [ring_coords]},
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

    return RushHourResult(
        mode=mode,
        active_shuttle_buses=active_buses_total,
        avg_congestion_added_pct=avg_congestion_added,
        school_traffic_zones=traffic_zones,
    )


def compute_school_zone_pressure(school_traffic_zones: list[dict[str, Any]]) -> dict[str, float]:
    """Aggregate per-district average congestion pressure (`%`) for `EducationRushPort`."""
    if not school_traffic_zones:
        return {}
    sums: dict[str, float] = {}
    counts: dict[str, int] = {}
    for zone in school_traffic_zones:
        d_slug = str(zone.get("district_slug") or "all")
        sums[d_slug] = sums.get(d_slug, 0.0) + float(zone.get("congestion_added_pct") or 0.0)
        counts[d_slug] = counts.get(d_slug, 0) + 1
    return {slug: round(sums[slug] / counts[slug], 2) for slug in sums}


def build_traffic_zones_geojson(school_traffic_zones: list[dict[str, Any]]) -> dict[str, Any]:
    """Assemble a GeoJSON FeatureCollection for all active school rush-hour traffic zones."""
    return {
        "type": "FeatureCollection",
        "features": [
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
        ],
    }

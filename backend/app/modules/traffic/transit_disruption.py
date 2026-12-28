"""City-agnostic rail/BRT transit disruption & modal-shift traffic spillover engine."""

from __future__ import annotations

import math
from datetime import UTC, datetime
from typing import Any

from app.cities.registry import DEFAULT_CITY_SLUG, city_registry
from app.core.city_pool import CityEnginePool

MODE_HOURLY_CAPACITY: dict[str, int] = {
    "marmaray": 68_000,
    "metrobus": 52_000,
    "metro": 46_000,
    "suburban": 38_000,
    "tram": 22_000,
    "ferry": 14_000,
}

MODE_LABELS_TR: dict[str, str] = {
    "marmaray": "Banliyö / Marmaray",
    "metrobus": "Metrobüs (BRT)",
    "metro": "Metro Hattı",
    "suburban": "Banliyö Raylı",
    "tram": "Tramvay",
    "ferry": "Deniz Ulaşımı",
}


def _line_midpoint(coords: list[list[float]]) -> tuple[float, float]:
    if not coords:
        return (0.0, 0.0)
    mid = coords[len(coords) // 2]
    return (float(mid[0]), float(mid[1]))


def _dist_sq(lng1: float, lat1: float, lng2: float, lat2: float) -> float:
    return (lng1 - lng2) ** 2 + (lat1 - lat2) ** 2


class TransitDisruptionEngine:
    """Computes passenger spillover, mode-split vehicle injection & replacement bus requirements."""

    def __init__(self, city_slug: str = DEFAULT_CITY_SLUG) -> None:
        self.city_slug = city_registry.normalize_slug(city_slug)
        self._last_result: dict[str, Any] | None = None

    def list_lines(self) -> list[dict[str, Any]]:
        pack = city_registry.get(self.city_slug)
        out: list[dict[str, Any]] = []
        for idx, line in enumerate(pack.transit_lines or []):
            mode = str(line.get("mode") or "metro").lower()
            cap = int(line.get("hourly_capacity") or MODE_HOURLY_CAPACITY.get(mode, 32_000))
            out.append(
                {
                    "id": str(line.get("id") or f"line-{idx}"),
                    "name": str(line.get("name") or f"Hat {idx + 1}"),
                    "mode": mode,
                    "mode_label": MODE_LABELS_TR.get(mode, mode.title()),
                    "color": str(line.get("color") or "#38bdf8"),
                    "hourly_capacity": cap,
                    "coordinates": list(line.get("coordinates") or []),
                }
            )
        return out

    def simulate(
        self,
        *,
        line_id: str,
        duration_minutes: int = 60,
        mode_shift_auto_pct: float = 42.0,
        parallel_roads: list[dict[str, Any]] | None = None,
        coupled_actions: list[str] | None = None,
    ) -> dict[str, Any]:
        lines = self.list_lines()
        chosen = next((ln for ln in lines if ln["id"] == line_id), lines[0] if lines else None)
        if not chosen:
            return self.get_status()

        dur = max(15, min(240, int(duration_minutes)))
        auto_pct = max(15.0, min(75.0, float(mode_shift_auto_pct)))
        hourly_cap = int(chosen["hourly_capacity"])

        # Peak-hour ridership utilization (~78%)
        displaced_per_hour = int(round(hourly_cap * 0.78))
        total_displaced_pax = int(round(displaced_per_hour * (dur / 60.0)))

        # Mode split: auto/taxi (avg 1.45 pax/veh) vs replacement shuttle buses (95 pax × 2.2 trips/hr)
        auto_pax_hr = displaced_per_hour * (auto_pct / 100.0)
        bus_pax_hr = displaced_per_hour - auto_pax_hr
        injected_vehicles_vph = int(round(auto_pax_hr / 1.45))
        required_shuttle_buses = max(4, int(math.ceil(bus_pax_hr / (95.0 * 2.2))))
        added_demand_pct = round(min(48.0, (injected_vehicles_vph / 450.0) * 1.15), 1)

        # Sample 4 station crowding hotspots along the line coordinates
        coords = chosen["coordinates"]
        station_hotspots: list[dict[str, Any]] = []
        if coords:
            step = max(1, len(coords) // 4)
            idxs = sorted({0, min(len(coords) - 1, step), min(len(coords) - 1, step * 2), len(coords) - 1})
            per_station = int(round(total_displaced_pax / max(1, len(idxs))))
            for s_i, pt_idx in enumerate(idxs, start=1):
                pt = coords[pt_idx]
                if len(pt) >= 2:
                    station_hotspots.append(
                        {
                            "id": f"{chosen['id']}-st-{s_i}",
                            "name": f"{chosen['name']} Aktarma Noktası #{s_i}",
                            "lng": float(pt[0]),
                            "lat": float(pt[1]),
                            "waiting_passengers": per_station,
                            "extra_buses_needed": max(1, int(math.ceil(required_shuttle_buses / len(idxs)))),
                        }
                    )

        mid_lng, mid_lat = _line_midpoint(coords)
        self._last_result = {
            "active": True,
            "disruption": {
                "line_id": chosen["id"],
                "line_name": chosen["name"],
                "mode": chosen["mode"],
                "mode_label": chosen["mode_label"],
                "color": chosen["color"],
                "duration_minutes": dur,
                "mode_shift_auto_pct": auto_pct,
                "midpoint": [mid_lng, mid_lat],
                "coordinates": coords,
                "coupled_actions": list(coupled_actions or []),
                "simulated_at": datetime.now(UTC).isoformat(),
            },
            "station_hotspots": station_hotspots,
            "parallel_roads": list(parallel_roads or []),
            "summary": {
                "displaced_passengers": total_displaced_pax,
                "displaced_per_hour": displaced_per_hour,
                "injected_vehicles_vph": injected_vehicles_vph,
                "required_shuttle_buses": required_shuttle_buses,
                "surface_demand_added_pct": added_demand_pct,
                "impacted_corridors_count": len(parallel_roads or []),
            },
        }
        return self.get_status()

    def reset(self) -> dict[str, Any]:
        self._last_result = None
        return self.get_status()

    def get_status(self) -> dict[str, Any]:
        lines = self.list_lines()
        if self._last_result is not None:
            return {"city": self.city_slug, "lines": lines, **self._last_result}
        return {
            "city": self.city_slug,
            "active": False,
            "lines": lines,
            "disruption": None,
            "station_hotspots": [],
            "parallel_roads": [],
            "summary": {
                "displaced_passengers": 0,
                "displaced_per_hour": 0,
                "injected_vehicles_vph": 0,
                "required_shuttle_buses": 0,
                "surface_demand_added_pct": 0.0,
                "impacted_corridors_count": 0,
            },
        }


def find_parallel_surface_roads(
    traffic_engine: Any,
    coords: list[list[float]],
    limit: int = 3,
) -> list[dict[str, Any]]:
    """Find surface road segments closest to a disrupted transit corridor."""
    if not traffic_engine.is_initialized or not coords:
        return []
    mid_lng, mid_lat = _line_midpoint(coords)
    roads = traffic_engine.find_entities(entity_type="road")
    scored: list[tuple[float, Any]] = []
    for ref in roads:
        if ref.lng is None or ref.lat is None:
            continue
        scored.append((_dist_sq(mid_lng, mid_lat, float(ref.lng), float(ref.lat)), ref))
    scored.sort(key=lambda item: item[0])
    return [
        {
            "id": ref.id,
            "name": ref.name,
            "district_slug": ref.district_slug,
            "lng": float(ref.lng),
            "lat": float(ref.lat),
        }
        for _, ref in scored[:limit]
    ]


transit_disruption_engines: CityEnginePool[TransitDisruptionEngine] = CityEnginePool(
    TransitDisruptionEngine
)

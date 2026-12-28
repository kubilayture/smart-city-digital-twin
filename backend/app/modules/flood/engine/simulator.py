"""Per-city isolated urban flash flood & drainage overflow simulator."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from app.cities.registry import DEFAULT_CITY_SLUG, city_registry
from app.core.city_pool import CityEnginePool
from app.modules.flood.engine.runoff import compute_basin_inundation


class FloodSimulationEngine:
    """Evaluates SCS-CN rainfall runoff and basin ponding per registered CityPack."""

    def __init__(self, city_slug: str = DEFAULT_CITY_SLUG) -> None:
        self.city_slug = city_registry.normalize_slug(city_slug)
        self._last_result: dict[str, Any] | None = None

    def _basin_catalog(self) -> list[dict[str, Any]]:
        pack = city_registry.get(self.city_slug)
        basins = [dict(b) for b in (pack.hazard_profile.get("flood_basins") or [])]
        if basins:
            return basins
        # Deterministic fallback for future cities without explicit basin catalog
        return [
            {
                "id": f"fl-{self.city_slug}-{pilot.slug}",
                "name": f"{pilot.name} Merkez Alt Geçit & Drenaj Havzası",
                "district_slug": pilot.slug,
                "basin_type": "underpass",
                "lng": float(pilot.camera.lng),
                "lat": float(pilot.camera.lat),
                "drainage_cap_mmh": 24.0,
                "curve_number": 91,
                "impervious_pct": 88,
                "population_exposed": 22000,
                "radius_m": 900,
                "road_keywords": [pilot.slug],
                "substation_keywords": [pilot.slug],
            }
            for pilot in pack.pilots[:3]
        ]

    def simulate(
        self,
        *,
        rain_mm_per_hour: float,
        duration_hours: float,
        couple_infrastructure: bool = True,
        source_label: str = "Manuel Yağış Senaryosu",
        coupled_actions: list[str] | None = None,
    ) -> dict[str, Any]:
        rate = round(max(5.0, min(140.0, float(rain_mm_per_hour))), 1)
        dur = round(max(0.5, min(12.0, float(duration_hours))), 1)

        basins = [
            compute_basin_inundation(b, rain_mm_per_hour=rate, duration_hours=dur)
            for b in self._basin_catalog()
        ]
        basins.sort(key=lambda b: (b["water_depth_m"], b["affected_population"]), reverse=True)

        flooded = [b for b in basins if b["water_depth_m"] >= 0.12]
        closed_underpasses = [b for b in basins if b["road_closed"]]
        risky_subs = [b for b in basins if b["substation_at_risk"]]
        max_depth = basins[0]["water_depth_m"] if basins else 0.0
        total_pop = sum(b["affected_population"] for b in basins)

        self._last_result = {
            "active": True,
            "event": {
                "rain_mm_per_hour": rate,
                "duration_hours": dur,
                "total_rain_mm": round(rate * dur, 1),
                "source_label": source_label,
                "couple_infrastructure": couple_infrastructure,
                "coupled_actions": list(coupled_actions or []),
                "simulated_at": datetime.now(UTC).isoformat(),
            },
            "basins": basins,
            "summary": {
                "total_basins": len(basins),
                "flooded_basins_count": len(flooded),
                "closed_underpasses_count": len(closed_underpasses),
                "substation_risk_count": len(risky_subs),
                "max_water_depth_m": max_depth,
                "affected_population": total_pop,
                "total_rain_mm": round(rate * dur, 1),
            },
        }
        return self.get_status()

    def reset(self) -> dict[str, Any]:
        self._last_result = None
        return self.get_status()

    def get_status(self) -> dict[str, Any]:
        if self._last_result is not None:
            return {"city": self.city_slug, **self._last_result}
        idle = [
            compute_basin_inundation(b, rain_mm_per_hour=0.0, duration_hours=1.0)
            for b in self._basin_catalog()
        ]
        return {
            "city": self.city_slug,
            "active": False,
            "event": None,
            "basins": idle,
            "summary": {
                "total_basins": len(idle),
                "flooded_basins_count": 0,
                "closed_underpasses_count": 0,
                "substation_risk_count": 0,
                "max_water_depth_m": 0.0,
                "affected_population": 0,
                "total_rain_mm": 0.0,
            },
        }


flood_engines: CityEnginePool[FloodSimulationEngine] = CityEnginePool(FloodSimulationEngine)

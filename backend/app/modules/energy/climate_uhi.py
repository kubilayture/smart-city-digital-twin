"""City-agnostic Urban Heat Island (UHI) & Green Corridor / Cool Roof / Solar PV simulator."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from app.cities.registry import DEFAULT_CITY_SLUG, city_registry
from app.core.city_pool import CityEnginePool

INTERVENTION_SPECS: dict[str, dict[str, Any]] = {
    "urban_park": {
        "label": "Kent Parkı & Yeşil Koridor",
        "radius_m": 950,
        "cooling_c": 1.6,
        "solar_mw": 0.0,
        "hvac_relief_mw": 2.4,
        "annual_mwh_saved": 4_200,
        "annual_co2_tons": 1_850,
        "cost_m_tl": 38.0,
        "hex": "#10b981",
    },
    "cool_roof": {
        "label": "Soğuk Yansıtıcı Çatı Kümesi",
        "radius_m": 820,
        "cooling_c": 1.1,
        "solar_mw": 0.0,
        "hvac_relief_mw": 1.9,
        "annual_mwh_saved": 3_400,
        "annual_co2_tons": 1_490,
        "cost_m_tl": 22.0,
        "hex": "#38bdf8",
    },
    "solar_pv": {
        "label": "Kamu Binası Çatı GES (Solar PV)",
        "radius_m": 760,
        "cooling_c": 0.5,
        "solar_mw": 5.2,
        "hvac_relief_mw": 0.8,
        "annual_mwh_saved": 8_100,
        "annual_co2_tons": 3_560,
        "cost_m_tl": 62.0,
        "hex": "#f59e0b",
    },
}


class ClimateUhiEngine:
    """Tracks UHI heat anomalies and placed green/solar interventions per city."""

    def __init__(self, city_slug: str = DEFAULT_CITY_SLUG) -> None:
        self.city_slug = city_registry.normalize_slug(city_slug)
        self._interventions: list[dict[str, Any]] = []
        self._ambient_temp_c: float = 26.0
        self._solar_wm2: float = 520.0

    def update_weather_context(self, ambient_temp_c: float, solar_wm2: float) -> None:
        self._ambient_temp_c = round(float(ambient_temp_c), 1)
        self._solar_wm2 = round(max(80.0, float(solar_wm2)), 1)

    def _build_heat_zones(self, energy_engine: Any) -> list[dict[str, Any]]:
        """Synthesize urban heat island hotspots from dense energy/substation clusters."""
        nodes = energy_engine.find_entities(entity_type="main_substation") if energy_engine.is_initialized else []
        seen_districts: set[str] = set()
        zones: list[dict[str, Any]] = []
        for idx, ref in enumerate(nodes[:14]):
            if ref.lng is None or ref.lat is None:
                continue
            d_slug = ref.district_slug or f"zone-{idx}"
            if d_slug in seen_districts and len(nodes) > 8:
                continue
            seen_districts.add(d_slug)

            base_anom = round(2.4 + ((idx * 7) % 11) * 0.34, 2)
            # Compute local cooling from nearby placed interventions
            local_cool = 0.0
            for iv in self._interventions:
                dist_deg = ((float(ref.lng) - iv["lng"]) ** 2 + (float(ref.lat) - iv["lat"]) ** 2) ** 0.5
                if dist_deg <= 0.032:
                    weight = max(0.25, 1.0 - dist_deg / 0.035)
                    local_cool += iv["cooling_c"] * weight

            eff_anom = round(max(0.6, base_anom - local_cool), 2)
            surface_temp = round(self._ambient_temp_c + eff_anom, 1)
            zones.append(
                {
                    "id": f"uhi-{d_slug}-{idx}",
                    "name": ref.name,
                    "district_slug": d_slug,
                    "lng": float(ref.lng),
                    "lat": float(ref.lat),
                    "base_anomaly_c": base_anom,
                    "effective_anomaly_c": eff_anom,
                    "cooling_applied_c": round(base_anom - eff_anom, 2),
                    "surface_temp_c": surface_temp,
                    "radius_m": 1150,
                }
            )
        zones.sort(key=lambda z: z["effective_anomaly_c"], reverse=True)
        return zones

    def add_intervention(
        self,
        *,
        lng: float,
        lat: float,
        intervention_type: str,
        name: str | None = None,
    ) -> dict[str, Any]:
        itype = intervention_type if intervention_type in INTERVENTION_SPECS else "solar_pv"
        spec = INTERVENTION_SPECS[itype]
        solar_factor = min(1.35, max(0.65, self._solar_wm2 / 500.0))
        solar_mw = round(float(spec["solar_mw"]) * solar_factor, 2)
        hvac_mw = float(spec["hvac_relief_mw"])
        item = {
            "id": f"uhi-iv-{uuid.uuid4().hex[:8]}",
            "type": itype,
            "label": spec["label"],
            "name": name or f"{spec['label']} #{len(self._interventions) + 1}",
            "lng": round(float(lng), 5),
            "lat": round(float(lat), 5),
            "radius_m": int(spec["radius_m"]),
            "cooling_c": float(spec["cooling_c"]),
            "solar_mw": solar_mw,
            "hvac_relief_mw": hvac_mw,
            "total_relief_mw": round(solar_mw + hvac_mw, 2),
            "annual_mwh_saved": int(spec["annual_mwh_saved"]),
            "annual_co2_tons": int(spec["annual_co2_tons"]),
            "cost_m_tl": float(spec["cost_m_tl"]),
            "hex": spec["hex"],
            "placed_at": datetime.now(UTC).isoformat(),
        }
        self._interventions.append(item)
        return item

    def reset(self) -> None:
        self._interventions = []

    def get_status(self, energy_engine: Any) -> dict[str, Any]:
        zones = self._build_heat_zones(energy_engine)
        total_solar_mw = round(sum(i["solar_mw"] for i in self._interventions), 2)
        total_hvac_mw = round(sum(i["hvac_relief_mw"] for i in self._interventions), 2)
        total_relief_mw = round(total_solar_mw + total_hvac_mw, 2)
        total_mwh = sum(i["annual_mwh_saved"] for i in self._interventions)
        total_co2 = sum(i["annual_co2_tons"] for i in self._interventions)
        total_cost = round(sum(i["cost_m_tl"] for i in self._interventions), 1)
        # ~3.6 TL/kWh commercial electricity tariff -> M TL/year
        annual_savings_m_tl = round((total_mwh * 3600.0) / 1_000_000.0, 2)
        avg_cooling = round(
            sum(z["cooling_applied_c"] for z in zones) / max(1, len(zones)), 2
        )
        max_anom = zones[0]["effective_anomaly_c"] if zones else 0.0

        return {
            "city": self.city_slug,
            "active": len(self._interventions) > 0,
            "ambient_temp_c": self._ambient_temp_c,
            "solar_radiation_wm2": self._solar_wm2,
            "intervention_catalog": [
                {"type": k, **v} for k, v in INTERVENTION_SPECS.items()
            ],
            "heat_zones": zones,
            "interventions": list(self._interventions),
            "summary": {
                "interventions_count": len(self._interventions),
                "max_uhi_anomaly_c": max_anom,
                "avg_cooling_c": avg_cooling,
                "solar_generated_mw": total_solar_mw,
                "hvac_relief_mw": total_hvac_mw,
                "total_grid_relief_mw": total_relief_mw,
                "annual_mwh_saved": total_mwh,
                "annual_co2_tons": total_co2,
                "annual_savings_m_tl": annual_savings_m_tl,
                "total_capex_m_tl": total_cost,
            },
        }


climate_uhi_engines: CityEnginePool[ClimateUhiEngine] = CityEnginePool(ClimateUhiEngine)


async def get_climate_status_for_runtime(runtime: Any) -> dict[str, Any]:
    from app.ingestion.weather_feed import fetch_city_weather

    eng = climate_uhi_engines.get(runtime.city_slug)
    weather = await fetch_city_weather(runtime.city_slug, force_refresh=False)
    eng.update_weather_context(
        float(weather.get("temperature_c") or 24.0),
        float(weather.get("solar_radiation_wm2") or 480.0),
    )
    return eng.get_status(runtime.energy)


async def apply_climate_intervention(
    runtime: Any, *, lng: float, lat: float, intervention_type: str, name: str | None = None
) -> dict[str, Any]:
    async with runtime.lock:
        eng = climate_uhi_engines.get(runtime.city_slug)
        eng.add_intervention(lng=lng, lat=lat, intervention_type=intervention_type, name=name)
        status = eng.get_status(runtime.energy)
        relief_mw = float(status["summary"]["total_grid_relief_mw"])
        if runtime.energy.is_initialized and relief_mw > 0:
            next_mult = max(0.75, round(1.0 - min(0.22, relief_mw / 160.0), 2))
            runtime.energy.set_peak_load(next_mult)
            await runtime.energy.sync_state_to_redis()
        return status


async def reset_climate_for_runtime(runtime: Any) -> dict[str, Any]:
    async with runtime.lock:
        eng = climate_uhi_engines.get(runtime.city_slug)
        eng.reset()
        if runtime.energy.is_initialized:
            runtime.energy.set_peak_load(1.0)
            await runtime.energy.sync_state_to_redis()
        return eng.get_status(runtime.energy)

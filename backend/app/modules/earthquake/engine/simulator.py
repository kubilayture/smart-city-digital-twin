"""City-agnostic earthquake shaking, building damage & AFAD assembly area simulator."""

from __future__ import annotations

import json
import math
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.cities.registry import DEFAULT_CITY_SLUG, city_registry
from app.core.city_pool import CityEnginePool
from app.core.models import District
from app.modules.earthquake.engine.gmpe import (
    compute_pga_g,
    estimate_damage_rates,
    haversine_km,
    mmi_roman_and_meta,
    pga_to_mmi,
)


def _extract_centroid(geom_json: str | None, fallback: tuple[float, float]) -> tuple[float, float]:
    if not geom_json:
        return fallback
    try:
        parsed = json.loads(geom_json)
        coords = parsed.get("coordinates")
        gtype = parsed.get("type")
        pts: list[tuple[float, float]] = []
        if gtype == "Polygon" and coords:
            pts = [(float(p[0]), float(p[1])) for p in coords[0] if len(p) >= 2]
        elif gtype == "MultiPolygon" and coords:
            ring = max((poly[0] for poly in coords if poly and poly[0]), key=len, default=[])
            pts = [(float(p[0]), float(p[1])) for p in ring if len(p) >= 2]
        if pts:
            lng = sum(p[0] for p in pts) / len(pts)
            lat = sum(p[1] for p in pts) / len(pts)
            return (round(lng, 5), round(lat, 5))
    except Exception:
        pass
    return fallback


class EarthquakeSimulationEngine:
    """Isolated per-city GMPE seismic intensity, debris, and assembly area solver."""

    def __init__(self, city_slug: str = DEFAULT_CITY_SLUG) -> None:
        self.city_slug = city_registry.normalize_slug(city_slug)
        self.is_initialized = False
        self._districts: list[dict[str, Any]] = []
        self._active_event: dict[str, Any] | None = None
        self._last_result: dict[str, Any] | None = None

    async def initialize(self, db: AsyncSession, force: bool = False) -> None:
        if self.is_initialized and not force:
            return
        from geoalchemy2.functions import ST_AsGeoJSON

        pack = city_registry.get(self.city_slug)
        fallback_center = (float(pack.camera.lng), float(pack.camera.lat))
        rows = (
            await db.execute(
                select(
                    District.slug,
                    District.name,
                    District.population,
                    ST_AsGeoJSON(District.geom).label("geom_json"),
                ).where(District.city_slug == self.city_slug)
            )
        ).all()

        loaded: list[dict[str, Any]] = []
        for slug, name, population, geom_json in rows:
            lng, lat = _extract_centroid(geom_json, fallback_center)
            loaded.append(
                {
                    "slug": str(slug),
                    "name": str(name),
                    "population": int(population or 0),
                    "lng": lng,
                    "lat": lat,
                }
            )
        self._districts = loaded
        self.is_initialized = True

    def _hazard_profile(self) -> dict[str, Any]:
        pack = city_registry.get(self.city_slug)
        return dict(pack.hazard_profile or {})

    def list_presets(self) -> list[dict[str, Any]]:
        profile = self._hazard_profile()
        presets = list(profile.get("fault_scenarios") or [])
        if presets:
            return presets
        pack = city_registry.get(self.city_slug)
        return [
            {
                "id": f"{self.city_slug}-local-fault",
                "name": f"{pack.name} Bölgesel Fay Senaryosu",
                "short_label": f"{pack.name} M6.8",
                "description": f"{pack.name} merkez yakınında örnek bölgesel kırılma senaryosu.",
                "lng": round(float(pack.camera.lng) - 0.12, 4),
                "lat": round(float(pack.camera.lat) - 0.14, 4),
                "default_magnitude": 6.8,
                "default_depth_km": 11.0,
                "length_km": 32.0,
            }
        ]

    def _assembly_catalog(self) -> list[dict[str, Any]]:
        profile = self._hazard_profile()
        areas = [dict(a) for a in (profile.get("assembly_areas") or [])]
        if areas:
            return areas
        # Deterministic fallback for future cities without explicit catalog
        return [
            {
                "id": f"afad-{self.city_slug}-{idx}",
                "name": f"{d['name']} Merkez Toplanma Alanı",
                "district_slug": d["slug"],
                "lng": d["lng"],
                "lat": d["lat"],
                "capacity_people": max(15000, int(d["population"] * 0.16)),
                "area_m2": max(52000, int(d["population"] * 0.55)),
            }
            for idx, d in enumerate(self._districts[:6], start=1)
        ]

    def simulate(
        self,
        *,
        magnitude: float,
        depth_km: float,
        lng: float,
        lat: float,
        scenario_id: str | None = None,
        scenario_name: str | None = None,
        couple_infrastructure: bool = True,
        coupled_actions: list[str] | None = None,
    ) -> dict[str, Any]:
        """Run GMPE shaking, damage fragility, and AFAD assembly area allocation."""
        mag = round(max(4.8, min(8.0, float(magnitude))), 1)
        depth = round(max(4.0, min(40.0, float(depth_km))), 1)
        soil_map: dict[str, float] = dict(self._hazard_profile().get("soil_amplification") or {})

        district_impacts: list[dict[str, Any]] = []
        total_heavy_buildings = 0
        total_moderate_buildings = 0
        total_displaced = 0
        total_estimated_er_need = 0

        for d in self._districts:
            dist_km = haversine_km(lng, lat, d["lng"], d["lat"])
            soil = float(soil_map.get(d["slug"], 1.08))
            pga = compute_pga_g(mag, dist_km, depth, soil)
            mmi = pga_to_mmi(pga)
            meta = mmi_roman_and_meta(mmi)
            rates = estimate_damage_rates(pga, soil)

            pop = int(d["population"])
            est_buildings = max(800, int(round(pop / 18.5)))
            heavy_b = int(round(est_buildings * (rates["heavy_damage_pct"] / 100.0)))
            mod_b = int(round(est_buildings * (rates["moderate_damage_pct"] / 100.0)))
            displaced = int(round(pop * (rates["displaced_pct"] / 100.0)))
            er_need = int(round(heavy_b * 0.22 + mod_b * 0.03))

            total_heavy_buildings += heavy_b
            total_moderate_buildings += mod_b
            total_displaced += displaced
            total_estimated_er_need += er_need

            district_impacts.append(
                {
                    "district_slug": d["slug"],
                    "name": d["name"],
                    "lng": d["lng"],
                    "lat": d["lat"],
                    "population": pop,
                    "distance_km": round(dist_km, 1),
                    "soil_amplification": round(soil, 2),
                    "pga_g": pga,
                    "mmi": mmi,
                    "mmi_roman": meta["roman"],
                    "intensity_label": meta["label"],
                    "severity": meta["severity"],
                    "hex": meta["hex"],
                    "heavy_damaged_buildings": heavy_b,
                    "moderate_damaged_buildings": mod_b,
                    "displaced_population": displaced,
                    "debris_blockage_prob": rates["debris_blockage_prob"],
                    "estimated_er_patients": er_need,
                }
            )

        district_impacts.sort(key=lambda x: (x["mmi"], x["displaced_population"]), reverse=True)

        # Allocate displaced population to nearest AFAD assembly areas
        assembly_areas = [
            {**a, "assigned_people": 0, "source_districts": []}
            for a in self._assembly_catalog()
        ]
        if assembly_areas:
            for d_imp in district_impacts:
                if d_imp["displaced_population"] <= 0:
                    continue
                nearest = min(
                    assembly_areas,
                    key=lambda a: haversine_km(d_imp["lng"], d_imp["lat"], a["lng"], a["lat"]),
                )
                nearest["assigned_people"] += int(d_imp["displaced_population"])
                if len(nearest["source_districts"]) < 4:
                    nearest["source_districts"].append(d_imp["name"])

        assembly_results: list[dict[str, Any]] = []
        total_assembly_cap = 0
        total_assembly_deficit = 0
        for a in assembly_areas:
            cap = max(1, int(a["capacity_people"]))
            assigned = int(a["assigned_people"])
            occ_pct = round((assigned / cap) * 100.0, 1)
            deficit = max(0, assigned - cap)
            total_assembly_cap += cap
            total_assembly_deficit += deficit
            status = "overloaded" if occ_pct > 100.0 else "busy" if occ_pct >= 75.0 else "available"
            assembly_results.append(
                {
                    "id": a["id"],
                    "name": a["name"],
                    "district_slug": a["district_slug"],
                    "lng": float(a["lng"]),
                    "lat": float(a["lat"]),
                    "capacity_people": cap,
                    "area_m2": int(a.get("area_m2") or cap * 3.5),
                    "assigned_people": assigned,
                    "occupancy_pct": occ_pct,
                    "deficit_people": deficit,
                    "status": status,
                    "source_districts": a["source_districts"],
                }
            )
        assembly_results.sort(key=lambda x: x["occupancy_pct"], reverse=True)

        max_mmi = district_impacts[0]["mmi"] if district_impacts else 0.0
        max_pga = max((d["pga_g"] for d in district_impacts), default=0.0)
        high_debris_districts = sum(1 for d in district_impacts if d["debris_blockage_prob"] >= 0.45)

        wave_rings = [
            {"label": "P-Dalgası (Yüksek Şiddet)", "radius_m": int(round(10_000 * math.pow(1.45, mag - 5.5))), "color": [239, 68, 68]},
            {"label": "S-Dalgası (Güçlü Sarsıntı)", "radius_m": int(round(22_000 * math.pow(1.45, mag - 5.5))), "color": [249, 115, 22]},
            {"label": "Hissedilen Alan", "radius_m": int(round(38_000 * math.pow(1.45, mag - 5.5))), "color": [245, 158, 11]},
        ]

        self._active_event = {
            "scenario_id": scenario_id,
            "scenario_name": scenario_name or f"M{mag:.1f} Deprem Senaryosu",
            "magnitude": mag,
            "depth_km": depth,
            "lng": round(float(lng), 5),
            "lat": round(float(lat), 5),
            "couple_infrastructure": couple_infrastructure,
            "coupled_actions": list(coupled_actions or []),
            "simulated_at": datetime.now(UTC).isoformat(),
        }
        self._last_result = {
            "active": True,
            "event": self._active_event,
            "wave_rings": wave_rings,
            "district_impacts": district_impacts,
            "assembly_areas": assembly_results,
            "summary": {
                "max_mmi": max_mmi,
                "max_mmi_roman": mmi_roman_and_meta(max_mmi)["roman"],
                "max_pga_g": round(max_pga, 3),
                "heavy_damaged_buildings": total_heavy_buildings,
                "moderate_damaged_buildings": total_moderate_buildings,
                "displaced_population": total_displaced,
                "estimated_er_patients": total_estimated_er_need,
                "high_debris_districts": high_debris_districts,
                "total_assembly_capacity": total_assembly_cap,
                "assembly_deficit_people": total_assembly_deficit,
                "overloaded_assembly_count": sum(1 for a in assembly_results if a["status"] == "overloaded"),
            },
        }
        return self.get_status()

    def reset(self) -> dict[str, Any]:
        self._active_event = None
        self._last_result = None
        return self.get_status()

    def get_status(self) -> dict[str, Any]:
        presets = self.list_presets()
        if self._last_result is not None:
            return {"city": self.city_slug, "presets": presets, **self._last_result}
        idle_assemblies = [
            {
                "id": a["id"],
                "name": a["name"],
                "district_slug": a["district_slug"],
                "lng": float(a["lng"]),
                "lat": float(a["lat"]),
                "capacity_people": int(a["capacity_people"]),
                "area_m2": int(a.get("area_m2") or int(a["capacity_people"]) * 3.5),
                "assigned_people": 0,
                "occupancy_pct": 0.0,
                "deficit_people": 0,
                "status": "available",
                "source_districts": [],
            }
            for a in self._assembly_catalog()
        ]
        return {
            "city": self.city_slug,
            "active": False,
            "presets": presets,
            "event": None,
            "wave_rings": [],
            "district_impacts": [],
            "assembly_areas": idle_assemblies,
            "summary": {
                "max_mmi": 0.0,
                "max_mmi_roman": "—",
                "max_pga_g": 0.0,
                "heavy_damaged_buildings": 0,
                "moderate_damaged_buildings": 0,
                "displaced_population": 0,
                "estimated_er_patients": 0,
                "high_debris_districts": 0,
                "total_assembly_capacity": sum(a["capacity_people"] for a in idle_assemblies),
                "assembly_deficit_people": 0,
                "overloaded_assembly_count": 0,
            },
        }


earthquake_engines: CityEnginePool[EarthquakeSimulationEngine] = CityEnginePool(
    EarthquakeSimulationEngine
)

"""Unit tests for GMPE seismic attenuation, fragility damage & assembly area allocation."""

from __future__ import annotations

from app.cities.registry import city_registry
from app.modules.earthquake.engine.gmpe import (
    compute_pga_g,
    estimate_damage_rates,
    pga_to_mmi,
)
from app.modules.earthquake.engine.simulator import EarthquakeSimulationEngine


def test_gmpe_attenuation_increases_with_magnitude_and_soil_and_decays_with_distance() -> None:
    pga_near = compute_pga_g(7.2, 12.0, 11.0, 1.0)
    pga_far = compute_pga_g(7.2, 55.0, 11.0, 1.0)
    pga_soft = compute_pga_g(7.2, 12.0, 11.0, 1.42)
    pga_small = compute_pga_g(5.5, 12.0, 11.0, 1.0)

    assert pga_near > pga_far > 0
    assert pga_soft > pga_near
    assert pga_near > pga_small
    assert pga_to_mmi(pga_soft) > pga_to_mmi(pga_far)


def test_fragility_damage_monotone_in_pga() -> None:
    low = estimate_damage_rates(0.08, 1.0)
    high = estimate_damage_rates(0.55, 1.35)
    assert high["heavy_damage_pct"] > low["heavy_damage_pct"]
    assert high["displaced_pct"] > low["displaced_pct"]
    assert high["debris_blockage_prob"] > low["debris_blockage_prob"]


def test_earthquake_engine_allocates_assembly_areas_for_istanbul_and_ankara() -> None:
    city_registry.discover()
    for slug in ("istanbul", "ankara"):
        eng = EarthquakeSimulationEngine(slug)
        eng._districts = [
            {"slug": "p1", "name": "Merkez", "population": 420_000, "lng": eng.list_presets()[0]["lng"] + 0.05, "lat": eng.list_presets()[0]["lat"] + 0.06},
            {"slug": "p2", "name": "Kuzey", "population": 250_000, "lng": eng.list_presets()[0]["lng"] + 0.25, "lat": eng.list_presets()[0]["lat"] + 0.28},
        ]
        eng.is_initialized = True
        preset = eng.list_presets()[0]
        res = eng.simulate(
            magnitude=preset["default_magnitude"],
            depth_km=preset["default_depth_km"],
            lng=preset["lng"],
            lat=preset["lat"],
            scenario_id=preset["id"],
            scenario_name=preset["name"],
        )
        assert res["active"] is True
        assert res["summary"]["max_mmi"] >= 5.5
        assert res["summary"]["displaced_population"] > 0
        assert len(res["assembly_areas"]) >= 6
        assert sum(a["assigned_people"] for a in res["assembly_areas"]) == res["summary"]["displaced_population"]

        reset = eng.reset()
        assert reset["active"] is False
        assert reset["summary"]["displaced_population"] == 0

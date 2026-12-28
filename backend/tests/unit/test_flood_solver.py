"""Unit tests for SCS-CN urban flash flood runoff & basin inundation solver."""

from __future__ import annotations

from app.cities.registry import city_registry
from app.modules.flood.engine.runoff import compute_basin_inundation, scs_cn_runoff_mm
from app.modules.flood.engine.simulator import FloodSimulationEngine


def test_scs_cn_runoff_behavior() -> None:
    assert scs_cn_runoff_mm(2.0, 80.0) == 0.0
    q_low_cn = scs_cn_runoff_mm(80.0, 75.0)
    q_high_cn = scs_cn_runoff_mm(80.0, 94.0)
    assert q_high_cn > q_low_cn > 0.0
    assert q_high_cn <= 80.0


def test_flood_engine_triggers_underpass_closures_and_resets_cleanly() -> None:
    city_registry.discover()
    for slug in ("istanbul", "ankara"):
        eng = FloodSimulationEngine(slug)
        dry = eng.simulate(rain_mm_per_hour=10.0, duration_hours=1.0)
        heavy = eng.simulate(rain_mm_per_hour=65.0, duration_hours=3.0)

        assert heavy["active"] is True
        assert heavy["summary"]["max_water_depth_m"] > dry["summary"]["max_water_depth_m"]
        assert heavy["summary"]["closed_underpasses_count"] >= 1
        assert heavy["summary"]["affected_population"] > 0

        cleared = eng.reset()
        assert cleared["active"] is False
        assert cleared["summary"]["flooded_basins_count"] == 0


def test_underpass_accumulates_deeper_water_than_coastal() -> None:
    base = {"id": "b1", "name": "Test", "district_slug": "d1", "lng": 29.0, "lat": 41.0, "drainage_cap_mmh": 22.0, "curve_number": 92, "impervious_pct": 90, "population_exposed": 20000}
    up = compute_basin_inundation({**base, "basin_type": "underpass"}, rain_mm_per_hour=55.0, duration_hours=2.5)
    coast = compute_basin_inundation({**base, "basin_type": "coastal_lowland"}, rain_mm_per_hour=55.0, duration_hours=2.5)
    assert up["water_depth_m"] > coast["water_depth_m"]
    assert up["road_closed"] is True

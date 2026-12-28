"""Unit tests for Drought Day-Zero, Transit Disruption, Climate UHI & Budget ROI engines."""

from __future__ import annotations

from app.cities.registry import city_registry
from app.modules.energy.climate_uhi import ClimateUhiEngine
from app.modules.traffic.transit_disruption import TransitDisruptionEngine
from app.modules.water.drought import project_drought_scenario


def test_drought_policies_gain_days_and_save_water() -> None:
    dams = [
        {"name": "Ömerli", "capacity_hm3": 235.0, "fill_pct": 58.0, "daily_supply_m3": 720_000},
        {"name": "Terkos", "capacity_hm3": 162.0, "fill_pct": 62.0, "daily_supply_m3": 520_000},
    ]
    res = project_drought_scenario(
        city_slug="istanbul",
        city_name="İstanbul",
        dams=dams,
        hydrology={"past_7d_rain_mm": 3.0, "next_7d_rain_mm": 2.0, "total_14d_et0_mm": 42.0, "net_balance_mm": -37.0},
        horizon_days=180,
        rainfall_anomaly_pct=-45.0,
        temp_anomaly_c=2.5,
        leak_reduction_enabled=True,
        night_prv_enabled=True,
        irrigation_ban_enabled=True,
        tiered_tariff_enabled=True,
    )
    assert res["summary"]["policy_savings_pct"] == 24.0
    assert res["summary"]["final_mitigated_pct"] > res["summary"]["final_baseline_pct"]
    assert res["summary"]["days_gained"] > 0
    assert res["summary"]["saved_water_hm3"] > 0
    assert len(res["series"]) >= 10


def test_transit_disruption_computes_modal_shift_and_buses_for_both_cities() -> None:
    city_registry.discover()
    for slug in ("istanbul", "ankara"):
        eng = TransitDisruptionEngine(slug)
        lines = eng.list_lines()
        assert len(lines) >= 2
        res = eng.simulate(line_id=lines[0]["id"], duration_minutes=90, mode_shift_auto_pct=45.0)
        assert res["active"] is True
        assert res["summary"]["displaced_passengers"] > 10_000
        assert res["summary"]["injected_vehicles_vph"] > 1_000
        assert res["summary"]["required_shuttle_buses"] >= 10
        assert len(res["station_hotspots"]) >= 2
        assert eng.reset()["active"] is False


def test_climate_uhi_interventions_cool_and_generate_grid_relief() -> None:
    class _FakeEnergy:
        is_initialized = False

        def find_entities(self, **_kwargs):
            return []

    eng = ClimateUhiEngine("ankara")
    eng.update_weather_context(34.5, 650.0)
    eng.add_intervention(lng=32.85, lat=39.92, intervention_type="urban_park")
    eng.add_intervention(lng=32.86, lat=39.93, intervention_type="solar_pv")
    status = eng.get_status(_FakeEnergy())
    assert status["active"] is True
    assert status["summary"]["interventions_count"] == 2
    assert status["summary"]["solar_generated_mw"] > 4.0
    assert status["summary"]["total_grid_relief_mw"] > 7.0
    assert status["summary"]["annual_co2_tons"] > 4000
    eng.reset()
    assert eng.get_status(_FakeEnergy())["active"] is False

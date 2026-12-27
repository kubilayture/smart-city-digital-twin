"""API JSON Contract Characterization Tests for Istanbul & Ankara (Phase B0).

Locks exact response keys, summary schemas, and nested shapes across all live
API endpoints before and after refactoring to guarantee zero breaking changes.

Run inside backend container:
    docker compose exec -T backend pytest -q tests/test_characterization.py
"""

from __future__ import annotations

import json
import urllib.request
from typing import Any

import pytest

BASE_URL = "http://localhost:8000/api/v1"
CITIES = ("istanbul", "ankara")
META_KEYS = {"lod", "bbox", "state_version", "total_entities", "returned_entities", "culled_ratio_pct"}


def _get(path: str) -> dict[str, Any]:
    with urllib.request.urlopen(f"{BASE_URL}{path}", timeout=15) as resp:
        assert resp.status == 200
        return json.loads(resp.read().decode("utf-8"))


def _post(path: str, payload: dict[str, Any]) -> dict[str, Any]:
    req = urllib.request.Request(
        f"{BASE_URL}{path}",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        assert resp.status in (200, 201)
        return json.loads(resp.read().decode("utf-8"))


@pytest.mark.parametrize("city", CITIES)
def test_water_network_and_dams_contract(city: str) -> None:
    net = _get(f"/water/network?city={city}")
    assert {
        "affected_facilities", "affected_neighborhood_geojson", "affected_neighborhoods",
        "affected_streets", "city", "district", "edges", "meta", "nodes", "summary",
    }.issubset(net.keys())
    assert net["city"] == city and len(net["nodes"]) > 0 and len(net["edges"]) > 0
    assert {
        "affected_hospitals_count", "affected_neighborhoods_count", "affected_pipes",
        "affected_population", "affected_schools_count", "affected_streets_count",
        "avg_pressure_bar", "burst_pipes", "closed_valves", "flow_loss_ls",
        "throttled_valves", "total_nodes", "total_pipes", "total_valves",
    }.issubset(net["summary"].keys())
    assert META_KEYS.issubset(net["meta"].keys())

    dams = _get(f"/water/dams?city={city}")
    assert {"city", "current_volume_mcm", "daily_supply_m3", "dams", "total_capacity_mcm", "weighted_fill_pct"}.issubset(
        dams.keys()
    )
    assert dams["city"] == city and len(dams["dams"]) > 0


@pytest.mark.parametrize("city", CITIES)
def test_traffic_and_energy_network_contracts(city: str) -> None:
    traffic = _get(f"/traffic/network?city={city}")
    assert {
        "active_incidents", "city", "demand_multiplier", "district", "diversion_routes",
        "edges", "gridlocked_streets", "meta", "nodes", "summary", "transit_lines",
    }.issubset(traffic.keys())
    assert traffic["city"] == city and len(traffic["edges"]) > 0
    assert {
        "active_incidents_count", "affected_neighborhoods_count", "avg_speed_kmh",
        "baseline_avg_speed_kmh", "congested_roads_count", "congestion_index",
        "diverted_vehicles_vph", "gridlocked_roads_count", "total_delay_vehicle_hours", "total_roads",
    }.issubset(traffic["summary"].keys())

    energy = _get(f"/energy/network?city={city}")
    assert {
        "affected_facilities", "affected_neighborhood_geojson", "affected_neighborhoods",
        "auto_load_transfer", "city", "district", "edges", "generation_mix",
        "load_multiplier", "load_transfers", "meta", "nodes", "summary",
    }.issubset(energy.keys())
    assert energy["city"] == city and len(energy["nodes"]) > 0
    assert {
        "active_transfers_count", "affected_hospitals_count", "affected_population",
        "affected_schools_count", "avg_utilization_pct", "backup_powered_count",
        "blackout_neighborhoods_count", "faulted_count", "overloaded_count", "shed_mw",
        "total_capacity_mw", "total_load_mw", "total_nodes", "total_substations", "total_transformers",
    }.issubset(energy["summary"].keys())


@pytest.mark.parametrize("city", CITIES)
def test_health_and_education_network_contracts(city: str) -> None:
    health = _get(f"/health/network?city={city}")
    assert {
        "active_isochrone", "ambulance_speed_kmh", "city", "congestion_index", "district",
        "diversion_arcs", "facilities", "meta", "summary", "traffic_avg_speed_kmh",
        "traffic_baseline_speed_kmh", "traffic_speed_factor",
    }.issubset(health.keys())
    assert health["city"] == city and len(health["facilities"]) > 0
    assert {
        "active_diversions_count", "avg_ambulance_eta_min", "avg_er_occupancy_pct",
        "avg_icu_occupancy_pct", "critical_hospitals_count", "diverting_hospitals_count",
        "free_er_beds", "total_diverted_patients", "total_er_beds", "total_facilities", "total_hospitals",
    }.issubset(health["summary"].keys())

    edu = _get(f"/education/network?city={city}")
    assert {
        "city", "coverage_geojson", "district", "district_stats", "facilities", "meta",
        "placed_facilities", "placement_coverage_geojson", "relief_arcs", "rush_hour_label",
        "rush_hour_mode", "rush_hour_window", "school_traffic_zones",
        "school_traffic_zones_geojson", "summary",
    }.issubset(edu.keys())
    assert edu["city"] == city and len(edu["facilities"]) > 0
    assert {
        "active_shuttle_buses", "avg_students_per_classroom", "libraries_count",
        "overloaded_schools_count", "placed_facilities_count", "school_zone_congestion_added_pct",
        "schools_count", "total_enrolled_students", "total_facilities",
        "total_relieved_students", "universities_count",
    }.issubset(edu["summary"].keys())


@pytest.mark.parametrize("city", CITIES)
def test_cascade_geo_overview_telemetry_alerts_contracts(city: str) -> None:
    status = _get(f"/cascade/status?city={city}")
    assert {
        "active_preset", "affected_hotspots", "cascade_links", "city", "domain_impacts",
        "overall_risk_score", "risk_level", "timeline", "timestamp", "totals",
    }.issubset(status.keys())
    assert status["city"] == city

    presets = _get(f"/cascade/presets?city={city}")
    assert {"city", "presets"}.issubset(presets.keys()) and len(presets["presets"]) >= 2

    districts = _get(f"/geo/districts?city={city}")
    assert {"bbox", "city", "count", "features", "lod", "type"}.issubset(districts.keys())
    assert districts["type"] == "FeatureCollection" and districts["count"] == len(districts["features"]) > 10

    nh = _get(f"/geo/neighborhoods?city={city}")
    assert {"bbox", "city", "count", "district", "features", "lod", "type"}.issubset(nh.keys())
    assert nh["type"] == "FeatureCollection"

    kpis = _get(f"/overview/kpis?city={city}")
    assert {"active_scenario", "city", "city_slug", "modules", "timestamp", "totals"}.issubset(kpis.keys())
    assert kpis["city_slug"] == city
    for mod in ("water", "traffic", "energy", "health", "education"):
        assert {"label", "primary_metric", "unit", "secondary", "status", "trend"}.issubset(kpis["modules"][mod].keys())

    timeline = _get(f"/telemetry/timeline?city={city}")
    assert {"city", "city_name", "count", "frames", "hours"}.issubset(timeline.keys())
    assert timeline["count"] == len(timeline["frames"]) >= 12
    assert {"index", "time", "hour_label", "date_label", "is_observed", "metrics", "domain_scales"}.issubset(
        timeline["frames"][0].keys()
    )

    alerts = _get(f"/alerts?city={city}")
    assert {"alerts", "count", "unacknowledged_count"}.issubset(alerts.keys())
    if alerts["alerts"]:
        assert {
            "id", "city", "severity", "domain", "title", "message",
            "district", "affected_summary", "acknowledged", "created_at",
        }.issubset(alerts["alerts"][0].keys())


@pytest.mark.parametrize("city", CITIES)
def test_live_feeds_and_copilot_contracts(city: str) -> None:
    weather = _get(f"/live/weather?city={city}")
    assert {
        "apparent_c", "cached", "city", "city_name", "fetched_at", "humidity_pct",
        "infra_coupling", "is_live", "observed_at", "precipitation_mm",
        "solar_radiation_wm2", "source", "temperature_c", "weather_code", "weather_label_tr", "wind_kmh",
    }.issubset(weather.keys())
    assert weather["city"] == city and "events" not in weather

    seismic = _get(f"/live/seismic?city={city}")
    assert {"cached", "city", "city_name", "count", "events", "fetched_at", "is_live", "max_magnitude", "source"}.issubset(
        seismic.keys()
    )
    assert seismic["city"] == city

    aqi = _get(f"/live/air-quality?city={city}")
    assert {
        "advisory_tr", "cached", "category_tr", "city", "city_name", "european_aqi",
        "fetched_at", "is_live", "nitrogen_dioxide", "observed_at", "ozone", "pm10", "pm2_5", "source", "tone",
    }.issubset(aqi.keys())
    assert aqi["city"] == city and "events" not in aqi

    hydro = _get(f"/live/hydrology?city={city}")
    assert {
        "basin_label", "cached", "city", "city_name", "days", "fetched_at", "is_live",
        "net_balance_mm", "next_7d_rain_mm", "outlook_tr", "past_7d_rain_mm", "source", "total_14d_et0_mm",
    }.issubset(hydro.keys())
    assert hydro["city"] == city and "events" not in hydro

    brief = _post("/copilot/command", {"prompt": "genel durum brifingi", "city": city})
    assert {
        "actions_executed", "briefing_cards", "city", "focus_camera", "focus_module",
        "intent", "markdown_report", "reply", "suggested_prompts", "timestamp",
    }.issubset(brief.keys())
    assert brief["city"] == city and brief["intent"] == "executive_briefing"
    assert len(brief["briefing_cards"]) >= 4 and len(brief["markdown_report"]) > 40

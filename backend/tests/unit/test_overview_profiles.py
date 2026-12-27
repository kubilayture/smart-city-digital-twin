"""Offline unit tests verifying single-source CityKpiProfile, CityGeographyPolicy & Copilot keys."""

from __future__ import annotations

from pathlib import Path

from app.api.v1.services.overview_service import build_default_modules, get_city_kpi_profile
from app.cities.base import CameraConfig, CityPack, OpenDataConfig
from app.cities.registry import city_registry
from app.worker.simulator import CityTelemetryState


def test_overview_service_and_worker_share_exact_kpi_baselines() -> None:
    city_registry.discover()

    for slug in ("istanbul", "ankara"):
        pack = city_registry.get(slug)
        assert pack.kpi_profile is not None

        api_profile = get_city_kpi_profile(slug)
        api_modules = build_default_modules({}, city_slug=slug)
        worker_state = CityTelemetryState(pack)
        worker_modules = worker_state.baseline_modules()

        # Worker initial values MUST match pack.kpi_profile with zero drift (e.g. 36.1 == 36.1)
        assert worker_state.base_water_flow == api_profile["default_flow_m3s"]
        assert worker_state.base_energy_mw == api_profile["default_mw"]
        assert worker_state.energy_peak_cap_mw == api_profile["peak_cap_mw"]
        assert worker_state.dam_fill_pct == api_profile["default_dam_pct"]
        assert worker_state.base_traffic == api_profile["default_traffic_idx"]
        assert worker_state.base_er == api_profile["default_er_pct"]
        assert worker_state.base_edu == api_profile["default_edu_pct"]

        # Assembled 5-domain module dicts MUST match identically
        assert api_modules == worker_modules

        # Stepping worker preserves canonical module contract
        snap = worker_state.step()
        assert snap["city"] == slug
        assert set(snap["modules"].keys()) == {"water", "traffic", "energy", "health", "education"}


def test_city_geography_policy_prevents_bosphorus_leak_into_ankara() -> None:
    city_registry.discover()
    ist_geo = city_registry.get("istanbul").geography_policy
    ank_geo = city_registry.get("ankara").geography_policy

    assert ist_geo.has_strait_crossing is True
    assert ist_geo.crosses_strait("europe", "asia") is True
    assert ist_geo.crosses_strait("europe", "europe") is False
    assert ist_geo.strait_extra_km == 3.2
    assert ist_geo.strait_overhead_min == 4.5

    assert ank_geo.has_strait_crossing is False
    assert ank_geo.crosses_strait("merkez", "kuzey") is False
    assert ank_geo.crosses_strait("europe", "asia") is False
    assert ank_geo.strait_extra_km == 0.0
    assert ank_geo.strait_overhead_min == 0.0


def test_synthetic_city_pack_scales_kpi_profile_automatically() -> None:
    izmir = CityPack(
        slug="izmir",
        name="İzmir",
        plate_code="35",
        region="Ege",
        population=4_479_525,
        camera=CameraConfig(lng=27.14, lat=38.42, zoom=11.0),
        bbox=[26.2, 37.8, 28.5, 39.4],
        branding={"water_agency": "İZSU"},
        pilots=[],
        open_data=OpenDataConfig(portal_name="İBB", portal_type="static"),
    )
    prof = izmir.resolve_kpi_profile()
    assert 1000.0 < prof.default_mw < 3000.0
    assert 5.0 < prof.default_flow_m3s < 20.0
    worker_state = CityTelemetryState(izmir)
    mods = worker_state.baseline_modules()
    assert mods["water"]["label"] == "Su & İZSU"


def test_copilot_service_uses_correct_domain_summary_keys() -> None:
    copilot_path = Path(__file__).resolve().parents[2] / "app" / "modules" / "copilot" / "service.py"
    src = copilot_path.read_text(encoding="utf-8")
    assert "total_shed_mw" not in src
    assert "total_er_free_beds" not in src
    assert "gridlocked_count" not in src
    assert "shed_mw" in src
    assert "free_er_beds" in src
    assert "gridlocked_roads_count" in src

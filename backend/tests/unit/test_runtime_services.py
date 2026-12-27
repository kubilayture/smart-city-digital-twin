"""Offline unit & concurrency tests for SimulationRegistry, CityRuntime locks, and domain services."""

from __future__ import annotations

import asyncio
import re
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock

import networkx as nx
import pytest

from app.cities.registry import DEFAULT_CITY_SLUG
from app.core.dependencies import resolve_effective_city
from app.core.messaging.alerts import AlertService
from app.core.simulation.runtime import CityRuntime, SimulationRegistry, sim_registry
from app.modules.education import service as education_service
from app.modules.education.engine import EducationSimulationEngine, education_engines
from app.modules.education.schemas import EducationTopology, PlaceFacilityRequest
from app.modules.energy import service as energy_service
from app.modules.energy.engine import EnergySimulationEngine, energy_engines
from app.modules.energy.schemas import EnergyTopology, SubstationFaultRequest
from app.modules.health import service as health_service
from app.modules.health.engine import HealthSimulationEngine, health_engines
from app.modules.health.schemas import HealthTopology, SurgeSimulateRequest
from app.modules.traffic import service as traffic_service
from app.modules.traffic.engine import TrafficSimulationEngine, traffic_engines
from app.modules.traffic.schemas import IncidentSimulateRequest, TrafficTopology
from app.modules.water import service as water_service
from app.modules.water.engine import WaterSimulationEngine, water_engines
from app.modules.water.schemas import ValveSimulateRequest, WaterTopology

BACKEND_APP_DIR = Path(__file__).resolve().parents[2] / "app"
DOMAINS = ("water", "traffic", "energy", "health", "education")
_DISTRICT = {"id": 1, "slug": "kadikoy", "name": "Kadıköy", "side": "anadolu", "population": 450000, "is_pilot": True, "center_lng": 29.03, "center_lat": 40.99}


def _mock_db(*, commit_fn: Any = None, commit_error: Exception | None = None) -> AsyncMock:
    db = AsyncMock()
    db.add = lambda _obj: None
    if commit_fn is not None:
        db.commit = commit_fn
    elif commit_error is not None:
        db.commit = AsyncMock(side_effect=commit_error)
    return db


def _offline_water(city_slug: str) -> WaterSimulationEngine:
    g = nx.DiGraph()
    g.add_node("res-1", id="res-1", name="Ana Depo", node_type="reservoir", district_slug="kadikoy", neighborhood="Caferağa", lng=29.02, lat=40.99, base_pressure_bar=5.8, properties={})
    g.add_node("val-1", id="val-1", name="Moda Ana Vana", node_type="main_valve", district_slug="kadikoy", neighborhood="Caferağa", lng=29.03, lat=40.985, base_pressure_bar=0.0, properties={})
    g.add_node("jun-1", id="jun-1", name="Moda Kavşağı", node_type="junction", district_slug="kadikoy", neighborhood="Caferağa", lng=29.035, lat=40.98, base_pressure_bar=0.0, properties={})
    g.add_edge("res-1", "val-1", id="pipe-1", name="İsale 1", street_name="Moda Cd", edge_type="transmission", diameter_mm=600, source_node_id="res-1", target_node_id="val-1", district_slug="kadikoy", neighborhood="Caferağa", base_flow_ls=200.0, is_backup=False, length_km=0.5, coordinates=[[29.02, 40.99], [29.03, 40.985]], properties={})
    g.add_edge("val-1", "jun-1", id="pipe-2", name="Dağıtım 1", street_name="Bahariye Cd", edge_type="distribution", diameter_mm=400, source_node_id="val-1", target_node_id="jun-1", district_slug="kadikoy", neighborhood="Caferağa", base_flow_ls=180.0, is_backup=False, length_km=0.4, coordinates=[[29.03, 40.985], [29.035, 40.98]], properties={})
    eng = WaterSimulationEngine(city_slug)
    eng.load_topology(WaterTopology(
        city_slug=city_slug, graph=g, edges_by_id={"pipe-1": ("res-1", "val-1"), "pipe-2": ("val-1", "jun-1")},
        districts={"kadikoy": dict(_DISTRICT)}, district_names={"kadikoy": "Kadıköy"},
        neighborhoods={("kadikoy", "Caferağa"): {"id": 1, "district_slug": "kadikoy", "name": "Caferağa", "population": 25000, "geometry": {"type": "Polygon", "coordinates": [[[29.02, 40.98], [29.04, 40.98], [29.04, 41.0], [29.02, 40.98]]]}}},
        default_valve_open_ratios={"val-1": 1.0},
    ))
    eng.sync_state_to_redis = AsyncMock()  # type: ignore[method-assign]
    return eng


def _offline_traffic(city_slug: str) -> TrafficSimulationEngine:
    g = nx.Graph()
    g.add_node("n1", id="n1", name="K1", node_type="intersection", district_slug="kadikoy", neighborhood="Caferağa", lng=29.02, lat=40.99, properties={})
    g.add_node("n2", id="n2", name="K2", node_type="intersection", district_slug="kadikoy", neighborhood="Caferağa", lng=29.04, lat=40.99, properties={})
    g.add_edge("n1", "n2", id="road-1", edge_id="road-1", name="Bağdat Cd", road_name="Bağdat Cd", road_class="arterial", lanes=2, source_node_id="n1", target_node_id="n2", district_slug="kadikoy", neighborhood="Caferağa", length_km=1.2, capacity_vph=1800.0, base_flow_vph=1200.0, free_flow_speed_kmh=55.0, coordinates=[[29.02, 40.99], [29.04, 40.99]], properties={})
    eng = TrafficSimulationEngine(city_slug)
    eng.load_topology(TrafficTopology(city_slug=city_slug, graph=g, edges_by_id={"road-1": ("n1", "n2")}, districts={"kadikoy": dict(_DISTRICT)}))
    eng.sync_state_to_redis = AsyncMock()  # type: ignore[method-assign]
    return eng


def _offline_energy(city_slug: str) -> EnergySimulationEngine:
    g = nx.Graph()
    g.add_node("sub-1", id="sub-1", code="TM-1", name="Kadıköy 154kV TM", node_type="main_substation", district_slug="kadikoy", neighborhood="Caferağa", served_neighborhoods=["Caferağa"], voltage_kv=154.0, capacity_mva=150.0, base_load_mw=0.0, served_customers=0, nearby_water_nodes=[], operator="AYEDAŞ", lng=29.03, lat=40.99, properties={})
    g.add_node("tr-1", id="tr-1", code="TR-1", name="Moda 34.5kV", node_type="transformer", district_slug="kadikoy", neighborhood="Caferağa", served_neighborhoods=["Caferağa"], voltage_kv=34.5, capacity_mva=40.0, base_load_mw=24.0, served_customers=12000, nearby_water_nodes=[], operator="AYEDAŞ", lng=29.035, lat=40.985, properties={})
    g.add_edge("sub-1", "tr-1", id="mv-1", code="F1", name="Fider 1", edge_type="mv_feeder", source_node_id="sub-1", target_node_id="tr-1", district_slug="kadikoy", voltage_kv=34.5, capacity_mva=45.0, corridor="Moda", coordinates=[[29.03, 40.99], [29.035, 40.985]], properties={})
    eng = EnergySimulationEngine(city_slug)
    eng.load_topology(EnergyTopology(
        city_slug=city_slug, graph=g, edges_by_id={"mv-1": ("sub-1", "tr-1")},
        primary_substation_by_transformer={"tr-1": "sub-1"}, transformers_by_substation={"sub-1": ["tr-1"]},
        districts={"kadikoy": dict(_DISTRICT)}, district_names={"kadikoy": "Kadıköy"},
    ))
    eng.sync_state_to_redis = AsyncMock()  # type: ignore[method-assign]
    return eng


def _offline_health(city_slug: str) -> HealthSimulationEngine:
    eng = HealthSimulationEngine(city_slug)
    eng.load_topology(HealthTopology(
        city_slug=city_slug, districts={"kadikoy": dict(_DISTRICT)},
        facilities={"hosp-1": {
            "id": "hosp-1", "name": "Göztepe Eğitim Araştırma", "short_name": "Göztepe EAH",
            "facility_type": "city_hospital", "district_slug": "kadikoy", "district_name": "Kadıköy",
            "neighborhood": "Göztepe", "side": "anadolu", "is_pilot_district": True,
            "lng": 29.05, "lat": 40.98, "bed_capacity": 400, "er_beds": 40, "icu_beds": 30,
            "base_er_occupancy_pct": 80.0, "base_icu_occupancy_pct": 75.0,
            "ambulances_available": 5, "trauma_level": 1, "water_node_id": None, "energy_node_id": None,
        }},
    ))
    eng.sync_state_to_redis = AsyncMock()  # type: ignore[method-assign]
    return eng


def _offline_education(city_slug: str) -> EducationSimulationEngine:
    eng = EducationSimulationEngine(city_slug)
    eng.load_topology(EducationTopology(
        city_slug=city_slug, districts={"kadikoy": dict(_DISTRICT)},
        facilities={"sch-1": {
            "id": "sch-1", "name": "Kadıköy Anadolu Lisesi", "short_name": "KAL",
            "facility_type": "high_school", "district_slug": "kadikoy", "district_name": "Kadıköy",
            "neighborhood": "Caferağa", "side": "anadolu", "is_pilot_district": True,
            "lng": 29.03, "lat": 40.985, "student_capacity": 800, "base_enrolled_students": 850,
            "classrooms": 28, "shuttle_buses": 14, "water_node_id": None, "energy_node_id": None,
        }},
        pilot_slugs=("kadikoy",), default_center=(29.03, 40.99),
    ))
    eng.sync_state_to_redis = AsyncMock()  # type: ignore[method-assign]
    return eng


def _make_runtime(city_slug: str) -> CityRuntime:
    rt = CityRuntime(
        city_slug, water=_offline_water(city_slug), traffic=_offline_traffic(city_slug),
        energy=_offline_energy(city_slug), health=_offline_health(city_slug), education=_offline_education(city_slug),
    )
    rt.wire_domain_ports()
    return rt


@pytest.mark.asyncio
async def test_city_runtime_lock_serializes_same_city_and_allows_parallel_cities(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Same-city mutations never interleave; distinct cities run concurrently without contention."""
    monkeypatch.setattr(water_service, "publish_event", AsyncMock())
    ist_rt, ank_rt = _make_runtime("istanbul"), _make_runtime("ankara")
    alerts = AlertService(publisher=AsyncMock())

    # 1. Same-city serialization
    active = max_overlap = 0

    async def slow_commit() -> None:
        nonlocal active, max_overlap
        active += 1
        max_overlap = max(max_overlap, active)
        await asyncio.sleep(0.05)
        active -= 1

    await asyncio.gather(
        water_service.simulate_valve(ist_rt, _mock_db(commit_fn=slow_commit), ValveSimulateRequest(valve_id="val-1", open_ratio=0.5), alerts=alerts),
        water_service.simulate_valve(ist_rt, _mock_db(commit_fn=slow_commit), ValveSimulateRequest(valve_id="val-1", open_ratio=0.2), alerts=alerts),
    )
    assert max_overlap == 1

    # 2. Cross-city parallelism (istanbul vs ankara run simultaneously)
    both_entered = asyncio.Event()
    entered: set[str] = set()

    def make_barrier_commit(slug: str) -> Any:
        async def _commit() -> None:
            entered.add(slug)
            if len(entered) == 2:
                both_entered.set()
            await asyncio.wait_for(both_entered.wait(), timeout=1.0)
        return _commit

    await asyncio.gather(
        water_service.simulate_valve(ist_rt, _mock_db(commit_fn=make_barrier_commit("istanbul")), ValveSimulateRequest(valve_id="val-1", open_ratio=0.4), alerts=alerts),
        water_service.simulate_valve(ank_rt, _mock_db(commit_fn=make_barrier_commit("ankara")), ValveSimulateRequest(valve_id="val-1", open_ratio=0.6), alerts=alerts),
    )
    assert entered == {"istanbul", "ankara"}
    assert ist_rt.water.valve_open_ratios["val-1"] == 0.4
    assert ank_rt.water.valve_open_ratios["val-1"] == 0.6


@pytest.mark.asyncio
async def test_db_commit_failure_rolls_back_ram_state_across_domains(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """When DB commit raises RuntimeError, engine RAM state cleanly reverts to pre-mutation snapshot."""
    for mod in (water_service, traffic_service, energy_service, health_service, education_service):
        monkeypatch.setattr(mod, "publish_event", AsyncMock())

    rt = _make_runtime("istanbul")
    alerts = AlertService(publisher=AsyncMock())
    err = RuntimeError("simulated DB commit failure")

    cases = [
        (rt.water, lambda db: water_service.simulate_valve(rt, db, ValveSimulateRequest(valve_id="val-1", open_ratio=0.0), alerts=alerts)),
        (rt.traffic, lambda db: traffic_service.simulate_incident(rt, db, IncidentSimulateRequest(edge_id="road-1", incident_type="closure"), alerts=alerts)),
        (rt.energy, lambda db: energy_service.simulate_fault(rt, db, SubstationFaultRequest(node_id="sub-1", faulted=True), alerts=alerts)),
        (rt.health, lambda db: health_service.simulate_surge(rt, db, SurgeSimulateRequest(hospital_id="hosp-1", added_patients=30), alerts=alerts)),
        (rt.education, lambda db: education_service.place_facility(rt, db, PlaceFacilityRequest(lng=29.03, lat=40.985, facility_type="primary_school"), alerts=alerts)),
    ]
    for engine, action in cases:
        before = engine.export_mutable_state()
        db = _mock_db(commit_error=err)
        with pytest.raises(RuntimeError, match="simulated DB commit failure"):
            await action(db)
        assert engine.export_mutable_state() == before
        db.rollback.assert_awaited_once()
        engine.sync_state_to_redis.assert_not_awaited()


def test_resolve_effective_city_and_registry_pool_identity() -> None:
    """Verify body > query > default city precedence and zero split-brain pool sharing."""
    assert resolve_effective_city(None, None) == DEFAULT_CITY_SLUG
    assert resolve_effective_city("ankara", None) == "ankara"
    assert resolve_effective_city("istanbul", "ankara") == "ankara"
    assert resolve_effective_city("ankara", "   ") == "ankara"

    ist_rt, ank_rt = sim_registry.get("istanbul"), sim_registry.get("ankara")
    assert ist_rt.lock is not ank_rt.lock
    assert ist_rt.water is water_engines.get("istanbul")
    assert ist_rt.traffic is traffic_engines.get("istanbul")
    assert ist_rt.energy is energy_engines.get("istanbul")
    assert ist_rt.health is health_engines.get("istanbul")
    assert ist_rt.education is education_engines.get("istanbul")
    assert ist_rt.traffic._education_rush_port is ist_rt.education

    custom_reg = SimulationRegistry(runtime_factory=_make_runtime)
    rt = custom_reg.get("ankara")
    assert rt.city_slug == "ankara" and rt.is_initialized is True


@pytest.mark.asyncio
async def test_water_dams_uses_city_pack_without_hardcoded_istanbul_import() -> None:
    """Verify water_service.get_dams reads `pack.dams` cleanly when DB returns no rows."""
    fake_res = AsyncMock()
    fake_res.all = lambda: []
    fake_db = _mock_db()
    fake_db.execute = AsyncMock(return_value=fake_res)

    ank_dams = await water_service.get_dams("ankara", fake_db)
    assert ank_dams["city"] == "ankara"
    assert len(ank_dams["dams"]) > 0 and ank_dams["total_capacity_mcm"] > 0


def test_router_and_service_architecture_guardrails() -> None:
    """Enforce thin <= 120L routers, <= 260L services, zero duplicate helpers, and zero city literals."""
    forbidden_tokens = (
        "_serialize_alert", "_format_tr_int", "_get_engine", "_normalize_district",
        "_district_label", "ResetSimulateRequest", "ResetEducationRequest",
    )
    city_literal_re = re.compile(r"\b(istanbul|ankara)\b", re.IGNORECASE)

    for domain in DOMAINS:
        router_text = (BACKEND_APP_DIR / "modules" / domain / "router.py").read_text(encoding="utf-8")
        service_text = (BACKEND_APP_DIR / "modules" / domain / "service.py").read_text(encoding="utf-8")
        assert len(router_text.splitlines()) <= 120, f"{domain}/router.py exceeds 120L"
        assert len(service_text.splitlines()) <= 260, f"{domain}/service.py exceeds 260L"
        for tok in forbidden_tokens:
            assert tok not in router_text, f"Forbidden helper '{tok}' in {domain}/router.py"
        assert not city_literal_re.search(router_text), f"City literal in {domain}/router.py"
        assert not city_literal_re.search(service_text), f"City literal in {domain}/service.py"
        assert "ISTANBUL_DAMS" not in service_text

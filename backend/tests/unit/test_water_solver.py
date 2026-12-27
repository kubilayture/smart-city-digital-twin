"""Offline pure unit tests for Water hydraulic solver, presenter, LOD policy, and engine facade."""

from __future__ import annotations

import networkx as nx

from app.core.simulation.protocols import DomainSimulator, EntityQueryPort
from app.core.spatial.lod import DomainLodPolicy
from app.modules.water.engine import WaterSimulationEngine
from app.modules.water.lod import WaterLodPolicy
from app.modules.water.presenter import filter_water_state_for_district, present_water_state
from app.modules.water.schemas import WaterTopology
from app.modules.water.solver import (
    classify_pressure,
    compute_friction_loss,
    solve_water_hydraulics,
)

_POLY_A = {"type": "Polygon", "coordinates": [[[29.01, 40.98], [29.02, 40.98], [29.02, 40.99], [29.01, 40.98]]]}
_POLY_B = {"type": "Polygon", "coordinates": [[[29.03, 40.98], [29.04, 40.98], [29.04, 40.99], [29.03, 40.98]]]}
_POLY_C = {"type": "Polygon", "coordinates": [[[29.00, 41.04], [29.01, 41.04], [29.01, 41.05], [29.00, 41.04]]]}


def _build_sample_water_topology(*, with_backup: bool = False) -> WaterTopology:
    """Build a synthetic 2-district hydraulic network (zero DB/Redis IO)."""
    g = nx.DiGraph()
    edges_by_id: dict[str, tuple[str, str]] = {}

    nodes = [
        ("res_a", "reservoir", "Merkez Deposu A", "alpha", "Merkez", 5.8, 29.01, 40.99),
        ("mv_a", "main_valve", "Ana İsale Vanası A", "alpha", "Merkez", 0.0, 29.015, 40.988),
        ("zv_a", "zone_valve", "Bölge Vanası A", "alpha", "Çarşı", 0.0, 29.02, 40.986),
        ("j_a1", "junction", "Çarşı Kavşağı", "alpha", "Çarşı", 0.0, 29.025, 40.985),
        ("j_a2", "junction", "Sahil Kavşağı", "alpha", "Sahil", 0.0, 29.035, 40.985),
        ("res_b", "pump", "Terfi Merkezi B", "beta", "Kuzey", 5.6, 29.005, 41.045),
        ("mv_b", "main_valve", "Kuzey Ana Vanası", "beta", "Kuzey", 0.0, 29.008, 41.043),
        ("j_b1", "junction", "Kuzey Dağıtım", "beta", "Kuzey", 0.0, 29.012, 41.041),
    ]
    for nid, ntype, name, dist, nh, base_p, lng, lat in nodes:
        g.add_node(
            nid, id=nid, name=name, node_type=ntype, district_slug=dist, neighborhood=nh,
            lng=lng, lat=lat, base_pressure_bar=base_p, properties={"street_name": f"{nh} Cad."},
        )

    edges = [
        ("e_a1", "res_a", "mv_a", "transmission", "İsale Hattı A", "Atatürk Blv.", "alpha", "Merkez", 900, 320.0, 0.8, False),
        ("e_a2", "mv_a", "zv_a", "distribution", "Dağıtım Hattı A1", "İstiklal Cad.", "alpha", "Çarşı", 500, 180.0, 0.6, False),
        ("e_a3", "zv_a", "j_a1", "street_feeder", "Çarşı Besleme", "Çarşı Sok.", "alpha", "Çarşı", 250, 110.0, 0.4, False),
        ("e_a4", "mv_a", "j_a2", "distribution", "Sahil Hattı", "Sahil Yolu", "alpha", "Sahil", 450, 140.0, 0.7, False),
        ("e_b1", "res_b", "mv_b", "transmission", "Kuzey İsale", "Barbaros Blv.", "beta", "Kuzey", 800, 260.0, 0.9, False),
        ("e_b2", "mv_b", "j_b1", "distribution", "Kuzey Dağıtım", "Yıldız Cad.", "beta", "Kuzey", 400, 130.0, 0.5, False),
    ]
    if with_backup:
        edges.append(
            ("e_bak", "j_a2", "j_a1", "distribution", "Yedek Ring Hattı", "Ring Sok.", "alpha", "Çarşı", 200, 90.0, 0.4, True)
        )

    for eid, u, v, etype, name, street, dist, nh, diam, flow, length_km, is_bak in edges:
        coords = [[g.nodes[u]["lng"], g.nodes[u]["lat"]], [g.nodes[v]["lng"], g.nodes[v]["lat"]]]
        g.add_edge(
            u, v, id=eid, name=name, street_name=street, edge_type=etype, diameter_mm=diam,
            source_node_id=u, target_node_id=v, district_slug=dist, neighborhood=nh,
            base_flow_ls=flow, is_backup=is_bak, length_km=length_km, coordinates=coords, properties={},
        )
        edges_by_id[eid] = (u, v)

    return WaterTopology(
        city_slug="testcity",
        graph=g,
        edges_by_id=edges_by_id,
        districts={
            "alpha": {"id": 1, "slug": "alpha", "name": "Alfa", "population": 80_000, "center_lng": 29.02, "center_lat": 40.985},
            "beta": {"id": 2, "slug": "beta", "name": "Beta", "population": 50_000, "center_lng": 29.008, "center_lat": 41.043},
        },
        district_names={"alpha": "Alfa", "beta": "Beta"},
        neighborhoods={
            ("alpha", "Çarşı"): {"id": 10, "district_slug": "alpha", "name": "Çarşı", "population": 20_000, "geometry": _POLY_A},
            ("alpha", "Sahil"): {"id": 11, "district_slug": "alpha", "name": "Sahil", "population": 12_000, "geometry": _POLY_B},
            ("beta", "Kuzey"): {"id": 12, "district_slug": "beta", "name": "Kuzey", "population": 18_000, "geometry": _POLY_C},
        },
        facilities=[
            {
                "id": "fac_hosp", "name": "Alfa Şehir Hastanesi", "facility_type": "city_hospital",
                "domain": "health", "district_slug": "alpha", "neighborhood": "Çarşı",
                "water_node_id": "j_a1", "lng": 29.025, "lat": 40.985,
            },
            {
                "id": "fac_sch", "name": "Alfa Anadolu Lisesi", "facility_type": "high_school",
                "domain": "education", "district_slug": "alpha", "neighborhood": "Sahil",
                "water_node_id": "j_a2", "lng": 29.035, "lat": 40.985,
            },
        ],
        default_valve_open_ratios={"mv_a": 1.0, "zv_a": 1.0, "mv_b": 1.0},
    )


def test_water_baseline_hydraulic_propagation() -> None:
    topo = _build_sample_water_topology()
    assert classify_pressure(0.2) == "no_water"
    assert classify_pressure(1.8) == "low_pressure"
    assert classify_pressure(3.4) == "normal"
    assert compute_friction_loss(1.0, 900, "transmission") < compute_friction_loss(1.0, 250, "street_feeder")

    res = solve_water_hydraulics(topo, topo.default_valve_open_ratios, set())
    # Pressure drops monotonically along the chain res_a -> mv_a -> zv_a -> j_a1
    assert res.node_pressures["res_a"] > res.node_pressures["mv_a"] > res.node_pressures["zv_a"] > res.node_pressures["j_a1"] > 3.5
    assert all(st == "normal" for st in res.node_statuses.values())
    assert all(st == "normal" for st in res.edge_statuses.values())
    assert res.edge_losses == {}

    state = present_water_state(topo, res, topo.default_valve_open_ratios, set())
    assert state["summary"]["affected_population"] == 0
    assert state["summary"]["flow_loss_ls"] == 0.0
    assert state["affected_neighborhoods"] == []
    assert state["affected_facilities"] == []


def test_water_valve_closure_and_throttling() -> None:
    topo = _build_sample_water_topology()

    # 1. Full closure of zv_a (open_ratio=0.0) cuts Çarşı & Alfa Hospital while Sahil & Beta remain healthy
    valves_closed = {**topo.default_valve_open_ratios, "zv_a": 0.0}
    res_closed = solve_water_hydraulics(topo, valves_closed, set())
    assert res_closed.node_statuses["zv_a"] == "closed"
    assert res_closed.node_statuses["j_a1"] == "no_water"
    assert res_closed.node_pressures["j_a1"] == 0.0
    assert res_closed.node_statuses["j_a2"] == "normal"
    assert res_closed.node_statuses["j_b1"] == "normal"
    # Upstream pipe e_a2 holds static pressure with zero forward flow
    assert res_closed.edge_flows["e_a2"] == 0.0

    state_closed = present_water_state(topo, res_closed, valves_closed, set())
    assert state_closed["summary"]["closed_valves"] == 1
    assert state_closed["summary"]["affected_population"] == 20_000
    assert state_closed["summary"]["affected_hospitals_count"] == 1
    assert state_closed["summary"]["affected_schools_count"] == 0
    assert state_closed["affected_neighborhoods"][0]["impact_level"] == "no_water"
    assert len(state_closed["affected_neighborhood_geojson"]["features"]) == 1

    # 2. Throttling mv_a to 0.5 applies orifice head loss (in_p * 0.5**0.85):
    # 2-hop downstream j_a1 drops to low_pressure (~2.48 bar) while closer 1-hop j_a2 stays >2.5 bar
    valves_half = {**topo.default_valve_open_ratios, "mv_a": 0.5}
    res_half = solve_water_hydraulics(topo, valves_half, set())
    assert res_half.node_statuses["mv_a"] == "throttled"
    expected_out = round(res_half.incoming_pressure["mv_a"] * (0.5**0.85), 2)
    assert res_half.node_pressures["mv_a"] == expected_out
    assert res_half.node_statuses["j_a1"] == "low_pressure"
    assert res_half.node_statuses["j_a2"] == "normal"
    assert res_half.node_pressures["j_a1"] < res_half.node_pressures["mv_a"]

    state_half = present_water_state(topo, res_half, valves_half, set())
    assert state_half["summary"]["throttled_valves"] == 1
    assert state_half["summary"]["affected_population"] == int(round(20_000 * 0.45))

    # Deeper throttling (0.35) pushes BOTH alpha branches (Çarşı + Sahil) into low_pressure
    valves_deep = {**topo.default_valve_open_ratios, "mv_a": 0.35}
    res_deep = solve_water_hydraulics(topo, valves_deep, set())
    assert res_deep.node_statuses["j_a1"] == "low_pressure"
    assert res_deep.node_statuses["j_a2"] == "low_pressure"
    state_deep = present_water_state(topo, res_deep, valves_deep, set())
    assert state_deep["summary"]["affected_population"] == int(round(20_000 * 0.45)) + int(round(12_000 * 0.45))


def test_water_pipe_burst_depressurization_and_valve_isolation() -> None:
    topo = _build_sample_water_topology()

    # Burst on e_a2 (mv_a -> zv_a): severe depressurization at mv_a, no_water at j_a1, high leak loss
    res_burst = solve_water_hydraulics(topo, topo.default_valve_open_ratios, {"e_a2"})
    assert res_burst.edge_statuses["e_a2"] == "burst"
    assert 0.75 <= res_burst.node_pressures["mv_a"] <= 2.15
    assert res_burst.node_statuses["j_a1"] == "no_water"
    assert res_burst.node_statuses["j_a2"] == "low_pressure"
    assert res_burst.edge_losses["e_a2"] > 100.0

    state_burst = present_water_state(topo, res_burst, topo.default_valve_open_ratios, {"e_a2"})
    assert state_burst["summary"]["burst_pipes"] == 1
    nh_levels = {nh["name"]: nh["impact_level"] for nh in state_burst["affected_neighborhoods"]}
    assert nh_levels["Çarşı"] == "no_water"
    assert nh_levels["Sahil"] == "low_pressure"
    assert nh_levels["Merkez"] == "low_pressure"
    assert state_burst["summary"]["affected_neighborhoods_count"] == 3
    assert any(s["status"] == "burst" and s["street_name"] == "İstiklal Cad." for s in state_burst["affected_streets"])

    # Closing upstream main valve mv_a isolates the burst and eliminates the active rupture leak!
    valves_isolated = {**topo.default_valve_open_ratios, "mv_a": 0.0}
    res_iso = solve_water_hydraulics(topo, valves_isolated, {"e_a2"})
    assert "e_a2" not in res_iso.edge_losses
    state_iso = present_water_state(topo, res_iso, valves_isolated, {"e_a2"})
    assert state_iso["summary"]["flow_loss_ls"] < state_burst["summary"]["flow_loss_ls"]


def test_water_backup_check_valve_rerouting() -> None:
    topo = _build_sample_water_topology(with_backup=True)

    # Healthy primary: backup line stays normal standby
    res_ok = solve_water_hydraulics(topo, topo.default_valve_open_ratios, set())
    assert res_ok.edge_statuses["e_bak"] == "normal"

    # Closing zv_a cuts primary feed to j_a1, so backup loop e_bak reroutes at reduced head
    valves_closed = {**topo.default_valve_open_ratios, "zv_a": 0.0}
    res_rerouted = solve_water_hydraulics(topo, valves_closed, set())
    assert res_rerouted.node_statuses["j_a1"] == "low_pressure"
    assert 0.5 <= res_rerouted.node_pressures["j_a1"] <= 2.15
    assert res_rerouted.edge_statuses["e_bak"] == "low_pressure"

    state = present_water_state(topo, res_rerouted, valves_closed, set())
    carsi = next(nh for nh in state["affected_neighborhoods"] if nh["name"] == "Çarşı")
    assert carsi["impact_level"] == "low_pressure"
    assert carsi["affected_population"] == int(round(20_000 * 0.45))


def test_water_district_filter_engine_cache_lod_and_entity_query_port() -> None:
    engine = WaterSimulationEngine(city_slug="testcity")
    engine.load_topology(_build_sample_water_topology())
    assert isinstance(engine, DomainSimulator)
    assert isinstance(engine, EntityQueryPort)
    assert isinstance(WaterLodPolicy(), DomainLodPolicy)

    # Close valve in alpha only; beta stays completely unaffected
    engine.set_valve_ratio("zv_a", 0.0)
    full_state = engine.compute_state("all")
    alpha_state = engine.compute_state("alpha")
    beta_state = engine.compute_state("beta")
    standalone_alpha = filter_water_state_for_district(
        full_state, "alpha",
        edge_losses=engine._last_edge_losses, affected_edge_ids=engine._last_affected_edge_ids,
    )

    assert alpha_state["summary"] == standalone_alpha["summary"]
    assert alpha_state["summary"]["affected_population"] == 20_000
    assert beta_state["summary"]["affected_population"] == 0
    assert all(n["district_slug"] == "alpha" for n in alpha_state["nodes"])
    assert all(n["district_slug"] == "beta" for n in beta_state["nodes"])
    assert engine._ensure_district_cache().size == 2

    # EntityQueryPort supports BOTH legacy protocol kwargs and Cascade kwargs with Turkish folding
    valves_alpha = engine.find_entities(kind="valve", district_slug="alpha", name_hints=["isale"])
    assert [e.id for e in valves_alpha] == ["mv_a"]
    pipes_beta = engine.find_entities(entity_type="transmission", district="beta", name_contains="kuzey")
    assert [e.id for e in pipes_beta] == ["e_b1"]
    assert engine.get_entity("e_a2") is not None
    assert engine.get_entity("missing") is None

    # Mutable state export/import and reset
    engine.set_pipe_burst("e_a4", True)
    snap = engine.export_mutable_state()
    reset_res = engine.reset_state_result("alpha")
    assert reset_res.cleared_items == 3  # 2 alpha valves + 1 alpha burst
    assert engine.compute_state("alpha")["summary"]["affected_population"] == 0
    engine.import_mutable_state(snap)
    assert engine.valve_open_ratios["zv_a"] == 0.0
    assert "e_a4" in engine.burst_edges

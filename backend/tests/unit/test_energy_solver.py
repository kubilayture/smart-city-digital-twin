"""Offline pure unit tests for Energy load-flow solver, presenter, LOD policy, and engine facade."""

from __future__ import annotations

import math

import networkx as nx

from app.core.simulation.protocols import DomainSimulator, EntityQueryPort
from app.core.spatial.lod import DomainLodPolicy
from app.modules.energy.engine import EnergySimulationEngine
from app.modules.energy.lod import EnergyLodPolicy
from app.modules.energy.presenter import filter_energy_state_for_district, present_energy_state
from app.modules.energy.schemas import EnergyTopology
from app.modules.energy.solver import solve_energy_grid

_POLY_1 = {"type": "Polygon", "coordinates": [[[29.01, 40.98], [29.02, 40.98], [29.02, 40.99], [29.01, 40.98]]]}
_POLY_2 = {"type": "Polygon", "coordinates": [[[29.03, 40.98], [29.04, 40.98], [29.04, 40.99], [29.03, 40.98]]]}
_POLY_3 = {"type": "Polygon", "coordinates": [[[29.00, 41.04], [29.01, 41.04], [29.01, 41.05], [29.00, 41.04]]]}


def _build_sample_energy_topology(*, backup_sub_cap_mva: float = 120.0) -> EnergyTopology:
    """Build a synthetic 2-district 154 kV / 34.5 kV network (zero DB/Redis IO)."""
    g = nx.Graph()
    edges_by_id: dict[str, tuple[str, str]] = {}
    primary_sub_by_tr: dict[str, str] = {}
    trs_by_sub: dict[str, list[str]] = {}

    nodes = [
        ("sub_a", "SUB-A", "main_substation", "Alfa 154kV TM", "alpha", "Merkez", [], 154.0, 100.0, 0.0, 29.01, 40.99),
        ("sub_b", "SUB-B", "main_substation", "Beta 154kV TM", "beta", "Kuzey", [], 154.0, backup_sub_cap_mva, 0.0, 29.005, 41.045),
        ("tr_a1", "TR-A1", "transformer", "Çarşı Trafosu", "alpha", "Çarşı", ["Çarşı"], 34.5, 40.0, 30.0, 29.02, 40.986),
        ("tr_a2", "TR-A2", "transformer", "Hastane Trafosu", "alpha", "Sahil", ["Sahil"], 34.5, 40.0, 28.0, 29.03, 40.985),
        ("tr_b1", "TR-B1", "transformer", "Kuzey Trafosu", "beta", "Kuzey", ["Kuzey"], 34.5, 50.0, 32.0, 29.012, 41.041),
    ]
    for nid, code, ntype, name, dist, nh, served, kv, cap, load_mw, lng, lat in nodes:
        g.add_node(
            nid, id=nid, code=code, name=name, node_type=ntype, district_slug=dist,
            neighborhood=nh, served_neighborhoods=served, voltage_kv=kv, capacity_mva=cap,
            base_load_mw=load_mw, served_customers=12_000, nearby_water_nodes=[],
            operator="Test EDAŞ", lng=lng, lat=lat, properties={},
        )

    edges = [
        ("hv_ab", "HV-AB", "hv_line", "154kV Ana Ring", "sub_a", "sub_b", "alpha", 154.0, 180.0, "Ana Ring"),
        ("mv_a1", "MV-A1", "mv_feeder", "Alfa Fider 1", "sub_a", "tr_a1", "alpha", 34.5, 42.0, "Çarşı"),
        ("mv_a2", "MV-A2", "mv_feeder", "Alfa Fider 2", "sub_a", "tr_a2", "alpha", 34.5, 42.0, "Sahil"),
        ("mv_b1", "MV-B1", "mv_feeder", "Beta Fider 1", "sub_b", "tr_b1", "beta", 34.5, 52.0, "Kuzey"),
        ("tie_1", "TIE-1", "backup_tie", "Yedek Fider 1", "tr_a1", "tr_b1", "alpha", 34.5, 48.0, "Yedek-1"),
        ("tie_2", "TIE-2", "backup_tie", "Yedek Fider 2", "tr_a2", "tr_b1", "alpha", 34.5, 48.0, "Yedek-2"),
    ]
    for eid, code, etype, name, u, v, dist, kv, cap, corridor in edges:
        coords = [[g.nodes[u]["lng"], g.nodes[u]["lat"]], [g.nodes[v]["lng"], g.nodes[v]["lat"]]]
        g.add_edge(
            u, v, id=eid, code=code, name=name, edge_type=etype, source_node_id=u, target_node_id=v,
            district_slug=dist, voltage_kv=kv, capacity_mva=cap, corridor=corridor, coordinates=coords, properties={},
        )
        edges_by_id[eid] = (u, v)
        if etype == "mv_feeder":
            primary_sub_by_tr[v] = u
            trs_by_sub.setdefault(u, []).append(v)

    return EnergyTopology(
        city_slug="istanbul",
        graph=g,
        edges_by_id=edges_by_id,
        primary_substation_by_transformer=primary_sub_by_tr,
        transformers_by_substation=trs_by_sub,
        districts={
            "alpha": {"id": 1, "slug": "alpha", "name": "Alfa", "population": 80_000, "center_lng": 29.02, "center_lat": 40.985},
            "beta": {"id": 2, "slug": "beta", "name": "Beta", "population": 50_000, "center_lng": 29.008, "center_lat": 41.043},
        },
        district_names={"alpha": "Alfa", "beta": "Beta"},
        neighborhoods={
            ("alpha", "Çarşı"): {"id": 1, "district_slug": "alpha", "name": "Çarşı", "population": 25_000, "lng": 29.02, "lat": 40.986, "geometry": _POLY_1},
            ("alpha", "Sahil"): {"id": 2, "district_slug": "alpha", "name": "Sahil", "population": 18_000, "lng": 29.03, "lat": 40.985, "geometry": _POLY_2},
            ("beta", "Kuzey"): {"id": 3, "district_slug": "beta", "name": "Kuzey", "population": 20_000, "lng": 29.012, "lat": 41.041, "geometry": _POLY_3},
        },
        facilities=[
            {
                "id": "fac_hosp", "name": "Sahil Eğitim Hastanesi", "facility_type": "training_hospital",
                "domain": "health", "district_slug": "alpha", "neighborhood": "Sahil",
                "energy_node_id": "tr_a2", "energy_node_name": "Hastane Trafosu",
                "is_hospital": True, "lng": 29.03, "lat": 40.985,
            },
            {
                "id": "fac_sch", "name": "Çarşı Fen Lisesi", "facility_type": "high_school",
                "domain": "education", "district_slug": "alpha", "neighborhood": "Çarşı",
                "energy_node_id": "tr_a1", "energy_node_name": "Çarşı Trafosu",
                "is_hospital": False, "lng": 29.02, "lat": 40.986,
            },
        ],
        hospital_transformers={"tr_a2"},
    )


def test_energy_baseline_load_flow() -> None:
    topo = _build_sample_energy_topology()
    lf = solve_energy_grid(topo, set(), load_multiplier=1.0, auto_load_transfer=True)

    assert lf.node_load_mw["sub_a"] == 58.0  # 30 + 28 MW
    assert lf.node_load_mw["sub_b"] == 32.0
    assert all(st == "normal" for st in lf.node_status.values())
    assert lf.edge_status["tie_1"] == "standby"
    assert lf.edge_status["tie_2"] == "standby"
    assert lf.edge_status["hv_ab"] == "normal"
    assert lf.active_transfers == []

    state = present_energy_state(topo, lf, set())
    assert state["summary"]["total_load_mw"] == 90.0
    assert state["summary"]["shed_mw"] == 0.0
    assert state["summary"]["affected_population"] == 0
    assert len(state["generation_mix"]) >= 4
    assert all(math.isfinite(item["mw"]) and item["mw"] > 0 for item in state["generation_mix"])


def test_energy_substation_fault_cascading_outage_without_transfer() -> None:
    topo = _build_sample_energy_topology()
    lf = solve_energy_grid(topo, {"sub_a"}, load_multiplier=1.0, auto_load_transfer=False)

    assert lf.node_status["sub_a"] == "fault"
    assert lf.node_status["tr_a1"] == "blackout"
    assert lf.node_status["tr_a2"] == "blackout"
    assert lf.node_status["sub_b"] == "normal"
    assert lf.edge_status["hv_ab"] == "de_energized"
    assert lf.edge_status["mv_a1"] == "de_energized"
    assert lf.edge_status["mv_a2"] == "de_energized"
    assert lf.active_transfers == []

    state = present_energy_state(topo, lf, {"sub_a"})
    assert state["summary"]["faulted_count"] == 1
    assert state["summary"]["blackout_neighborhoods_count"] == 2
    assert state["summary"]["shed_mw"] == 58.0
    assert state["summary"]["affected_population"] == 43_000
    hosp = next(f for f in state["affected_facilities"] if f["id"] == "fac_hosp")
    assert hosp["generator_active"] is True
    assert hosp["impact_level"] == "blackout"


def test_energy_hospital_priority_n1_backup_tie_transfer() -> None:
    # sub_b cap = 70 MVA -> backup_cap_mw = 64.4 MW, headroom limit = 1.12 -> max ~72.13 MW.
    # sub_b starts at 32 MW: it can rescue ONE transformer (32+28=60 MW <= 72.13) but NOT both (60+30=90 > 72.13).
    # Even though tr_a1 sorts alphabetically before tr_a2 ("TR-A1" < "TR-A2"), tr_a2 serves a hospital and MUST win!
    topo = _build_sample_energy_topology(backup_sub_cap_mva=70.0)
    lf = solve_energy_grid(topo, {"sub_a"}, load_multiplier=1.0, auto_load_transfer=True)

    assert lf.node_status["tr_a2"] == "backup_powered"
    assert lf.transformer_powered_by["tr_a2"] == "sub_b"
    assert lf.node_status["tr_a1"] == "blackout"
    assert lf.edge_status["tie_2"] == "backup_transfer"
    assert lf.edge_flow_mw["tie_2"] == 28.0
    assert lf.edge_status["tie_1"] == "standby"
    assert len(lf.active_transfers) == 1
    assert lf.active_transfers[0]["to_transformer_id"] == "tr_a2"

    state = present_energy_state(topo, lf, {"sub_a"})
    assert state["summary"]["backup_powered_count"] == 1
    assert state["summary"]["active_transfers_count"] == 1
    assert state["summary"]["shed_mw"] == 30.0
    # Hospital rescued via backup tie -> generator NOT active, Sahil has 0 sustained outage population
    hosp = next(f for f in state["affected_facilities"] if f["id"] == "fac_hosp")
    assert hosp["impact_level"] == "backup_powered"
    assert hosp["generator_active"] is False
    sahil = next(nh for nh in state["affected_neighborhoods"] if nh["name"] == "Sahil")
    assert sahil["impact_level"] == "backup_powered"
    assert sahil["affected_population"] == 0


def test_energy_peak_load_multiplier_overload() -> None:
    topo = _build_sample_energy_topology()
    # tr_a1 base=30 MW, cap=40 MVA -> at 1.35x: 40.5 MW -> 101.2% >= 92% overload!
    # tr_a2 base=28 MW, cap=40 MVA -> at 1.35x: 37.8 MW -> 94.5% >= 92% overload!
    # sub_a total = 78.3 MW / 100 MVA = 78.3% normal; tr_b1 = 43.2 / 50 = 86.4% normal.
    lf = solve_energy_grid(topo, set(), load_multiplier=1.35, auto_load_transfer=True)

    assert lf.node_status["tr_a1"] == "overload"
    assert lf.node_status["tr_a2"] == "overload"
    assert lf.node_status["tr_b1"] == "normal"
    assert lf.edge_status["mv_a1"] == "overload"
    assert lf.edge_status["mv_a2"] == "overload"

    state = present_energy_state(topo, lf, set())
    assert state["load_multiplier"] == 1.35
    assert state["summary"]["overloaded_count"] == 2
    assert state["summary"]["affected_population"] == int(round(25_000 * 0.30)) + int(round(18_000 * 0.30))


def test_energy_district_filter_lsp_compat_lod_and_entity_query_port() -> None:
    engine = EnergySimulationEngine(city_slug="ankara")
    topo = _build_sample_energy_topology()
    topo.city_slug = "ankara"
    engine.load_topology(topo)

    assert isinstance(engine, DomainSimulator)
    assert isinstance(engine, EntityQueryPort)
    assert isinstance(EnergyLodPolicy(), DomainLodPolicy)

    # Trip sub_a via alias and disable auto transfer
    engine.set_peak_load(1.0, auto_load_transfer=False)
    engine.set_substation_fault("sub_a", True)
    assert "sub_a" in engine.tripped_nodes

    # Both standard `district=` AND legacy `district_filter=` keyword arguments work identically
    full_state = engine.compute_state("all")
    alpha_std = engine.compute_state(district="alpha")
    alpha_legacy = engine.compute_state(district_filter="alpha")
    beta_state = engine.compute_state("beta")
    standalone_alpha = filter_energy_state_for_district(full_state, "alpha")

    assert alpha_std["summary"] == alpha_legacy["summary"] == standalone_alpha["summary"]
    assert alpha_std["summary"]["blackout_neighborhoods_count"] == 2
    assert beta_state["summary"]["blackout_neighborhoods_count"] == 0
    # Cross-district HV ring connecting sub_a (alpha) <-> sub_b (beta) appears in beta view
    assert any(e["id"] == "hv_ab" for e in beta_state["edges"])
    assert engine._ensure_district_cache().size == 2

    # EntityQueryPort supports BOTH protocol kwargs and Cascade kwargs
    subs = engine.find_entities(kind="substation", district_slug="alpha", name_hints=["alfa"])
    assert [e.id for e in subs] == ["sub_a"]
    trs = engine.find_entities(entity_type="transformer", district="alpha", name_contains="carsi")
    assert [e.id for e in trs] == ["tr_a1"]
    assert engine.get_entity("hv_ab") is not None
    assert engine.get_entity("nonexistent") is None

    # Mutable state export/import and reset
    snap = engine.export_mutable_state()
    reset_res = engine.reset_state_result("alpha")
    assert reset_res.cleared_items == 1
    assert engine.compute_state("alpha")["summary"]["faulted_count"] == 0
    engine.import_mutable_state(snap)
    assert "sub_a" in engine.faulted_nodes
    assert engine.auto_load_transfer is False

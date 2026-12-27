"""Pure, IO-free unit tests for the decomposed Traffic simulation module."""

from __future__ import annotations

import networkx as nx
import pytest

from app.core.simulation.protocols import (
    DomainSimulator,
    EducationRushPort,
    EntityQueryPort,
    ResetResult,
    TrafficSpeedPort,
)
from app.modules.traffic.engine import TrafficSimulationEngine
from app.modules.traffic.lod import traffic_lod_policy
from app.modules.traffic.schemas import FALLBACK_SPEED_CONTEXT, MIN_SPEED_KMH, TrafficTopology
from app.modules.traffic.solver import bpr_metrics, classify_vc_status


class _FakeEducationRushPort:
    """Zero-coupling fake implementing `EducationRushPort` for DIP verification."""

    def __init__(self, mode: str = "normal", version: int = 1) -> None:
        self.mode = mode
        self.version = version

    def get_rush_hour_mode(self) -> str:
        return self.mode

    def get_school_zone_pressure(self) -> dict[str, float]:
        return {"east": 22.0} if self.mode != "normal" else {}

    def get_state_version(self) -> int:
        return self.version


def _build_traffic_topology(*, alt1_cap: float = 2200.0, alt1_base: float = 900.0) -> TrafficTopology:
    """Build a synthetic 2-district diamond network (east: A-B with 2 detours; west: X-Y)."""
    g = nx.Graph()
    nodes = [
        ("nA", "Ana Kavşak A", "interchange", "east", "Merkez", 29.010, 41.000),
        ("nB", "Ana Kavşak B", "hub", "east", "Merkez", 29.030, 41.000),
        ("nC", "Kuzey Kavşağı C", "intersection", "east", "Kuzey Mah.", 29.020, 41.008),
        ("nD", "Güney Kavşağı D", "intersection", "east", "Güney Mah.", 29.020, 40.992),
        ("nX", "Batı Kavşağı X", "intersection", "west", "Batı Mah.", 28.950, 41.010),
        ("nY", "Batı Kavşağı Y", "intersection", "west", "Batı Mah.", 28.970, 41.010),
    ]
    for nid, name, ntype, dslug, nh, lng, lat in nodes:
        g.add_node(
            nid, id=nid, name=name, node_type=ntype, district_slug=dslug,
            neighborhood=nh, lng=lng, lat=lat, properties={},
        )

    edges = [
        ("e_main", "nA", "nB", "Bağdat Bulvarı", "arterial", 4, "east", "Merkez", 1.6, 2000.0, 1600.0, 60.0),
        ("e_alt1_a", "nA", "nC", "Kuzey Paralel Cad. 1", "collector", 2, "east", "Kuzey Mah.", 1.1, alt1_cap, alt1_base, 50.0),
        ("e_alt1_b", "nC", "nB", "Kuzey Paralel Cad. 2", "collector", 2, "east", "Kuzey Mah.", 1.1, alt1_cap, alt1_base, 50.0),
        ("e_alt2_a", "nA", "nD", "Güney Sahil Yolu 1", "local", 2, "east", "Güney Mah.", 1.4, 2400.0, 700.0, 45.0),
        ("e_alt2_b", "nD", "nB", "Güney Sahil Yolu 2", "local", 2, "east", "Güney Mah.", 1.4, 2400.0, 700.0, 45.0),
        ("e_west", "nX", "nY", "Batı Otoyolu", "highway", 4, "west", "Batı Mah.", 2.0, 3200.0, 1800.0, 80.0),
    ]
    edges_by_id: dict[str, tuple[str, str]] = {}
    for eid, u, v, rname, rclass, lanes, dslug, nh, l_km, cap, base, vfree in edges:
        un, vn = g.nodes[u], g.nodes[v]
        coords = [[un["lng"], un["lat"]], [vn["lng"], vn["lat"]]]
        g.add_edge(
            u, v, id=eid, edge_id=eid, name=rname, road_name=rname, road_class=rclass,
            lanes=lanes, source_node_id=u, target_node_id=v, district_slug=dslug,
            neighborhood=nh, length_km=l_km, capacity_vph=cap, base_flow_vph=base,
            free_flow_speed_kmh=vfree, coordinates=coords, properties={},
        )
        edges_by_id[eid] = (u, v)

    districts = {
        "east": {"id": 1, "slug": "east", "name": "Doğu", "side": "east"},
        "west": {"id": 2, "slug": "west", "name": "Batı", "side": "west"},
    }
    return TrafficTopology(
        city_slug="testcity", graph=g, edges_by_id=edges_by_id, districts=districts,
        transit_lines=[{"id": "t1", "code": "M1", "name": "Test Metro"}],
        default_center=(29.02, 41.00),
    )


def test_bpr_speed_degradation_curve_and_classification() -> None:
    t0_0, vc_0, t_0, v_0, d_0 = bpr_metrics(2.0, 60.0, 0.0, 2000.0)
    assert vc_0 == 0.0 and v_0 == pytest.approx(60.0) and d_0 == 0.0 and t_0 == pytest.approx(t0_0)

    _, vc_1, t_1, v_1, d_1 = bpr_metrics(2.0, 60.0, 2000.0, 2000.0)
    assert vc_1 == pytest.approx(1.0)
    assert t_1 == pytest.approx(t0_0 * 1.15, rel=1e-4)
    assert v_1 < v_0 and d_1 > 0.0

    _, _, t_2, v_2, d_2 = bpr_metrics(2.0, 60.0, 3200.0, 2000.0)
    assert v_2 < v_1 and d_2 > d_1 and t_2 > t_1

    # Extreme overload floors at MIN_SPEED_KMH
    _, _, _, v_extreme, _ = bpr_metrics(2.0, 60.0, 25_000.0, 2000.0)
    assert v_extreme == pytest.approx(MIN_SPEED_KMH)

    assert classify_vc_status(0.40) == "free"
    assert classify_vc_status(0.70) == "moderate"
    assert classify_vc_status(0.90) == "congested"
    assert classify_vc_status(1.10) == "gridlock"


def test_roadwork_capacity_reduction_and_diversion_conservation() -> None:
    fake_edu = _FakeEducationRushPort()
    eng = TrafficSimulationEngine(city_slug="istanbul", education_rush_port=fake_edu)
    eng.load_topology(_build_traffic_topology())

    # Roadwork at 0.2x capacity: cap=2000 -> eff_cap=400, base=1600 -> displaced=1200 vph
    inc = eng.set_road_incident("e_main", "roadwork", 0.2)
    assert inc == {"incident_type": "roadwork", "capacity_factor": 0.2}

    state = eng.compute_state("all")
    by_id = {e["id"]: e for e in state["edges"]}
    main_edge = by_id["e_main"]
    assert main_edge["status"] == "roadwork"
    assert main_edge["effective_capacity_vph"] == 400.0
    assert main_edge["current_flow_vph"] == 400.0

    inc_info = state["active_incidents"][0]
    assert inc_info["displaced_vph"] == 1200.0
    assert inc_info["diversion_count"] == 2

    routes = state["diversion_routes"]
    assert len(routes) == 2
    # Conservation of diverted vehicles across alternative k-shortest paths
    assert sum(r["diverted_vph"] for r in routes) == pytest.approx(1200.0, abs=2.0)
    assert sum(r["share_pct"] for r in routes) == pytest.approx(100.0, abs=0.2)

    # Stitched polylines start at nA and end at nB
    for route in routes:
        assert route["coordinates"][0] == [29.01, 41.0]
        assert route["coordinates"][-1] == [29.03, 41.0]

    # Alternate edges carry exact added diverted flow
    alt1_added = by_id["e_alt1_a"]["diverted_added_vph"]
    alt2_added = by_id["e_alt2_a"]["diverted_added_vph"]
    assert alt1_added + alt2_added == pytest.approx(1200.0, abs=2.0)
    assert by_id["e_alt1_a"]["current_flow_vph"] == pytest.approx(900.0 + alt1_added, abs=2.0)

    # Full closure displaces 100% of flow and drops main speed to 0
    eng.set_road_incident("e_main", "closure", 0.0)
    closed_state = eng.compute_state("all")
    closed_main = next(e for e in closed_state["edges"] if e["id"] == "e_main")
    assert closed_main["status"] == "closed" and closed_main["current_speed_kmh"] == 0.0
    assert closed_state["active_incidents"][0]["displaced_vph"] == 1600.0


def test_gridlock_detection_district_filtering_and_reset() -> None:
    fake_edu = _FakeEducationRushPort()
    eng = TrafficSimulationEngine(city_slug="istanbul", education_rush_port=fake_edu)
    # Narrow alt1 corridor (cap=1200, base=1000) will gridlock when main road closes
    eng.load_topology(_build_traffic_topology(alt1_cap=1200.0, alt1_base=1000.0))

    baseline_ci = eng.compute_state("all")["summary"]["congestion_index"]
    eng.set_road_incident("e_main", "closure", 0.0)
    state = eng.compute_state("all")

    gridlock_ids = {g["edge_id"] for g in state["gridlocked_streets"]}
    assert "e_alt1_a" in gridlock_ids and "e_alt1_b" in gridlock_ids
    assert state["summary"]["gridlocked_roads_count"] >= 2
    assert state["summary"]["congestion_index"] > baseline_ci

    # District filtering & VersionedDistrictCache reuse
    east_state = eng.compute_state(district="east")
    west_state = eng.compute_state(district_filter="west")
    assert all(e["district_slug"] == "east" for e in east_state["edges"])
    assert all(e["district_slug"] == "west" for e in west_state["edges"])
    assert west_state["summary"]["active_incidents_count"] == 0
    assert eng.compute_state(district="east") is east_state

    # District-scoped reset preserves other districts & returns cleared edge IDs
    eng.set_road_incident("e_west", "accident", 0.35)
    cleared_east = eng.reset_state("east")
    assert cleared_east == ["e_main"]
    assert "e_west" in eng.incidents

    res = eng.reset_state_result("all")
    assert isinstance(res, ResetResult) and res.cleared_items == 1 and not eng.incidents


def test_education_rush_hour_uplift_via_fake_port() -> None:
    fake_port = _FakeEducationRushPort(mode="normal", version=1)
    assert isinstance(fake_port, EducationRushPort)

    eng = TrafficSimulationEngine(city_slug="istanbul", education_rush_port=fake_port)
    eng.load_topology(_build_traffic_topology())

    normal_state = eng.compute_state("all")
    normal_main_flow = next(e["current_flow_vph"] for e in normal_state["edges"] if e["id"] == "e_main")
    normal_speed = normal_state["summary"]["avg_speed_kmh"]

    # Activate rush hour on fake port and bump its version -> traffic cache auto-invalidates
    fake_port.mode = "morning_dropoff"
    fake_port.version = 2
    rush_state = eng.compute_state("all")
    rush_main_flow = next(e["current_flow_vph"] for e in rush_state["edges"] if e["id"] == "e_main")

    assert rush_state is not normal_state
    assert rush_main_flow == pytest.approx(round(1600.0 * 1.08), abs=1.0)
    assert rush_main_flow > normal_main_flow
    assert rush_state["summary"]["avg_speed_kmh"] <= normal_speed
    assert rush_state["summary"]["congestion_index"] >= normal_state["summary"]["congestion_index"]


def test_traffic_speed_port_entity_query_port_and_lod() -> None:
    fake_port = _FakeEducationRushPort()
    eng = TrafficSimulationEngine(city_slug="istanbul", education_rush_port=fake_port)
    assert isinstance(eng, TrafficSpeedPort)
    assert isinstance(eng, EntityQueryPort)

    # Uninitialized engine safely returns fallback speed context
    assert eng.get_speed_context("all") == FALLBACK_SPEED_CONTEXT

    eng.load_topology(_build_traffic_topology(alt1_cap=1200.0, alt1_base=1000.0))
    base_ctx = eng.get_speed_context("all")
    assert base_ctx.speed_factor == pytest.approx(1.0, abs=0.02)
    assert base_ctx.avg_speed_kmh == pytest.approx(base_ctx.baseline_speed_kmh, abs=0.2)

    eng.set_demand_multiplier(1.5)
    eng.set_road_incident("e_main", "closure", 0.0)
    stressed_ctx = eng.get_speed_context("east")
    assert stressed_ctx.speed_factor < base_ctx.speed_factor
    assert stressed_ctx.congestion_index > base_ctx.congestion_index
    assert eng.get_state_version() == eng.state_version

    # EntityQueryPort lookups across edges & nodes with Turkish folding
    arterials = eng.find_entities(entity_type="arterial", district="east")
    assert [e.id for e in arterials] == ["e_main"]
    by_hint = eng.find_entities(kind="road", district_slug="east", name_hints=["Bagdat"])
    assert [e.id for e in by_hint] == ["e_main"]
    interchanges = eng.find_entities(entity_type="interchange")
    assert [n.id for n in interchanges] == ["nA"]
    assert eng.get_entity("e_main") is not None and eng.get_entity("nA") is not None
    assert eng.get_entity("missing") is None

    # Protocol & mutable state export/import round-trip + LOD policy check
    assert isinstance(eng, DomainSimulator)
    exported = eng.export_mutable_state()
    eng.reset_state("all")
    assert not eng.incidents and eng.demand_multiplier == 1.0
    eng.import_mutable_state(exported)
    assert "e_main" in eng.incidents and eng.demand_multiplier == 1.5

    assert traffic_lod_policy.passes_edge({"road_class": "highway", "status": "free"}, lod=0)
    assert traffic_lod_policy.passes_edge({"road_class": "local", "status": "roadwork", "incident_type": "roadwork"}, lod=0)
    assert not traffic_lod_policy.passes_edge({"road_class": "arterial", "status": "free"}, lod=0)

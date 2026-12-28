"""Offline unit tests for modular Cross-Module Cascade components (zero DB/Redis)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.cities.ankara.pack import CITY_PACK as ANKARA_PACK
from app.cities.istanbul.pack import CITY_PACK as ISTANBUL_PACK
from app.core.simulation.protocols import EntityRef
from app.modules.cascade.comparator import build_comparison_metrics, extract_metrics_from_summary
from app.modules.cascade.link_builder import build_cascade_links
from app.modules.cascade.preset_executor import PresetExecutor
from app.modules.cascade.risk_scorer import compute_cascade_risk_and_totals
from app.modules.cascade.schemas import CascadePresetSpec
from app.modules.cascade.timeline_hotspots import build_hotspots, build_timeline


@dataclass
class _FakeEngine:
    entities: list[EntityRef]
    calls: list[tuple[str, Any]] = field(default_factory=list)
    is_initialized: bool = True

    def find_entities(
        self,
        *,
        entity_type: str | None = None,
        district: str | None = None,
        name_contains: str | None = None,
    ) -> list[EntityRef]:
        out = self.entities
        if entity_type:
            out = [e for e in out if e.entity_type == entity_type]
        if district:
            out = [e for e in out if e.district_slug == district]
        if name_contains:
            out = [e for e in out if name_contains.lower() in e.name.lower()]
        return out

    def set_peak_load(self, mult: float, auto_load_transfer: bool | None = None) -> None:
        self.calls.append(("peak", (mult, auto_load_transfer)))

    def set_node_fault(self, nid: str, faulted: bool) -> None:
        self.calls.append(("fault", (nid, faulted)))

    def set_valve_open_ratio(self, vid: str, ratio: float) -> float:
        self.calls.append(("valve", (vid, ratio)))
        return ratio

    def set_burst_edge(self, eid: str, active: bool) -> None:
        self.calls.append(("burst", (eid, active)))

    def set_demand_multiplier(self, val: float) -> None:
        self.calls.append(("demand", val))

    def set_incident(self, rid: str, inc_type: str, cap: float | None = None) -> dict[str, Any]:
        self.calls.append(("incident", (rid, inc_type, cap)))
        return {"incident_type": inc_type, "capacity_factor": cap if cap is not None else 0.0}

    def set_surge(self, hid: str, added: int) -> int:
        self.calls.append(("surge", (hid, added)))
        return added

    def set_isochrone_origin(self, **kwargs: Any) -> dict[str, Any]:
        self.calls.append(("iso", kwargs))
        return kwargs

    def set_rush_hour(self, mode: str) -> str:
        self.calls.append(("rush", mode))
        return mode


def test_preset_executor_runs_declarative_steps_via_entity_query_port() -> None:
    energy = _FakeEngine([EntityRef(id="e1", domain="energy", name="Çankaya 154kV TM", entity_type="main_substation", district_slug="cankaya")])
    water = _FakeEngine([
        EntityRef(id="w1", domain="water", name="Çankaya Ana Vana", entity_type="main_valve", district_slug="cankaya"),
        EntityRef(id="p1", domain="water", name="Atatürk İsale", entity_type="transmission", district_slug="cankaya", metadata={"base_flow_ls": 500}),
    ])
    traffic = _FakeEngine([EntityRef(id="t1", domain="traffic", name="Atatürk Bulvarı", entity_type="road", district_slug="cankaya")])
    health = _FakeEngine([EntityRef(id="h1", domain="health", name="Ankara Şehir Hastanesi", entity_type="hospital", district_slug="cankaya")])
    education = _FakeEngine([])

    spec = CascadePresetSpec.from_dict(ANKARA_PACK.cascade_presets[0])
    executor = PresetExecutor(water=water, traffic=traffic, energy=energy, health=health, education=education)
    applied = executor.execute_preset("ankara", spec, {})

    assert applied["energy_faulted_nodes"] == ["e1"]
    assert applied["water_valves"] and applied["water_valves"][0][0] == "w1"
    assert applied["traffic_incidents"] and applied["traffic_incidents"][0][0] == "t1"
    assert applied["health_surges"] and applied["health_surges"][0][0] == "h1"


def test_cascade_links_and_scoring_respect_city_branding_and_coords() -> None:
    domain_states = {
        "energy": {
            "nodes": [{"id": "e1", "name": "Çankaya TM", "district_slug": "cankaya", "faulted": True, "status": "fault", "lng": 32.85, "lat": 39.91, "shed_mw": 80.0}],
            "affected_neighborhoods": [{"district_slug": "cankaya", "name": "Kızılay", "affected_population": 45000, "impact_level": "blackout", "shed_mw": 40.0, "lng": 32.85, "lat": 39.92}],
            "affected_facilities": [],
            "summary": {"faulted_count": 1, "shed_mw": 80.0, "blackout_neighborhoods_count": 1, "overloaded_count": 0, "avg_utilization_pct": 82.0},
        },
        "water": {
            "nodes": [{"id": "w1", "name": "Kızılay Ana Vana", "node_type": "main_valve", "district_slug": "cankaya", "status": "closed", "open_ratio": 0.0, "lng": 32.86, "lat": 39.92}],
            "edges": [],
            "affected_neighborhoods": [{"district_slug": "cankaya", "name": "Kızılay", "affected_population": 40000}],
            "affected_facilities": [],
            "summary": {"closed_valves": 1, "throttled_valves": 0, "burst_pipes": 0, "affected_population": 40000, "affected_neighborhoods_count": 1, "avg_pressure_bar": 2.9},
        },
        "traffic": {"active_incidents": [], "gridlocked_streets": [], "summary": {"active_incidents_count": 0, "gridlocked_roads_count": 0, "avg_speed_kmh": 38.0, "congestion_index": 42.0}},
        "health": {"facilities": [], "diversion_arcs": [], "summary": {"diverting_hospitals_count": 0, "avg_er_occupancy_pct": 72.0, "avg_ambulance_eta_min": 7.0}},
        "education": {"facilities": [], "rush_hour_mode": "normal", "school_traffic_zones": [], "summary": {"total_facilities": 8, "active_shuttle_buses": 0}},
    }

    ank_scored = compute_cascade_risk_and_totals(domain_states, ANKARA_PACK)
    assert ank_scored["domain_impacts"]["water"]["label"] == "Su & ASKİ"
    assert ank_scored["totals"]["total_affected_population"] == 45000  # deduplicated max(45000, 40000)

    ank_links = build_cascade_links(
        signals=ank_scored["signals"], water_aff_facilities=[], energy_aff_facilities=[], city_pack=ANKARA_PACK
    )
    assert len(ank_links) >= 1
    assert "ASKİ" in ank_links[0]["description"]
    assert "İSKİ" not in ank_links[0]["description"]

    ist_scored = compute_cascade_risk_and_totals(domain_states, ISTANBUL_PACK)
    assert ist_scored["domain_impacts"]["water"]["label"] == "Su & İSKİ"

    timeline = build_timeline(
        domain_impacts=ank_scored["domain_impacts"],
        signals=ank_scored["signals"],
        active_spec=None,
        city_pack=ANKARA_PACK,
    )
    hotspots = build_hotspots(
        signals=ank_scored["signals"],
        energy_aff_nhs=domain_states["energy"]["affected_neighborhoods"],
        water_aff_facilities=[],
        energy_aff_facilities=[],
        city_pack=ANKARA_PACK,
    )
    assert len(timeline) >= 2
    assert len(hotspots) >= 2
    assert all(31.0 < h["lng"] < 34.0 for h in hotspots)


def test_scenario_comparator_extracts_and_diffs_metrics() -> None:
    m_a = extract_metrics_from_summary({"totals": {"total_affected_population": 25000, "total_shed_mw": 40.0}, "overall_risk_score": 52.0})
    m_b = extract_metrics_from_summary({"affected_population": 60000, "shed_mw": 95.5, "risk_score": 81.0})
    rows = build_comparison_metrics(m_a, m_b)
    by_key = {r["key"]: r for r in rows}
    assert by_key["affected_population"]["delta"] == 35000.0
    assert by_key["shed_mw"]["delta"] == 55.5
    assert by_key["risk_score"]["delta"] == 29.0

"""Pure, IO-free unit tests for the decomposed Education simulation module."""

from __future__ import annotations

import pytest
from shapely.geometry import box

from app.core.simulation.protocols import (
    DomainSimulator,
    EducationRushPort,
    EntityQueryPort,
    ResetResult,
)
from app.modules.education.engine import EducationSimulationEngine
from app.modules.education.lod import education_lod_policy
from app.modules.education.schemas import MAX_PLACED_FACILITIES, EducationTopology


def _build_education_topology() -> EducationTopology:
    """Create a synthetic two-district city topology with Shapely polygons (zero IO)."""
    north_poly = box(29.00, 41.00, 29.06, 41.05)
    south_poly = box(29.00, 40.94, 29.06, 41.00)
    nh_north_a = box(29.00, 41.00, 29.03, 41.05)
    nh_south_a = box(29.00, 40.94, 29.06, 41.00)

    districts = {
        "north": {
            "id": 1, "slug": "north", "name": "Kuzey", "side": "west", "population": 90_000,
            "is_pilot": True, "center_lng": 29.03, "center_lat": 41.025,
            "polygon": north_poly, "poly_area": float(north_poly.area),
        },
        "south": {
            "id": 2, "slug": "south", "name": "Güney", "side": "west", "population": 75_000,
            "is_pilot": True, "center_lng": 29.03, "center_lat": 40.97,
            "polygon": south_poly, "poly_area": float(south_poly.area),
        },
    }
    neighborhoods = [
        {
            "id": 10, "district_slug": "north", "district_name": "Kuzey", "name": "Merkez Mah.",
            "population": 55_000, "center_lng": 29.015, "center_lat": 41.025,
            "polygon": nh_north_a, "poly_area": float(nh_north_a.area),
        },
        {
            "id": 11, "district_slug": "south", "district_name": "Güney", "name": "Sahil Mah.",
            "population": 75_000, "center_lng": 29.03, "center_lat": 40.97,
            "polygon": nh_south_a, "poly_area": float(nh_south_a.area),
        },
    ]
    facilities = {
        "sch_over_1": {
            "id": "sch_over_1", "name": "Atatürk İlkokulu", "short_name": "Atatürk İlk.",
            "facility_type": "primary_school", "district_slug": "north", "district_name": "Kuzey",
            "neighborhood": "Merkez Mah.", "side": "west", "is_pilot_district": True,
            "lng": 29.012, "lat": 41.022, "student_capacity": 800, "base_enrolled_students": 1000,
            "classrooms": 25, "shuttle_buses": 16, "water_node_id": None, "energy_node_id": None,
        },
        "sch_over_2": {
            "id": "sch_over_2", "name": "Cumhuriyet Anadolu Lisesi", "short_name": "Cumhuriyet AL",
            "facility_type": "high_school", "district_slug": "north", "district_name": "Kuzey",
            "neighborhood": "Merkez Mah.", "side": "west", "is_pilot_district": True,
            "lng": 29.020, "lat": 41.024, "student_capacity": 900, "base_enrolled_students": 990,
            "classrooms": 30, "shuttle_buses": 18, "water_node_id": None, "energy_node_id": None,
        },
        "sch_ok_near": {
            "id": "sch_ok_near", "name": "Sakin İlkokulu", "short_name": "Sakin İlk.",
            "facility_type": "primary_school", "district_slug": "north", "district_name": "Kuzey",
            "neighborhood": "Merkez Mah.", "side": "west", "is_pilot_district": True,
            "lng": 29.016, "lat": 41.023, "student_capacity": 800, "base_enrolled_students": 640,
            "classrooms": 25, "shuttle_buses": 12, "water_node_id": None, "energy_node_id": None,
        },
        "sch_far_south": {
            "id": "sch_far_south", "name": "Güney Fen Lisesi", "short_name": "Güney FL",
            "facility_type": "high_school", "district_slug": "south", "district_name": "Güney",
            "neighborhood": "Sahil Mah.", "side": "west", "is_pilot_district": True,
            "lng": 29.030, "lat": 40.960, "student_capacity": 600, "base_enrolled_students": 720,
            "classrooms": 20, "shuttle_buses": 14, "water_node_id": None, "energy_node_id": None,
        },
        "lib_south": {
            "id": "lib_south", "name": "Güney Halk Kütüphanesi", "short_name": "Güney Küt.",
            "facility_type": "library", "district_slug": "south", "district_name": "Güney",
            "neighborhood": "Sahil Mah.", "side": "west", "is_pilot_district": True,
            "lng": 29.028, "lat": 40.972, "student_capacity": 450, "base_enrolled_students": 300,
            "classrooms": 0, "shuttle_buses": 0, "water_node_id": None, "energy_node_id": None,
        },
    }
    return EducationTopology(
        city_slug="testcity",
        districts=districts,
        neighborhoods=neighborhoods,
        facilities=facilities,
        pilot_slugs=("north", "south"),
        default_center=(29.03, 41.00),
    )


def _make_engine() -> EducationSimulationEngine:
    eng = EducationSimulationEngine(city_slug="istanbul")
    eng.load_topology(_build_education_topology())
    return eng


def test_virtual_placement_coverage_and_removal() -> None:
    eng = _make_engine()
    placed = eng.place_facility(29.015, 41.023, "primary_school", name="Yeni Merkez İlkokulu", capacity=840)
    assert placed["district_slug"] == "north"
    assert placed["neighborhood"] == "Merkez Mah."
    assert placed["student_capacity"] == 840

    state = eng.compute_state("all")
    assert state["summary"]["placed_facilities_count"] == 1
    p_view = state["placed_facilities"][0]
    assert p_view["covered_population"] > 0
    assert p_view["covered_students"] > 0
    assert len(p_view["walk_ring_geojson"]["coordinates"][0]) == 65
    assert len(state["coverage_geojson"]["features"]) == 2

    # Library placement carries zero classrooms & zero shuttles and produces no relief arcs
    lib = eng.place_facility(29.025, 40.970, "library")
    assert lib["classrooms"] == 0 and lib["shuttle_buses"] == 0
    assert eng.compute_state("all")["summary"]["placed_facilities_count"] == 2

    removed = eng.remove_placed_facility(placed["id"])
    assert removed is not None and removed["id"] == placed["id"]
    assert eng.remove_placed_facility("missing_id") is None
    assert eng.compute_state("all")["summary"]["placed_facilities_count"] == 1


def test_max_10_placement_cap_and_validation() -> None:
    eng = _make_engine()
    for i in range(MAX_PLACED_FACILITIES):
        eng.place_facility(29.015 + i * 0.001, 41.020, "primary_school")
    assert len(eng.placed_facilities) == MAX_PLACED_FACILITIES

    with pytest.raises(ValueError, match=str(MAX_PLACED_FACILITIES)):
        eng.place_facility(29.025, 41.020, "primary_school")

    with pytest.raises(ValueError, match="Invalid facility_type"):
        eng.place_facility(29.015, 41.020, "stadium")

    eng.reset_state("all")
    with pytest.raises(ValueError, match="finite"):
        eng.place_facility(float("nan"), 41.02, "library")


def test_proportional_overcrowding_relief_conservation() -> None:
    eng = _make_engine()
    # Cap 200 -> usable capacity = round(200 * 0.92) = 184 < combined excess (328 + 234 = 562)
    eng.place_facility(29.015, 41.023, "primary_school", capacity=200)
    state = eng.compute_state("all")

    arcs = state["relief_arcs"]
    relieved_ids = {a["from_school_id"] for a in arcs}
    assert relieved_ids == {"sch_over_1", "sch_over_2"}  # excludes 80% school & >5km south school

    total_relieved = sum(a["relieved_students"] for a in arcs)
    assert 0 < total_relieved <= int(round(200 * 0.92))
    assert state["summary"]["total_relieved_students"] == total_relieved

    by_from = {a["from_school_id"]: a for a in arcs}
    # Primary school at 125% occupancy & same level gets higher proportional share than 110% high school
    assert by_from["sch_over_1"]["relieved_students"] > by_from["sch_over_2"]["relieved_students"]
    assert by_from["sch_over_1"]["new_class_size"] < by_from["sch_over_1"]["old_class_size"]

    fac_by_id = {f["id"]: f for f in state["facilities"]}
    assert fac_by_id["sch_over_1"]["enrolled_students"] == 1000 - by_from["sch_over_1"]["relieved_students"]
    assert fac_by_id["sch_ok_near"]["relieved_students"] == 0
    assert fac_by_id["sch_far_south"]["relieved_students"] == 0


def test_rush_hour_modes_shuttle_zones_and_port() -> None:
    eng = _make_engine()
    assert isinstance(eng, EducationRushPort)
    assert isinstance(eng, EntityQueryPort)

    normal_state = eng.compute_state("all")
    assert normal_state["rush_hour_mode"] == "normal"
    assert normal_state["school_traffic_zones"] == []
    assert normal_state["summary"]["school_zone_congestion_added_pct"] == 0.0
    assert eng.get_school_zone_pressure() == {}
    normal_shuttles = normal_state["summary"]["active_shuttle_buses"]

    ver_before = eng.get_state_version()
    assert eng.set_rush_hour_mode("morning_dropoff") == "morning_dropoff"
    assert eng.get_rush_hour_mode() == "morning_dropoff"
    assert eng.get_state_version() > ver_before

    morning = eng.compute_state("all")
    assert morning["summary"]["active_shuttle_buses"] > normal_shuttles
    assert len(morning["school_traffic_zones"]) == 4  # 4 schools, excluding 0-shuttle library
    for z in morning["school_traffic_zones"]:
        assert 320 <= z["radius_m"] <= 520
        assert 14.0 <= z["congestion_added_pct"] <= 32.0
        assert z["geojson"]["type"] == "Polygon"
    pressure = eng.get_school_zone_pressure()
    assert "north" in pressure and "south" in pressure and pressure["north"] > 0.0

    eng.set_rush_hour_mode("afternoon_pickup")
    afternoon = eng.compute_state("all")
    assert afternoon["rush_hour_window"] == "15:15–16:45"
    assert afternoon["summary"]["active_shuttle_buses"] < morning["summary"]["active_shuttle_buses"]
    for z in afternoon["school_traffic_zones"]:
        assert 350 <= z["radius_m"] <= 560
        assert 12.0 <= z["congestion_added_pct"] <= 26.0

    with pytest.raises(ValueError, match="Invalid rush-hour mode"):
        eng.set_rush_hour_mode("midnight")


def test_district_filtering_cache_reset_and_entity_query_port() -> None:
    eng = _make_engine()
    p_north = eng.place_facility(29.015, 41.023, "primary_school", name="Kuzey Yeni Okul")
    eng.place_facility(29.030, 40.968, "library", name="Güney Yeni Kütüphane")

    north_view = eng.compute_state(district_filter="north")
    assert north_view["district"] == "north"
    assert all(f["district_slug"] == "north" for f in north_view["facilities"])
    assert len(north_view["placed_facilities"]) == 1
    # VersionedDistrictCache hit returns identical cached object
    assert eng.compute_state(district="north") is north_view

    # EntityQueryPort queries (both protocol kwargs and cascade alias kwargs)
    schools_north = eng.find_entities(entity_type="primary_school", district="north")
    assert {e.id for e in schools_north} == {"sch_over_1", "sch_ok_near", p_north["id"]}
    by_hint = eng.find_entities(kind="school", district_slug="north", name_hints=["Ataturk", "Cumhuriyet"])
    assert [e.id for e in by_hint] == ["sch_over_1", "sch_over_2"]
    libs = eng.find_entities(name_contains="kutuphane")
    assert len(libs) == 2
    assert eng.get_entity(p_north["id"]) is not None
    assert eng.get_entity("unknown") is None

    # District-scoped reset clears only north placements and resets rush hour
    eng.set_rush_hour_mode("morning_dropoff")
    res = eng.reset_state("north")
    assert isinstance(res, ResetResult)
    assert res.cleared_items == 1
    assert eng.rush_hour_mode == "normal"
    assert len(eng.placed_facilities) == 1 and eng.placed_facilities[0]["district_slug"] == "south"

    # LOD policy check & mutable state export/import round-trip
    assert isinstance(eng, DomainSimulator)
    eng.set_rush_hour_mode("afternoon_pickup")
    exported = eng.export_mutable_state()
    eng.reset_state("all")
    assert eng.rush_hour_mode == "normal" and len(eng.placed_facilities) == 0
    eng.import_mutable_state(exported)
    assert eng.rush_hour_mode == "afternoon_pickup" and len(eng.placed_facilities) == 1

    assert education_lod_policy.passes_facility({"facility_type": "university", "status": "optimal"}, lod=0)
    assert education_lod_policy.passes_facility({"facility_type": "primary_school", "status": "overloaded"}, lod=0)
    assert not education_lod_policy.passes_facility({"facility_type": "library", "status": "optimal"}, lod=0)

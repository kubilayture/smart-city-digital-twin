"""Pure, IO-free offline unit tests for the decomposed Health simulation engine."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

from shapely.geometry import Polygon

from app.cities.registry import city_registry
from app.core.simulation.protocols import (
    DomainSimulator,
    EntityQueryPort,
    ResetResult,
    TrafficSpeedContext,
    TrafficSpeedPort,
)
from app.core.spatial.lod import DomainLodPolicy
from app.modules.health.engine import (
    DISTRICT_DISPLAY_NAMES,
    ISOCHRONE_BANDS,
    HealthSimulationEngine,
)
from app.modules.health.isochrone import ambulance_speed_kmh, estimate_ambulance_trip
from app.modules.health.lod import HEALTH_LOD_POLICY, HealthLodPolicy
from app.modules.health.schemas import ISOCHRONE_VERTICES, HealthTopology
from app.modules.health.surge_solver import solve_er_surge_and_diversions

BACKEND_ROOT = Path(__file__).resolve().parents[2]
HEALTH_DIR = BACKEND_ROOT / "app" / "modules" / "health"


class FakeTrafficSpeedPort:
    """In-memory controllable `TrafficSpeedPort` for deterministic offline testing."""

    def __init__(
        self,
        speed_factor: float = 1.0,
        congestion_index: float = 28.0,
        avg_speed_kmh: float = 42.0,
        baseline_speed_kmh: float = 42.0,
        version: int = 1,
    ) -> None:
        self.speed_factor = speed_factor
        self.congestion_index = congestion_index
        self.avg_speed_kmh = avg_speed_kmh
        self.baseline_speed_kmh = baseline_speed_kmh
        self.version = version

    def get_speed_context(self, district: str = "all") -> TrafficSpeedContext:
        return TrafficSpeedContext(
            speed_factor=self.speed_factor,
            congestion_index=self.congestion_index,
            avg_speed_kmh=self.avg_speed_kmh,
            baseline_speed_kmh=self.baseline_speed_kmh,
        )

    def get_state_version(self) -> int:
        return self.version


def _square_poly(lng: float, lat: float, half_deg: float = 0.02) -> Polygon:
    return Polygon(
        [
            (lng - half_deg, lat - half_deg),
            (lng + half_deg, lat - half_deg),
            (lng + half_deg, lat + half_deg),
            (lng - half_deg, lat + half_deg),
            (lng - half_deg, lat - half_deg),
        ]
    )


def _make_facility(
    fid: str,
    name: str,
    *,
    short_name: str | None = None,
    facility_type: str = "hospital",
    district_slug: str = "kadikoy",
    district_name: str = "Kadıköy",
    neighborhood: str = "Göztepe",
    side: str = "asia",
    lng: float = 29.058,
    lat: float = 40.986,
    er_beds: int = 50,
    icu_beds: int = 20,
    base_er_occ: float = 70.0,
    trauma_level: int = 1,
) -> dict[str, Any]:
    return {
        "id": fid,
        "name": name,
        "short_name": short_name or name,
        "facility_type": facility_type,
        "district_slug": district_slug,
        "district_name": district_name,
        "neighborhood": neighborhood,
        "side": side,
        "is_pilot_district": True,
        "lng": lng,
        "lat": lat,
        "bed_capacity": er_beds * 8,
        "er_beds": er_beds,
        "icu_beds": icu_beds,
        "base_er_occupancy_pct": base_er_occ,
        "base_icu_occupancy_pct": 72.0,
        "ambulances_available": 4,
        "trauma_level": trauma_level,
        "water_node_id": None,
        "energy_node_id": None,
    }


def _istanbul_topology() -> HealthTopology:
    kad_poly = _square_poly(29.05, 40.985, 0.04)
    bes_poly = _square_poly(29.01, 41.045, 0.03)
    nh_poly = _square_poly(29.058, 40.986, 0.015)

    districts = {
        "kadikoy": {
            "id": 1,
            "slug": "kadikoy",
            "name": "Kadıköy",
            "side": "asia",
            "population": 462_000,
            "is_pilot": True,
            "center_lng": 29.05,
            "center_lat": 40.985,
            "polygon": kad_poly,
            "poly_area": float(kad_poly.area),
        },
        "besiktas": {
            "id": 2,
            "slug": "besiktas",
            "name": "Beşiktaş",
            "side": "europe",
            "population": 167_000,
            "is_pilot": True,
            "center_lng": 29.01,
            "center_lat": 41.045,
            "polygon": bes_poly,
            "poly_area": float(bes_poly.area),
        },
    }
    neighborhoods = [
        {
            "id": 10,
            "district_slug": "kadikoy",
            "district_name": "Kadıköy",
            "name": "Göztepe",
            "population": 42_000,
            "center_lng": 29.058,
            "center_lat": 40.986,
            "polygon": nh_poly,
            "poly_area": float(nh_poly.area),
        }
    ]
    facilities = {
        "h_goztepe": _make_facility(
            "h_goztepe",
            "Göztepe Prof. Dr. Süleyman Yalçın Şehir Hastanesi",
            short_name="Göztepe Şehir Hast.",
            facility_type="city_hospital",
            district_slug="kadikoy",
            district_name="Kadıköy",
            side="asia",
            lng=29.058,
            lat=40.986,
            er_beds=80,
            base_er_occ=80.0,
            trauma_level=1,
        ),
        "h_haydarpasa": _make_facility(
            "h_haydarpasa",
            "Haydarpaşa Numune Eğitim ve Araştırma Hastanesi",
            short_name="Haydarpaşa Numune EAH",
            facility_type="training_hospital",
            district_slug="kadikoy",
            district_name="Kadıköy",
            side="asia",
            lng=29.024,
            lat=40.997,
            er_beds=60,
            base_er_occ=68.0,
            trauma_level=1,
        ),
        "h_kadikoy_t3": _make_facility(
            "h_kadikoy_t3",
            "Kadıköy Semt Hastanesi",
            short_name="Kadıköy Semt",
            facility_type="hospital",
            district_slug="kadikoy",
            district_name="Kadıköy",
            side="asia",
            lng=29.052,
            lat=40.988,
            er_beds=40,
            base_er_occ=55.0,
            trauma_level=3,
        ),
        "h_kadikoy_full": _make_facility(
            "h_kadikoy_full",
            "Acıbadem Dolu Hastanesi",
            short_name="Acıbadem Dolu",
            facility_type="hospital",
            district_slug="kadikoy",
            district_name="Kadıköy",
            side="asia",
            lng=29.048,
            lat=40.992,
            er_beds=40,
            base_er_occ=93.0,
            trauma_level=1,
        ),
        "h_kadikoy_asm": _make_facility(
            "h_kadikoy_asm",
            "Caferağa Aile Sağlığı Merkezi",
            short_name="Caferağa ASM",
            facility_type="asm",
            district_slug="kadikoy",
            district_name="Kadıköy",
            side="asia",
            lng=29.055,
            lat=40.987,
            er_beds=10,
            base_er_occ=40.0,
            trauma_level=3,
        ),
        "h_far_pendik": _make_facility(
            "h_far_pendik",
            "Pendik Uzak Devlet Hastanesi",
            short_name="Pendik Devlet",
            facility_type="hospital",
            district_slug="pendik",
            district_name="Pendik",
            side="asia",
            lng=29.275,
            lat=40.880,  # > 18 km away from Göztepe
            er_beds=80,
            base_er_occ=50.0,
            trauma_level=1,
        ),
        "h_besiktas": _make_facility(
            "h_besiktas",
            "Beşiktaş Sait Çiftçi Devlet Hastanesi",
            short_name="Beşiktaş Sait Çiftçi",
            facility_type="hospital",
            district_slug="besiktas",
            district_name="Beşiktaş",
            side="europe",
            lng=29.007,
            lat=41.043,
            er_beds=50,
            base_er_occ=60.0,
            trauma_level=1,
        ),
    }
    return HealthTopology(
        city_slug="istanbul",
        districts=districts,
        neighborhoods=neighborhoods,
        facilities=facilities,
    )


def test_isochrone_64_vertices_and_contraction_under_congestion() -> None:
    traffic_port = FakeTrafficSpeedPort(
        speed_factor=1.05, congestion_index=22.0, avg_speed_kmh=46.0, baseline_speed_kmh=43.8, version=1
    )
    assert isinstance(traffic_port, TrafficSpeedPort)

    engine = HealthSimulationEngine(city_slug="istanbul", traffic_speed_port=traffic_port)
    engine.load_topology(_istanbul_topology())
    origin = engine.set_isochrone(lng=29.058, lat=40.986, origin_name="Göztepe Kavşağı")
    assert origin["district_slug"] == "kadikoy"
    assert engine.active_isochrone_req is not None
    assert engine.active_isochrone_req.origin_name == "Göztepe Kavşağı"

    free_state = engine.compute_state("all")
    free_iso = free_state["active_isochrone"]
    assert free_iso is not None

    features = free_iso["geojson"]["features"]
    assert [f["properties"]["minutes"] for f in features] == [15, 10, 5]
    for feat in features:
        ring = feat["geometry"]["coordinates"][0]
        assert len(ring) == ISOCHRONE_VERTICES + 1  # 64 vertices + closing vertex
        assert ring[0] == ring[-1]
        assert Polygon(ring).is_valid
        assert feat["properties"]["area_km2"] > 0.0
        assert feat["properties"]["covered_population"] > 0

    bands_free = {b["minutes"]: b for b in free_iso["bands"]}
    assert [b["minutes"] for b in free_iso["bands"]] == [5, 10, 15]
    assert bands_free[5]["area_km2"] < bands_free[10]["area_km2"] < bands_free[15]["area_km2"]

    # Switch fake traffic port to heavy congestion and bump its version -> cache must recompute
    traffic_port.speed_factor = 0.52
    traffic_port.congestion_index = 84.0
    traffic_port.avg_speed_kmh = 21.8
    traffic_port.version = 2

    cong_state = engine.compute_state("all")
    assert cong_state is not free_state
    cong_iso = cong_state["active_isochrone"]
    assert cong_iso is not None
    bands_cong = {b["minutes"]: b for b in cong_iso["bands"]}

    for mins in (5, 10, 15):
        assert bands_cong[mins]["area_km2"] < bands_free[mins]["area_km2"] * 0.4
        assert bands_cong[mins]["radius_km"] < bands_free[mins]["radius_km"]

    # Nearest hospital ETAs must increase significantly under congestion
    assert cong_iso["nearest_hospitals"][0]["eta_min"] > free_iso["nearest_hospitals"][0]["eta_min"]
    assert cong_state["ambulance_speed_kmh"] < free_state["ambulance_speed_kmh"]


def test_ankara_vs_istanbul_bosphorus_policy_regression() -> None:
    city_registry.discover()
    ist_policy = city_registry.get("istanbul").geography_policy
    ank_policy = city_registry.get("ankara").geography_policy

    speed_kmh = ambulance_speed_kmh(1.0)
    assert speed_kmh == 44.0

    # 1. Istanbul cross-strait (europe <-> asia) MUST apply Bosphorus detour (+3.2 km, +4.5 min)
    ist_same = estimate_ambulance_trip(
        29.007, 41.043, "europe", 29.058, 40.986, "europe", speed_kmh, 1.0, ist_policy
    )
    ist_cross = estimate_ambulance_trip(
        29.007, 41.043, "europe", 29.058, 40.986, "asia", speed_kmh, 1.0, ist_policy
    )
    assert ist_same.crossed_strait is False
    assert ist_cross.crossed_strait is True
    # Extra road km = straight_km * (1.48 - 1.32) + 3.2 > 3.2 km
    extra_km = ist_cross.road_distance_km - ist_same.road_distance_km
    assert extra_km > 3.2
    # Extra ETA = extra_drive_min + 4.5 min bridge overhead
    extra_drive_min = (extra_km / speed_kmh) * 60.0
    assert math.isclose(ist_cross.eta_min - ist_same.eta_min, extra_drive_min + 4.5, abs_tol=0.2)

    # 2. Ankara cross-district (merkez <-> kuzey/guney/dogu/bati) MUST add 0.0 Bosphorus penalty
    ank_same = estimate_ambulance_trip(
        32.854, 39.920, "merkez", 32.863, 40.005, "merkez", speed_kmh, 1.0, ank_policy
    )
    for other_side in ("kuzey", "guney", "dogu", "bati"):
        ank_cross = estimate_ambulance_trip(
            32.854, 39.920, "merkez", 32.863, 40.005, other_side, speed_kmh, 1.0, ank_policy
        )
        assert ank_cross.crossed_strait is False
        assert ank_cross.road_distance_km == ank_same.road_distance_km
        assert ank_cross.eta_min == ank_same.eta_min

    # 3. Full Ankara engine isochrone from Çankaya (merkez) to a Kuzey hospital incurs 0 penalty
    ank_port = FakeTrafficSpeedPort(speed_factor=1.0, congestion_index=32.0, version=1)
    ank_engine = HealthSimulationEngine(city_slug="ankara", traffic_speed_port=ank_port)
    ank_engine.load_topology(
        HealthTopology(
            city_slug="ankara",
            districts={
                "cankaya": {
                    "id": 101,
                    "slug": "cankaya",
                    "name": "Çankaya",
                    "side": "merkez",
                    "population": 942_000,
                    "is_pilot": True,
                    "center_lng": 32.854,
                    "center_lat": 39.903,
                    "polygon": _square_poly(32.854, 39.903, 0.05),
                    "poly_area": 0.01,
                },
                "cubuk": {
                    "id": 102,
                    "slug": "cubuk",
                    "name": "Çubuk",
                    "side": "kuzey",
                    "population": 99_000,
                    "is_pilot": False,
                    "center_lng": 32.870,
                    "center_lat": 39.970,
                    "polygon": _square_poly(32.870, 39.970, 0.05),
                    "poly_area": 0.01,
                },
            },
            facilities={
                "ank_kuzey": _make_facility(
                    "ank_kuzey",
                    "Çubuk Bölge Hastanesi",
                    district_slug="cubuk",
                    district_name="Çubuk",
                    side="kuzey",
                    lng=32.863,
                    lat=39.960,
                    er_beds=50,
                    base_er_occ=65.0,
                )
            },
        )
    )
    iso = ank_engine.compute_isochrone(lng=32.854, lat=39.920)
    expected = estimate_ambulance_trip(
        32.854, 39.920, "merkez", 32.863, 39.960, "kuzey", speed_kmh, 1.0, ank_policy
    )
    assert iso["origin"]["side"] == "merkez"
    assert iso["nearest_hospitals"][0]["distance_km"] == expected.road_distance_km
    assert iso["nearest_hospitals"][0]["eta_min"] == expected.eta_min


def test_er_surge_overflow_and_trauma_aware_hospital_diversion() -> None:
    topo = _istanbul_topology()
    ist_policy = city_registry.get("istanbul").geography_policy

    # Göztepe has 80 ER beds @ 80% (64 occupied). Adding +40 surge -> 104 > 96% (77) -> overflow = 104 - 76 = 28.
    # Receiver headroom (<92%):
    # - Haydarpaşa (same side, trauma 1, 60 beds @ 68% = 41 occ, max safe <55.2 -> 55): headroom = 14
    # - Kadıköy Semt (same side, trauma 3, 40 beds @ 55% = 22 occ, max safe <36.8 -> 36): headroom = 14
    # - Acıbadem Dolu (93% >= 92%): excluded!
    # - Caferağa ASM (facility_type='asm'): excluded!
    # - Pendik Uzak (>15 km): excluded!
    # - Beşiktaş (cross-strait europe, trauma 1): ranked after same-side hospitals!
    states, arcs = solve_er_surge_and_diversions(
        topo.facilities,
        surge_patients={"h_goztepe": 40},
        traffic_speed_factor=1.0,
        ambulance_speed_kmh_val=44.0,
        geography_policy=ist_policy,
    )

    src = states["h_goztepe"]
    assert src["status"] == "diverting"
    assert src["surge_patients"] == 40
    assert src["surge_added_patients"] == 40
    assert src["overflow_patients"] == 28
    assert src["diverted_out"] == 28
    assert sum(a["diverted_patients"] for a in arcs) == 28

    # Trauma level 1 Haydarpaşa MUST be first receiver, then same-side level 3 Kadıköy Semt
    assert [a["to_hospital_id"] for a in arcs] == ["h_haydarpasa", "h_kadikoy_t3"]
    assert arcs[0]["diverted_patients"] == 14
    assert arcs[1]["diverted_patients"] == 14

    # Excluded facilities must receive 0 patients
    assert states["h_kadikoy_full"]["diverted_in"] == 0
    assert states["h_kadikoy_asm"]["diverted_in"] == 0
    assert states["h_far_pendik"]["diverted_in"] == 0
    assert states["h_besiktas"]["diverted_in"] == 0

    # Every receiving hospital MUST stay strictly below 92% capacity cap
    for rid in ("h_haydarpasa", "h_kadikoy_t3"):
        rec = states[rid]
        assert (rec["er_occupied_beds"] / rec["er_beds"]) < 0.92
        assert rec["er_occupancy_pct"] < 92.0

    # Extra surge beyond same-side headroom spills over to cross-strait Beşiktaş (<= 15 km, trauma 1)
    states_heavy, arcs_heavy = solve_er_surge_and_diversions(
        topo.facilities,
        surge_patients={"h_goztepe": 50},
        traffic_speed_factor=1.0,
        ambulance_speed_kmh_val=44.0,
        geography_policy=ist_policy,
    )
    assert [a["to_hospital_id"] for a in arcs_heavy] == ["h_haydarpasa", "h_kadikoy_t3", "h_besiktas"]
    assert states_heavy["h_besiktas"]["diverted_in"] == 10
    assert states_heavy["h_far_pendik"]["diverted_in"] == 0  # Still > 15 km


def test_district_filtering_entity_query_port_lod_and_lifecycle() -> None:
    port = FakeTrafficSpeedPort(speed_factor=0.95, congestion_index=40.0, version=1)
    engine = HealthSimulationEngine(city_slug="istanbul", traffic_speed_port=port)
    engine.load_topology(_istanbul_topology())

    assert isinstance(engine, DomainSimulator)
    assert isinstance(engine, EntityQueryPort)
    assert isinstance(HEALTH_LOD_POLICY, DomainLodPolicy)
    assert isinstance(HealthLodPolicy(), DomainLodPolicy)
    assert len(ISOCHRONE_BANDS) == 3
    assert "kadikoy" in DISTRICT_DISPLAY_NAMES

    # Trigger surge causing cross-district diversion Kadıköy -> Beşiktaş
    engine.set_hospital_surge("h_goztepe", 50)

    all_state = engine.compute_state("all")
    assert all_state is engine.compute_state(district="all")  # Full-state cache hit
    assert len(all_state["facilities"]) == 7

    kad_state = engine.compute_state(district="kadikoy")
    assert kad_state is engine.compute_state(district_filter="kadikoy")  # District cache hit
    assert all(f["district_slug"] == "kadikoy" for f in kad_state["facilities"])
    assert len(kad_state["diversion_arcs"]) == 3

    bes_state = engine.compute_state(district_filter="besiktas")
    assert [f["id"] for f in bes_state["facilities"]] == ["h_besiktas"]
    assert len(bes_state["diversion_arcs"]) == 1
    assert bes_state["diversion_arcs"][0]["to_hospital_id"] == "h_besiktas"

    # EntityQueryPort: both protocol kwargs and hint kwargs + Turkish diacritic folding
    by_hints = engine.find_entities(kind="hospital", district_slug="kadikoy", name_hints=["goztepe", "numune"])
    assert [ref.id for ref in by_hints] == ["h_goztepe", "h_haydarpasa"]

    by_protocol = engine.find_entities(entity_type="hospital", district="kadikoy")
    assert "h_kadikoy_asm" not in {ref.id for ref in by_protocol}
    assert engine.find_entities(entity_type="asm", district="kadikoy")[0].id == "h_kadikoy_asm"

    ref = engine.get_entity("h_besiktas")
    assert ref is not None and ref.domain == "health" and ref.district_slug == "besiktas"

    # HealthLodPolicy preserves city hospitals & surging/diverting facilities, culls normal ASM
    assert HEALTH_LOD_POLICY.passes_facility({"facility_type": "city_hospital", "status": "normal"}, 0) is True
    assert HEALTH_LOD_POLICY.passes_facility({"facility_type": "asm", "status": "normal"}, 0) is False
    assert HEALTH_LOD_POLICY.passes_facility({"facility_type": "asm", "status": "normal"}, 1) is False
    assert HEALTH_LOD_POLICY.passes_facility({"facility_type": "asm", "status": "normal"}, 2) is True
    assert HEALTH_LOD_POLICY.passes_facility({"facility_type": "asm", "status": "diverting"}, 0) is True
    assert HEALTH_LOD_POLICY.passes_facility({"facility_type": "hospital", "surge_patients": 5}, 0) is True

    # Snapshot export/import & reset lifecycle
    engine.set_isochrone(29.058, 40.986, origin_name="Test")
    snap = engine.export_mutable_state()
    engine.clear_isochrone()
    assert engine.active_isochrone_req is None

    res = engine.reset_state("kadikoy")
    assert isinstance(res, ResetResult)
    assert res.domain == "health" and res.cleared_items == 1
    assert engine.surge_patients == {}

    engine.import_mutable_state(snap)
    assert engine.surge_patients == {"h_goztepe": 50}
    assert engine.active_isochrone_req is not None


def test_health_module_hygiene_and_line_limits() -> None:
    for path in sorted(HEALTH_DIR.glob("*.py")):
        src = path.read_text(encoding="utf-8")
        lines = src.splitlines()
        assert len(lines) <= 320, f"{path.name} exceeded 320 lines ({len(lines)})"
        assert "ASIAN_SIDE_DISTRICTS" not in src, f"Hardcoded Istanbul side list found in {path.name}"
        assert 'city_slug == "istanbul"' not in src, f"Hardcoded city branch found in {path.name}"
        assert "city_slug == 'istanbul'" not in src, f"Hardcoded city branch found in {path.name}"

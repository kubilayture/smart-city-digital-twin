"""Offline unit tests for BBox culling, OCP LodPolicyRegistry, caches, and AlertService."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any
from unittest.mock import AsyncMock

import pytest

from app.core.messaging.alerts import AlertService, serialize_alert
from app.core.models import Alert
from app.core.simulation.cache import StateCacheMixin, VersionedDistrictCache
from app.core.spatial.bbox import (
    coords_intersect_bbox,
    geojson_feature_intersects_bbox,
    parse_bbox,
    point_in_bbox,
)
from app.core.spatial.lod import (
    DefaultLodPolicy,
    LodPolicyRegistry,
    lod_registry,
    project_network_payload,
)


def test_bbox_parsing_and_intersections() -> None:
    bbox = parse_bbox("28.90,40.95,29.10,41.05")
    assert bbox == (28.90, 40.95, 29.10, 41.05)
    assert parse_bbox(None) is None
    assert parse_bbox("bad,bbox") is None
    assert parse_bbox("29.10,40.95,28.90,41.05") is None
    assert parse_bbox("-200,40,29,41") is None

    assert point_in_bbox(29.00, 41.00, bbox) is True
    assert point_in_bbox(32.85, 39.92, bbox) is False
    assert coords_intersect_bbox([[28.80, 41.00], [29.20, 41.00]], bbox) is True
    assert coords_intersect_bbox([[32.80, 39.90], [32.90, 39.95]], bbox) is False

    feat_in = {
        "type": "Feature",
        "geometry": {"type": "Polygon", "coordinates": [[[28.95, 40.98], [29.05, 40.98], [29.05, 41.02], [28.95, 40.98]]]},
    }
    feat_out = {
        "type": "Feature",
        "geometry": {"type": "Point", "coordinates": [32.85, 39.92]},
    }
    assert geojson_feature_intersects_bbox(feat_in, bbox) is True
    assert geojson_feature_intersects_bbox(feat_out, bbox) is False


def test_lod_projection_all_five_domains_and_critical_preservation() -> None:
    assert set(lod_registry.registered_domains()) == {"education", "energy", "health", "traffic", "water"}

    # 1. Water: LOD 0 keeps main_valve + closed junction, culls normal junction
    water_payload = {
        "summary": {"total_valves": 3},
        "nodes": [
            {"id": "n1", "node_type": "main_valve", "status": "operational", "open_ratio": 1.0, "lng": 29.02, "lat": 41.00},
            {"id": "n2", "node_type": "junction", "status": "operational", "open_ratio": 1.0, "lng": 29.02, "lat": 41.00},
            {"id": "n3", "node_type": "junction", "status": "closed", "open_ratio": 0.0, "lng": 29.02, "lat": 41.00},
        ],
        "edges": [
            {"id": "e1", "edge_type": "transmission", "status": "operational", "coordinates": [[29.0, 41.0], [29.05, 41.0]]},
            {"id": "e2", "edge_type": "service", "status": "operational", "coordinates": [[29.0, 41.0], [29.05, 41.0]]},
            {"id": "e3", "edge_type": "service", "status": "burst", "coordinates": [[29.0, 41.0], [29.05, 41.0]]},
        ],
        "affected_neighborhoods": [{"name": "Caferağa", "geometry": {"type": "Polygon"}}],
        "affected_neighborhood_geojson": {"type": "FeatureCollection", "features": []},
    }
    w_lod0 = project_network_payload(water_payload, domain="water", lod=0, state_version=7)
    assert [n["id"] for n in w_lod0["nodes"]] == ["n1", "n3"]
    assert [e["id"] for e in w_lod0["edges"]] == ["e1", "e3"]
    assert "geometry" not in w_lod0["affected_neighborhoods"][0]
    assert "geometry" in water_payload["affected_neighborhoods"][0]  # non-mutating
    assert w_lod0["meta"]["state_version"] == 7
    assert w_lod0["meta"]["culled_ratio_pct"] > 0.0

    # 2. Traffic: LOD 0 keeps highway + incident street, culls normal arterial
    traffic_payload = {
        "nodes": [{"id": "t1", "node_type": "interchange", "status": "normal", "lng": 29.0, "lat": 41.0}],
        "edges": [
            {"id": "r1", "road_class": "highway", "status": "normal", "coordinates": [[29.0, 41.0], [29.05, 41.0]]},
            {"id": "r2", "road_class": "arterial", "status": "normal", "coordinates": [[29.0, 41.0], [29.05, 41.0]]},
            {"id": "r3", "road_class": "local", "status": "accident", "incident_type": "accident", "coordinates": [[29.0, 41.0], [29.05, 41.0]]},
        ],
    }
    t_lod0 = project_network_payload(traffic_payload, domain="traffic", lod=0)
    assert [e["id"] for e in t_lod0["edges"]] == ["r1", "r3"]

    # 3. Energy: LOD 0 keeps main_substation + faulted transformer
    energy_payload = {
        "nodes": [
            {"id": "en1", "node_type": "main_substation", "status": "normal", "lng": 29.0, "lat": 41.0},
            {"id": "en2", "node_type": "transformer", "status": "normal", "lng": 29.0, "lat": 41.0},
            {"id": "en3", "node_type": "transformer", "status": "fault", "faulted": True, "lng": 29.0, "lat": 41.0},
        ],
        "edges": [
            {"id": "el1", "edge_type": "hv_line", "status": "normal", "coordinates": [[29.0, 41.0], [29.05, 41.0]]},
            {"id": "el2", "edge_type": "mv_feeder", "status": "normal", "coordinates": [[29.0, 41.0], [29.05, 41.0]]},
        ],
    }
    e_lod0 = project_network_payload(energy_payload, domain="energy", lod=0)
    assert [n["id"] for n in e_lod0["nodes"]] == ["en1", "en3"]
    assert [e["id"] for e in e_lod0["edges"]] == ["el1"]

    # 4. Health: LOD 0 keeps city_hospital + diverting ASM, culls normal ASM
    health_payload = {
        "facilities": [
            {"id": "h1", "facility_type": "city_hospital", "status": "normal", "lng": 29.0, "lat": 41.0},
            {"id": "h2", "facility_type": "asm", "status": "normal", "lng": 29.0, "lat": 41.0},
            {"id": "h3", "facility_type": "asm", "status": "diverting", "lng": 29.0, "lat": 41.0},
        ]
    }
    h_lod0 = project_network_payload(health_payload, domain="health", lod=0)
    assert [f["id"] for f in h_lod0["facilities"]] == ["h1", "h3"]

    # 5. Education: LOD 0 keeps university + overloaded school, culls normal library
    edu_payload = {
        "facilities": [
            {"id": "ed1", "facility_type": "university", "status": "optimal", "lng": 29.0, "lat": 41.0},
            {"id": "ed2", "facility_type": "library", "status": "optimal", "lng": 29.0, "lat": 41.0},
            {"id": "ed3", "facility_type": "primary_school", "status": "overloaded", "lng": 29.0, "lat": 41.0},
        ]
    }
    ed_lod0 = project_network_payload(edu_payload, domain="education", lod=0)
    assert [f["id"] for f in ed_lod0["facilities"]] == ["ed1", "ed3"]

    # 6. OCP extensibility: custom domain policy works without modifying core
    class CustomTelecomPolicy(DefaultLodPolicy):
        domain = "telecom"

        def passes_node(self, item: dict[str, Any], lod: int) -> bool:
            return lod >= 1 or item.get("node_type") == "core_tower"

    custom_reg = LodPolicyRegistry((CustomTelecomPolicy(),))
    tel = project_network_payload(
        {"nodes": [{"id": "c1", "node_type": "core_tower"}, {"id": "c2", "node_type": "microcell"}]},
        domain="telecom",
        lod=0,
        registry=custom_reg,
    )
    assert [n["id"] for n in tel["nodes"]] == ["c1"]


def test_versioned_district_cache_and_mixin_isolation() -> None:
    cache = VersionedDistrictCache()
    calls = 0

    def compute() -> dict[str, Any]:
        nonlocal calls
        calls += 1
        return {"calls": calls}

    assert cache.get_or_compute("kadikoy", (1,), compute) == {"calls": 1}
    assert cache.get_or_compute("kadikoy", (1,), compute) == {"calls": 1}  # cache hit
    assert cache.get_or_compute("besiktas", (1,), compute) == {"calls": 2}
    assert cache.size == 2

    # Version change invalidates all previous district entries
    assert cache.get_or_compute("kadikoy", (2,), compute) == {"calls": 3}
    assert cache.size == 1
    assert cache.get("besiktas", (2,)) is None

    # Mixin instances must NEVER share mutable district cache dicts
    class DummyEngine(StateCacheMixin):
        pass

    e1, e2 = DummyEngine(), DummyEngine()
    e1.get_or_compute_district_state("kadikoy", compute_fn=lambda: {"city": "istanbul"})
    e2.get_or_compute_district_state("cankaya", compute_fn=lambda: {"city": "ankara"})
    assert e1._ensure_district_cache() is not e2._ensure_district_cache()
    e1.bump_state_version()
    assert e1._ensure_district_cache().size == 0
    assert e2._ensure_district_cache().size == 1


@pytest.mark.asyncio
async def test_alert_service_serialization_and_broadcast() -> None:
    alert = Alert(
        id=uuid.uuid4(),
        city_slug="ankara",
        severity="critical",
        domain="energy",
        title="Çankaya 154 kV Arızası",
        message="Test mesajı",
        district="Çankaya",
        affected_summary={"shed_mw": 42.5},
        acknowledged=False,
        created_at=datetime.now(timezone.utc),
    )
    serialized = serialize_alert(alert)
    assert serialized["city"] == "ankara"
    assert serialized["affected_summary"] == {"shed_mw": 42.5}

    published: list[tuple[str, dict[str, Any], str | None]] = []

    async def fake_publish(event_type: str, data: dict[str, Any], domain: str | None) -> None:
        published.append((event_type, data, domain))

    fake_db = AsyncMock()
    fake_db.add = lambda obj: setattr(obj, "id", uuid.uuid4())
    svc = AlertService(publisher=fake_publish)
    out = await svc.create_and_broadcast(
        fake_db,
        city_slug="istanbul",
        domain="water",
        severity="warning",
        title="Vana Kapatıldı",
        message="Kadıköy vana kapalı",
        district="Kadıköy",
        affected_summary={"closed_valves": 1},
        commit=False,
    )
    fake_db.flush.assert_awaited_once()
    assert out["city"] == "istanbul"
    assert out["affected_summary"] == {"closed_valves": 1}
    assert len(published) == 1 and published[0][0] == "alert" and published[0][2] == "water"

"""Offline unit tests for geo cache/metrics enrichment and telemetry service."""

from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from app.api.v1.geo.cache import (
    GeoResponseCache,
    bbox_cache_key,
    enrich_district_metrics,
    geo_response_cache,
    invalidate_geo_cache,
)
from app.api.v1.telemetry.service import build_timeline_frames, deduplicate_telemetry_rows
from app.cities.registry import city_registry

EXPECTED_SCALE_KEYS = {
    "overview",
    "water",
    "traffic",
    "energy",
    "health",
    "education",
    "crisis",
}


class _FakeClock:
    def __init__(self, now: float = 100.0) -> None:
        self.now = now

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


def test_geo_cache_ttl_expiry_and_invalidation() -> None:
    clock = _FakeClock(1000.0)
    cache = GeoResponseCache(ttl_sec=60.0, max_entries=8, clock=clock)

    cache.set(("districts", "istanbul", 1, None), {"count": 39})
    assert cache.get(("districts", "istanbul", 1, None)) == {"count": 39}

    clock.advance(59.5)
    assert cache.get(("districts", "istanbul", 1, None)) == {"count": 39}

    clock.advance(1.0)
    assert cache.get(("districts", "istanbul", 1, None)) is None
    assert len(cache) == 0

    cache.set(("k1",), {"v": 1})
    cache.set(("k2",), {"v": 2})
    assert len(cache) == 2
    cache.invalidate()
    assert len(cache) == 0
    assert cache.get(("k1",)) is None


def test_geo_cache_max_entries_eviction_and_singleton_invalidation() -> None:
    clock = _FakeClock(10.0)
    cache = GeoResponseCache(ttl_sec=120.0, max_entries=2, clock=clock)

    cache.set(("a",), {"n": 1})
    clock.advance(5.0)
    cache.set(("b",), {"n": 2})
    clock.advance(5.0)

    # Updating an existing key should not evict sibling entries
    cache.set(("b",), {"n": 20})
    assert len(cache) == 2
    assert cache.get(("a",)) == {"n": 1}

    # Inserting a 3rd distinct key evicts the oldest entry ("a")
    clock.advance(5.0)
    cache.set(("c",), {"n": 3})
    assert len(cache) == 2
    assert cache.get(("a",)) is None
    assert cache.get(("b",)) == {"n": 20}
    assert cache.get(("c",)) == {"n": 3}

    # Global invalidate_geo_cache clears the default singleton cache
    geo_response_cache.set(("test_singleton",), {"ok": True})
    assert geo_response_cache.get(("test_singleton",)) == {"ok": True}
    invalidate_geo_cache()
    assert geo_response_cache.get(("test_singleton",)) is None

    assert bbox_cache_key(None) is None
    assert bbox_cache_key((28.91234, 40.98766, 29.12346, 41.05432)) == (
        28.9123,
        40.9877,
        29.1235,
        41.0543,
    )

    # Expired entries are purged before evicting live entries when cache is full
    exp_clock = _FakeClock(0.0)
    exp_cache = GeoResponseCache(ttl_sec=10.0, max_entries=2, clock=exp_clock)
    exp_cache.set(("old",), {"v": 1})
    exp_clock.advance(8.0)
    exp_cache.set(("fresh",), {"v": 2})
    exp_clock.advance(5.0)  # "old" is now expired (age 13 > 10), "fresh" is alive (age 5 <= 10)
    exp_cache.set(("newest",), {"v": 3})
    assert exp_cache.get(("old",)) is None
    assert exp_cache.get(("fresh",)) == {"v": 2}
    assert exp_cache.get(("newest",)) == {"v": 3}


def test_enrich_district_metrics_fallback_and_preservation() -> None:
    # Synthetic fallback for pilot and non-pilot districts
    pilot = enrich_district_metrics(None, 520_000, True)
    non_pilot = enrich_district_metrics({}, 10_000, False)

    assert pilot["water_usage_m3"] == round(520_000 * 0.195)
    assert pilot["energy_mw"] == round(520_000 / 1000.0 * 0.42, 1)
    assert pilot["hospital_count"] == round(520_000 / 52_000) + 3
    assert pilot["school_count"] == round(520_000 / 3_800)

    assert non_pilot["hospital_count"] == 1
    assert non_pilot["school_count"] == 8

    # Preservation of explicit values, energy_load_mw fallback, and extra keys
    raw = {
        "water_usage_m3": 99_999,
        "energy_load_mw": 185.67,
        "hospital_count": 7,
        "school_count": 42,
        "custom_tag": "keep-me",
    }
    enriched = enrich_district_metrics(raw, 400_000, True)
    assert enriched["water_usage_m3"] == 99_999
    assert enriched["energy_mw"] == 185.7
    assert enriched["hospital_count"] == 7
    assert enriched["school_count"] == 42
    assert enriched["custom_tag"] == "keep-me"
    assert "energy_mw" not in raw  # Input dictionary must not be mutated


def test_deduplicate_telemetry_rows_same_second_and_chronological_order() -> None:
    t1_a = datetime(2026, 5, 1, 10, 0, 5, 120_000, tzinfo=timezone.utc)
    t1_b = datetime(2026, 5, 1, 10, 0, 5, 850_000, tzinfo=timezone.utc)
    t0_tr = datetime(2026, 5, 1, 12, 59, 0, tzinfo=timezone(timedelta(hours=3)))  # 09:59:00 UTC

    rows = [
        SimpleNamespace(time=None, domain="water", entity_id="istanbul", metric="dam_fill_pct", value=50.0),
        SimpleNamespace(time=t1_a, domain="water", entity_id="istanbul", metric="dam_fill_pct", value=61.1111),
        SimpleNamespace(time=t1_b, domain="water", entity_id="istanbul", metric="dam_fill_pct", value=62.2226),
        SimpleNamespace(time=t0_tr, domain="traffic", entity_id="istanbul", metric="congestion_index", value=48.5),
    ]

    points, series = deduplicate_telemetry_rows(rows)
    assert len(points) == 2
    assert [p["time"] for p in points] == [
        "2026-05-01T09:59:00+00:00",
        "2026-05-01T10:00:05+00:00",
    ]
    assert points[1]["value"] == 62.223
    assert set(series.keys()) == {"traffic.congestion_index", "water.dam_fill_pct"}

    # Domain-filtered series keys omit the domain prefix
    filtered_points, filtered_series = deduplicate_telemetry_rows(rows[1:3], domain_filter="water")
    assert len(filtered_points) == 1
    assert set(filtered_series.keys()) == {"dam_fill_pct"}


@pytest.mark.parametrize("city_slug", ["istanbul", "ankara"])
def test_build_timeline_frames_city_scoping_and_finite_scales(city_slug: str) -> None:
    city_registry.discover()
    now = datetime(2026, 5, 1, 15, 30, 0, tzinfo=timezone.utc)
    obs_bucket = datetime(2026, 5, 1, 15, 0, 0, tzinfo=timezone.utc)
    observed = [
        SimpleNamespace(bucket=obs_bucket, domain="water", metric="dam_fill_pct", avg_val=64.4),
        SimpleNamespace(bucket=obs_bucket, domain="traffic", metric="congestion_index", avg_val=71.2),
    ]

    payload = build_timeline_frames(city_slug, 24, observed, now=now)
    assert payload["city"] == city_slug
    assert payload["city_name"] == city_registry.get(city_slug).name
    assert payload["hours"] == 24
    assert payload["count"] == 24
    assert len(payload["frames"]) == 24

    times = [f["time"] for f in payload["frames"]]
    assert len(set(times)) == 24
    assert times == sorted(times)

    # Last frame reflects observed bucket; earlier frames are interpolated
    assert payload["frames"][-1]["is_observed"] is True
    assert payload["frames"][-1]["metrics"]["water_dam_pct"] == 64.4
    assert payload["frames"][-1]["metrics"]["traffic_index"] == 71.2
    assert payload["frames"][0]["is_observed"] is False

    for frame in payload["frames"]:
        assert set(frame["domain_scales"].keys()) == EXPECTED_SCALE_KEYS
        assert all(math.isfinite(v) and v > 0.0 for v in frame["domain_scales"].values())
        assert all(math.isfinite(v) for v in frame["metrics"].values())


def test_build_timeline_frames_distinguishes_istanbul_and_ankara_baselines() -> None:
    city_registry.discover()
    now = datetime(2026, 5, 1, 12, 0, 0, tzinfo=timezone.utc)
    ist = build_timeline_frames("istanbul", 24, [], now=now)
    ank = build_timeline_frames("ankara", 24, [], now=now)

    assert ist["city_name"] != ank["city_name"]
    assert ist["frames"][-1]["metrics"]["energy_mw"] > ank["frames"][-1]["metrics"]["energy_mw"]

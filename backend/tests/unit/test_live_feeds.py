"""Offline unit tests for modular live feeds & EMSC copy-paste cache bug fixes."""

from __future__ import annotations

from typing import Any

import pytest

from app.cities.registry import city_registry
from app.ingestion import air_quality_feed, hydrology_feed, live_feeds, seismic_feed, weather_feed


@pytest.mark.asyncio
async def test_non_seismic_cache_hits_have_no_emsc_translation_bug(monkeypatch: pytest.MonkeyPatch) -> None:
    city_registry.discover()

    # Seed cache payloads with an unrelated "events" sentinel that MUST NOT be mutated by EMSC translator
    sentinel = [{"place": "SEA OF MARMARA"}]

    async def fake_weather_cache(_key: str) -> dict[str, Any]:
        return {"city": "istanbul", "temperature_c": 16.5, "cached": False, "events": [dict(sentinel[0])]}

    async def fake_aqi_cache(_key: str) -> dict[str, Any]:
        return {"city": "istanbul", "european_aqi": 28, "cached": False, "events": [dict(sentinel[0])]}

    async def fake_hydro_cache(_key: str) -> dict[str, Any]:
        return {"city": "ankara", "net_balance_mm": 4.2, "cached": False, "events": [dict(sentinel[0])]}

    monkeypatch.setattr(weather_feed, "get_cached_json", fake_weather_cache)
    monkeypatch.setattr(air_quality_feed, "get_cached_json", fake_aqi_cache)
    monkeypatch.setattr(hydrology_feed, "get_cached_json", fake_hydro_cache)

    w = await weather_feed.fetch_city_weather("istanbul")
    a = await air_quality_feed.fetch_city_air_quality("istanbul")
    h = await hydrology_feed.fetch_city_hydrology("ankara")

    assert w["cached"] is True and w["events"][0]["place"] == "SEA OF MARMARA"
    assert a["cached"] is True and a["events"][0]["place"] == "SEA OF MARMARA"
    assert h["cached"] is True and h["events"][0]["place"] == "SEA OF MARMARA"


@pytest.mark.asyncio
async def test_seismic_cache_hit_translates_emsc_regions(monkeypatch: pytest.MonkeyPatch) -> None:
    city_registry.discover()

    async def fake_seismic_cache(_key: str) -> dict[str, Any]:
        return {
            "city": "istanbul",
            "cached": False,
            "events": [{"id": "1", "place": "SEA OF MARMARA", "magnitude": 3.4}],
        }

    monkeypatch.setattr(seismic_feed, "get_cached_json", fake_seismic_cache)
    res = await seismic_feed.fetch_city_seismic("istanbul")
    assert res["cached"] is True
    assert res["events"][0]["place"] == "Marmara Denizi"


@pytest.mark.asyncio
async def test_hydrology_uses_city_geography_policy_without_hardcoding(monkeypatch: pytest.MonkeyPatch) -> None:
    city_registry.discover()
    captured_params: dict[str, dict[str, Any]] = {}

    async def fake_cache_miss(_key: str) -> None:
        return None

    async def fake_cache_set(_key: str, _payload: dict[str, Any], _ttl: int) -> None:
        return None

    async def fake_fetch(url: str, *, params: dict[str, Any] | None = None, **_kw: Any) -> dict[str, Any]:
        assert "open-meteo.com" in url
        assert params is not None
        captured_params[f"{params['latitude']},{params['longitude']}"] = dict(params)
        return {
            "daily": {
                "time": [f"2026-04-{d:02d}" for d in range(1, 15)],
                "precipitation_sum": [2.0] * 7 + [3.0] * 7,
                "et0_fao_evapotranspiration": [1.0] * 14,
            }
        }

    monkeypatch.setattr(hydrology_feed, "get_cached_json", fake_cache_miss)
    monkeypatch.setattr(hydrology_feed, "set_cached_json", fake_cache_set)
    monkeypatch.setattr(hydrology_feed, "fetch_json_url", fake_fetch)

    ist = await hydrology_feed.fetch_city_hydrology("istanbul", force_refresh=True)
    ank = await hydrology_feed.fetch_city_hydrology("ankara", force_refresh=True)

    ist_pack = city_registry.get("istanbul")
    ank_pack = city_registry.get("ankara")
    assert ist["basin_label"] == ist_pack.geography_policy.hydrology_basin_label
    assert ank["basin_label"] == ank_pack.geography_policy.hydrology_basin_label
    assert ist["past_7d_rain_mm"] == 14.0
    assert ist["next_7d_rain_mm"] == 21.0
    assert ist["net_balance_mm"] == 21.0

    ist_lat, ist_lng = ist_pack.geography_policy.hydrology_coords(ist_pack.weather_coords)
    ank_lat, ank_lng = ank_pack.geography_policy.hydrology_coords(ank_pack.weather_coords)
    assert f"{ist_lat},{ist_lng}" in captured_params
    assert f"{ank_lat},{ank_lng}" in captured_params


@pytest.mark.asyncio
async def test_weather_fallback_uses_geography_policy_and_facade_aggregates(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    city_registry.discover()

    async def fake_none(*_a: Any, **_kw: Any) -> None:
        return None

    async def fake_noop(*_a: Any, **_kw: Any) -> None:
        return None

    monkeypatch.setattr(weather_feed, "get_cached_json", fake_none)
    monkeypatch.setattr(weather_feed, "set_cached_json", fake_noop)
    monkeypatch.setattr(weather_feed, "fetch_json_url", fake_none)

    ank_w = await weather_feed.fetch_city_weather("ankara", force_refresh=True)
    assert ank_w["is_live"] is False
    assert ank_w["temperature_c"] == city_registry.get("ankara").geography_policy.fallback_temp_c

    # Facade aggregation
    monkeypatch.setattr(live_feeds, "fetch_city_weather", lambda c, force_refresh=False: _coro({"city": c, "ok": "w"}))
    monkeypatch.setattr(live_feeds, "fetch_city_seismic", lambda c, force_refresh=False: _coro({"city": c, "ok": "s"}))
    monkeypatch.setattr(live_feeds, "fetch_city_air_quality", lambda c, force_refresh=False: _coro({"city": c, "ok": "a"}))
    monkeypatch.setattr(live_feeds, "fetch_city_hydrology", lambda c, force_refresh=False: _coro({"city": c, "ok": "h"}))
    all_feeds = await live_feeds.fetch_all_live_feeds("istanbul")
    assert set(all_feeds.keys()) == {"weather", "seismic", "air_quality", "hydrology"}


async def _coro(val: Any) -> Any:
    return val

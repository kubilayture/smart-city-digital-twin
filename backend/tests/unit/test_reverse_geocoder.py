"""Unit tests for the Redis-cached on-demand OSM Nominatim reverse geocoder."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, patch

import pytest

from app.api.v1.geo.geocoder import parse_nominatim_reverse, reverse_geocode_building


def test_parse_nominatim_reverse_with_full_address() -> None:
    raw: dict[str, Any] = {
        "name": "Zorlu Center",
        "category": "shop",
        "type": "mall",
        "display_name": "Zorlu Center, Koru Sokak, 2, Levazım, Beşiktaş, İstanbul, 34340, Türkiye",
        "address": {
            "road": "Koru Sokak",
            "house_number": "2",
            "suburb": "Levazım",
            "town": "Beşiktaş",
            "province": "İstanbul",
            "postcode": "34340",
        },
    }
    parsed = parse_nominatim_reverse(raw, 41.0666, 29.0172, cached=False)
    assert parsed["available"] is True
    assert parsed["building_name"] == "Zorlu Center"
    assert parsed["road"] == "Koru Sokak"
    assert parsed["house_number"] == "2"
    assert parsed["neighbourhood"] == "Levazım"
    assert parsed["district"] == "Beşiktaş"
    assert parsed["city"] == "İstanbul"
    assert parsed["postcode"] == "34340"
    assert parsed["cached"] is False


def test_parse_nominatim_reverse_without_house_number_deduplicates_road_name() -> None:
    raw: dict[str, Any] = {
        "name": "Barbaros Bulvarı",
        "category": "highway",
        "display_name": "Barbaros Bulvarı, Cihannüma, Beşiktaş, İstanbul",
        "address": {
            "road": "Barbaros Bulvarı",
            "neighbourhood": "Cihannüma",
            "town": "Beşiktaş",
            "province": "İstanbul",
        },
    }
    parsed = parse_nominatim_reverse(raw, 41.0442, 29.0074, cached=False)
    assert parsed["available"] is True
    assert parsed["building_name"] is None
    assert parsed["road"] == "Barbaros Bulvarı"
    assert parsed["house_number"] is None
    assert parsed["neighbourhood"] == "Cihannüma"


@pytest.mark.asyncio
async def test_reverse_geocode_building_returns_redis_cache_hit_without_http() -> None:
    cached_payload = {
        "available": True,
        "building_name": None,
        "road": "Atatürk Bulvarı",
        "house_number": "125",
        "neighbourhood": "Kavaklıdere",
        "district": "Çankaya",
        "city": "Ankara",
        "postcode": "06680",
        "category": "building",
        "display_name": "Atatürk Bulvarı 125, Çankaya, Ankara",
        "source": "OpenStreetMap Nominatim",
        "cached": False,
    }
    with (
        patch("app.api.v1.geo.geocoder.get_cached_json", AsyncMock(return_value=cached_payload)),
        patch("app.api.v1.geo.geocoder._fetch_nominatim_json", AsyncMock()) as mock_fetch,
    ):
        result = await reverse_geocode_building(39.90412, 32.85811)
        assert result["cached"] is True
        assert result["road"] == "Atatürk Bulvarı"
        assert result["house_number"] == "125"
        mock_fetch.assert_not_called()


@pytest.mark.asyncio
async def test_reverse_geocode_building_graceful_fallback_on_network_failure() -> None:
    with (
        patch("app.api.v1.geo.geocoder.get_cached_json", AsyncMock(return_value=None)),
        patch("app.api.v1.geo.geocoder._fetch_nominatim_json", AsyncMock(return_value=None)),
        patch("app.api.v1.geo.geocoder.set_cached_json", AsyncMock()) as mock_set,
    ):
        result = await reverse_geocode_building(41.0442, 29.0074)
        assert result["available"] is False
        assert result["road"] is None
        assert result["cached"] is False
        mock_set.assert_not_called()

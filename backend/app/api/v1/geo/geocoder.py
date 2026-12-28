"""On-demand OpenStreetMap Nominatim reverse geocoder with Redis TTL cache and 1 req/s throttle.

Stores zero rows in PostgreSQL/PostGIS; caches lightweight JSON responses in Redis (24h TTL)
quantized to ~11m coordinate cells to comply with OSM Nominatim's public usage policy.
"""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any

import httpx

from app.ingestion.http_cache import get_cached_json, set_cached_json

logger = logging.getLogger(__name__)

NOMINATIM_REVERSE_URL = "https://nominatim.openstreetmap.org/reverse"
NOMINATIM_USER_AGENT = (
    "SmartCityDigitalTwin/1.2 (+https://github.com/kubilayture/smart-city-digital-twin)"
)
REVERSE_CACHE_TTL_SEC = 86_400  # 24 hours in Redis
MIN_NOMINATIM_INTERVAL_SEC = 1.05  # Respect OSM Nominatim 1 req/sec fair-use policy

_rate_lock = asyncio.Lock()
_last_nominatim_call_ts = 0.0


def _first_non_empty(mapping: dict[str, Any], *keys: str) -> str | None:
    for key in keys:
        val = mapping.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()
    return None


def parse_nominatim_reverse(
    raw: dict[str, Any],
    lat: float,
    lng: float,
    *,
    cached: bool = False,
) -> dict[str, Any]:
    """Normalize OSM Nominatim JSONv2 payload into a clean municipal building address record."""
    address = raw.get("address") if isinstance(raw.get("address"), dict) else {}

    road = _first_non_empty(
        address,
        "road",
        "pedestrian",
        "footway",
        "residential",
        "path",
        "cycleway",
        "square",
    )
    house_number = _first_non_empty(address, "house_number")
    neighbourhood = _first_non_empty(
        address,
        "neighbourhood",
        "quarter",
        "suburb",
        "city_block",
        "village",
        "hamlet",
    )
    district = _first_non_empty(
        address,
        "town",
        "city_district",
        "county",
        "municipality",
        "borough",
    )
    city = _first_non_empty(address, "province", "city", "state")
    postcode = _first_non_empty(address, "postcode")

    raw_name = raw.get("name")
    candidate_name = raw_name.strip() if isinstance(raw_name, str) and raw_name.strip() else None
    building_name = candidate_name or _first_non_empty(
        address,
        "building",
        "amenity",
        "shop",
        "office",
        "tourism",
        "historic",
        "leisure",
        "healthcare",
    )
    # Avoid duplicating street or neighborhood name as building title
    if building_name and building_name in {road, neighbourhood, district, city}:
        building_name = None

    return {
        "available": True,
        "lat": round(lat, 6),
        "lng": round(lng, 6),
        "building_name": building_name,
        "road": road,
        "house_number": house_number,
        "neighbourhood": neighbourhood,
        "district": district,
        "city": city,
        "postcode": postcode,
        "category": _first_non_empty(raw, "category", "type"),
        "display_name": _first_non_empty(raw, "display_name"),
        "source": "OpenStreetMap Nominatim",
        "cached": cached,
    }


def _unavailable_response(lat: float, lng: float) -> dict[str, Any]:
    return {
        "available": False,
        "lat": round(lat, 6),
        "lng": round(lng, 6),
        "building_name": None,
        "road": None,
        "house_number": None,
        "neighbourhood": None,
        "district": None,
        "city": None,
        "postcode": None,
        "category": None,
        "display_name": None,
        "source": "OpenStreetMap Nominatim",
        "cached": False,
    }


async def _fetch_nominatim_json(lat: float, lng: float) -> dict[str, Any] | None:
    """Rate-limited async GET to OSM Nominatim reverse endpoint."""
    global _last_nominatim_call_ts
    async with _rate_lock:
        now = time.monotonic()
        wait_sec = MIN_NOMINATIM_INTERVAL_SEC - (now - _last_nominatim_call_ts)
        if wait_sec > 0:
            await asyncio.sleep(wait_sec)
        _last_nominatim_call_ts = time.monotonic()

    timeout = httpx.Timeout(connect=3.5, read=5.0, write=3.5, pool=3.5)
    headers = {
        "User-Agent": NOMINATIM_USER_AGENT,
        "Accept": "application/json",
        "Accept-Language": "tr,en;q=0.5",
    }
    params = {
        "lat": f"{lat:.6f}",
        "lon": f"{lng:.6f}",
        "zoom": "18",
        "addressdetails": "1",
        "format": "jsonv2",
    }
    try:
        async with httpx.AsyncClient(timeout=timeout, headers=headers) as client:
            resp = await client.get(NOMINATIM_REVERSE_URL, params=params)
            if resp.status_code != 200 or not resp.text.strip():
                logger.debug("Nominatim returned HTTP %s for (%s, %s)", resp.status_code, lat, lng)
                return None
            data = resp.json()
            if isinstance(data, dict) and not data.get("error"):
                return data
    except Exception as exc:
        logger.debug("Nominatim reverse lookup failed for (%s, %s): %s", lat, lng, exc)
    return None


async def reverse_geocode_building(lat: float, lng: float) -> dict[str, Any]:
    """Resolve building street/house number/neighborhood via Redis cache + OSM Nominatim."""
    q_lat = round(lat, 4)
    q_lng = round(lng, 4)
    cache_key = f"geo:reverse:v1:{q_lat:.4f}:{q_lng:.4f}"

    cached = await get_cached_json(cache_key)
    if cached is not None:
        return {**cached, "lat": round(lat, 6), "lng": round(lng, 6), "cached": True}

    raw = await _fetch_nominatim_json(lat, lng)
    if raw is None:
        return _unavailable_response(lat, lng)

    parsed = parse_nominatim_reverse(raw, lat, lng, cached=False)
    await set_cached_json(cache_key, parsed, ttl_seconds=REVERSE_CACHE_TTL_SEC)
    return parsed

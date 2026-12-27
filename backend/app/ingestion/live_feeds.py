"""Backward-compatible facade re-exporting modular live data feeds."""

from __future__ import annotations

import asyncio
from typing import Any

from app.cities.registry import DEFAULT_CITY_SLUG
from app.ingestion.air_quality_feed import fetch_city_air_quality
from app.ingestion.hydrology_feed import fetch_city_hydrology
from app.ingestion.seismic_feed import EMSC_REGION_TR, fetch_city_seismic
from app.ingestion.weather_feed import WMO_WEATHER_TR, fetch_city_weather


async def fetch_all_live_feeds(
    city_slug: str = DEFAULT_CITY_SLUG,
    force_refresh: bool = False,
) -> dict[str, Any]:
    """Fetch weather, seismic, air quality, and hydrology concurrently for one city."""
    weather, seismic, air_quality, hydrology = await asyncio.gather(
        fetch_city_weather(city_slug, force_refresh=force_refresh),
        fetch_city_seismic(city_slug, force_refresh=force_refresh),
        fetch_city_air_quality(city_slug, force_refresh=force_refresh),
        fetch_city_hydrology(city_slug, force_refresh=force_refresh),
    )
    return {"weather": weather, "seismic": seismic, "air_quality": air_quality, "hydrology": hydrology}


__all__ = [
    "EMSC_REGION_TR", "WMO_WEATHER_TR", "fetch_all_live_feeds",
    "fetch_city_air_quality", "fetch_city_hydrology", "fetch_city_seismic", "fetch_city_weather",
]

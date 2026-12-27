"""Live Open-Meteo 14-day watershed precipitation & evapotranspiration hydrology feed."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from app.cities.registry import DEFAULT_CITY_SLUG, city_registry
from app.ingestion.http_cache import fetch_json_url, get_cached_json, set_cached_json

HYDROLOGY_TTL_SECONDS = 1800


async def fetch_city_hydrology(
    city_slug: str = DEFAULT_CITY_SLUG,
    force_refresh: bool = False,
) -> dict[str, Any]:
    """Fetch 7-day past + 7-day forecast watershed hydrology using `pack.geography_policy`."""
    slug = city_registry.normalize_slug(city_slug)
    pack = city_registry.get(slug)
    cache_key = f"twin:live:hydro:{slug}"

    if not force_refresh:
        cached = await get_cached_json(cache_key)
        if cached is not None:
            cached["cached"] = True
            return cached

    geo = pack.geography_policy
    basin_lat, basin_lng = geo.hydrology_coords(pack.weather_coords)
    basin_label = geo.hydrology_basin_label or f"{pack.name} Su Havzası"
    now_iso = datetime.now(timezone.utc).isoformat()

    raw = await fetch_json_url(
        "https://api.open-meteo.com/v1/forecast",
        params={
            "latitude": basin_lat,
            "longitude": basin_lng,
            "daily": "precipitation_sum,et0_fao_evapotranspiration",
            "past_days": 7,
            "forecast_days": 7,
            "timezone": "Europe/Istanbul",
        },
    )

    if raw is not None:
        daily = raw.get("daily") or {}
        dates = daily.get("time") or []
        precips = [float(x or 0.0) for x in (daily.get("precipitation_sum") or [])]
        et0s = [float(x or 0.0) for x in (daily.get("et0_fao_evapotranspiration") or [])]

        past_7d_rain = round(sum(precips[:7]), 1)
        next_7d_rain = round(sum(precips[7:14]), 1)
        total_et0 = round(sum(et0s), 1)
        net_balance_mm = round(past_7d_rain + next_7d_rain - total_et0, 1)

        if net_balance_mm >= 12.0:
            outlook_tr = "Baraj havzalarında pozitif besleme bekleniyor"
        elif net_balance_mm >= 0.0:
            outlook_tr = "Havza su dengesi stabil"
        else:
            outlook_tr = "Düşük yağış · buharlaşma baskısı izlenmeli"

        days = [
            {
                "date": dates[i],
                "precipitation_mm": round(precips[i], 1) if i < len(precips) else 0.0,
                "et0_mm": round(et0s[i], 1) if i < len(et0s) else 0.0,
                "is_forecast": i >= 7,
            }
            for i in range(len(dates))
        ]

        payload: dict[str, Any] = {
            "city": slug,
            "city_name": pack.name,
            "basin_label": basin_label,
            "source": "open-meteo-hydrology-live",
            "is_live": True,
            "fetched_at": now_iso,
            "cached": False,
            "past_7d_rain_mm": past_7d_rain,
            "next_7d_rain_mm": next_7d_rain,
            "total_14d_et0_mm": total_et0,
            "net_balance_mm": net_balance_mm,
            "outlook_tr": outlook_tr,
            "days": days,
        }
    else:
        payload = {
            "city": slug,
            "city_name": pack.name,
            "basin_label": basin_label,
            "source": "fallback",
            "is_live": False,
            "fetched_at": now_iso,
            "cached": False,
            "past_7d_rain_mm": 6.4,
            "next_7d_rain_mm": 8.2,
            "total_14d_et0_mm": 11.5,
            "net_balance_mm": 3.1,
            "outlook_tr": "Havza su dengesi stabil",
            "days": [],
        }

    await set_cached_json(cache_key, payload, HYDROLOGY_TTL_SECONDS)
    return payload

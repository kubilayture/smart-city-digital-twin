"""Live Open-Meteo weather feed + municipal infrastructure coupling indices."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from app.cities.registry import DEFAULT_CITY_SLUG, city_registry
from app.ingestion.http_cache import fetch_json_url, get_cached_json, set_cached_json

WMO_WEATHER_TR: dict[int, str] = {
    0: "Açık",
    1: "Az Bulutlu",
    2: "Parçalı Bulutlu",
    3: "Çok Bulutlu",
    45: "Sisli",
    48: "Kırağılı Sis",
    51: "Hafif Çiseleme",
    53: "Çiseleme",
    55: "Yoğun Çiseleme",
    61: "Hafif Yağmurlu",
    63: "Yağmurlu",
    65: "Şiddetli Yağmurlu",
    71: "Hafif Karlı",
    73: "Kar Yağışlı",
    75: "Yoğun Karlı",
    80: "Sağanak Yağışlı",
    81: "Kuvvetli Sağanak",
    82: "Şiddetli Sağanak",
    95: "Gök Gürültülü Fırtına",
    96: "Dolu / Fırtına",
    99: "Şiddetli Fırtına",
}

WEATHER_TTL_SECONDS = 600


async def fetch_city_weather(
    city_slug: str = DEFAULT_CITY_SLUG,
    force_refresh: bool = False,
) -> dict[str, Any]:
    """Fetch live weather for any registered city from Open-Meteo with Redis caching."""
    slug = city_registry.normalize_slug(city_slug)
    pack = city_registry.get(slug)
    cache_key = f"twin:live:weather:{slug}"

    if not force_refresh:
        cached = await get_cached_json(cache_key)
        if cached is not None:
            cached["cached"] = True
            return cached

    lat, lng = pack.weather_coords
    now_iso = datetime.now(timezone.utc).isoformat()
    raw = await fetch_json_url(
        "https://api.open-meteo.com/v1/forecast",
        params={
            "latitude": lat,
            "longitude": lng,
            "current": (
                "temperature_2m,relative_humidity_2m,apparent_temperature,"
                "precipitation,wind_speed_10m,shortwave_radiation,weather_code"
            ),
            "timezone": "Europe/Istanbul",
        },
    )

    if raw is not None:
        cur = raw.get("current") or {}
        temp_c = float(cur.get("temperature_2m", 14.0))
        apparent_c = float(cur.get("apparent_temperature", temp_c))
        humidity = float(cur.get("relative_humidity_2m", 65.0))
        wind_kmh = float(cur.get("wind_speed_10m", 10.0))
        precip_mm = float(cur.get("precipitation", 0.0))
        solar_wm2 = float(cur.get("shortwave_radiation", 0.0))
        w_code = int(cur.get("weather_code", 2))

        if temp_c >= 32.0:
            energy_mult = round(min(1.45, 1.05 + (temp_c - 30.0) * 0.045), 2)
            stress_note = "Yüksek klima pik yükü riski"
        elif temp_c <= 3.0:
            energy_mult = round(min(1.38, 1.08 + (3.0 - temp_c) * 0.04), 2)
            stress_note = "Soğuk hava ısınma / doğalgaz yük artışı"
        else:
            energy_mult = 1.0
            stress_note = "Mevsim normalleri · dengeli talep"

        payload: dict[str, Any] = {
            "city": slug,
            "city_name": pack.name,
            "source": "open-meteo-live",
            "is_live": True,
            "observed_at": cur.get("time") or now_iso,
            "fetched_at": now_iso,
            "cached": False,
            "temperature_c": round(temp_c, 1),
            "apparent_c": round(apparent_c, 1),
            "humidity_pct": round(humidity, 0),
            "wind_kmh": round(wind_kmh, 1),
            "precipitation_mm": round(precip_mm, 2),
            "solar_radiation_wm2": round(solar_wm2, 1),
            "weather_code": w_code,
            "weather_label_tr": WMO_WEATHER_TR.get(w_code, "Parçalı Bulutlu"),
            "infra_coupling": {
                "recommended_energy_multiplier": energy_mult,
                "wind_output_pct": round(min(100.0, max(5.0, (wind_kmh / 38.0) * 100.0)), 1),
                "solar_output_pct": round(min(100.0, max(0.0, (solar_wm2 / 800.0) * 100.0)), 1),
                "dam_inflow_status": "Yağış beslemesi aktif" if precip_mm > 0.2 else "Yağışsız",
                "stress_note": stress_note,
            },
        }
    else:
        geo = pack.geography_policy
        payload = {
            "city": slug,
            "city_name": pack.name,
            "source": "fallback",
            "is_live": False,
            "observed_at": now_iso,
            "fetched_at": now_iso,
            "cached": False,
            "temperature_c": geo.fallback_temp_c,
            "apparent_c": geo.fallback_apparent_c,
            "humidity_pct": 74,
            "wind_kmh": 11.5,
            "precipitation_mm": 0.0,
            "solar_radiation_wm2": 0.0,
            "weather_code": 2,
            "weather_label_tr": "Parçalı Bulutlu",
            "infra_coupling": {
                "recommended_energy_multiplier": 1.0,
                "wind_output_pct": 30.0,
                "solar_output_pct": 0.0,
                "dam_inflow_status": "Yağışsız",
                "stress_note": "Mevsim normalleri",
            },
        }

    await set_cached_json(cache_key, payload, WEATHER_TTL_SECONDS)
    return payload

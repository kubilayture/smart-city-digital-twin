"""Live Open-Meteo European Air Quality Index (AQI) feed."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from app.cities.registry import DEFAULT_CITY_SLUG, city_registry
from app.ingestion.http_cache import fetch_json_url, get_cached_json, set_cached_json

AQI_TTL_SECONDS = 900


def _eaqi_category_tr(eaqi: float) -> tuple[str, str]:
    if eaqi <= 20:
        return "Çok İyi", "emerald"
    if eaqi <= 40:
        return "İyi", "emerald"
    if eaqi <= 60:
        return "Orta", "amber"
    if eaqi <= 80:
        return "Hassas", "amber"
    if eaqi <= 100:
        return "Kötü", "rose"
    return "Çok Kötü", "rose"


async def fetch_city_air_quality(
    city_slug: str = DEFAULT_CITY_SLUG,
    force_refresh: bool = False,
) -> dict[str, Any]:
    """Fetch real-time European AQI, PM2.5, PM10, NO2, and Ozone from Open-Meteo."""
    slug = city_registry.normalize_slug(city_slug)
    pack = city_registry.get(slug)
    cache_key = f"twin:live:aqi:{slug}"

    if not force_refresh:
        cached = await get_cached_json(cache_key)
        if cached is not None:
            cached["cached"] = True
            return cached

    lat, lng = pack.weather_coords
    now_iso = datetime.now(timezone.utc).isoformat()
    raw = await fetch_json_url(
        "https://air-quality-api.open-meteo.com/v1/air-quality",
        params={
            "latitude": lat,
            "longitude": lng,
            "current": "european_aqi,pm10,pm2_5,nitrogen_dioxide,ozone",
            "timezone": "Europe/Istanbul",
        },
    )

    if raw is not None:
        cur = raw.get("current") or {}
        eaqi = round(float(cur.get("european_aqi", 32.0)), 0)
        pm25 = round(float(cur.get("pm2_5", 11.0)), 1)
        pm10 = round(float(cur.get("pm10", 18.0)), 1)
        no2 = round(float(cur.get("nitrogen_dioxide", 22.0)), 1)
        o3 = round(float(cur.get("ozone", 48.0)), 1)
        label_tr, tone = _eaqi_category_tr(eaqi)

        advisory = (
            "Açık hava etkinlikleri ve toplu taşıma için uygun hava kalitesi."
            if eaqi <= 40
            else (
                "Hassas gruplar (astım/KOAH) yoğun arterlerde uzun süre kalmamalı."
                if eaqi <= 80
                else "Yüksek partikül yoğunluğu — düşük emisyon bölgesi & sağlık uyarısı önerilir."
            )
        )

        payload: dict[str, Any] = {
            "city": slug,
            "city_name": pack.name,
            "source": "open-meteo-aqi-live",
            "is_live": True,
            "observed_at": cur.get("time") or now_iso,
            "fetched_at": now_iso,
            "cached": False,
            "european_aqi": int(eaqi),
            "category_tr": label_tr,
            "tone": tone,
            "pm2_5": pm25,
            "pm10": pm10,
            "nitrogen_dioxide": no2,
            "ozone": o3,
            "advisory_tr": advisory,
        }
    else:
        payload = {
            "city": slug,
            "city_name": pack.name,
            "source": "fallback",
            "is_live": False,
            "observed_at": now_iso,
            "fetched_at": now_iso,
            "cached": False,
            "european_aqi": 35,
            "category_tr": "İyi",
            "tone": "emerald",
            "pm2_5": 11.4,
            "pm10": 19.2,
            "nitrogen_dioxide": 21.0,
            "ozone": 46.0,
            "advisory_tr": "Hava kalitesi normal değerlerde.",
        }

    await set_cached_json(cache_key, payload, AQI_TTL_SECONDS)
    return payload

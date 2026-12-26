"""Live external real-time public data feeds (Open-Meteo weather & EMSC seismic).

Both feeds are 100% free, require zero API keys, and dynamically adapt to ANY
registered `CityPack` via `pack.weather_coords` and `pack.seismic_bbox`.
"""

from __future__ import annotations

import json
import logging
import math
import re
from datetime import datetime, timezone
from typing import Any

import httpx

from app.cities.registry import DEFAULT_CITY_SLUG, city_registry
from app.core.redis_ws import get_redis

logger = logging.getLogger(__name__)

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


EMSC_REGION_TR: dict[str, str] = {
    "WESTERN TURKEY": "Batı Anadolu",
    "CENTRAL TURKEY": "İç Anadolu",
    "NORTHWESTERN TURKEY": "Kuzeybatı Anadolu / Marmara",
    "NORTHERN TURKEY": "Kuzey Anadolu / Karadeniz",
    "NORTHEASTERN TURKEY": "Kuzeydoğu Anadolu",
    "EASTERN TURKEY": "Doğu Anadolu",
    "SOUTHEASTERN TURKEY": "Güneydoğu Anadolu",
    "SOUTHERN TURKEY": "Güney Anadolu / Akdeniz",
    "SOUTHWESTERN TURKEY": "Güneybatı Anadolu",
    "TURKEY": "Türkiye",
    "NEAR COAST OF WESTERN TURKEY": "Batı Anadolu Kıyıları",
    "NEAR THE COAST OF WESTERN TURKEY": "Batı Anadolu Kıyıları",
    "OFF COAST OF WESTERN TURKEY": "Batı Anadolu Açıkları",
    "NEAR SOUTH COAST OF WESTERN TURKEY": "Güneybatı Anadolu Kıyıları",
    "NEAR NORTH COAST OF TURKEY": "Kuzey Anadolu Kıyıları",
    "TURKEY-SYRIA BORDER REGION": "Türkiye–Suriye Sınır Bölgesi",
    "TURKEY-IRAN BORDER REGION": "Türkiye–İran Sınır Bölgesi",
    "TURKEY-IRAQ BORDER REGION": "Türkiye–Irak Sınır Bölgesi",
    "TURKEY-ARMENIA BORDER REGION": "Türkiye–Ermenistan Sınır Bölgesi",
    "TURKEY-GEORGIA BORDER REGION": "Türkiye–Gürcistan Sınır Bölgesi",
    "GREECE-TURKEY BORDER REGION": "Türkiye–Yunanistan Sınır Bölgesi",
    "TURKEY-GREECE BORDER REGION": "Türkiye–Yunanistan Sınır Bölgesi",
    "BULGARIA-GREECE-TURKEY BORDER REGION": "Trakya / Sınır Bölgesi",
    "AEGEAN SEA": "Ege Denizi",
    "NORTHERN AEGEAN SEA": "Kuzey Ege Denizi",
    "SOUTHERN AEGEAN SEA": "Güney Ege Denizi",
    "EASTERN AEGEAN SEA": "Doğu Ege Denizi",
    "SEA OF MARMARA": "Marmara Denizi",
    "MARMARA SEA": "Marmara Denizi",
    "BLACK SEA": "Karadeniz",
    "EASTERN MEDITERRANEAN SEA": "Doğu Akdeniz",
    "MEDITERRANEAN SEA": "Akdeniz",
    "DODECANESE ISLANDS, GREECE": "Oniki Adalar / Ege",
    "DODECANESE ISLANDS": "Oniki Adalar / Ege",
    "DODECANESE ISLANDS-TURKEY BORDER REGION": "Oniki Adalar / Ege Açıkları",
    "GREECE": "Yunanistan / Ege",
    "NORTHERN GREECE": "Kuzey Yunanistan / Ege",
    "CENTRAL GREECE": "Orta Yunanistan / Ege",
    "SOUTHERN GREECE": "Güney Yunanistan",
    "CRETE, GREECE": "Girit Açıkları",
    "CRETE": "Girit Açıkları",
    "CYPRUS REGION": "Kıbrıs Açıkları",
    "CYPRUS": "Kıbrıs",
    "BULGARIA": "Bulgaristan",
    "ROMANIA": "Romanya",
    "GEORGIA": "Gürcistan",
    "ARMENIA": "Ermenistan",
    "SYRIA": "Suriye",
    "IRAQ": "Irak",
    "NORTHWESTERN IRAN": "Kuzeybatı İran",
    "WESTERN IRAN": "Batı İran",
}


def _translate_emsc_region_tr(place: str) -> str:
    """Translate EMSC Flynn-Engdahl English region labels to Turkish; keep unrecognized labels."""
    raw = (place or "").strip()
    if not raw:
        return "Türkiye"
    normalized = re.sub(r"\s+", " ", raw.upper())
    if normalized in EMSC_REGION_TR:
        return EMSC_REGION_TR[normalized]
    # Also handle minor variations like "OFF THE COAST OF WESTERN TURKEY"
    compact = normalized.replace("THE ", "").strip()
    if compact in EMSC_REGION_TR:
        return EMSC_REGION_TR[compact]
    return raw


def _haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return round(2 * r * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1 - a))), 1)


async def fetch_city_weather(city_slug: str = DEFAULT_CITY_SLUG, force_refresh: bool = False) -> dict[str, Any]:
    """Fetch live weather for any registered city from Open-Meteo with Redis caching."""
    slug = city_registry.normalize_slug(city_slug)
    pack = city_registry.get(slug)
    cache_key = f"twin:live:weather:{slug}"

    if not force_refresh:
        try:
            cached = await get_redis().get(cache_key)
            if cached:
                parsed = json.loads(cached)
                for ev in parsed.get("events") or []:
                    if isinstance(ev, dict) and "place" in ev:
                        ev["place"] = _translate_emsc_region_tr(str(ev["place"]))
                parsed["cached"] = True
                return parsed
        except Exception:
            pass

    lat, lng = pack.weather_coords
    url = "https://api.open-meteo.com/v1/forecast"
    params = {
        "latitude": lat,
        "longitude": lng,
        "current": "temperature_2m,relative_humidity_2m,apparent_temperature,precipitation,wind_speed_10m,shortwave_radiation,weather_code",
        "timezone": "Europe/Istanbul",
    }

    now_iso = datetime.now(timezone.utc).isoformat()
    payload: dict[str, Any] | None = None

    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(connect=4.0, read=8.0, write=4.0, pool=4.0)) as client:
            resp = await client.get(url, params=params)
            resp.raise_for_status()
            raw = resp.json()
            cur = raw.get("current") or {}
            temp_c = float(cur.get("temperature_2m", 14.0))
            apparent_c = float(cur.get("apparent_temperature", temp_c))
            humidity = float(cur.get("relative_humidity_2m", 65.0))
            wind_kmh = float(cur.get("wind_speed_10m", 10.0))
            precip_mm = float(cur.get("precipitation", 0.0))
            solar_wm2 = float(cur.get("shortwave_radiation", 0.0))
            w_code = int(cur.get("weather_code", 2))

            # Weather -> Infrastructure coupling indices
            if temp_c >= 32.0:
                energy_mult = round(min(1.45, 1.05 + (temp_c - 30.0) * 0.045), 2)
                stress_note = "Yüksek klima pik yükü riski"
            elif temp_c <= 3.0:
                energy_mult = round(min(1.38, 1.08 + (3.0 - temp_c) * 0.04), 2)
                stress_note = "Soğuk hava ısınma / doğalgaz yük artışı"
            else:
                energy_mult = 1.0
                stress_note = "Mevsim normalleri · dengeli talep"

            wind_output_pct = round(min(100.0, max(5.0, (wind_kmh / 38.0) * 100.0)), 1)
            solar_output_pct = round(min(100.0, max(0.0, (solar_wm2 / 800.0) * 100.0)), 1)

            payload = {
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
                    "wind_output_pct": wind_output_pct,
                    "solar_output_pct": solar_output_pct,
                    "dam_inflow_status": "Yağış beslemesi aktif" if precip_mm > 0.2 else "Yağışsız",
                    "stress_note": stress_note,
                },
            }
    except Exception as exc:
        logger.debug("Open-Meteo weather fetch failed for %s: %s", slug, exc)

    if payload is None:
        payload = {
            "city": slug,
            "city_name": pack.name,
            "source": "fallback",
            "is_live": False,
            "observed_at": now_iso,
            "fetched_at": now_iso,
            "cached": False,
            "temperature_c": 12.4 if slug == "istanbul" else 6.8,
            "apparent_c": 11.2 if slug == "istanbul" else 4.9,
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

    try:
        await get_redis().set(cache_key, json.dumps(payload), ex=600)
    except Exception:
        pass
    return payload


async def fetch_city_seismic(city_slug: str = DEFAULT_CITY_SLUG, force_refresh: bool = False) -> dict[str, Any]:
    """Fetch live regional earthquakes around the active city from EMSC Seismic Portal."""
    slug = city_registry.normalize_slug(city_slug)
    pack = city_registry.get(slug)
    cache_key = f"twin:live:seismic:{slug}"

    if not force_refresh:
        try:
            cached = await get_redis().get(cache_key)
            if cached:
                parsed = json.loads(cached)
                for ev in parsed.get("events") or []:
                    if isinstance(ev, dict) and "place" in ev:
                        ev["place"] = _translate_emsc_region_tr(str(ev["place"]))
                parsed["cached"] = True
                return parsed
        except Exception:
            pass

    now_iso = datetime.now(timezone.utc).isoformat()
    c_lat, c_lng = pack.weather_coords
    bbox = pack.seismic_bbox or {
        "minlat": c_lat - 2.0,
        "maxlat": c_lat + 2.0,
        "minlon": c_lng - 2.5,
        "maxlon": c_lng + 2.5,
    }

    # Broad regional window around city so real recent events always appear
    params = {
        "format": "json",
        "minlat": round(bbox["minlat"] - 1.5, 2),
        "maxlat": round(bbox["maxlat"] + 1.0, 2),
        "minlon": round(bbox["minlon"] - 2.0, 2),
        "maxlon": round(bbox["maxlon"] + 2.0, 2),
        "minmag": 1.8,
        "limit": 12,
        "orderby": "time",
    }

    events: list[dict[str, Any]] = []
    is_live = False

    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(connect=4.0, read=9.0, write=4.0, pool=4.0)) as client:
            resp = await client.get("https://www.seismicportal.eu/fdsnws/event/1/query", params=params)
            if resp.status_code == 200 and resp.text.strip():
                raw = resp.json()
                is_live = True
                for feat in raw.get("features") or []:
                    props = feat.get("properties") or {}
                    geom = feat.get("geometry") or {}
                    coords = geom.get("coordinates") or []
                    if len(coords) < 2:
                        continue
                    e_lng = float(coords[0])
                    e_lat = float(coords[1])
                    depth_km = round(abs(float(coords[2])) if len(coords) >= 3 else float(props.get("depth", 10.0)), 1)
                    mag = round(float(props.get("mag", 2.0)), 1)
                    dist_km = _haversine_km(c_lat, c_lng, e_lat, e_lng)
                    sev = "critical" if mag >= 4.5 else ("warning" if mag >= 3.2 else "info")
                    events.append(
                        {
                            "id": str(feat.get("id") or props.get("unid") or f"eq_{len(events)}"),
                            "magnitude": mag,
                            "depth_km": depth_km,
                            "place": _translate_emsc_region_tr(
                                str(props.get("flynn_region") or "Türkiye")
                            ),
                            "time": str(props.get("time") or now_iso),
                            "lng": round(e_lng, 4),
                            "lat": round(e_lat, 4),
                            "distance_km": dist_km,
                            "severity": sev,
                        }
                    )
    except Exception as exc:
        logger.debug("EMSC seismic fetch failed for %s: %s", slug, exc)

    max_mag = max((e["magnitude"] for e in events), default=0.0)
    payload = {
        "city": slug,
        "city_name": pack.name,
        "source": "emsc-live" if is_live else "unavailable",
        "is_live": is_live,
        "fetched_at": now_iso,
        "cached": False,
        "count": len(events),
        "max_magnitude": max_mag,
        "events": events,
    }

    try:
        await get_redis().set(cache_key, json.dumps(payload), ex=180)
    except Exception:
        pass
    return payload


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
    city_slug: str = DEFAULT_CITY_SLUG, force_refresh: bool = False
) -> dict[str, Any]:
    """Fetch real-time European AQI, PM2.5, PM10, NO2, and Ozone from Open-Meteo (zero API key)."""
    slug = city_registry.normalize_slug(city_slug)
    pack = city_registry.get(slug)
    cache_key = f"twin:live:aqi:{slug}"

    if not force_refresh:
        try:
            cached = await get_redis().get(cache_key)
            if cached:
                parsed = json.loads(cached)
                for ev in parsed.get("events") or []:
                    if isinstance(ev, dict) and "place" in ev:
                        ev["place"] = _translate_emsc_region_tr(str(ev["place"]))
                parsed["cached"] = True
                return parsed
        except Exception:
            pass

    lat, lng = pack.weather_coords
    now_iso = datetime.now(timezone.utc).isoformat()
    payload: dict[str, Any] | None = None

    try:
        async with httpx.AsyncClient(
            timeout=httpx.Timeout(connect=4.0, read=8.0, write=4.0, pool=4.0)
        ) as client:
            resp = await client.get(
                "https://air-quality-api.open-meteo.com/v1/air-quality",
                params={
                    "latitude": lat,
                    "longitude": lng,
                    "current": "european_aqi,pm10,pm2_5,nitrogen_dioxide,ozone",
                    "timezone": "Europe/Istanbul",
                },
            )
            resp.raise_for_status()
            cur = resp.json().get("current") or {}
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

            payload = {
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
    except Exception as exc:
        logger.debug("Open-Meteo AQI fetch failed for %s: %s", slug, exc)

    if payload is None:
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

    try:
        await get_redis().set(cache_key, json.dumps(payload), ex=900)
    except Exception:
        pass
    return payload


async def fetch_city_hydrology(
    city_slug: str = DEFAULT_CITY_SLUG, force_refresh: bool = False
) -> dict[str, Any]:
    """Fetch 7-day past + 7-day forecast watershed precipitation & ET0 evapotranspiration (Open-Meteo)."""
    slug = city_registry.normalize_slug(city_slug)
    pack = city_registry.get(slug)
    cache_key = f"twin:live:hydro:{slug}"

    if not force_refresh:
        try:
            cached = await get_redis().get(cache_key)
            if cached:
                parsed = json.loads(cached)
                for ev in parsed.get("events") or []:
                    if isinstance(ev, dict) and "place" in ev:
                        ev["place"] = _translate_emsc_region_tr(str(ev["place"]))
                parsed["cached"] = True
                return parsed
        except Exception:
            pass

    # Slightly north of city center for major reservoir basins (Ömerli/Terkos or Çamlıdere/Kurtboğazı)
    lat, lng = pack.weather_coords
    basin_lat = round(lat + (0.18 if slug == "istanbul" else 0.35), 3)
    basin_lng = round(lng - (0.04 if slug == "istanbul" else 0.15), 3)
    now_iso = datetime.now(timezone.utc).isoformat()
    payload: dict[str, Any] | None = None

    try:
        async with httpx.AsyncClient(
            timeout=httpx.Timeout(connect=4.0, read=8.0, write=4.0, pool=4.0)
        ) as client:
            resp = await client.get(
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
            resp.raise_for_status()
            daily = resp.json().get("daily") or {}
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

            payload = {
                "city": slug,
                "city_name": pack.name,
                "basin_label": "Kuzey Baraj Havzaları (Terkos/Ömerli)" if slug == "istanbul" else "Kuzey Baraj Havzaları (Çamlıdere/Kurtboğazı)",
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
    except Exception as exc:
        logger.debug("Open-Meteo hydrology fetch failed for %s: %s", slug, exc)

    if payload is None:
        payload = {
            "city": slug,
            "city_name": pack.name,
            "basin_label": f"{pack.name} Su Havzası",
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

    try:
        await get_redis().set(cache_key, json.dumps(payload), ex=1800)
    except Exception:
        pass
    return payload

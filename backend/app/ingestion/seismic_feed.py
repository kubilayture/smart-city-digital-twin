"""Live EMSC regional seismic feed and Flynn-Engdahl Turkish region translator."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any

from app.cities.registry import DEFAULT_CITY_SLUG, city_registry
from app.core.spatial.geo_math import haversine_latlng_km
from app.ingestion.http_cache import fetch_json_url, get_cached_json, set_cached_json

SEISMIC_TTL_SECONDS = 180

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


def translate_emsc_region_tr(place: str) -> str:
    """Translate EMSC Flynn-Engdahl English region labels to Turkish."""
    raw = (place or "").strip()
    if not raw:
        return "Türkiye"
    normalized = re.sub(r"\s+", " ", raw.upper())
    if normalized in EMSC_REGION_TR:
        return EMSC_REGION_TR[normalized]
    return EMSC_REGION_TR.get(normalized.replace("THE ", "").strip(), raw)


async def fetch_city_seismic(
    city_slug: str = DEFAULT_CITY_SLUG,
    force_refresh: bool = False,
) -> dict[str, Any]:
    """Fetch live regional earthquakes around the active city from EMSC Seismic Portal."""
    slug = city_registry.normalize_slug(city_slug)
    pack = city_registry.get(slug)
    cache_key = f"twin:live:seismic:{slug}"

    if not force_refresh:
        cached = await get_cached_json(cache_key)
        if cached is not None:
            for ev in cached.get("events") or []:
                if isinstance(ev, dict) and "place" in ev:
                    ev["place"] = translate_emsc_region_tr(str(ev["place"]))
            cached["cached"] = True
            return cached

    now_iso = datetime.now(timezone.utc).isoformat()
    c_lat, c_lng = pack.weather_coords
    bbox = pack.seismic_bbox or {
        "minlat": c_lat - 2.0, "maxlat": c_lat + 2.0, "minlon": c_lng - 2.5, "maxlon": c_lng + 2.5,
    }
    raw = await fetch_json_url(
        "https://www.seismicportal.eu/fdsnws/event/1/query",
        params={
            "format": "json", "minlat": round(bbox["minlat"] - 1.5, 2),
            "maxlat": round(bbox["maxlat"] + 1.0, 2), "minlon": round(bbox["minlon"] - 2.0, 2),
            "maxlon": round(bbox["maxlon"] + 2.0, 2), "minmag": 1.8, "limit": 12, "orderby": "time",
        },
        read_timeout=9.0,
    )

    events: list[dict[str, Any]] = []
    is_live = raw is not None
    if raw is not None:
        for feat in raw.get("features") or []:
            props = feat.get("properties") or {}
            coords = (feat.get("geometry") or {}).get("coordinates") or []
            if len(coords) < 2:
                continue
            e_lng, e_lat = float(coords[0]), float(coords[1])
            depth_km = round(abs(float(coords[2])) if len(coords) >= 3 else float(props.get("depth", 10.0)), 1)
            mag = round(float(props.get("mag", 2.0)), 1)
            events.append({
                "id": str(feat.get("id") or props.get("unid") or f"eq_{len(events)}"),
                "magnitude": mag,
                "depth_km": depth_km,
                "place": translate_emsc_region_tr(str(props.get("flynn_region") or "Türkiye")),
                "time": str(props.get("time") or now_iso),
                "lng": round(e_lng, 4),
                "lat": round(e_lat, 4),
                "distance_km": round(haversine_latlng_km(c_lat, c_lng, e_lat, e_lng), 1),
                "severity": "critical" if mag >= 4.5 else ("warning" if mag >= 3.2 else "info"),
            })

    payload: dict[str, Any] = {
        "city": slug, "city_name": pack.name, "source": "emsc-live" if is_live else "unavailable",
        "is_live": is_live, "fetched_at": now_iso, "cached": False,
        "count": len(events), "max_magnitude": max((e["magnitude"] for e in events), default=0.0),
        "events": events,
    }
    await set_cached_json(cache_key, payload, SEISMIC_TTL_SECONDS)
    return payload

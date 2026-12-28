"""Real-world open-data threshold watcher that emits deduplicated operational alerts.

Evaluates live EMSC seismic, Open-Meteo weather, Open-Meteo EAQI air quality,
and 14-day watershed hydrology feeds per city and persists threshold breaches as
`source="real_feed"` alerts with Redis cooldown deduplication.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from app.cities.registry import city_registry
from app.core.database import AsyncSessionLocal
from app.core.messaging.alerts import alert_service
from app.core.redis_ws import get_redis
from app.ingestion.live_feeds import fetch_all_live_feeds

logger = logging.getLogger("citytwin.alert_watcher")

SEISMIC_DEDUP_TTL_SECONDS = 86_400  # 24h per unique EMSC event ID
METEO_DEDUP_TTL_SECONDS = 21_600  # 6h cooldown per threshold bucket


@dataclass(frozen=True)
class RealAlertCandidate:
    """Normalized alert emitted when a live external feed breaches a safety threshold."""

    event_key: str
    severity: str
    domain: str
    title: str
    message: str
    district: str
    ttl_seconds: int = METEO_DEDUP_TTL_SECONDS
    coords: list[float] | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


def _date_bucket() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%d")


def evaluate_real_feed_alerts(
    city_slug: str,
    city_name: str,
    feeds: dict[str, Any],
    *,
    city_center: list[float] | None = None,
    dam_fill_pct: float | None = None,
) -> list[RealAlertCandidate]:
    """Pure threshold evaluator for live external feeds (zero I/O, fully unit-testable)."""
    candidates: list[RealAlertCandidate] = []
    day = _date_bucket()
    default_district = f"{city_name} Geneli"

    # 1. Live EMSC Seismic Events
    seismic = feeds.get("seismic") or {}
    for ev in seismic.get("events") or []:
        mag = float(ev.get("magnitude") or 0.0)
        dist = float(ev.get("distance_km") or 9999.0)
        ev_id = str(ev.get("id") or "")
        if not ev_id:
            continue
        severity: str | None = None
        if mag >= 4.0 and dist <= 200.0:
            severity = "critical"
        elif mag >= 3.0 and dist <= 120.0:
            severity = "warning"
        if not severity:
            continue

        place = str(ev.get("place") or default_district)
        depth = float(ev.get("depth_km") or 0.0)
        lng = ev.get("lng")
        lat = ev.get("lat")
        coords = (
            [float(lng), float(lat)]
            if isinstance(lng, (int, float)) and isinstance(lat, (int, float))
            else city_center
        )
        candidates.append(
            RealAlertCandidate(
                event_key=f"seismic:{ev_id}",
                severity=severity,
                domain="crisis",
                title=f"Canlı Deprem Uyarısı: M{mag:.1f} ({place})",
                message=(
                    f"EMSC canlı sismik akışında {city_name} merkezine {dist:.0f} km mesafede, "
                    f"{depth:.1f} km derinlikte M{mag:.1f} büyüklüğünde deprem kaydedildi."
                ),
                district=default_district,
                ttl_seconds=SEISMIC_DEDUP_TTL_SECONDS,
                coords=coords,
                metadata={
                    "feed_kind": "seismic",
                    "magnitude": mag,
                    "depth_km": depth,
                    "distance_km": dist,
                    "place": place,
                },
            )
        )

    # 2. Live Open-Meteo European Air Quality (EAQI)
    aqi = feeds.get("air_quality") or {}
    eaqi = float(aqi.get("european_aqi") or 0.0)
    if eaqi >= 60.0:
        sev = "critical" if eaqi >= 80.0 else "warning"
        pm25 = float(aqi.get("pm2_5") or 0.0)
        pm10 = float(aqi.get("pm10") or 0.0)
        category = str(aqi.get("category_tr") or "Yüksek")
        candidates.append(
            RealAlertCandidate(
                event_key=f"aqi:{sev}:{day}",
                severity=sev,
                domain="health",
                title=f"Hava Kalitesi Uyarısı: EAQI {eaqi:.0f} ({category})",
                message=(
                    f"{city_name} canlı EAQI endeksi {eaqi:.0f} seviyesinde "
                    f"(PM2.5: {pm25:.1f} µg/m³, PM10: {pm10:.1f} µg/m³). "
                    f"Hassas gruplar ve açık alan faaliyetleri için tedbir önerilir."
                ),
                district=default_district,
                coords=city_center,
                metadata={"feed_kind": "air_quality", "european_aqi": eaqi, "pm2_5": pm25, "pm10": pm10},
            )
        )

    # 3. Live Open-Meteo Weather Extremes (Heat, Frost, Wind/Storm, Heavy Rain)
    weather = feeds.get("weather") or {}
    if weather:
        temp = float(weather.get("temperature_c") or 15.0)
        wind = float(weather.get("wind_kmh") or 0.0)
        rain = float(weather.get("precipitation_mm") or 0.0)

        if temp >= 35.0:
            sev = "critical" if temp >= 38.0 else "warning"
            candidates.append(
                RealAlertCandidate(
                    event_key=f"heat:{sev}:{day}",
                    severity=sev,
                    domain="energy",
                    title=f"Aşırı Sıcak & Pik Enerji Uyarısı ({temp:.1f}°C)",
                    message=(
                        f"{city_name} canlı hava sıcaklığı {temp:.1f}°C. Klima kaynaklı şebeke "
                        f"pik yükü artışı ve kentsel ısı adası stresi bekleniyor."
                    ),
                    district=default_district,
                    coords=city_center,
                    metadata={"feed_kind": "heat", "temperature_c": temp},
                )
            )
        elif temp <= 0.0:
            candidates.append(
                RealAlertCandidate(
                    event_key=f"frost:{day}",
                    severity="warning",
                    domain="water",
                    title=f"Don & İsale Hattı Buzlanma Riski ({temp:.1f}°C)",
                    message=(
                        f"{city_name} sıcaklığı {temp:.1f}°C seviyesine düştü. "
                        f"Ana arterlerde buzlanma ve yüzeysel su hatlarında patlak riski arttı."
                    ),
                    district=default_district,
                    coords=city_center,
                    metadata={"feed_kind": "frost", "temperature_c": temp},
                )
            )

        if wind >= 50.0:
            sev = "critical" if wind >= 65.0 else "warning"
            candidates.append(
                RealAlertCandidate(
                    event_key=f"wind:{sev}:{day}",
                    severity=sev,
                    domain="traffic",
                    title=f"Kuvvetli Rüzgar / Fırtına Uyarısı ({wind:.0f} km/s)",
                    message=(
                        f"{city_name} rüzgar hızı {wind:.0f} km/s ölçüldü. "
                        f"Deniz/köprü ulaşımında aksama ve havai enerji hatlarında arıza riski var."
                    ),
                    district=default_district,
                    coords=city_center,
                    metadata={"feed_kind": "wind", "wind_kmh": wind},
                )
            )

        if rain >= 15.0:
            sev = "critical" if rain >= 25.0 else "warning"
            candidates.append(
                RealAlertCandidate(
                    event_key=f"rain:{sev}:{day}",
                    severity=sev,
                    domain="crisis",
                    title=f"Şiddetli Yağış & Kentsel Sel Riski ({rain:.1f} mm/sa)",
                    message=(
                        f"{city_name} canlı yağış şiddeti {rain:.1f} mm/saat. "
                        f"Dere yatakları ve alt geçitlerde su baskını riski bulunuyor."
                    ),
                    district=default_district,
                    coords=city_center,
                    metadata={"feed_kind": "flood_rain", "precipitation_mm": rain},
                )
            )

    # 4. Live Open-Meteo 14-Day Watershed Hydrology Balance
    hydro = feeds.get("hydrology") or {}
    if hydro:
        net_balance = float(hydro.get("net_balance_mm") or 0.0)
        if net_balance <= -25.0:
            is_crit = net_balance <= -45.0 and (dam_fill_pct is None or dam_fill_pct < 45.0)
            sev = "critical" if is_crit else "warning"
            candidates.append(
                RealAlertCandidate(
                    event_key=f"hydrology:{sev}:{day}",
                    severity=sev,
                    domain="water",
                    title=f"Havza Kuraklık Dengesi Uyarısı ({net_balance:.1f} mm)",
                    message=(
                        f"{city_name} baraj havzalarında 14 günlük net su bilançosu "
                        f"({net_balance:.1f} mm) kritik negatif bölgede. Kuraklık projeksiyonu önerilir."
                    ),
                    district=default_district,
                    coords=city_center,
                    metadata={"feed_kind": "drought", "net_balance_mm": net_balance},
                )
            )

    return candidates


async def check_city_real_feed_alerts(
    city_slug: str,
    *,
    dam_fill_pct: float | None = None,
) -> int:
    """Fetch live feeds for one city, deduplicate in Redis, and persist/broadcast new alerts."""
    pack = city_registry.get(city_slug)
    if not pack:
        return 0

    feeds = await fetch_all_live_feeds(city_slug, force_refresh=False)
    city_center = [float(pack.camera.lng), float(pack.camera.lat)]
    candidates = evaluate_real_feed_alerts(
        city_slug,
        pack.name,
        feeds,
        city_center=city_center,
        dam_fill_pct=dam_fill_pct,
    )
    if not candidates:
        return 0

    redis = get_redis()
    emitted = 0
    async with AsyncSessionLocal() as db:
        for cand in candidates:
            dedup_key = f"twin:real_alert_seen:{city_slug}:{cand.event_key}"
            try:
                claimed = await redis.set(dedup_key, "1", ex=cand.ttl_seconds, nx=True)
            except Exception as exc:
                logger.debug("Redis dedup error for %s: %s", dedup_key, exc)
                claimed = False
            if not claimed:
                continue

            await alert_service.create_and_broadcast(
                db,
                city_slug=city_slug,
                domain=cand.domain,
                severity=cand.severity,
                title=cand.title,
                message=cand.message,
                district=cand.district,
                affected_summary={"source": "real_feed", **cand.metadata},
                source="real_feed",
                coords=cand.coords,
                commit=True,
                event_type="alerts.new",
            )
            emitted += 1

    if emitted:
        logger.info("Emitted %d real-feed threshold alert(s) for city=%s", emitted, city_slug)
    return emitted

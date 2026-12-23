"""Async multi-city live telemetry worker for Smart City Digital Twin.

Every 5 seconds:
- Generates subtle realistic live fluctuations across all 5 municipal domains
  independently for EVERY registered CityPack (Istanbul, Ankara, and future cities)
- Updates per-city Redis live snapshot (`twin:telemetry:latest:{city_slug}` + legacy Istanbul key)
- Publishes city-tagged `telemetry.tick` over Redis Pub/Sub for WebSocket broadcast
- Periodically persists per-city snapshots to TimescaleDB (`telemetry_ts`)

Every ~60 seconds:
- Refreshes İBB CKAN dataset discovery cache in background.
"""

from __future__ import annotations

import asyncio
import json
import logging
import math
import random
import signal
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.cities.base import CityPack
from app.cities.registry import DEFAULT_CITY_SLUG, city_registry
from app.core.config import settings
from app.core.database import AsyncSessionLocal, init_db
from app.core.models import TelemetryTS
from app.core.redis_ws import KEY_LIVE_SNAPSHOT, close_redis, get_redis, publish_event
from app.ingestion.ibb_client import fetch_ibb_ckan_status

logging.basicConfig(
    level=getattr(logging, settings.log_level.upper(), logging.INFO),
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger("citytwin.worker")


CITY_PROFILES: dict[str, dict[str, Any]] = {
    "istanbul": {
        "dam_fill_pct": 68.4,
        "water_flow_m3s": 36.2,  # ~3.13M m³/day
        "traffic_index": 64.0,
        "energy_load_mw": 6420.0,
        "energy_peak_cap_mw": 8400.0,
        "er_occupancy_pct": 74.2,
        "ambulance_eta_min": 7.4,
        "school_active_pct": 96.8,
        "schools_secondary": "3.142 Okul Aktif · 2.86M öğrenci",
    },
    "ankara": {
        "dam_fill_pct": 54.8,
        "water_flow_m3s": 17.1,  # ~1.48M m³/day (realistic ASKİ supply)
        "traffic_index": 46.0,
        "energy_load_mw": 2420.0,
        "energy_peak_cap_mw": 3400.0,
        "er_occupancy_pct": 70.5,
        "ambulance_eta_min": 6.6,
        "school_active_pct": 97.4,
        "schools_secondary": "1.412 Okul Aktif · 1.04M öğrenci",
    },
}


def _profile_for_pack(pack: CityPack) -> dict[str, Any]:
    if pack.slug in CITY_PROFILES:
        return CITY_PROFILES[pack.slug]
    pop_ratio = max(0.05, pack.population / 15_655_924.0)
    schools = max(120, int(round(3142 * pop_ratio)))
    students_m = round(2.86 * pop_ratio, 2)
    return {
        "dam_fill_pct": 61.5,
        "water_flow_m3s": round(36.0 * pop_ratio, 1),
        "traffic_index": round(min(68.0, 32.0 + 30.0 * pop_ratio), 1),
        "energy_load_mw": round(max(320.0, 6400.0 * pop_ratio), 0),
        "energy_peak_cap_mw": round(max(450.0, 8400.0 * pop_ratio), 0),
        "er_occupancy_pct": 69.0,
        "ambulance_eta_min": 6.9,
        "school_active_pct": 97.2,
        "schools_secondary": f"{schools:,} Okul Aktif · {students_m:.2f}M öğrenci".replace(",", "."),
    }


class CityTelemetryState:
    """Maintains smooth mean-reverting live state for a single registered CityPack."""

    def __init__(self, pack: CityPack) -> None:
        self.pack = pack
        prof = _profile_for_pack(pack)
        self.city_slug = pack.slug
        self.water_agency = pack.branding.get("water_agency", "Su İdaresi")
        self.dam_fill_pct: float = float(prof["dam_fill_pct"])
        self.base_water_flow: float = float(prof["water_flow_m3s"])
        self.water_flow_m3s: float = float(prof["water_flow_m3s"])
        self.base_traffic: float = float(prof["traffic_index"])
        self.traffic_index: float = float(prof["traffic_index"])
        self.avg_speed_kmh: float = round(max(20.0, 64.0 - self.traffic_index * 0.5), 1)
        self.base_energy_mw: float = float(prof["energy_load_mw"])
        self.energy_peak_cap_mw: float = float(prof["energy_peak_cap_mw"])
        self.energy_load_mw: float = float(prof["energy_load_mw"])
        self.base_er: float = float(prof["er_occupancy_pct"])
        self.er_occupancy_pct: float = float(prof["er_occupancy_pct"])
        self.ambulance_eta_min: float = float(prof["ambulance_eta_min"])
        self.school_active_pct: float = float(prof["school_active_pct"])
        self.schools_secondary: str = str(prof["schools_secondary"])

    def step(self) -> dict[str, Any]:
        now = datetime.now(timezone.utc)
        local_hour = (now.hour + 3) % 24
        daytime = 1.0 if 7 <= local_hour <= 22 else 0.62

        prev_dam = self.dam_fill_pct
        self.dam_fill_pct = round(
            max(35.0, min(94.0, self.dam_fill_pct + random.uniform(-0.03, 0.03))), 2
        )
        target_flow = self.base_water_flow * daytime
        self.water_flow_m3s = round(
            max(
                self.base_water_flow * 0.55,
                min(
                    self.base_water_flow * 1.25,
                    self.water_flow_m3s
                    + (target_flow - self.water_flow_m3s) * 0.06
                    + random.uniform(-0.25, 0.25),
                ),
            ),
            2,
        )
        daily_mcm = round(self.water_flow_m3s * 86400 / 1_000_000, 2)

        prev_traffic = self.traffic_index
        if 7 <= local_hour <= 10 or 16 <= local_hour <= 20:
            target_traffic = min(84.0, self.base_traffic * 1.08)
        elif 10 < local_hour < 16:
            target_traffic = self.base_traffic * 0.82
        else:
            target_traffic = max(16.0, self.base_traffic * 0.42)

        self.traffic_index = round(
            max(
                12.0,
                min(
                    94.0,
                    self.traffic_index
                    + (target_traffic - self.traffic_index) * 0.06
                    + random.uniform(-1.2, 1.2),
                ),
            ),
            1,
        )
        self.avg_speed_kmh = round(
            max(16.0, min(72.0, 66.0 - self.traffic_index * 0.5 + random.uniform(-0.7, 0.7))),
            1,
        )

        prev_energy = self.energy_load_mw
        target_energy = self.base_energy_mw * (1.02 if 9 <= local_hour <= 21 else 0.76)
        jitter = self.base_energy_mw * 0.005
        self.energy_load_mw = round(
            max(
                self.base_energy_mw * 0.58,
                min(
                    self.energy_peak_cap_mw * 0.96,
                    self.energy_load_mw
                    + (target_energy - self.energy_load_mw) * 0.05
                    + random.uniform(-jitter, jitter),
                ),
            ),
            1,
        )
        energy_cap_pct = round(
            min(99.5, (self.energy_load_mw / max(self.energy_peak_cap_mw, 1.0)) * 100.0), 1
        )

        prev_er = self.er_occupancy_pct
        self.er_occupancy_pct = round(
            max(
                45.0,
                min(
                    94.0,
                    self.er_occupancy_pct
                    + (self.base_er - self.er_occupancy_pct) * 0.05
                    + random.uniform(-0.6, 0.6),
                ),
            ),
            1,
        )

        prev_edu = self.school_active_pct
        self.school_active_pct = round(
            max(
                92.0,
                min(
                    99.6,
                    self.school_active_pct
                    + (97.0 - self.school_active_pct) * 0.08
                    + random.uniform(-0.1, 0.1),
                ),
            ),
            2,
        )

        modules = {
            "water": {
                "label": f"Su & {self.water_agency}",
                "primary_metric": round(self.dam_fill_pct, 1),
                "unit": "%",
                "secondary": f"Baraj Doluluk · {daily_mcm:.2f}M m³/gün",
                "status": "warning" if self.dam_fill_pct < 55.0 else "normal",
                "trend": round(self.dam_fill_pct - prev_dam, 2),
            },
            "traffic": {
                "label": "Ulaşım & Trafik",
                "primary_metric": int(round(self.traffic_index)),
                "unit": "%",
                "secondary": f"Yoğunluk Endeksi · {self.avg_speed_kmh:.0f} km/s ort.",
                "status": (
                    "critical"
                    if self.traffic_index >= 80
                    else ("warning" if self.traffic_index >= 60 else "normal")
                ),
                "trend": round(self.traffic_index - prev_traffic, 1),
            },
            "energy": {
                "label": "Enerji & Şebeke",
                "primary_metric": int(round(self.energy_load_mw)),
                "unit": "MW",
                "secondary": f"Anlık Yük · %{energy_cap_pct:.1f} kapasite",
                "status": "warning" if energy_cap_pct >= 85.0 else "normal",
                "trend": round(
                    ((self.energy_load_mw - prev_energy) / max(prev_energy, 1.0)) * 100.0, 2
                ),
            },
            "health": {
                "label": "Sağlık & Acil",
                "primary_metric": self.er_occupancy_pct,
                "unit": "%",
                "secondary": f"Acil Servis Doluluk · 112 ort. {self.ambulance_eta_min:.1f} dk",
                "status": "warning" if self.er_occupancy_pct >= 80.0 else "normal",
                "trend": round(self.er_occupancy_pct - prev_er, 1),
            },
            "education": {
                "label": "Eğitim & Kampüs",
                "primary_metric": round(self.school_active_pct, 1),
                "unit": "%",
                "secondary": self.schools_secondary,
                "status": "normal",
                "trend": round(self.school_active_pct - prev_edu, 2),
            },
        }

        return {
            "city": self.city_slug,
            "timestamp": now.isoformat(),
            "metrics": {
                "dam_fill_pct": self.dam_fill_pct,
                "supply_flow_m3s": self.water_flow_m3s,
                "congestion_index": self.traffic_index,
                "avg_speed_kmh": self.avg_speed_kmh,
                "grid_load_mw": self.energy_load_mw,
                "er_occupancy_pct": self.er_occupancy_pct,
                "school_active_pct": self.school_active_pct,
            },
            "modules": modules,
            "wave": round(math.sin(now.timestamp() / 60.0), 3),
        }


async def persist_snapshot(city_slug: str, snapshot: dict[str, Any]) -> None:
    """Persist current city domain metrics into TimescaleDB telemetry_ts."""
    now = datetime.now(timezone.utc).replace(microsecond=0)
    m = snapshot["metrics"]
    rows = [
        {"time": now, "domain": "water", "entity_id": city_slug, "metric": "dam_fill_pct", "value": m["dam_fill_pct"]},
        {"time": now, "domain": "water", "entity_id": city_slug, "metric": "supply_flow_m3s", "value": m["supply_flow_m3s"]},
        {"time": now, "domain": "traffic", "entity_id": city_slug, "metric": "congestion_index", "value": m["congestion_index"]},
        {"time": now, "domain": "traffic", "entity_id": city_slug, "metric": "avg_speed_kmh", "value": m["avg_speed_kmh"]},
        {"time": now, "domain": "energy", "entity_id": city_slug, "metric": "grid_load_mw", "value": m["grid_load_mw"]},
        {"time": now, "domain": "health", "entity_id": city_slug, "metric": "er_occupancy_pct", "value": m["er_occupancy_pct"]},
        {"time": now, "domain": "education", "entity_id": city_slug, "metric": "school_active_pct", "value": m["school_active_pct"]},
    ]
    async with AsyncSessionLocal() as session:
        stmt = pg_insert(TelemetryTS).values(rows).on_conflict_do_nothing()
        await session.execute(stmt)
        await session.commit()


async def run_worker() -> None:
    stop_event = asyncio.Event()

    def _handle_stop(*_args: Any) -> None:
        logger.info("Worker received shutdown signal.")
        stop_event.set()

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, _handle_stop)
        except NotImplementedError:
            pass

    logger.info("Initializing Multi-City Digital Twin Telemetry Worker...")
    for attempt in range(1, 11):
        try:
            await init_db()
            break
        except Exception as exc:
            logger.warning("Worker DB init attempt %d/10 failed: %s", attempt, exc)
            await asyncio.sleep(2.0)

    city_registry.discover()
    states = [CityTelemetryState(pack) for pack in city_registry.list_packs()]
    logger.info(
        "Telemetry worker tracking %d cities: %s",
        len(states),
        [st.city_slug for st in states],
    )

    tick = 0
    interval = max(1, settings.telemetry_interval_seconds)

    while not stop_event.is_set():
        tick += 1
        try:
            redis = get_redis()
            for st in states:
                snapshot = st.step()
                await redis.set(
                    f"twin:telemetry:latest:{st.city_slug}",
                    json.dumps(snapshot),
                    ex=60,
                )
                if st.city_slug == DEFAULT_CITY_SLUG:
                    await redis.set(KEY_LIVE_SNAPSHOT, json.dumps(snapshot), ex=60)

                await publish_event("telemetry.tick", snapshot, domain=None)

                if tick == 1 or tick % 6 == 0:
                    await persist_snapshot(st.city_slug, snapshot)

            if tick == 1 or tick % 12 == 0:
                asyncio.create_task(_safe_ibb_sync())

        except Exception as exc:
            logger.warning("Telemetry worker tick #%d error: %s", tick, exc)

        try:
            await asyncio.wait_for(stop_event.wait(), timeout=interval)
        except asyncio.TimeoutError:
            continue

    await close_redis()
    logger.info("Telemetry worker stopped cleanly.")


async def _safe_ibb_sync() -> None:
    try:
        summary = await fetch_ibb_ckan_status(force_refresh=False)
        logger.debug(
            "İBB CKAN sync status=%s (live_domains=%s, datasets=%s)",
            summary.get("status"),
            summary.get("live_domains"),
            summary.get("total_matching_datasets"),
        )
    except Exception as exc:
        logger.debug("Background İBB sync failed: %s", exc)


if __name__ == "__main__":
    asyncio.run(run_worker())

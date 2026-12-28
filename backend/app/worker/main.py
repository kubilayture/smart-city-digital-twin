"""Async multi-city live telemetry worker for Smart City Digital Twin.

Every 5 seconds:
- Steps `CityTelemetryState` across all 5 municipal domains for EVERY registered `CityPack`
- Updates per-city Redis live snapshot (`twin:telemetry:latest:{city_slug}` + legacy default key)
- Publishes city-tagged `telemetry.tick` over Redis Pub/Sub for WebSocket broadcast
- Periodically persists per-city snapshots to TimescaleDB (`telemetry_ts`)

Every ~60 seconds:
- Refreshes İBB CKAN dataset discovery cache in background.
"""

from __future__ import annotations

import asyncio
import json
import logging
import signal
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.cities.registry import DEFAULT_CITY_SLUG, city_registry
from app.core.config import settings
from app.core.database import AsyncSessionLocal, init_db
from app.core.models import TelemetryTS
from app.core.redis_ws import KEY_LIVE_SNAPSHOT, close_redis, get_redis, publish_event
from app.ingestion.ibb_client import fetch_ibb_ckan_status
from app.worker.alert_watcher import check_city_real_feed_alerts
from app.worker.simulator import CityTelemetryState

logging.basicConfig(
    level=getattr(logging, settings.log_level.upper(), logging.INFO),
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger("citytwin.worker")


async def persist_snapshot(city_slug: str, snapshot: dict[str, Any]) -> None:
    """Persist current city domain metrics into TimescaleDB `telemetry_ts`."""
    now = datetime.now(UTC).replace(microsecond=0)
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


async def _safe_real_alert_watch(states: list[CityTelemetryState]) -> None:
    for st in states:
        try:
            await check_city_real_feed_alerts(
                st.city_slug,
                dam_fill_pct=st.dam_fill_pct,
            )
        except Exception as exc:
            logger.debug("Real-feed alert watch error for city=%s: %s", st.city_slug, exc)


async def run_worker() -> None:
    """Initialize DB/packs and run the continuous multi-city telemetry broadcast loop."""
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

            if tick == 1 or tick % 36 == 0:
                asyncio.create_task(_safe_real_alert_watch(states))

        except Exception as exc:
            logger.warning("Telemetry worker tick #%d error: %s", tick, exc)

        try:
            await asyncio.wait_for(stop_event.wait(), timeout=interval)
        except TimeoutError:
            continue

    await close_redis()
    logger.info("Telemetry worker stopped cleanly.")


if __name__ == "__main__":
    asyncio.run(run_worker())

"""Redis async Pub/Sub and WebSocket connection manager for live telemetry."""

from __future__ import annotations

import asyncio
import json
import logging
from datetime import UTC, datetime
from typing import Any

import redis.asyncio as aioredis
from fastapi import WebSocket

from app.core.config import settings

logger = logging.getLogger(__name__)

CHANNEL_LIVE = "istanbul:live"
KEY_LIVE_SNAPSHOT = "istanbul:telemetry:latest"

_redis_client: aioredis.Redis | None = None


def get_redis() -> aioredis.Redis:
    """Return a shared async Redis client."""
    global _redis_client
    if _redis_client is None:
        _redis_client = aioredis.from_url(
            settings.redis_url,
            encoding="utf-8",
            decode_responses=True,
        )
    return _redis_client


async def close_redis() -> None:
    """Close shared async Redis client on shutdown."""
    global _redis_client
    if _redis_client is not None:
        await _redis_client.aclose()
        _redis_client = None


async def publish_event(
    event_type: str,
    data: dict[str, Any],
    domain: str | None = None,
) -> None:
    """Publish a structured real-time event onto the Redis pub/sub channel."""
    payload = {
        "type": event_type,
        "domain": domain,
        "timestamp": datetime.now(UTC).isoformat(),
        "data": data,
    }
    try:
        client = get_redis()
        await client.publish(CHANNEL_LIVE, json.dumps(payload, default=str))
    except Exception as exc:
        logger.warning("Failed to publish Redis event %s: %s", event_type, exc)


class ConnectionManager:
    """Manages active WebSocket clients and bridges Redis Pub/Sub broadcasts."""

    def __init__(self) -> None:
        self._connections: dict[WebSocket, set[str] | None] = {}
        self._city_filters: dict[WebSocket, str | None] = {}
        self._listener_task: asyncio.Task[None] | None = None
        self._stop_event = asyncio.Event()

    @property
    def active_count(self) -> int:
        return len(self._connections)

    async def connect(self, websocket: WebSocket) -> None:
        await websocket.accept()
        # None means subscribed to all domains / all cities
        self._connections[websocket] = None
        self._city_filters[websocket] = None
        logger.info("WebSocket connected (active=%d)", len(self._connections))

    def disconnect(self, websocket: WebSocket) -> None:
        self._connections.pop(websocket, None)
        self._city_filters.pop(websocket, None)
        logger.info("WebSocket disconnected (active=%d)", len(self._connections))

    def set_subscriptions(
        self,
        websocket: WebSocket,
        domains: list[str] | None,
        city: str | None = None,
    ) -> list[str]:
        if city is not None:
            cleaned = city.strip().lower()
            self._city_filters[websocket] = None if cleaned in ("", "all") else cleaned
        if not domains or "all" in domains:
            self._connections[websocket] = None
            return ["all"]
        normalized = {d.strip().lower() for d in domains if isinstance(d, str) and d.strip()}
        self._connections[websocket] = normalized or None
        return sorted(normalized) if normalized else ["all"]

    async def send_personal(self, websocket: WebSocket, payload: dict[str, Any]) -> None:
        await websocket.send_text(json.dumps(payload, default=str))

    async def broadcast_raw(self, message: str) -> None:
        """Broadcast a JSON string from Redis to matching WebSocket clients."""
        if not self._connections:
            return

        domain: str | None = None
        msg_city: str | None = None
        try:
            parsed = json.loads(message)
            domain = parsed.get("domain")
            data_obj = parsed.get("data")
            if isinstance(data_obj, dict):
                raw_city = data_obj.get("city") or data_obj.get("city_slug")
                if isinstance(raw_city, str) and raw_city.strip():
                    msg_city = raw_city.strip().lower()
        except Exception:
            pass

        stale: list[WebSocket] = []
        for ws, sub_domains in list(self._connections.items()):
            if sub_domains is not None and domain is not None and domain not in sub_domains:
                continue
            sub_city = self._city_filters.get(ws)
            if sub_city is not None and msg_city is not None and msg_city != sub_city:
                continue
            try:
                await ws.send_text(message)
            except Exception:
                stale.append(ws)

        for ws in stale:
            self.disconnect(ws)

    async def start_redis_listener(self) -> None:
        """Start background task listening to CHANNEL_LIVE on Redis."""
        if self._listener_task is not None and not self._listener_task.done():
            return
        self._stop_event.clear()
        self._listener_task = asyncio.create_task(
            self._redis_listener_loop(), name="redis-ws-listener"
        )

    async def stop_redis_listener(self) -> None:
        self._stop_event.set()
        if self._listener_task is not None:
            self._listener_task.cancel()
            try:
                await self._listener_task
            except asyncio.CancelledError:
                pass
            self._listener_task = None

    async def _redis_listener_loop(self) -> None:
        while not self._stop_event.is_set():
            pubsub_client: aioredis.Redis | None = None
            pubsub = None
            try:
                pubsub_client = aioredis.from_url(
                    settings.redis_url,
                    encoding="utf-8",
                    decode_responses=True,
                )
                pubsub = pubsub_client.pubsub()
                await pubsub.subscribe(CHANNEL_LIVE)
                logger.info("Subscribed to Redis pub/sub channel '%s'", CHANNEL_LIVE)

                while not self._stop_event.is_set():
                    msg = await pubsub.get_message(
                        ignore_subscribe_messages=True, timeout=1.0
                    )
                    if msg and msg.get("type") == "message":
                        data = msg.get("data")
                        if isinstance(data, str):
                            await self.broadcast_raw(data)
            except asyncio.CancelledError:
                break
            except Exception as exc:
                logger.warning("Redis WS listener error (reconnecting in 2s): %s", exc)
                await asyncio.sleep(2.0)
            finally:
                if pubsub is not None:
                    try:
                        await pubsub.unsubscribe(CHANNEL_LIVE)
                        await pubsub.aclose()
                    except Exception:
                        pass
                if pubsub_client is not None:
                    try:
                        await pubsub_client.aclose()
                    except Exception:
                        pass


ws_manager = ConnectionManager()

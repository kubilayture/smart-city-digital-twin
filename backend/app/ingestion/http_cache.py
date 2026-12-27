"""Shared Redis-cached async HTTP JSON client helpers for live external feeds."""

from __future__ import annotations

import json
import logging
from typing import Any

import httpx

from app.core.redis_ws import get_redis

logger = logging.getLogger(__name__)


async def get_cached_json(cache_key: str) -> dict[str, Any] | None:
    """Return parsed JSON dict from Redis for `cache_key`, or `None` on miss/error."""
    try:
        raw = await get_redis().get(cache_key)
        if raw:
            parsed = json.loads(raw)
            if isinstance(parsed, dict):
                return parsed
    except Exception as exc:
        logger.debug("Redis cache read failed for %s: %s", cache_key, exc)
    return None


async def set_cached_json(
    cache_key: str,
    payload: dict[str, Any],
    ttl_seconds: int,
) -> None:
    """Persist JSON dict in Redis with expiration TTL, swallowing transport errors."""
    try:
        await get_redis().set(cache_key, json.dumps(payload), ex=ttl_seconds)
    except Exception as exc:
        logger.debug("Redis cache write failed for %s: %s", cache_key, exc)


async def fetch_json_url(
    url: str,
    *,
    params: dict[str, Any] | None = None,
    connect_timeout: float = 4.0,
    read_timeout: float = 8.0,
) -> dict[str, Any] | None:
    """Fetch a remote JSON endpoint with bounded timeouts; returns `None` on error."""
    timeout = httpx.Timeout(
        connect=connect_timeout,
        read=read_timeout,
        write=connect_timeout,
        pool=connect_timeout,
    )
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.get(url, params=params)
            if resp.status_code != 200 or not resp.text.strip():
                return None
            data = resp.json()
            return data if isinstance(data, dict) else None
    except Exception as exc:
        logger.debug("HTTP JSON fetch failed for %s: %s", url, exc)
        return None

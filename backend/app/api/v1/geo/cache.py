"""Bounded TTL response cache and district metric enrichment helpers for GeoJSON API."""

from __future__ import annotations

import time
from collections.abc import Callable
from typing import Any

from app.core.spatial.bbox import BBox

GEO_CACHE_TTL_SEC = 120.0
GEO_CACHE_MAX_ENTRIES = 256


class GeoResponseCache:
    """Bounded in-memory TTL cache for serialized GeoJSON API responses."""

    def __init__(
        self,
        ttl_sec: float = GEO_CACHE_TTL_SEC,
        max_entries: int = GEO_CACHE_MAX_ENTRIES,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.ttl_sec = ttl_sec
        self.max_entries = max_entries
        self._clock = clock
        self._entries: dict[tuple[Any, ...], tuple[float, dict[str, Any]]] = {}

    def __len__(self) -> int:
        return len(self._entries)

    def get(self, key: tuple[Any, ...]) -> dict[str, Any] | None:
        """Return cached payload if present and unexpired, else ``None``."""
        entry = self._entries.get(key)
        if entry is None:
            return None
        ts, payload = entry
        if (self._clock() - ts) > self.ttl_sec:
            self._entries.pop(key, None)
            return None
        return payload

    def set(self, key: tuple[Any, ...], payload: dict[str, Any]) -> None:
        """Store payload with current timestamp, evicting expired or oldest entries if full."""
        if self.max_entries <= 0:
            return
        now = self._clock()
        if key not in self._entries and len(self._entries) >= self.max_entries:
            expired = [k for k, (ts, _) in self._entries.items() if (now - ts) > self.ttl_sec]
            for k in expired:
                self._entries.pop(k, None)
            if len(self._entries) >= self.max_entries:
                oldest_key = min(self._entries.items(), key=lambda item: item[1][0])[0]
                self._entries.pop(oldest_key, None)
        self._entries[key] = (now, payload)

    def invalidate(self) -> None:
        """Remove all entries from the cache."""
        self._entries.clear()


geo_response_cache = GeoResponseCache()


def invalidate_geo_cache() -> None:
    """Clear all cached GeoJSON responses."""
    geo_response_cache.invalidate()


def bbox_cache_key(parsed_bbox: BBox | None) -> tuple[float, float, float, float] | None:
    """Quantize a parsed WGS84 BBox to 4 decimal places for stable cache keys."""
    if parsed_bbox is None:
        return None
    return (
        round(parsed_bbox[0], 4),
        round(parsed_bbox[1], 4),
        round(parsed_bbox[2], 4),
        round(parsed_bbox[3], 4),
    )


def enrich_district_metrics(
    raw_metrics: dict[str, Any] | None,
    population: int | None,
    is_pilot: bool,
) -> dict[str, Any]:
    """Return district metrics with population-derived fallbacks for missing core fields."""
    base = dict(raw_metrics or {})
    pop = int(population or 0)
    return {
        **base,
        "water_usage_m3": int(base.get("water_usage_m3") or round(pop * 0.195)),
        "energy_mw": round(
            float(
                base.get("energy_mw")
                or base.get("energy_load_mw")
                or (pop / 1000.0 * 0.42)
            ),
            1,
        ),
        "hospital_count": int(
            base.get("hospital_count")
            or max(1, round(pop / 52000) + (3 if is_pilot else 0))
        ),
        "school_count": int(base.get("school_count") or max(8, round(pop / 3800))),
    }

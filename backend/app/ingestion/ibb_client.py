"""Async İBB Open Data Portal (CKAN API v3) discovery client with Redis caching."""

from __future__ import annotations

import asyncio
import json
import logging
from datetime import datetime, timezone
from typing import Any

import httpx

from app.core.config import settings
from app.core.redis_ws import get_redis

logger = logging.getLogger(__name__)

IBB_CACHE_KEY = "istanbul:ibb:ckan:status"

DOMAIN_QUERIES: dict[str, str] = {
    "water": "iski",
    "traffic": "ulasim",
    "energy": "enerji",
    "health": "saglik",
    "education": "egitim",
}

FALLBACK_DATASETS: dict[str, list[dict[str, Any]]] = {
    "water": [
        {"title": "İSKİ Baraj Doluluk Oranları", "name": "iski-baraj-doluluk-oranlari", "resources": 2},
        {"title": "İstanbul Günlük Su Tüketimi", "name": "istanbul-gunluk-su-tuketimi", "resources": 1},
    ],
    "traffic": [
        {"title": "İBB Trafik Yoğunluk Verisi", "name": "trafik-yogunluk-verisi", "resources": 3},
        {"title": "İETT Hat ve Durak Verileri", "name": "iett-hat-durak", "resources": 2},
    ],
    "energy": [
        {"title": "İstanbul Enerji Tüketim Verileri", "name": "istanbul-enerji-tuketim", "resources": 2},
    ],
    "health": [
        {"title": "İstanbul Sağlık Kurumları Konumları", "name": "saglik-kurumlari", "resources": 2},
    ],
    "education": [
        {"title": "İstanbul Eğitim Kurumları ve Okullar", "name": "egitim-kurumlari", "resources": 2},
    ],
}


async def _query_ckan_domain(
    client: httpx.AsyncClient, domain: str, query: str
) -> tuple[str, dict[str, Any]]:
    url = f"{settings.ibb_ckan_base_url.rstrip('/')}/action/package_search"
    try:
        resp = await client.get(url, params={"q": query, "rows": 3})
        resp.raise_for_status()
        payload = resp.json()
        if payload.get("success") and isinstance(payload.get("result"), dict):
            result = payload["result"]
            datasets = [
                {
                    "title": pkg.get("title") or pkg.get("name"),
                    "name": pkg.get("name"),
                    "organization": (pkg.get("organization") or {}).get("title", "İBB"),
                    "resources": len(pkg.get("resources") or []),
                    "metadata_modified": pkg.get("metadata_modified"),
                }
                for pkg in (result.get("results") or [])[:3]
            ]
            return domain, {
                "source": "live",
                "query": query,
                "total_count": int(result.get("count", len(datasets))),
                "sample_datasets": datasets,
            }
    except Exception as exc:
        logger.debug("İBB CKAN query failed for domain '%s': %s", domain, exc)

    fallback = FALLBACK_DATASETS.get(domain, [])
    return domain, {
        "source": "fallback",
        "query": query,
        "total_count": len(fallback),
        "sample_datasets": fallback,
    }


async def fetch_ibb_ckan_status(force_refresh: bool = False) -> dict[str, Any]:
    """Fetch İBB CKAN dataset summary across all 5 domains with Redis caching."""
    redis_client = get_redis()

    if not force_refresh:
        try:
            cached = await redis_client.get(IBB_CACHE_KEY)
            if cached:
                parsed = json.loads(cached)
                parsed["cached"] = True
                return parsed
        except Exception as exc:
            logger.debug("Redis read failed for İBB cache: %s", exc)

    timeout = httpx.Timeout(connect=5.0, read=12.0, write=5.0, pool=5.0)
    headers = {"User-Agent": "IstanbulDigitalTwin/1.0 (+https://data.ibb.gov.tr)"}

    domains_data: dict[str, Any] = {}
    try:
        async with httpx.AsyncClient(timeout=timeout, headers=headers, follow_redirects=True) as client:
            tasks = [
                _query_ckan_domain(client, domain, query)
                for domain, query in DOMAIN_QUERIES.items()
            ]
            results = await asyncio.gather(*tasks, return_exceptions=False)
            for domain, info in results:
                domains_data[domain] = info
    except Exception as exc:
        logger.warning("İBB CKAN client encountered error: %s", exc)
        for domain, query in DOMAIN_QUERIES.items():
            fallback = FALLBACK_DATASETS.get(domain, [])
            domains_data[domain] = {
                "source": "fallback",
                "query": query,
                "total_count": len(fallback),
                "sample_datasets": fallback,
            }

    live_domains = sum(1 for d in domains_data.values() if d.get("source") == "live")
    total_datasets = sum(int(d.get("total_count", 0)) for d in domains_data.values())

    synced_at = datetime.now(timezone.utc).isoformat()
    summary: dict[str, Any] = {
        "portal": "İBB Açık Veri Portalı",
        "base_url": settings.ibb_ckan_base_url,
        "status": "online" if live_domains > 0 else "degraded_fallback",
        "connected": live_domains > 0,
        "live_domains": live_domains,
        "datasets_count": total_datasets,
        "total_matching_datasets": total_datasets,
        "last_sync": synced_at,
        "synced_at": synced_at,
        "cached": False,
        "domains": domains_data,
    }

    try:
        await redis_client.set(
            IBB_CACHE_KEY,
            json.dumps(summary, default=str),
            ex=settings.ibb_cache_ttl_seconds,
        )
    except Exception as exc:
        logger.debug("Redis write failed for İBB cache: %s", exc)

    return summary

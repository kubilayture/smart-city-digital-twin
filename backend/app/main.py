"""FastAPI application entrypoint for Smart City Digital Twin."""

from __future__ import annotations

import json
import logging
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.gzip import GZipMiddleware

from app.api.v1.router import api_v1_router
from app.cities.registry import city_registry
from app.core.config import settings
from app.core.database import AsyncSessionLocal, init_db
from app.core.redis_ws import close_redis, ws_manager
from app.modules.cascade.engine import cascade_engines
from app.modules.education.engine import education_engines
from app.modules.energy.engine import energy_engines
from app.modules.health.engine import health_engines
from app.modules.traffic.engine import traffic_engines
from app.modules.water.engine import water_engines

logging.basicConfig(
    level=getattr(logging, settings.log_level.upper(), logging.INFO),
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initialize DB, auto-discover & seed all CityPack plugins, and warm isolated city engines."""
    logger.info("Starting %s (%s)", settings.app_name, settings.app_env)
    await init_db()
    city_registry.discover()
    async with AsyncSessionLocal() as session:
        await city_registry.sync_and_seed_all(session)
        await water_engines.initialize_all(session)
        await traffic_engines.initialize_all(session)
        await energy_engines.initialize_all(session)
        await health_engines.initialize_all(session)
        await education_engines.initialize_all(session)
        await cascade_engines.initialize_all(session)
    await ws_manager.start_redis_listener()

    yield

    logger.info("Shutting down %s...", settings.app_name)
    await ws_manager.stop_redis_listener()
    await close_redis()


app = FastAPI(
    title=settings.app_name,
    version="1.2.0",
    lifespan=lifespan,
)

app.add_middleware(GZipMiddleware, minimum_size=500, compresslevel=5)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_v1_router, prefix="/api/v1")


@app.get("/")
async def root() -> dict[str, str]:
    return {
        "service": settings.app_name,
        "status": "running",
        "docs": "/docs",
        "api": "/api/v1/health",
    }


@app.websocket("/ws/live")
async def websocket_live(websocket: WebSocket) -> None:
    """Live telemetry & alert WebSocket endpoint backed by Redis Pub/Sub."""
    await ws_manager.connect(websocket)
    try:
        await ws_manager.send_personal(
            websocket,
            {
                "type": "connected",
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "message": "Connected to Smart City Digital Twin live stream",
            },
        )
        while True:
            raw = await websocket.receive_text()
            try:
                msg = json.loads(raw)
            except json.JSONDecodeError:
                msg = {"type": raw.strip().lower()}

            msg_type = str(msg.get("type", "")).lower()
            if msg_type == "ping":
                await ws_manager.send_personal(
                    websocket,
                    {
                        "type": "pong",
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                    },
                )
            elif msg_type == "subscribe":
                domains = msg.get("domains")
                if not isinstance(domains, list):
                    domains = [domains] if isinstance(domains, str) else ["all"]
                active = ws_manager.set_subscriptions(websocket, domains)
                await ws_manager.send_personal(
                    websocket,
                    {
                        "type": "subscribed",
                        "domains": active,
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                    },
                )
    except WebSocketDisconnect:
        ws_manager.disconnect(websocket)
    except Exception as exc:
        logger.debug("WebSocket error: %s", exc)
        ws_manager.disconnect(websocket)

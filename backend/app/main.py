"""FastAPI application entrypoint for Istanbul Digital Twin & Smart Municipality."""

from __future__ import annotations

import json
import logging
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.routes import router as v1_router
from app.cities.registry import city_registry
from app.core.config import settings
from app.core.database import AsyncSessionLocal, init_db
from app.core.redis_ws import close_redis, ws_manager
from app.modules.cascade.engine import cascade_engines
from app.modules.cascade.router import router as cascade_router
from app.modules.copilot.router import router as copilot_router
from app.modules.education.engine import education_engines
from app.modules.education.router import router as education_router
from app.modules.energy.engine import energy_engines
from app.modules.energy.router import router as energy_router
from app.modules.health.engine import health_engines
from app.modules.health.router import router as health_router
from app.modules.traffic.engine import traffic_engines
from app.modules.traffic.router import router as traffic_router
from app.modules.water.engine import water_engines
from app.modules.water.router import router as water_router

logging.basicConfig(
    level=getattr(logging, settings.log_level.upper(), logging.INFO),
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initialize DB, auto-discover & seed all CityPack plugins, and initialize isolated city engines."""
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
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(v1_router, prefix="/api/v1")
app.include_router(water_router, prefix="/api/v1/water")
app.include_router(traffic_router, prefix="/api/v1/traffic")
app.include_router(energy_router, prefix="/api/v1/energy")
app.include_router(health_router, prefix="/api/v1/health")
app.include_router(education_router, prefix="/api/v1/education")
app.include_router(cascade_router, prefix="/api/v1/cascade")
app.include_router(copilot_router, prefix="/api/v1/copilot")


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
                "message": "Connected to Istanbul Digital Twin live stream",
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

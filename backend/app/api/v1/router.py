"""API v1 root router aggregator.

Mounts all focused core routers and modular domain simulation routers under `/api/v1`.
"""

from __future__ import annotations

from fastapi import APIRouter

from app.api.v1.alerts import router as alerts_router
from app.api.v1.geo import router as geo_router
from app.api.v1.live_data import router as live_data_router
from app.api.v1.scenarios import router as scenarios_router
from app.api.v1.system import router as system_router
from app.api.v1.telemetry import router as telemetry_router
from app.modules.cascade.router import router as cascade_router
from app.modules.copilot.router import router as copilot_router
from app.modules.earthquake.router import router as earthquake_router
from app.modules.education.router import router as education_router
from app.modules.energy.router import router as energy_router
from app.modules.flood.router import router as flood_router
from app.modules.health.router import router as health_router
from app.modules.traffic.router import router as traffic_router
from app.modules.water.router import router as water_router

api_v1_router = APIRouter()

# Core platform routers
api_v1_router.include_router(system_router)
api_v1_router.include_router(geo_router)
api_v1_router.include_router(telemetry_router)
api_v1_router.include_router(alerts_router)
api_v1_router.include_router(scenarios_router)
api_v1_router.include_router(live_data_router)

# Domain simulation & command modules
api_v1_router.include_router(water_router, prefix="/water")
api_v1_router.include_router(traffic_router, prefix="/traffic")
api_v1_router.include_router(energy_router, prefix="/energy")
api_v1_router.include_router(health_router, prefix="/health")
api_v1_router.include_router(education_router, prefix="/education")
api_v1_router.include_router(cascade_router, prefix="/cascade")
api_v1_router.include_router(earthquake_router, prefix="/earthquake")
api_v1_router.include_router(flood_router, prefix="/flood")
api_v1_router.include_router(copilot_router, prefix="/copilot")

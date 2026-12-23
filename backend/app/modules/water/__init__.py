"""İSKİ Water Digital Twin & Hydraulic Simulation Module."""

from app.modules.water.engine import water_engine
from app.modules.water.router import router as water_router
from app.modules.water.seed import seed_water_network

__all__ = ["water_engine", "water_router", "seed_water_network"]

"""Istanbul Education Digital Twin, Facility Placement & School Rush-Hour Simulation Module."""

from app.modules.education.engine import education_engine
from app.modules.education.router import router as education_router
from app.modules.education.seed import seed_education_network

__all__ = ["education_engine", "education_router", "seed_education_network"]

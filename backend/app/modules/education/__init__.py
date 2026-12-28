"""Education & campus capacity simulation module (city-agnostic)."""

from app.modules.education.engine import (
    EducationSimulationEngine,
    education_engine,
    education_engines,
)
from app.modules.education.router import router

__all__ = ["EducationSimulationEngine", "education_engine", "education_engines", "router"]

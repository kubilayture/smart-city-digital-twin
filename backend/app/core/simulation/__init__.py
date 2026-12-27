"""Simulation protocols, ports, and versioned caching primitives."""

from app.core.simulation.cache import StateCacheMixin, VersionedDistrictCache
from app.core.simulation.protocols import (
    DomainSimulator,
    EducationRushPort,
    EntityQueryPort,
    EntityRef,
    ResetResult,
    TrafficSpeedContext,
    TrafficSpeedPort,
)

__all__ = [
    "DomainSimulator",
    "EducationRushPort",
    "EntityQueryPort",
    "EntityRef",
    "ResetResult",
    "StateCacheMixin",
    "TrafficSpeedContext",
    "TrafficSpeedPort",
    "VersionedDistrictCache",
]

"""Simulation protocols, ports, versioned caching, and per-city runtime registry."""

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
from app.core.simulation.runtime import (
    CityRuntime,
    SimulationRegistry,
    normalize_district_filter,
    resolve_district_label,
    sim_registry,
)

__all__ = [
    "CityRuntime",
    "DomainSimulator",
    "EducationRushPort",
    "EntityQueryPort",
    "EntityRef",
    "ResetResult",
    "SimulationRegistry",
    "StateCacheMixin",
    "TrafficSpeedContext",
    "TrafficSpeedPort",
    "VersionedDistrictCache",
    "normalize_district_filter",
    "resolve_district_label",
    "sim_registry",
]

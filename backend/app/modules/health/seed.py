"""Backward-compatible re-export shim for Istanbul health facility seeder & catalog."""

from app.cities.istanbul.data.health_catalog import ISTANBUL_HEALTH_FACILITIES
from app.cities.istanbul.seeders.facilities_seeder import (
    seed_istanbul_facilities as seed_health_network,
)

__all__ = ["ISTANBUL_HEALTH_FACILITIES", "seed_health_network"]

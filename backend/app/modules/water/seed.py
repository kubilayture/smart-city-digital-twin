"""Backward-compatible re-export shim for Istanbul water seeder & dams (moved to cities/istanbul/)."""

from app.cities.istanbul.data.water_pilots import (
    ISTANBUL_DAMS,
    PILOT_FACILITY_LINKS,
    PILOT_WATER_NETWORKS,
)
from app.cities.istanbul.seeders.water_seeder import (
    seed_water_pilot_network as seed_water_network,
)

__all__ = [
    "ISTANBUL_DAMS",
    "PILOT_WATER_NETWORKS",
    "PILOT_FACILITY_LINKS",
    "seed_water_network",
]

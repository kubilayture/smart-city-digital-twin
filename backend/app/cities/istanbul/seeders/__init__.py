"""Unified idempotent Istanbul (34) seeder orchestration."""

from __future__ import annotations

import logging
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.cities.istanbul.seeders.base_seeder import seed_istanbul_base
from app.cities.istanbul.seeders.energy_seeder import (
    seed_energy_pilot_network,
    seed_istanbul_energy,
)
from app.cities.istanbul.seeders.facilities_seeder import seed_istanbul_facilities
from app.cities.istanbul.seeders.neighborhoods_seeder import seed_istanbul_neighborhoods
from app.cities.istanbul.seeders.traffic_seeder import (
    seed_istanbul_traffic,
    seed_traffic_pilot_network,
)
from app.cities.istanbul.seeders.water_seeder import (
    seed_istanbul_water,
    seed_water_pilot_network,
)

logger = logging.getLogger(__name__)


async def seed_istanbul_all(session: AsyncSession) -> dict[str, Any]:
    """Run all Istanbul seeders in clean dependency order with a single facility-linking pass."""
    results: dict[str, Any] = {
        "base": await seed_istanbul_base(session),
        "neighborhoods": await seed_istanbul_neighborhoods(session),
        "water": await seed_istanbul_water(session),
        "traffic": await seed_istanbul_traffic(session),
        "energy": await seed_istanbul_energy(session),
        "facilities": await seed_istanbul_facilities(session),
    }
    logger.info("Istanbul (34) City Pack seeding finished: %s", results)
    return results


__all__ = [
    "seed_istanbul_all",
    "seed_istanbul_base",
    "seed_istanbul_neighborhoods",
    "seed_istanbul_water",
    "seed_istanbul_traffic",
    "seed_istanbul_energy",
    "seed_istanbul_facilities",
    "seed_water_pilot_network",
    "seed_traffic_pilot_network",
    "seed_energy_pilot_network",
]

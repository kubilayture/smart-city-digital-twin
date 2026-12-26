"""Full 39-district Istanbul digital twin coverage orchestration package."""

from __future__ import annotations

import logging
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.cities.istanbul.coverage.energy_generator import (
    link_unlinked_energy_facilities,
    seed_istanbul_energy_full,
)
from app.cities.istanbul.coverage.neighborhoods import seed_istanbul_neighborhoods
from app.cities.istanbul.coverage.water_generator import (
    link_unlinked_water_facilities,
    seed_istanbul_water_full,
)

logger = logging.getLogger(__name__)


async def seed_istanbul_full_coverage(session: AsyncSession) -> dict[str, Any]:
    """Idempotently expand Istanbul coverage across all 39 districts for every domain.

    Execution order:
    1. Real ADM2-clipped neighborhoods (3-5 per uncovered district, 3-tier LODs)
    2. İSKİ regional hubs + 39-district water hydraulic DAGs
    3. TEİAŞ/BEDAŞ/AYEDAŞ 154 kV substations, 34.5 kV transformers, HV backbone & backup ties
    4. Optional traffic road-mesh expansion (`.traffic_generator`)
    5. Optional health/education facilities expansion (`.facilities_catalog`) + infra node linking
    """
    results: dict[str, Any] = {}

    results["neighborhoods"] = await seed_istanbul_neighborhoods(session)
    results["water"] = await seed_istanbul_water_full(session)
    results["energy"] = await seed_istanbul_energy_full(session)

    # Optional Agent 2B module: Traffic full-coverage generator
    seed_traffic_fn = None
    try:
        from app.cities.istanbul.coverage import traffic_generator as _tg

        seed_traffic_fn = getattr(
            _tg, "seed_istanbul_traffic_full", None
        ) or getattr(_tg, "seed_istanbul_traffic_coverage", None)
    except ImportError:
        logger.debug("Optional traffic_generator module not yet present; skipping.")

    if seed_traffic_fn is not None:
        results["traffic"] = await seed_traffic_fn(session)

    # Optional Agent 2B module: Health & Education 39-district facilities catalog
    seed_facilities_fn = None
    try:
        from app.cities.istanbul.coverage import facilities_catalog as _fc

        seed_facilities_fn = getattr(
            _fc, "seed_istanbul_facilities_full", None
        ) or getattr(_fc, "seed_istanbul_facilities_coverage", None)
    except ImportError:
        logger.debug("Optional facilities_catalog module not yet present; skipping.")

    if seed_facilities_fn is not None:
        results["facilities"] = await seed_facilities_fn(session)
        # Ensure any newly seeded facilities are linked to water junctions & energy transformers
        w_linked = await link_unlinked_water_facilities(session)
        e_linked = await link_unlinked_energy_facilities(session)
        if w_linked > 0 or e_linked > 0:
            await session.commit()
            results["facilities_linked"] = {"water": w_linked, "energy": e_linked}

    logger.info("Istanbul 39-district full-coverage seeding finished: %s", results)
    return results


__all__ = [
    "seed_istanbul_full_coverage",
    "seed_istanbul_neighborhoods",
    "seed_istanbul_water_full",
    "seed_istanbul_energy_full",
]

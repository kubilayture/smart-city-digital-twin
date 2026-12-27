"""REST API router for Education Digital Twin, Facility Placement & Rush-Hour Engine (/api/v1/education)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import (
    ResetSimulationRequest,
    get_city_runtime,
    get_sim_registry,
    resolve_city_runtime,
)
from app.core.simulation import CityRuntime, SimulationRegistry
from app.modules.education import service as education_service
from app.modules.education.schemas import PlaceFacilityRequest, RushHourRequest

router = APIRouter(tags=["education"])


@router.get("/network")
async def get_education_network(
    district: str = Query(default="all"),
    lod: int = Query(default=2, ge=0, le=2),
    bbox: str | None = Query(default=None),
    runtime: CityRuntime = Depends(get_city_runtime),
) -> dict[str, Any]:
    """Return real-time education facilities, placed schools/libraries, relief arcs, and rush-hour zones."""
    return education_service.get_network(runtime, district=district, lod=lod, bbox=bbox)


@router.post("/simulate/place")
async def simulate_place_facility(
    payload: PlaceFacilityRequest,
    city: str | None = Query(default=None),
    registry: SimulationRegistry = Depends(get_sim_registry),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Place a new virtual school or library, relieve nearby crowding, alert, sync Redis, and broadcast."""
    runtime = await resolve_city_runtime(registry, db, city, payload.city)
    return await education_service.place_facility(runtime, db, payload)


@router.post("/simulate/rush-hour")
async def simulate_school_rush_hour(
    payload: RushHourRequest,
    city: str | None = Query(default=None),
    registry: SimulationRegistry = Depends(get_sim_registry),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Activate/deactivate school shuttle rush-hour mode, alert, sync Redis, and broadcast."""
    runtime = await resolve_city_runtime(registry, db, city, payload.city)
    return await education_service.simulate_rush_hour(runtime, db, payload)


@router.post("/simulate/reset")
async def reset_education_simulation(
    payload: ResetSimulationRequest | None = Body(default=None),
    city: str | None = Query(default=None),
    registry: SimulationRegistry = Depends(get_sim_registry),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Clear placed virtual facilities and reset school rush-hour mode to normal."""
    runtime = await resolve_city_runtime(registry, db, city, payload.city if payload else None)
    return await education_service.reset_education(runtime, district=payload.district if payload else None)

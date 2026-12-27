"""REST API router for Water Digital Twin & Hydraulic Simulation (/api/v1/water)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import (
    ResetSimulationRequest,
    get_city_runtime,
    get_city_slug,
    get_sim_registry,
    resolve_city_runtime,
)
from app.core.simulation import CityRuntime, SimulationRegistry
from app.modules.water import service as water_service
from app.modules.water.schemas import PipeBurstRequest, ValveSimulateRequest

router = APIRouter(tags=["water"])


@router.get("/dams")
async def get_city_dams(
    city_slug: str = Depends(get_city_slug),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Return major water dams for the requested city with weighted fill %, volumes, and supply."""
    return await water_service.get_dams(city_slug, db)


@router.get("/network")
async def get_water_network(
    district: str = Query(default="all"),
    lod: int = Query(default=2, ge=0, le=2),
    bbox: str | None = Query(default=None),
    runtime: CityRuntime = Depends(get_city_runtime),
) -> dict[str, Any]:
    """Return real-time hydraulic state of city water networks with LOD & BBox culling."""
    return water_service.get_network(runtime, district=district, lod=lod, bbox=bbox)


@router.post("/simulate/valve")
async def simulate_valve_operation(
    payload: ValveSimulateRequest,
    city: str | None = Query(default=None),
    registry: SimulationRegistry = Depends(get_sim_registry),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Set a valve's open_ratio (0.0..1.0), recompute hydraulics, persist, alert, and broadcast."""
    runtime = await resolve_city_runtime(registry, db, city, payload.city)
    return await water_service.simulate_valve(runtime, db, payload)


@router.post("/simulate/burst")
async def simulate_pipe_burst(
    payload: PipeBurstRequest,
    city: str | None = Query(default=None),
    registry: SimulationRegistry = Depends(get_sim_registry),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Toggle a simulated pipe burst on a water edge, persist, alert, and broadcast."""
    runtime = await resolve_city_runtime(registry, db, city, payload.city)
    return await water_service.simulate_burst(runtime, db, payload)


@router.post("/simulate/reset")
async def reset_water_simulation(
    payload: ResetSimulationRequest | None = Body(default=None),
    city: str | None = Query(default=None),
    registry: SimulationRegistry = Depends(get_sim_registry),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Reset valves to 100% open and clear simulated pipe bursts (all or single district)."""
    runtime = await resolve_city_runtime(registry, db, city, payload.city if payload else None)
    return await water_service.reset_water(runtime, db, district=payload.district if payload else None)

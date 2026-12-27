"""REST API router for Health Digital Twin, Ambulance Isochrone & ER Surge Diversion (/api/v1/health)."""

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
from app.modules.health import service as health_service
from app.modules.health.schemas import IsochroneSimulateRequest, SurgeSimulateRequest

router = APIRouter(tags=["health"])


@router.get("/network")
async def get_health_network(
    district: str = Query(default="all"),
    lod: int = Query(default=2, ge=0, le=2),
    bbox: str | None = Query(default=None),
    runtime: CityRuntime = Depends(get_city_runtime),
) -> dict[str, Any]:
    """Return real-time hospital ER/ICU state, diversion arcs, active 112 isochrone, and KPIs."""
    return health_service.get_network(runtime, district=district, lod=lod, bbox=bbox)


@router.post("/simulate/isochrone")
async def simulate_ambulance_isochrone(
    payload: IsochroneSimulateRequest,
    city: str | None = Query(default=None),
    registry: SimulationRegistry = Depends(get_sim_registry),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Set active 112 ambulance isochrone origin, sync Redis, broadcast `sim.state`, and return network."""
    runtime = await resolve_city_runtime(registry, db, city, payload.city)
    return await health_service.simulate_isochrone(runtime, payload)


@router.post("/simulate/surge")
async def simulate_er_surge(
    payload: SurgeSimulateRequest,
    city: str | None = Query(default=None),
    registry: SimulationRegistry = Depends(get_sim_registry),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Simulate an ER patient surge at a hospital, compute diversions, alert, sync Redis, and broadcast."""
    runtime = await resolve_city_runtime(registry, db, city, payload.city)
    return await health_service.simulate_surge(runtime, db, payload)


@router.post("/simulate/reset")
async def reset_health_simulation(
    payload: ResetSimulationRequest | None = Body(default=None),
    city: str | None = Query(default=None),
    registry: SimulationRegistry = Depends(get_sim_registry),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Clear simulated ER surges and active ambulance isochrone, sync Redis, and broadcast."""
    runtime = await resolve_city_runtime(registry, db, city, payload.city if payload else None)
    return await health_service.reset_health(runtime, district=payload.district if payload else None)

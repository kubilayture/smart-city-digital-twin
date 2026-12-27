"""REST API router for Mobility Traffic & Roadwork Diversion Simulation (/api/v1/traffic)."""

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
from app.modules.traffic import service as traffic_service
from app.modules.traffic.schemas import DemandSimulateRequest, IncidentSimulateRequest

router = APIRouter(tags=["traffic"])


@router.get("/network")
async def get_traffic_network(
    district: str = Query(default="all"),
    lod: int = Query(default=2, ge=0, le=2),
    bbox: str | None = Query(default=None),
    runtime: CityRuntime = Depends(get_city_runtime),
) -> dict[str, Any]:
    """Return real-time BPR traffic flow, diversions, gridlocked streets, and transit corridors."""
    return traffic_service.get_network(runtime, district=district, lod=lod, bbox=bbox)


@router.post("/simulate/incident")
async def simulate_road_incident(
    payload: IncidentSimulateRequest,
    city: str | None = Query(default=None),
    registry: SimulationRegistry = Depends(get_sim_registry),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Apply or clear a road closure/roadwork/accident, recompute diversions, persist, alert, and broadcast."""
    runtime = await resolve_city_runtime(registry, db, city, payload.city)
    return await traffic_service.simulate_incident(runtime, db, payload)


@router.post("/simulate/demand")
async def simulate_traffic_demand(
    payload: DemandSimulateRequest,
    city: str | None = Query(default=None),
    registry: SimulationRegistry = Depends(get_sim_registry),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Adjust traffic demand multiplier (0.7..1.6), recompute BPR speeds, sync Redis, and broadcast."""
    runtime = await resolve_city_runtime(registry, db, city, payload.city)
    return await traffic_service.simulate_demand(runtime, payload)


@router.post("/simulate/reset")
async def reset_traffic_simulation(
    payload: ResetSimulationRequest | None = Body(default=None),
    city: str | None = Query(default=None),
    registry: SimulationRegistry = Depends(get_sim_registry),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Clear simulated traffic incidents and reset demand multiplier to 1.0."""
    runtime = await resolve_city_runtime(registry, db, city, payload.city if payload else None)
    return await traffic_service.reset_traffic(runtime, db, district=payload.district if payload else None)

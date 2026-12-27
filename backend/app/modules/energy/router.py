"""REST API router for Power Grid, Substation Outage & Load-Transfer Simulation (/api/v1/energy)."""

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
from app.modules.energy import service as energy_service
from app.modules.energy.schemas import PeakLoadRequest, SubstationFaultRequest

router = APIRouter(tags=["energy"])


@router.get("/network")
async def get_energy_network(
    district: str = Query(default="all"),
    lod: int = Query(default=2, ge=0, le=2),
    bbox: str | None = Query(default=None),
    runtime: CityRuntime = Depends(get_city_runtime),
) -> dict[str, Any]:
    """Return real-time power grid state, load transfers, generation mix, and outage impacts."""
    return energy_service.get_network(runtime, district=district, lod=lod, bbox=bbox)


@router.post("/simulate/fault")
async def simulate_node_fault(
    payload: SubstationFaultRequest,
    city: str | None = Query(default=None),
    registry: SimulationRegistry = Depends(get_sim_registry),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Trip or restore a 154kV substation or 34.5kV transformer, persist, alert, and broadcast."""
    runtime = await resolve_city_runtime(registry, db, city, payload.city)
    return await energy_service.simulate_fault(runtime, db, payload)


@router.post("/simulate/peak-load")
async def simulate_peak_load(
    payload: PeakLoadRequest,
    city: str | None = Query(default=None),
    registry: SimulationRegistry = Depends(get_sim_registry),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Adjust peak load multiplier (0.7..1.6) and/or auto load transfer toggle, alert if stressed, broadcast."""
    runtime = await resolve_city_runtime(registry, db, city, payload.city)
    return await energy_service.simulate_peak_load(runtime, db, payload)


@router.post("/simulate/reset")
async def reset_energy_simulation(
    payload: ResetSimulationRequest | None = Body(default=None),
    city: str | None = Query(default=None),
    registry: SimulationRegistry = Depends(get_sim_registry),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Clear simulated faults, restore load_multiplier=1.0 and auto_load_transfer=True."""
    runtime = await resolve_city_runtime(registry, db, city, payload.city if payload else None)
    return await energy_service.reset_energy(runtime, db, district=payload.district if payload else None)

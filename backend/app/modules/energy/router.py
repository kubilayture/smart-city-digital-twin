"""REST API router for Power Grid, Substation Outage & Climate UHI/Solar Simulation (/api/v1/energy)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, Depends, Query
from pydantic import BaseModel, Field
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
from app.modules.energy.climate_uhi import (
    apply_climate_intervention,
    climate_uhi_engines,
    get_climate_status_for_runtime,
    reset_climate_for_runtime,
)
from app.modules.energy.schemas import PeakLoadRequest, SubstationFaultRequest

router = APIRouter(tags=["energy"])


class ClimateInterveneRequest(BaseModel):
    lng: float
    lat: float
    intervention_type: str = Field(default="solar_pv")
    name: str | None = Field(default=None)
    city: str | None = Field(default=None)


@router.get("/network")
async def get_energy_network(
    district: str = Query(default="all"),
    lod: int = Query(default=2, ge=0, le=2),
    bbox: str | None = Query(default=None),
    runtime: CityRuntime = Depends(get_city_runtime),
) -> dict[str, Any]:
    return energy_service.get_network(runtime, district=district, lod=lod, bbox=bbox)


@router.post("/simulate/fault")
async def simulate_node_fault(
    payload: SubstationFaultRequest,
    city: str | None = Query(default=None),
    registry: SimulationRegistry = Depends(get_sim_registry),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    runtime = await resolve_city_runtime(registry, db, city, payload.city)
    return await energy_service.simulate_fault(runtime, db, payload)


@router.post("/simulate/peak-load")
async def simulate_peak_load(
    payload: PeakLoadRequest,
    city: str | None = Query(default=None),
    registry: SimulationRegistry = Depends(get_sim_registry),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    runtime = await resolve_city_runtime(registry, db, city, payload.city)
    return await energy_service.simulate_peak_load(runtime, db, payload)


@router.post("/simulate/reset")
async def reset_energy_simulation(
    payload: ResetSimulationRequest | None = Body(default=None),
    city: str | None = Query(default=None),
    registry: SimulationRegistry = Depends(get_sim_registry),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    runtime = await resolve_city_runtime(registry, db, city, payload.city if payload else None)
    climate_uhi_engines.get(runtime.city_slug).reset()
    return await energy_service.reset_energy(runtime, db, district=payload.district if payload else None)


@router.get("/climate/status")
async def get_climate_uhi_status(
    runtime: CityRuntime = Depends(get_city_runtime),
) -> dict[str, Any]:
    return await get_climate_status_for_runtime(runtime)


@router.post("/climate/intervene")
async def place_climate_intervention(
    payload: ClimateInterveneRequest,
    city: str | None = Query(default=None),
    registry: SimulationRegistry = Depends(get_sim_registry),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    runtime = await resolve_city_runtime(registry, db, city, payload.city)
    return await apply_climate_intervention(
        runtime, lng=payload.lng, lat=payload.lat, intervention_type=payload.intervention_type, name=payload.name
    )


@router.post("/climate/reset")
async def reset_climate_interventions(
    payload: ResetSimulationRequest | None = Body(default=None),
    city: str | None = Query(default=None),
    registry: SimulationRegistry = Depends(get_sim_registry),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    runtime = await resolve_city_runtime(registry, db, city, payload.city if payload else None)
    return await reset_climate_for_runtime(runtime)

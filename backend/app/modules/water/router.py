"""REST API router for Water Digital Twin & Hydraulic Simulation (/api/v1/water)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.cities.registry import city_registry
from app.core.database import get_db
from app.core.dependencies import (
    ResetSimulationRequest,
    get_city_runtime,
    get_city_slug,
    get_sim_registry,
    resolve_city_runtime,
)
from app.core.simulation import CityRuntime, SimulationRegistry
from app.ingestion.hydrology_feed import fetch_city_hydrology
from app.modules.water import service as water_service
from app.modules.water.drought import project_drought_scenario
from app.modules.water.schemas import PipeBurstRequest, ValveSimulateRequest

router = APIRouter(tags=["water"])


class DroughtProjectRequest(BaseModel):
    horizon_days: int = Field(default=180, ge=30, le=365)
    rainfall_anomaly_pct: float = Field(default=-30.0, ge=-70.0, le=50.0)
    temp_anomaly_c: float = Field(default=1.5, ge=-2.0, le=5.0)
    leak_reduction_enabled: bool = Field(default=False)
    night_prv_enabled: bool = Field(default=False)
    irrigation_ban_enabled: bool = Field(default=False)
    tiered_tariff_enabled: bool = Field(default=False)
    city: str | None = Field(default=None)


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


@router.post("/simulate/drought")
async def simulate_drought_projection(
    payload: DroughtProjectRequest,
    city: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Project 30-365 day reservoir levels & Day-Zero date using live hydrology + policies."""
    eff_city = city_registry.normalize_slug(payload.city or city)
    pack = city_registry.get(eff_city)
    dams_resp = await water_service.get_dams(eff_city, db)
    hydro = await fetch_city_hydrology(eff_city, force_refresh=False)
    return project_drought_scenario(
        city_slug=eff_city,
        city_name=pack.name,
        dams=list(dams_resp.get("dams") or []),
        hydrology=hydro,
        horizon_days=payload.horizon_days,
        rainfall_anomaly_pct=payload.rainfall_anomaly_pct,
        temp_anomaly_c=payload.temp_anomaly_c,
        leak_reduction_enabled=payload.leak_reduction_enabled,
        night_prv_enabled=payload.night_prv_enabled,
        irrigation_ban_enabled=payload.irrigation_ban_enabled,
        tiered_tariff_enabled=payload.tiered_tariff_enabled,
    )

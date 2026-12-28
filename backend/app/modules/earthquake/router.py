"""Thin FastAPI router for Earthquake GMPE, Debris & AFAD Assembly Area simulation."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import (
    get_city_runtime,
    get_sim_registry,
    resolve_city_runtime,
)
from app.core.simulation.runtime import CityRuntime, SimulationRegistry
from app.modules.earthquake import service as eq_service

router = APIRouter(tags=["earthquake"])


class EarthquakeSimulateRequest(BaseModel):
    scenario_id: str | None = Field(default=None)
    magnitude: float | None = Field(default=None, ge=4.8, le=8.0)
    depth_km: float | None = Field(default=None, ge=4.0, le=40.0)
    lng: float | None = Field(default=None)
    lat: float | None = Field(default=None)
    couple_infrastructure: bool = Field(default=True)
    city: str | None = Field(default=None)


class EarthquakeResetRequest(BaseModel):
    reset_coupled: bool = Field(default=True)
    city: str | None = Field(default=None)


@router.get("/status")
async def get_status(
    runtime: CityRuntime = Depends(get_city_runtime),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    return await eq_service.get_earthquake_status(runtime, db)


@router.post("/simulate")
async def run_simulation(
    payload: EarthquakeSimulateRequest,
    city: str | None = Query(default=None),
    registry: SimulationRegistry = Depends(get_sim_registry),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    runtime = await resolve_city_runtime(registry, db, query_city=city, body_city=payload.city)
    return await eq_service.simulate_earthquake(
        runtime,
        db,
        scenario_id=payload.scenario_id,
        magnitude=payload.magnitude,
        depth_km=payload.depth_km,
        lng=payload.lng,
        lat=payload.lat,
        couple_infrastructure=payload.couple_infrastructure,
    )


@router.post("/reset")
async def reset_simulation(
    payload: EarthquakeResetRequest | None = None,
    city: str | None = Query(default=None),
    registry: SimulationRegistry = Depends(get_sim_registry),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    body_city = payload.city if payload else None
    reset_coupled = payload.reset_coupled if payload else True
    runtime = await resolve_city_runtime(registry, db, query_city=city, body_city=body_city)
    return await eq_service.reset_earthquake(runtime, db, reset_coupled=reset_coupled)

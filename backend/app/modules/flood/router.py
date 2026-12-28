"""Thin FastAPI router for SCS-CN Urban Flash Flood & Underpass Inundation simulation."""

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
from app.modules.flood import service as flood_service

router = APIRouter(tags=["flood"])


class FloodSimulateRequest(BaseModel):
    rain_mm_per_hour: float | None = Field(default=48.0, ge=5.0, le=140.0)
    duration_hours: float = Field(default=2.0, ge=0.5, le=12.0)
    use_live_rain: bool = Field(default=False)
    couple_infrastructure: bool = Field(default=True)
    city: str | None = Field(default=None)


class FloodResetRequest(BaseModel):
    reset_coupled: bool = Field(default=True)
    city: str | None = Field(default=None)


@router.get("/status")
async def get_status(
    runtime: CityRuntime = Depends(get_city_runtime),
) -> dict[str, Any]:
    return await flood_service.get_flood_status(runtime)


@router.post("/simulate")
async def run_simulation(
    payload: FloodSimulateRequest,
    city: str | None = Query(default=None),
    registry: SimulationRegistry = Depends(get_sim_registry),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    runtime = await resolve_city_runtime(registry, db, query_city=city, body_city=payload.city)
    return await flood_service.simulate_flood(
        runtime,
        db,
        rain_mm_per_hour=payload.rain_mm_per_hour,
        duration_hours=payload.duration_hours,
        use_live_rain=payload.use_live_rain,
        couple_infrastructure=payload.couple_infrastructure,
    )


@router.post("/reset")
async def reset_simulation(
    payload: FloodResetRequest | None = None,
    city: str | None = Query(default=None),
    registry: SimulationRegistry = Depends(get_sim_registry),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    body_city = payload.city if payload else None
    reset_coupled = payload.reset_coupled if payload else True
    runtime = await resolve_city_runtime(registry, db, query_city=city, body_city=body_city)
    return await flood_service.reset_flood(runtime, reset_coupled=reset_coupled)

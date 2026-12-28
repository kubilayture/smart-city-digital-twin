"""REST API router for Mobility Traffic & Roadwork Diversion Simulation (/api/v1/traffic)."""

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
from app.modules.traffic import service as traffic_service
from app.modules.traffic.schemas import DemandSimulateRequest, IncidentSimulateRequest
from app.modules.traffic.transit_disruption import (
    find_parallel_surface_roads,
    transit_disruption_engines,
)

router = APIRouter(tags=["traffic"])


class TransitDisruptionRequest(BaseModel):
    line_id: str = Field(..., min_length=1)
    duration_minutes: int = Field(default=60, ge=15, le=240)
    mode_shift_auto_pct: float = Field(default=42.0, ge=15.0, le=75.0)
    couple_traffic: bool = Field(default=True)
    city: str | None = Field(default=None)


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
    transit_disruption_engines.get(runtime.city_slug).reset()
    return await traffic_service.reset_traffic(runtime, db, district=payload.district if payload else None)


@router.get("/transit-disruption/status")
async def get_transit_disruption_status(
    runtime: CityRuntime = Depends(get_city_runtime),
) -> dict[str, Any]:
    return transit_disruption_engines.get(runtime.city_slug).get_status()


@router.post("/simulate/transit-disruption")
async def simulate_transit_disruption(
    payload: TransitDisruptionRequest,
    city: str | None = Query(default=None),
    registry: SimulationRegistry = Depends(get_sim_registry),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    runtime = await resolve_city_runtime(registry, db, city, payload.city)
    async with runtime.lock:
        eng = transit_disruption_engines.get(runtime.city_slug)
        line = next((ln for ln in eng.list_lines() if ln["id"] == payload.line_id), None)
        roads = find_parallel_surface_roads(runtime.traffic, line["coordinates"] if line else [])
        coupled: list[str] = []
        if payload.couple_traffic and runtime.traffic.is_initialized:
            runtime.traffic.set_demand_multiplier(min(1.5, 1.18 + payload.mode_shift_auto_pct / 220.0))
            for r in roads[:2]:
                runtime.traffic.set_incident(r["id"], "roadwork", 0.35)
                coupled.append(f"Modal taşma yoğunluğu: {r['name']}")
            await runtime.traffic.sync_state_to_redis()
        return eng.simulate(
            line_id=payload.line_id,
            duration_minutes=payload.duration_minutes,
            mode_shift_auto_pct=payload.mode_shift_auto_pct,
            parallel_roads=roads,
            coupled_actions=coupled,
        )

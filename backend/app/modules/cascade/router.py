"""Thin FastAPI router for Cross-Module Cascade & Scenario Comparison (/api/v1/cascade)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.cities.registry import DEFAULT_CITY_SLUG
from app.core.database import get_db
from app.core.dependencies import get_city_runtime, get_sim_registry, resolve_city_runtime
from app.core.simulation.runtime import CityRuntime, SimulationRegistry
from app.modules.cascade.optimizer import optimize_municipal_budget
from app.modules.cascade.schemas import CascadeResetRequest, CascadeRunRequest
from app.modules.cascade.service import cascade_service

router = APIRouter(tags=["cascade"])


class OptimizeBudgetRequest(BaseModel):
    budget_m_tl: float = Field(default=150.0, ge=30.0, le=600.0)
    focus: str = Field(default="balanced")
    city: str | None = Field(default=None)


@router.get("/presets")
async def list_cascade_presets(
    city: str = Query(default=DEFAULT_CITY_SLUG),
) -> dict[str, Any]:
    """Return pre-built multi-domain crisis cascade presets for the selected city."""
    return cascade_service.get_presets(city)


@router.get("/status")
async def get_cascade_status(
    runtime: CityRuntime = Depends(get_city_runtime),
) -> dict[str, Any]:
    """Return live aggregated 5-domain risk scores, 3D cascade links, timeline, hotspots & totals."""
    return cascade_service.get_status(runtime)


@router.post("/run")
async def run_cascade_preset(
    payload: CascadeRunRequest,
    city: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
    registry: SimulationRegistry = Depends(get_sim_registry),
) -> dict[str, Any]:
    """Reset all 5 engines for the city, execute a pre-built crisis preset, alert, and broadcast."""
    runtime = await resolve_city_runtime(registry, db, query_city=city, body_city=payload.city)
    return await cascade_service.run_preset(runtime, db, payload.preset_id)


@router.post("/reset")
async def reset_cascade_simulation(
    payload: CascadeResetRequest | None = None,
    city: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
    registry: SimulationRegistry = Depends(get_sim_registry),
) -> dict[str, Any]:
    """Reset ALL 5 domain simulation engines for the city cleanly and clear active crisis preset."""
    body_city = payload.city if payload else None
    runtime = await resolve_city_runtime(registry, db, query_city=city, body_city=body_city)
    return await cascade_service.reset_all(runtime, db)


@router.get("/compare")
async def compare_scenarios(
    scenario_a_id: str = Query(..., min_length=1, description="Saved Scenario UUID (or 'live')"),
    scenario_b_id: str = Query(..., min_length=1, description="Saved Scenario UUID or 'live'"),
    runtime: CityRuntime = Depends(get_city_runtime),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Compare two saved scenarios side-by-side, or compare a saved scenario against 'live' state."""
    return await cascade_service.compare_scenarios(runtime, db, scenario_a_id, scenario_b_id)


@router.post("/optimize-budget")
async def optimize_budget(
    payload: OptimizeBudgetRequest,
    city: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
    registry: SimulationRegistry = Depends(get_sim_registry),
) -> dict[str, Any]:
    """Inverse simulation returning highest-ROI capital projects within a municipal budget cap."""
    runtime = await resolve_city_runtime(registry, db, query_city=city, body_city=payload.city)
    status = cascade_service.get_status(runtime)
    domain_scores = {
        k: float(v.get("risk_score") or 0.0)
        for k, v in (status.get("domain_impacts") or {}).items()
    }
    return optimize_municipal_budget(
        runtime,
        budget_m_tl=payload.budget_m_tl,
        focus=payload.focus,
        baseline_domain_scores=domain_scores,
    )

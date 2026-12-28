"""Thin HTTP controller for the AI Command Copilot module."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.cities.registry import DEFAULT_CITY_SLUG, city_registry
from app.core.database import get_db
from app.core.dependencies import get_sim_registry, resolve_city_runtime
from app.core.simulation.runtime import SimulationRegistry
from app.modules.copilot.schemas import CopilotCommandRequest
from app.modules.copilot.service import copilot_service

router = APIRouter(tags=["copilot"])


@router.get("/suggestions")
async def get_copilot_suggestions(
    city: str = Query(default=DEFAULT_CITY_SLUG),
) -> dict[str, Any]:
    """Return dynamic Turkish command suggestions tailored to the active city."""
    city_slug = city_registry.normalize_slug(city)
    pack = city_registry.get(city_slug)
    return {
        "city": city_slug,
        "city_name": pack.name,
        "suggestions": copilot_service.build_suggestions(city_slug),
    }


@router.post("/command")
async def execute_copilot_command(
    payload: CopilotCommandRequest,
    city: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
    registry: SimulationRegistry = Depends(get_sim_registry),
) -> dict[str, Any]:
    """Interpret & execute a natural-language Turkish operational command for the active city."""
    runtime = await resolve_city_runtime(registry, db, query_city=city, body_city=payload.city)
    return await copilot_service.execute(
        prompt=payload.prompt,
        city=runtime.city_slug,
        runtime=runtime,
        db=db,
    )

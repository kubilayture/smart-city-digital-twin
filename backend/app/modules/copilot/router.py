"""Thin HTTP controller for the AI Command Copilot module."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Query

from app.cities.registry import DEFAULT_CITY_SLUG, city_registry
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
) -> dict[str, Any]:
    """Interpret & execute a natural-language Turkish operational command for the active city."""
    return await copilot_service.execute(
        prompt=payload.prompt,
        city=city or payload.city or DEFAULT_CITY_SLUG,
    )

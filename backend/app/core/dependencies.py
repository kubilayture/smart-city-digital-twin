"""Shared FastAPI dependencies and request helpers for multi-city simulation routes."""

from __future__ import annotations

from fastapi import Depends, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.cities.base import CityPack
from app.cities.registry import DEFAULT_CITY_SLUG, city_registry
from app.core.database import get_db
from app.core.simulation.runtime import (
    CityRuntime,
    SimulationRegistry,
    normalize_district_filter,
    resolve_district_label,
    sim_registry,
)

__all__ = [
    "ResetSimulationRequest",
    "get_city_pack",
    "get_city_runtime",
    "get_city_slug",
    "get_sim_registry",
    "normalize_district_filter",
    "resolve_city_runtime",
    "resolve_district_label",
    "resolve_effective_city",
]


class ResetSimulationRequest(BaseModel):
    """Shared optional request body for `/simulate/reset` endpoints across all domains."""

    district: str | None = Field(default=None)
    city: str | None = Field(default=None)


def resolve_effective_city(
    query_city: str | None = None,
    body_city: str | None = None,
) -> str:
    """Resolve effective city slug with JSON body taking precedence over query string."""
    raw_body = body_city.strip() if isinstance(body_city, str) else ""
    raw_query = query_city.strip() if isinstance(query_city, str) else ""
    return city_registry.normalize_slug(raw_body or raw_query or DEFAULT_CITY_SLUG)


def get_city_slug(city: str = Query(default=DEFAULT_CITY_SLUG)) -> str:
    """FastAPI dependency normalizing the `?city=` query parameter."""
    return city_registry.normalize_slug(city)


def get_city_pack(city_slug: str = Depends(get_city_slug)) -> CityPack:
    """FastAPI dependency returning the active `CityPack` manifest for `?city=`."""
    return city_registry.get(city_slug)


def get_sim_registry(request: Request) -> SimulationRegistry:
    """FastAPI dependency retrieving `app.state.sim_registry` (with module singleton fallback)."""
    reg = getattr(request.app.state, "sim_registry", None)
    if isinstance(reg, SimulationRegistry):
        return reg
    return sim_registry


async def get_city_runtime(
    request: Request,
    city_slug: str = Depends(get_city_slug),
    db: AsyncSession = Depends(get_db),
) -> CityRuntime:
    """FastAPI dependency returning an initialized `CityRuntime` for GET endpoints."""
    registry = get_sim_registry(request)
    return await registry.ensure_initialized(city_slug, db)


async def resolve_city_runtime(
    registry: SimulationRegistry,
    db: AsyncSession,
    query_city: str | None = None,
    body_city: str | None = None,
) -> CityRuntime:
    """Resolve and ensure-initialize the `CityRuntime` for POST routes accepting body or query city."""
    city_slug = resolve_effective_city(query_city, body_city)
    return await registry.ensure_initialized(city_slug, db)

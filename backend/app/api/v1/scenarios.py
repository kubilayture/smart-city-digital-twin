"""What-If scenario persistence and live replay endpoints."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import desc, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.schemas import ScenarioCreate, serialize_scenario
from app.cities.registry import DEFAULT_CITY_SLUG, city_registry
from app.core.database import get_db
from app.core.dependencies import get_sim_registry, resolve_city_runtime
from app.core.models import Scenario
from app.core.redis_ws import publish_event
from app.core.simulation.runtime import SimulationRegistry
from app.modules.cascade.engine import cascade_engines
from app.modules.cascade.service import cascade_service

router = APIRouter(prefix="/scenarios", tags=["scenarios"])


@router.get("")
async def list_scenarios(
    city: str = Query(default=DEFAULT_CITY_SLUG),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """List all saved simulation / What-If scenarios for the requested city."""
    city_slug = city_registry.normalize_slug(city)
    stmt = (
        select(Scenario)
        .where(Scenario.city_slug == city_slug)
        .order_by(desc(Scenario.created_at))
    )
    rows = (await db.scalars(stmt)).all()
    items = [serialize_scenario(s) for s in rows]
    return {"city": city_slug, "count": len(items), "scenarios": items}


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_scenario(
    payload: ScenarioCreate,
    city: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Create a new simulation scenario scoped to city."""
    city_slug = city_registry.normalize_slug(city or payload.city or DEFAULT_CITY_SLUG)
    if payload.is_active:
        await db.execute(
            update(Scenario).where(Scenario.city_slug == city_slug).values(is_active=False)
        )

    merged_summary = dict(payload.result_summary or {})
    if not merged_summary and payload.parameters:
        merged_summary = dict(payload.parameters)

    scenario = Scenario(
        city_slug=city_slug,
        name=payload.name,
        description=payload.description,
        domain=payload.domain,
        actions=payload.actions,
        result_summary=merged_summary,
        is_active=payload.is_active,
    )
    db.add(scenario)
    await db.commit()
    await db.refresh(scenario)

    serialized = serialize_scenario(scenario)
    await publish_event("scenario.created", serialized, domain=scenario.domain)
    return serialized


@router.post("/{scenario_id}/apply")
async def apply_saved_scenario(
    scenario_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    registry: SimulationRegistry = Depends(get_sim_registry),
) -> dict[str, Any]:
    """Replay a saved What-If scenario onto its city's live simulation engines."""
    scenario = await db.get(Scenario, scenario_id)
    if scenario is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Scenario '{scenario_id}' not found.",
        )

    city_slug = city_registry.normalize_slug(scenario.city_slug)
    await db.execute(
        update(Scenario).where(Scenario.city_slug == city_slug).values(is_active=False)
    )
    scenario.is_active = True
    await db.commit()

    rs = dict(scenario.result_summary or {})
    c_eng = cascade_engines.get(city_slug)
    preset_id = rs.get("preset_id") or rs.get("active_preset_id")
    replayed = False

    if isinstance(preset_id, str) and preset_id in c_eng.presets_by_id():
        runtime = await resolve_city_runtime(registry, db, query_city=city_slug)
        await cascade_service.run_preset(
            runtime, db, preset_id, emit_alert=False, action_name="scenario_apply"
        )
        replayed = True

    await publish_event(
        "sim.state",
        {
            "city": city_slug,
            "domain": scenario.domain or "crisis",
            "action": "scenario_apply",
            "scenario_id": str(scenario.id),
            "scenario_name": scenario.name,
            "replayed_preset": preset_id if replayed else None,
        },
        domain="crisis",
    )
    return {
        "status": "applied",
        "replayed": replayed,
        "scenario": serialize_scenario(scenario),
    }


@router.delete("/{scenario_id}")
async def delete_scenario(
    scenario_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Delete a saved scenario by UUID."""
    scenario = await db.get(Scenario, scenario_id)
    if scenario is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Scenario '{scenario_id}' not found.",
        )

    domain = scenario.domain
    await db.delete(scenario)
    await db.commit()

    await publish_event("scenario.deleted", {"id": str(scenario_id)}, domain=domain)
    return {"status": "deleted", "id": str(scenario_id)}

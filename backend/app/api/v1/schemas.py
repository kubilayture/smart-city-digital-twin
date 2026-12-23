"""Shared API v1 Pydantic schemas and ORM-to-dict serializers."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from app.cities.registry import DEFAULT_CITY_SLUG
from app.core.models import Alert, Scenario


class ScenarioCreate(BaseModel):
    """Payload to save a simulation / What-If scenario snapshot."""

    name: str = Field(..., min_length=1, max_length=160)
    description: str = Field(default="")
    domain: str = Field(default="multi", max_length=32)
    city: str = Field(default=DEFAULT_CITY_SLUG, max_length=64)
    actions: list[dict[str, Any]] = Field(default_factory=list)
    result_summary: dict[str, Any] = Field(default_factory=dict)
    parameters: dict[str, Any] = Field(default_factory=dict)
    is_active: bool = Field(default=False)


def serialize_alert(alert: Alert) -> dict[str, Any]:
    return {
        "id": str(alert.id),
        "city": alert.city_slug,
        "severity": alert.severity,
        "domain": alert.domain,
        "title": alert.title,
        "message": alert.message,
        "district": alert.district,
        "affected_summary": alert.affected_summary or {},
        "acknowledged": alert.acknowledged,
        "created_at": alert.created_at.isoformat() if alert.created_at else None,
    }


def serialize_scenario(scenario: Scenario) -> dict[str, Any]:
    return {
        "id": str(scenario.id),
        "city": scenario.city_slug,
        "name": scenario.name,
        "description": scenario.description,
        "domain": scenario.domain,
        "actions": scenario.actions or [],
        "result_summary": scenario.result_summary or {},
        "parameters": scenario.result_summary or {},
        "is_active": scenario.is_active,
        "created_at": scenario.created_at.isoformat() if scenario.created_at else None,
    }

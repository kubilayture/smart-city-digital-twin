"""Pydantic API schemas and typed declarative specs for Cross-Module Cascade."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from pydantic import BaseModel, Field

PUBLIC_PRESET_KEYS: tuple[str, ...] = (
    "id",
    "name",
    "short_title",
    "description",
    "severity",
    "district_focus",
    "camera",
    "domains_involved",
)


class CascadeRunRequest(BaseModel):
    """Request body for `POST /api/v1/cascade/run`."""

    preset_id: str = Field(..., min_length=1, max_length=128)
    city: str | None = Field(default=None, max_length=64)


class CascadeResetRequest(BaseModel):
    """Optional request body for `POST /api/v1/cascade/reset`."""

    city: str | None = Field(default=None, max_length=64)


class CascadeCompareRequest(BaseModel):
    """Typed parameters for side-by-side scenario KPI comparison."""

    scenario_a_id: str = Field(..., min_length=1, max_length=128)
    scenario_b_id: str = Field(..., min_length=1, max_length=128)
    city: str | None = Field(default=None, max_length=64)


@dataclass(frozen=True)
class CascadeActionStep:
    """Single declarative cross-domain mutation step inside a city cascade preset."""

    action: str
    district: str | None = None
    name_hints: tuple[str, ...] = ()
    entity_type: str | None = None
    value: float | int | str | None = None
    ratio: float | None = None
    auto_load_transfer: bool | None = None
    incident_type: str | None = None
    capacity_factor: float | None = None
    mode: str | None = None
    lng: float | None = None
    lat: float | None = None
    origin_name: str | None = None
    facility_type: str | None = None
    name: str | None = None
    capacity: int | None = None
    prefer_main: bool = True
    prefer_edge_types: tuple[str, ...] = ("transmission", "distribution")
    active: bool = True
    faulted: bool = True

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> CascadeActionStep:
        hints = tuple(str(h) for h in (raw.get("name_hints") or ()) if str(h).strip())
        edge_types = tuple(
            str(et) for et in (raw.get("prefer_edge_types") or ("transmission", "distribution"))
        )
        return cls(
            action=str(raw["action"]).strip().lower(),
            district=str(raw["district"]).strip().lower() if raw.get("district") else None,
            name_hints=hints,
            entity_type=str(raw["entity_type"]).strip().lower() if raw.get("entity_type") else None,
            value=raw.get("value"),
            ratio=float(raw["ratio"]) if raw.get("ratio") is not None else None,
            auto_load_transfer=(
                bool(raw["auto_load_transfer"]) if raw.get("auto_load_transfer") is not None else None
            ),
            incident_type=str(raw["incident_type"]).strip().lower() if raw.get("incident_type") else None,
            capacity_factor=(
                float(raw["capacity_factor"]) if raw.get("capacity_factor") is not None else None
            ),
            mode=str(raw["mode"]).strip().lower() if raw.get("mode") else None,
            lng=float(raw["lng"]) if raw.get("lng") is not None else None,
            lat=float(raw["lat"]) if raw.get("lat") is not None else None,
            origin_name=str(raw["origin_name"]) if raw.get("origin_name") else None,
            facility_type=str(raw["facility_type"]).strip().lower() if raw.get("facility_type") else None,
            name=str(raw["name"]) if raw.get("name") else None,
            capacity=int(raw["capacity"]) if raw.get("capacity") is not None else None,
            prefer_main=bool(raw.get("prefer_main", True)),
            prefer_edge_types=edge_types or ("transmission", "distribution"),
            active=bool(raw.get("active", True)),
            faulted=bool(raw.get("faulted", True)),
        )


@dataclass(frozen=True)
class CascadePresetSpec:
    """Typed declarative cascade preset loaded from a `CityPack` manifest."""

    id: str
    name: str
    short_title: str
    description: str
    severity: str
    district_focus: str
    camera: dict[str, Any]
    domains_involved: tuple[str, ...]
    steps: tuple[CascadeActionStep, ...] = ()
    timeline_order: tuple[str, ...] = ()
    extra: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> CascadePresetSpec:
        steps = tuple(CascadeActionStep.from_dict(s) for s in (raw.get("steps") or ()))
        timeline_order = tuple(str(d) for d in (raw.get("timeline_order") or ()))
        domains = tuple(str(d) for d in (raw.get("domains_involved") or ()))
        return cls(
            id=str(raw["id"]),
            name=str(raw.get("name") or raw["id"]),
            short_title=str(raw.get("short_title") or raw.get("name") or raw["id"]),
            description=str(raw.get("description") or ""),
            severity=str(raw.get("severity") or "critical"),
            district_focus=str(raw.get("district_focus") or "all"),
            camera=dict(raw.get("camera") or {}),
            domains_involved=domains,
            steps=steps,
            timeline_order=timeline_order,
        )

    def to_public_dict(self) -> dict[str, Any]:
        """Serialize public client-facing preset metadata (exact API contract)."""
        return {
            "id": self.id,
            "name": self.name,
            "short_title": self.short_title,
            "description": self.description,
            "severity": self.severity,
            "district_focus": self.district_focus,
            "camera": dict(self.camera),
            "domains_involved": list(self.domains_involved),
        }

"""Schemas, constants, and typed dataclasses for the Education Simulation domain."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

from pydantic import BaseModel, Field

VALID_PLACED_TYPES: tuple[str, ...] = ("primary_school", "high_school", "library")
VALID_RUSH_MODES: tuple[str, ...] = ("normal", "morning_dropoff", "afternoon_pickup")
SCHOOL_TYPES: frozenset[str] = frozenset({"primary_school", "high_school"})

MAX_PLACED_FACILITIES = 10
RELIEF_RADIUS_KM = 2.6
RELIEF_TRIGGER_OCC_PCT = 90.0
RELIEF_TARGET_OCC_PCT = 84.0
RING_VERTICES = 64
CATCHMENT_MULTIPLIER = 2.2

SCHOOL_AGE_POP_SHARE = 0.16
LIBRARY_READER_POP_SHARE = 0.28

FACILITY_TYPE_DEFAULTS: dict[str, dict[str, Any]] = {
    "primary_school": {
        "capacity": 840,
        "classrooms": 28,
        "walk_radius_m": 800,
        "shuttle_buses": 14,
        "label_tr": "İlkokul",
        "pop_share": SCHOOL_AGE_POP_SHARE,
        "walk_color": "#10b981",
        "catchment_color": "#38bdf8",
    },
    "high_school": {
        "capacity": 960,
        "classrooms": 32,
        "walk_radius_m": 1100,
        "shuttle_buses": 18,
        "label_tr": "Anadolu Lisesi",
        "pop_share": SCHOOL_AGE_POP_SHARE,
        "walk_color": "#6366f1",
        "catchment_color": "#38bdf8",
    },
    "library": {
        "capacity": 450,
        "classrooms": 0,
        "walk_radius_m": 900,
        "shuttle_buses": 0,
        "label_tr": "Halk Kütüphanesi",
        "pop_share": LIBRARY_READER_POP_SHARE,
        "walk_color": "#a855f7",
        "catchment_color": "#c084fc",
    },
}

RUSH_HOUR_META: dict[str, dict[str, Any]] = {
    "normal": {
        "label_tr": "Normal Akış",
        "window": "Gün İçi Normal",
        "shuttle_active_ratio": 0.12,
    },
    "morning_dropoff": {
        "label_tr": "Sabah Giriş (07:30–09:00)",
        "window": "07:30–09:00",
        "shuttle_active_ratio": 1.00,
    },
    "afternoon_pickup": {
        "label_tr": "Akşam Çıkış (15:15–16:45)",
        "window": "15:15–16:45",
        "shuttle_active_ratio": 0.90,
    },
}


@dataclass
class EducationTopology:
    """In-memory snapshot of one city's districts, neighborhoods, and education facilities."""

    city_slug: str
    districts: dict[str, dict[str, Any]] = field(default_factory=dict)
    neighborhoods: list[dict[str, Any]] = field(default_factory=list)
    facilities: dict[str, dict[str, Any]] = field(default_factory=dict)
    pilot_slugs: tuple[str, ...] = ()
    default_center: tuple[float, float] = (0.0, 0.0)


@dataclass
class PlacementResult:
    """Pure solver output after applying virtual placements and proportional overcrowding relief."""

    facility_states: dict[str, dict[str, Any]]
    placed_facilities: list[dict[str, Any]]
    relief_arcs: list[dict[str, Any]]


@dataclass
class RushHourResult:
    """Pure output for school shuttle activation and localized rush-hour traffic zones."""

    mode: str
    active_shuttle_buses: int
    avg_congestion_added_pct: float
    school_traffic_zones: list[dict[str, Any]]


class PlaceFacilityRequest(BaseModel):
    lng: float = Field(..., ge=-180.0, le=180.0, description="Facility longitude")
    lat: float = Field(..., ge=-90.0, le=90.0, description="Facility latitude")
    facility_type: Literal["primary_school", "high_school", "library"] = Field(
        ..., description="Type of new facility to place"
    )
    name: str | None = Field(default=None, max_length=160)
    capacity: int | None = Field(default=None, ge=120, le=3000)
    district: str | None = Field(default=None)
    city: str | None = Field(default=None)


class RushHourRequest(BaseModel):
    mode: Literal["normal", "morning_dropoff", "afternoon_pickup"] = Field(
        ..., description="School shuttle rush-hour mode"
    )
    district: str | None = Field(default=None)
    city: str | None = Field(default=None)


class ResetEducationRequest(BaseModel):
    district: str | None = Field(default=None)
    city: str | None = Field(default=None)

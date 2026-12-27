"""Simulation engine protocols and narrow cross-domain read ports (LSP / ISP / DIP)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable

from sqlalchemy.ext.asyncio import AsyncSession


@dataclass(frozen=True)
class ResetResult:
    """Structured result returned by `DomainSimulator.reset_state(...)`."""

    domain: str
    city_slug: str
    district: str = "all"
    cleared_items: int = 0
    details: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class EntityRef:
    """Lightweight immutable handle for cross-domain entity discovery (e.g. Cascade/Copilot)."""

    id: str
    domain: str
    entity_type: str
    name: str
    district_slug: str = ""
    neighborhood: str = ""
    lng: float | None = None
    lat: float | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class TrafficSpeedContext:
    """Live city/district traffic speed snapshot consumed by Health ambulance ETA physics."""

    speed_factor: float
    congestion_index: float
    avg_speed_kmh: float
    baseline_speed_kmh: float


@runtime_checkable
class DomainSimulator(Protocol):
    """Unified lifecycle & state contract implemented by all 5 domain engines (LSP)."""

    city_slug: str

    @property
    def is_initialized(self) -> bool: ...

    @property
    def state_version(self) -> int: ...

    @property
    def valid_districts(self) -> tuple[str, ...]: ...

    async def initialize(self, session: AsyncSession, force: bool = False) -> None: ...

    def compute_state(self, district: str = "all") -> dict[str, Any]: ...

    def reset_state(self, district: str = "all") -> ResetResult | None: ...

    def export_mutable_state(self) -> dict[str, Any]: ...

    def import_mutable_state(self, payload: dict[str, Any]) -> None: ...

    async def sync_state_to_redis(self) -> None: ...


@runtime_checkable
class EntityQueryPort(Protocol):
    """Narrow read-only entity lookup port so callers never touch engine internals (ISP)."""

    def find_entities(
        self,
        *,
        entity_type: str | None = None,
        district: str | None = None,
        name_contains: str | None = None,
    ) -> list[EntityRef]: ...

    def get_entity(self, entity_id: str) -> EntityRef | None: ...


@runtime_checkable
class TrafficSpeedPort(Protocol):
    """Narrow port exposing live traffic speed context to Health isochrone/ETA solvers."""

    def get_speed_context(self, district: str = "all") -> TrafficSpeedContext: ...

    def get_state_version(self) -> int: ...


@runtime_checkable
class EducationRushPort(Protocol):
    """Narrow port exposing school shuttle rush-hour pressure to Traffic solver."""

    def get_rush_hour_mode(self) -> str: ...

    def get_school_zone_pressure(self) -> dict[str, float]: ...

    def get_state_version(self) -> int: ...

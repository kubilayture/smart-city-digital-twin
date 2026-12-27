"""Schemas, constants, and typed dataclasses for the Traffic Simulation domain."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

import networkx as nx
from pydantic import BaseModel, Field

from app.core.simulation.protocols import TrafficSpeedContext

TRAFFIC_NODE_TYPES: tuple[str, ...] = ("intersection", "interchange", "hub")
TRAFFIC_EDGE_TYPES: tuple[str, ...] = ("highway", "arterial", "collector", "local")

INCIDENT_DEFAULT_CAPACITY_FACTOR: dict[str, float] = {
    "closure": 0.0,
    "roadwork": 0.15,
    "accident": 0.35,
}

INCIDENT_STATUS_MAP: dict[str, str] = {
    "closure": "closed",
    "roadwork": "roadwork",
    "accident": "accident",
}

MIN_DEMAND_MULTIPLIER = 0.7
MAX_DEMAND_MULTIPLIER = 1.6
MIN_SPEED_KMH = 4.0
BPR_ALPHA = 0.15
BPR_BETA = 4.0
K_ALTERNATIVE_ROUTES = 3
ROUTE_RANK_BIAS: tuple[float, ...] = (1.0, 0.55, 0.28)
EDUCATION_RUSH_DEMAND_UPLIFT = 1.08

FALLBACK_SPEED_CONTEXT = TrafficSpeedContext(
    speed_factor=0.94,
    congestion_index=46.0,
    avg_speed_kmh=32.8,
    baseline_speed_kmh=34.9,
)


@dataclass
class TrafficTopology:
    """In-memory snapshot of one city's road graph, districts, and transit lines."""

    city_slug: str
    graph: nx.Graph
    edges_by_id: dict[str, tuple[str, str]]
    districts: dict[str, dict[str, Any]]
    initial_incidents: dict[str, dict[str, Any]] = field(default_factory=dict)
    transit_lines: list[dict[str, Any]] = field(default_factory=list)
    default_center: tuple[float, float] = (0.0, 0.0)


@dataclass
class TrafficFlowResult:
    """Pure BPR & k-shortest diversion flow assignment output."""

    effective_demand_multiplier: float
    edge_flow: dict[str, float]
    edge_diverted: dict[str, float]
    edge_eff_cap: dict[str, float]
    edge_original_flow: dict[str, float]
    edge_t0: dict[str, float]
    raw_diversions: list[dict[str, Any]]
    incident_stats: dict[str, dict[str, Any]]


class IncidentSimulateRequest(BaseModel):
    edge_id: str = Field(..., min_length=1)
    incident_type: Literal["roadwork", "closure", "accident", "clear"]
    capacity_factor: float | None = Field(default=None, ge=0.0, le=1.0)
    district: str | None = Field(default=None)
    city: str | None = Field(default=None)


class DemandSimulateRequest(BaseModel):
    demand_multiplier: float = Field(
        ..., ge=MIN_DEMAND_MULTIPLIER, le=MAX_DEMAND_MULTIPLIER
    )
    district: str | None = Field(default=None)
    city: str | None = Field(default=None)


class ResetSimulateRequest(BaseModel):
    district: str | None = Field(default=None)
    city: str | None = Field(default=None)

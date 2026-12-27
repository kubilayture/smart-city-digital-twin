"""Typed schemas, constants, and data structures for the Water Digital Twin module."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import networkx as nx
from pydantic import BaseModel, Field

PILOT_NODE_TYPES: tuple[str, ...] = (
    "reservoir",
    "pump",
    "main_valve",
    "zone_valve",
    "junction",
)
PILOT_EDGE_TYPES: tuple[str, ...] = ("transmission", "distribution", "street_feeder")
VALVE_NODE_TYPES: tuple[str, ...] = ("main_valve", "zone_valve")
SOURCE_NODE_TYPES: tuple[str, ...] = ("reservoir", "pump")
VALID_DISTRICTS: tuple[str, ...] = ("all", "kadikoy", "besiktas", "fatih")

DISTRICT_DISPLAY_NAMES: dict[str, str] = {
    "kadikoy": "Kadıköy",
    "besiktas": "Beşiktaş",
    "fatih": "Fatih",
}


class ValveSimulateRequest(BaseModel):
    valve_id: str = Field(..., min_length=1)
    open_ratio: float = Field(..., ge=0.0, le=1.0)
    district: str | None = Field(default=None)
    city: str | None = Field(default=None)


class PipeBurstRequest(BaseModel):
    edge_id: str = Field(..., min_length=1)
    active: bool = Field(default=True)
    district: str | None = Field(default=None)
    city: str | None = Field(default=None)


class ResetWaterRequest(BaseModel):
    district: str | None = Field(default=None)
    city: str | None = Field(default=None)


@dataclass
class WaterTopology:
    """In-memory snapshot of city water hydraulic topology, neighborhoods, and facilities."""

    city_slug: str
    graph: nx.DiGraph = field(default_factory=nx.DiGraph)
    edges_by_id: dict[str, tuple[str, str]] = field(default_factory=dict)
    districts: dict[str, dict[str, Any]] = field(default_factory=dict)
    district_names: dict[str, str] = field(default_factory=dict)
    neighborhoods: dict[tuple[str, str], dict[str, Any]] = field(default_factory=dict)
    facilities: list[dict[str, Any]] = field(default_factory=list)
    default_valve_open_ratios: dict[str, float] = field(default_factory=dict)
    default_burst_edges: set[str] = field(default_factory=set)


@dataclass(frozen=True)
class WaterHydraulicResult:
    """Immutable output of a pure hydraulic solver pass."""

    incoming_pressure: dict[str, float]
    outgoing_pressure: dict[str, float]
    node_pressures: dict[str, float]
    node_statuses: dict[str, str]
    edge_pressures: dict[str, float]
    edge_flows: dict[str, float]
    edge_statuses: dict[str, str]
    edge_losses: dict[str, float]
    affected_edge_ids: frozenset[str]

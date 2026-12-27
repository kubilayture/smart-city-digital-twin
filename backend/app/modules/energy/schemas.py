"""Typed schemas, constants, and data structures for the Energy Power Grid module."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import networkx as nx
from pydantic import BaseModel, Field

PILOT_ENERGY_NODE_TYPES: tuple[str, ...] = ("main_substation", "transformer")
PILOT_ENERGY_EDGE_TYPES: tuple[str, ...] = ("hv_line", "mv_feeder", "backup_tie")
VALID_DISTRICTS: tuple[str, ...] = ("all", "kadikoy", "besiktas", "fatih")

DISTRICT_DISPLAY_NAMES: dict[str, str] = {
    "kadikoy": "Kadıköy",
    "besiktas": "Beşiktaş",
    "fatih": "Fatih",
}

MIN_LOAD_MULTIPLIER: float = 0.7
MAX_LOAD_MULTIPLIER: float = 1.6
OVERLOAD_THRESHOLD_PCT: float = 92.0
BACKUP_HEADROOM_LIMIT: float = 1.12

DEFAULT_GENERATION_MIX: tuple[dict[str, Any], ...] = (
    {
        "key": "natural_gas",
        "name": "Doğalgaz Çevrim",
        "share_pct": 45.0,
        "renewable": False,
        "color": "#f59e0b",
        "description": "Bölgesel kombine çevrim santralleri",
    },
    {
        "key": "national_hydro",
        "name": "Ulusal Şebeke / Hidro",
        "share_pct": 30.0,
        "renewable": True,
        "color": "#38bdf8",
        "description": "380 kV TEİAŞ enterkonnekte hattı ve HES katkısı",
    },
    {
        "key": "wind_res",
        "name": "Rüzgar RES",
        "share_pct": 15.0,
        "renewable": True,
        "color": "#22c55e",
        "description": "Bölgesel rüzgar enerji santralleri",
    },
    {
        "key": "solar_ges",
        "name": "Güneş GES",
        "share_pct": 10.0,
        "renewable": True,
        "color": "#eab308",
        "description": "Çatı ve saha güneş enerji santralleri",
    },
)


class SubstationFaultRequest(BaseModel):
    node_id: str = Field(..., min_length=1)
    faulted: bool = Field(default=True)
    district: str | None = Field(default=None)
    city: str | None = Field(default=None)


class PeakLoadRequest(BaseModel):
    load_multiplier: float = Field(..., ge=MIN_LOAD_MULTIPLIER, le=MAX_LOAD_MULTIPLIER)
    auto_load_transfer: bool | None = Field(default=None)
    district: str | None = Field(default=None)
    city: str | None = Field(default=None)


class ResetEnergyRequest(BaseModel):
    district: str | None = Field(default=None)
    city: str | None = Field(default=None)


@dataclass
class EnergyTopology:
    """In-memory snapshot of city 154 kV / 34.5 kV topology, neighborhoods, and facilities."""

    city_slug: str
    graph: nx.Graph = field(default_factory=nx.Graph)
    edges_by_id: dict[str, tuple[str, str]] = field(default_factory=dict)
    primary_substation_by_transformer: dict[str, str] = field(default_factory=dict)
    transformers_by_substation: dict[str, list[str]] = field(default_factory=dict)
    districts: dict[str, dict[str, Any]] = field(default_factory=dict)
    district_names: dict[str, str] = field(default_factory=dict)
    neighborhoods: dict[tuple[str, str], dict[str, Any]] = field(default_factory=dict)
    facilities: list[dict[str, Any]] = field(default_factory=list)
    hospital_transformers: set[str] = field(default_factory=set)
    default_faulted_nodes: set[str] = field(default_factory=set)


@dataclass(frozen=True)
class EnergyLoadFlowResult:
    """Immutable output of a pure electrical load-flow and backup-tie transfer pass."""

    load_multiplier: float
    auto_load_transfer: bool
    substation_load_mw: dict[str, float]
    transformer_demand_mw: dict[str, float]
    transformer_state: dict[str, str]
    transformer_powered_by: dict[str, str | None]
    transformer_shed_mw: dict[str, float]
    node_status: dict[str, str]
    node_load_mw: dict[str, float]
    node_util_pct: dict[str, float]
    active_transfers: list[dict[str, Any]]
    edge_transfer_info: dict[str, dict[str, Any]]
    edge_status: dict[str, str]
    edge_flow_mw: dict[str, float]
    edge_util_pct: dict[str, float]

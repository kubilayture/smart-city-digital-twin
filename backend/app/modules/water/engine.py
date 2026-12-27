"""Thin facade orchestrating Water Digital Twin repository, hydraulic solver, presenter, and cache."""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Sequence
from typing import Any

import networkx as nx
from sqlalchemy.ext.asyncio import AsyncSession

from app.cities.registry import DEFAULT_CITY_SLUG, city_registry
from app.core.city_pool import CityEnginePool
from app.core.simulation.cache import StateCacheMixin
from app.core.simulation.protocols import EntityRef, ResetResult
from app.core.spatial.geo_math import midpoint
from app.core.text import finite_float, normalize_tr
from app.modules.water.presenter import filter_water_state_for_district, present_water_state
from app.modules.water.repository import (
    load_water_redis_state,
    load_water_topology,
    save_water_redis_state,
)
from app.modules.water.schemas import (
    DISTRICT_DISPLAY_NAMES,
    PILOT_EDGE_TYPES,
    PILOT_NODE_TYPES,
    SOURCE_NODE_TYPES,
    VALID_DISTRICTS,
    VALVE_NODE_TYPES,
    WaterHydraulicResult,
    WaterTopology,
)
from app.modules.water.solver import solve_water_hydraulics

logger = logging.getLogger(__name__)

__all__ = [
    "DISTRICT_DISPLAY_NAMES", "PILOT_EDGE_TYPES", "PILOT_NODE_TYPES",
    "SOURCE_NODE_TYPES", "VALID_DISTRICTS", "VALVE_NODE_TYPES",
    "WaterSimulationEngine", "water_engine", "water_engines",
]


def _parse_hints(name_hints: Sequence[str] | str | None, name_contains: str | None) -> list[str]:
    hints: list[str] = []
    if isinstance(name_hints, str):
        if norm := normalize_tr(name_hints):
            hints.append(norm)
    elif name_hints:
        hints.extend(norm for h in name_hints if (norm := normalize_tr(str(h))))
    if name_contains and (norm := normalize_tr(name_contains)):
        hints.append(norm)
    return hints


def _hint_rank(haystack: str, hints: list[str]) -> int | None:
    if not hints:
        return 0
    for idx, hint in enumerate(hints):
        if hint in haystack:
            return idx
    return None


class WaterSimulationEngine(StateCacheMixin):
    """Per-city hydraulic simulation facade implementing `DomainSimulator` & `EntityQueryPort`."""

    def __init__(self, city_slug: str = DEFAULT_CITY_SLUG) -> None:
        self.city_slug: str = city_slug
        self.redis_state_key: str = f"twin:sim:{city_slug}:water:state"
        self._initialized: bool = False
        self._init_lock = asyncio.Lock()
        self._bind_topology(WaterTopology(city_slug=city_slug))

    def _bind_topology(self, topology: WaterTopology) -> None:
        self.topology: WaterTopology = topology
        self.graph: nx.DiGraph = topology.graph
        self.edges_by_id: dict[str, tuple[str, str]] = topology.edges_by_id
        self.districts: dict[str, dict[str, Any]] = topology.districts
        self.district_names: dict[str, str] = topology.district_names
        self.neighborhoods: dict[tuple[str, str], dict[str, Any]] = topology.neighborhoods
        self.facilities: list[dict[str, Any]] = topology.facilities
        self.valve_open_ratios: dict[str, float] = dict(topology.default_valve_open_ratios)
        self.burst_edges: set[str] = set(topology.default_burst_edges)
        self._last_hydraulic: WaterHydraulicResult | None = None
        self._last_edge_losses: dict[str, float] = {}
        self._last_affected_edge_ids: set[str] = set()

    @property
    def valid_districts(self) -> tuple[str, ...]:
        if self.districts:
            return ("all", *sorted(self.districts.keys()))
        return ("all", *[p.slug for p in city_registry.get(self.city_slug).pilots])

    @property
    def is_initialized(self) -> bool:
        return self._initialized

    def load_topology(self, topology: WaterTopology) -> None:
        """Bind a pre-built `WaterTopology` directly (used by `initialize` and offline tests)."""
        self._bind_topology(topology)
        self._initialized = True
        self.bump_state_version()

    async def initialize(self, session: AsyncSession, force: bool = False) -> None:
        """Load hydraulic topology from PostGIS and restore/seed Redis mutable state."""
        async with self._init_lock:
            if self._initialized and not force:
                return
            t0 = time.perf_counter()
            self.load_topology(await load_water_topology(session, self.city_slug))

            restored = await load_water_redis_state(
                self.redis_state_key,
                set(self.valve_open_ratios.keys()),
                set(self.edges_by_id.keys()),
            )
            if restored is not None:
                valve_updates, burst_set = restored
                self.valve_open_ratios.update(valve_updates)
                self.burst_edges = burst_set
                self.bump_state_version()
            else:
                await self.sync_state_to_redis()

            logger.info(
                "WaterSimulationEngine[%s] initialized in %.1fms (%d districts, %d nodes, %d pipes, %d valves).",
                self.city_slug, (time.perf_counter() - t0) * 1000.0,
                len(self.districts), self.graph.number_of_nodes(),
                self.graph.number_of_edges(), len(self.valve_open_ratios),
            )

    async def sync_state_to_redis(self) -> None:
        await save_water_redis_state(self.redis_state_key, self.valve_open_ratios, self.burst_edges)

    def export_mutable_state(self) -> dict[str, Any]:
        return {"valve_open_ratios": dict(self.valve_open_ratios), "burst_edges": sorted(self.burst_edges)}

    def import_mutable_state(self, payload: dict[str, Any]) -> None:
        valves = payload.get("valve_open_ratios", {})
        if isinstance(valves, dict):
            for vid, ratio in valves.items():
                if vid in self.valve_open_ratios:
                    self.valve_open_ratios[vid] = round(max(0.0, min(1.0, finite_float(ratio, 1.0))), 3)
        bursts = payload.get("burst_edges", [])
        if isinstance(bursts, list):
            self.burst_edges = {str(eid) for eid in bursts if str(eid) in self.edges_by_id}
        self.bump_state_version()

    def get_node(self, node_id: str) -> dict[str, Any] | None:
        return dict(self.graph.nodes[node_id]) if node_id in self.graph else None

    def get_edge(self, edge_id: str) -> dict[str, Any] | None:
        pair = self.edges_by_id.get(edge_id)
        return dict(self.graph.edges[pair[0], pair[1]]) if pair is not None else None

    def set_valve_open_ratio(self, valve_id: str, open_ratio: float) -> float:
        clamped = round(max(0.0, min(1.0, float(open_ratio))), 3)
        self.valve_open_ratios[valve_id] = clamped
        self.bump_state_version()
        return clamped

    set_valve_ratio = set_valve_open_ratio

    def set_burst_edge(self, edge_id: str, active: bool) -> None:
        if active:
            self.burst_edges.add(edge_id)
        else:
            self.burst_edges.discard(edge_id)
        self.bump_state_version()

    set_pipe_burst = set_burst_edge

    def reset_state(self, district: str | None = None) -> tuple[list[str], list[str]]:
        """Reset valves to 1.0 and clear burst edges; returns `(reset_valves, cleared_bursts)`."""
        target = (district or "all").strip().lower()
        reset_valves: list[str] = []
        cleared_bursts: list[str] = []

        for vid in list(self.valve_open_ratios.keys()):
            if vid in self.graph and (target == "all" or self.graph.nodes[vid]["district_slug"] == target):
                self.valve_open_ratios[vid] = 1.0
                reset_valves.append(vid)

        for eid in list(self.burst_edges):
            pair = self.edges_by_id.get(eid)
            if pair is None:
                self.burst_edges.discard(eid)
                continue
            if target == "all" or self.graph.edges[pair[0], pair[1]]["district_slug"] == target:
                self.burst_edges.discard(eid)
                cleared_bursts.append(eid)

        self.bump_state_version()
        return reset_valves, cleared_bursts

    def reset_state_result(self, district: str | None = None) -> ResetResult:
        """Structured `ResetResult` wrapper around `reset_state`."""
        target = (district or "all").strip().lower()
        valves, bursts = self.reset_state(district=target)
        return ResetResult(
            domain="water", city_slug=self.city_slug, district=target,
            cleared_items=len(valves) + len(bursts),
            details={"reset_valve_ids": valves, "cleared_burst_edge_ids": bursts},
        )

    def _compute_all_state(self) -> dict[str, Any]:
        hydraulic = solve_water_hydraulics(self.topology, self.valve_open_ratios, self.burst_edges)
        self._last_hydraulic = hydraulic
        self._last_edge_losses = dict(hydraulic.edge_losses)
        self._last_affected_edge_ids = set(hydraulic.affected_edge_ids)
        return present_water_state(self.topology, hydraulic, self.valve_open_ratios, self.burst_edges)

    def compute_state(self, district: str = "all") -> dict[str, Any]:
        """Return memoized citywide state or O(1) cached district projection."""
        d_filter = (district or "all").strip().lower()
        if d_filter not in self.valid_districts:
            d_filter = "all"

        full_state = self.get_or_compute_full_state((), self._compute_all_state)
        if d_filter == "all":
            return dict(full_state)
        return dict(
            self.get_or_compute_district_state(
                d_filter, (),
                lambda: filter_water_state_for_district(
                    full_state, d_filter,
                    edge_losses=self._last_edge_losses,
                    affected_edge_ids=self._last_affected_edge_ids,
                ),
            )
        )

    def _node_to_ref(self, node_id: str, data: dict[str, Any]) -> EntityRef:
        return EntityRef(
            id=node_id, domain="water", entity_type=str(data["node_type"]), name=str(data["name"]),
            district_slug=str(data.get("district_slug") or ""), neighborhood=str(data.get("neighborhood") or ""),
            lng=float(data["lng"]), lat=float(data["lat"]),
            metadata={"is_valve": data["node_type"] in VALVE_NODE_TYPES, "open_ratio": self.valve_open_ratios.get(node_id, 1.0)},
        )

    def _edge_to_ref(self, u: str, v: str, e_data: dict[str, Any]) -> EntityRef:
        lng, lat = midpoint(e_data.get("coordinates"))
        return EntityRef(
            id=str(e_data["id"]), domain="water", entity_type=str(e_data["edge_type"]), name=str(e_data["name"]),
            district_slug=str(e_data.get("district_slug") or ""), neighborhood=str(e_data.get("neighborhood") or ""),
            lng=lng, lat=lat,
            metadata={
                "street_name": str(e_data.get("street_name") or ""), "diameter_mm": int(e_data.get("diameter_mm") or 0),
                "base_flow_ls": float(e_data.get("base_flow_ls") or 0.0), "is_backup": bool(e_data.get("is_backup", False)),
                "source_node_id": u, "target_node_id": v,
            },
        )

    def get_entity(self, entity_id: str) -> EntityRef | None:
        if entity_id in self.graph:
            return self._node_to_ref(entity_id, self.graph.nodes[entity_id])
        pair = self.edges_by_id.get(entity_id)
        return self._edge_to_ref(pair[0], pair[1], self.graph.edges[pair[0], pair[1]]) if pair is not None else None

    def find_entities(
        self,
        *,
        entity_type: str | None = None,
        district: str | None = None,
        name_contains: str | None = None,
        kind: str | None = None,
        district_slug: str | None = None,
        name_hints: Sequence[str] | str | None = None,
    ) -> list[EntityRef]:
        """Read-only `EntityQueryPort` lookup across hydraulic nodes and pipes."""
        target_kind = (kind or entity_type or "").strip().lower() or None
        raw_dist = (district_slug or district or "").strip().lower()
        target_dist = None if raw_dist in ("", "all") else raw_dist
        hints = _parse_hints(name_hints, name_contains)

        scored: list[tuple[int, str, EntityRef]] = []
        if target_kind in (None, "node", "valve", *PILOT_NODE_TYPES):
            for nid, data in self.graph.nodes(data=True):
                ntype = str(data.get("node_type") or "")
                if (target_kind == "valve" and ntype not in VALVE_NODE_TYPES) or (
                    target_kind in PILOT_NODE_TYPES and ntype != target_kind
                ):
                    continue
                if target_dist and data.get("district_slug") != target_dist:
                    continue
                rank = _hint_rank(normalize_tr(f"{data.get('name', '')} {data.get('neighborhood', '')}"), hints)
                if rank is not None:
                    scored.append((rank, str(data.get("name", "")), self._node_to_ref(nid, data)))

        if target_kind in (None, "edge", "pipe", *PILOT_EDGE_TYPES):
            for u, v, e_data in self.graph.edges(data=True):
                if target_kind in PILOT_EDGE_TYPES and str(e_data.get("edge_type") or "") != target_kind:
                    continue
                if target_dist and e_data.get("district_slug") != target_dist:
                    continue
                hay = normalize_tr(f"{e_data.get('name', '')} {e_data.get('street_name', '')} {e_data.get('neighborhood', '')}")
                rank = _hint_rank(hay, hints)
                if rank is not None:
                    scored.append((rank, str(e_data.get("name", "")), self._edge_to_ref(u, v, e_data)))

        scored.sort(key=lambda item: (item[0], item[1]))
        return [ref for _, _, ref in scored]


water_engines = CityEnginePool(WaterSimulationEngine)
water_engine = water_engines.get(DEFAULT_CITY_SLUG)

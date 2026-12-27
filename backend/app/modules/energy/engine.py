"""Thin facade orchestrating Energy Grid repository, load-flow solver, presenter, and cache."""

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
from app.modules.energy.presenter import filter_energy_state_for_district, present_energy_state
from app.modules.energy.repository import (
    load_energy_redis_state,
    load_energy_topology,
    save_energy_redis_state,
)
from app.modules.energy.schemas import (
    BACKUP_HEADROOM_LIMIT,
    DISTRICT_DISPLAY_NAMES,
    MAX_LOAD_MULTIPLIER,
    MIN_LOAD_MULTIPLIER,
    OVERLOAD_THRESHOLD_PCT,
    PILOT_ENERGY_EDGE_TYPES,
    PILOT_ENERGY_NODE_TYPES,
    VALID_DISTRICTS,
    EnergyTopology,
)
from app.modules.energy.solver import solve_energy_grid

logger = logging.getLogger(__name__)

__all__ = [
    "BACKUP_HEADROOM_LIMIT", "DISTRICT_DISPLAY_NAMES", "EnergySimulationEngine",
    "MAX_LOAD_MULTIPLIER", "MIN_LOAD_MULTIPLIER", "OVERLOAD_THRESHOLD_PCT",
    "PILOT_ENERGY_EDGE_TYPES", "PILOT_ENERGY_NODE_TYPES", "VALID_DISTRICTS",
    "energy_engine", "energy_engines",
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


class EnergySimulationEngine(StateCacheMixin):
    """Per-city electrical grid facade implementing `DomainSimulator` & `EntityQueryPort`."""

    def __init__(self, city_slug: str = DEFAULT_CITY_SLUG) -> None:
        self.city_slug: str = city_slug
        self.redis_state_key: str = f"twin:sim:{city_slug}:energy:state"
        self._initialized: bool = False
        self._init_lock = asyncio.Lock()
        self._bind_topology(EnergyTopology(city_slug=city_slug))

    def _bind_topology(self, topology: EnergyTopology) -> None:
        self.topology: EnergyTopology = topology
        self.graph: nx.Graph = topology.graph
        self.edges_by_id: dict[str, tuple[str, str]] = topology.edges_by_id
        self.primary_substation_by_transformer: dict[str, str] = topology.primary_substation_by_transformer
        self.transformers_by_substation: dict[str, list[str]] = topology.transformers_by_substation
        self.districts: dict[str, dict[str, Any]] = topology.districts
        self.district_names: dict[str, str] = topology.district_names
        self.neighborhoods: dict[tuple[str, str], dict[str, Any]] = topology.neighborhoods
        self.facilities: list[dict[str, Any]] = topology.facilities
        self.hospital_transformers: set[str] = topology.hospital_transformers
        self.faulted_nodes: set[str] = set(topology.default_faulted_nodes)
        self.load_multiplier: float = 1.0
        self.auto_load_transfer: bool = True

    @property
    def tripped_nodes(self) -> set[str]:
        return self.faulted_nodes

    @tripped_nodes.setter
    def tripped_nodes(self, nodes: set[str]) -> None:
        self.faulted_nodes = set(nodes)
        self.bump_state_version()

    @property
    def valid_districts(self) -> tuple[str, ...]:
        if self.districts:
            return ("all", *sorted(self.districts.keys()))
        return ("all", *[p.slug for p in city_registry.get(self.city_slug).pilots])

    @property
    def is_initialized(self) -> bool:
        return self._initialized

    def load_topology(self, topology: EnergyTopology) -> None:
        """Bind a pre-built `EnergyTopology` directly (used by `initialize` and offline tests)."""
        self._bind_topology(topology)
        self._initialized = True
        self.bump_state_version()

    async def initialize(self, session: AsyncSession, force: bool = False) -> None:
        """Load 154 kV / 34.5 kV topology from PostGIS and restore/seed Redis state."""
        async with self._init_lock:
            if self._initialized and not force:
                return
            t0 = time.perf_counter()
            self.load_topology(await load_energy_topology(session, self.city_slug))

            restored = await load_energy_redis_state(self.redis_state_key, set(self.graph.nodes))
            if restored is not None:
                self.faulted_nodes, self.load_multiplier, self.auto_load_transfer = restored
                self.bump_state_version()
            else:
                await self.sync_state_to_redis()

            logger.info(
                "EnergySimulationEngine[%s] initialized in %.1fms (%d districts, %d nodes, %d edges).",
                self.city_slug, (time.perf_counter() - t0) * 1000.0,
                len(self.districts), self.graph.number_of_nodes(), self.graph.number_of_edges(),
            )

    async def sync_state_to_redis(self) -> None:
        await save_energy_redis_state(
            self.redis_state_key, self.faulted_nodes, self.load_multiplier, self.auto_load_transfer
        )

    def export_mutable_state(self) -> dict[str, Any]:
        return {
            "faulted_nodes": sorted(self.faulted_nodes),
            "load_multiplier": self.load_multiplier,
            "auto_load_transfer": self.auto_load_transfer,
        }

    def import_mutable_state(self, payload: dict[str, Any]) -> None:
        raw_faults = payload.get("faulted_nodes", [])
        if isinstance(raw_faults, list):
            self.faulted_nodes = {str(nid) for nid in raw_faults if str(nid) in self.graph}
        if "load_multiplier" in payload:
            self.load_multiplier = round(
                max(MIN_LOAD_MULTIPLIER, min(MAX_LOAD_MULTIPLIER, finite_float(payload["load_multiplier"], 1.0))),
                2,
            )
        if "auto_load_transfer" in payload:
            self.auto_load_transfer = bool(payload["auto_load_transfer"])
        self.bump_state_version()

    def get_node(self, node_id: str) -> dict[str, Any] | None:
        return dict(self.graph.nodes[node_id]) if node_id in self.graph else None

    def set_node_fault(self, node_id: str, faulted: bool) -> bool:
        if faulted:
            self.faulted_nodes.add(node_id)
        else:
            self.faulted_nodes.discard(node_id)
        self.bump_state_version()
        return node_id in self.faulted_nodes

    set_substation_fault = set_node_fault

    def set_peak_load(
        self, load_multiplier: float, auto_load_transfer: bool | None = None
    ) -> tuple[float, bool]:
        self.load_multiplier = round(
            max(MIN_LOAD_MULTIPLIER, min(MAX_LOAD_MULTIPLIER, float(load_multiplier))), 2
        )
        if auto_load_transfer is not None:
            self.auto_load_transfer = bool(auto_load_transfer)
        self.bump_state_version()
        return self.load_multiplier, self.auto_load_transfer

    def reset_state(self, district: str | None = None) -> list[str]:
        """Clear faulted nodes (all or single district) and restore default load & transfer."""
        target = (district or "all").strip().lower()
        cleared: list[str] = []
        for nid in list(self.faulted_nodes):
            if nid not in self.graph:
                self.faulted_nodes.discard(nid)
                continue
            if target == "all" or self.graph.nodes[nid]["district_slug"] == target:
                self.faulted_nodes.discard(nid)
                cleared.append(nid)
        self.load_multiplier = 1.0
        self.auto_load_transfer = True
        self.bump_state_version()
        return cleared

    def reset_state_result(self, district: str | None = None) -> ResetResult:
        """Structured `ResetResult` wrapper around `reset_state`."""
        target = (district or "all").strip().lower()
        cleared = self.reset_state(district=target)
        return ResetResult(
            domain="energy", city_slug=self.city_slug, district=target,
            cleared_items=len(cleared), details={"cleared_node_ids": cleared},
        )

    def _compute_all_state(self) -> dict[str, Any]:
        load_flow = solve_energy_grid(
            self.topology, self.faulted_nodes,
            load_multiplier=self.load_multiplier, auto_load_transfer=self.auto_load_transfer,
        )
        return present_energy_state(self.topology, load_flow, self.faulted_nodes)

    def compute_state(self, district: str = "all", *, district_filter: str | None = None) -> dict[str, Any]:
        """Return memoized citywide grid state or O(1) cached district projection."""
        raw_d = district_filter if district_filter is not None else district
        d_filter = (raw_d or "all").strip().lower()
        if d_filter not in self.valid_districts:
            d_filter = "all"
        full_state = self.get_or_compute_full_state((), self._compute_all_state)
        if d_filter == "all":
            return dict(full_state)
        node_districts = {nid: str(d.get("district_slug") or "") for nid, d in self.graph.nodes(data=True)}
        return dict(
            self.get_or_compute_district_state(
                d_filter, (),
                lambda: filter_energy_state_for_district(full_state, d_filter, node_districts=node_districts),
            )
        )

    def _node_to_ref(self, node_id: str, data: dict[str, Any]) -> EntityRef:
        return EntityRef(
            id=node_id, domain="energy", entity_type=str(data["node_type"]), name=str(data["name"]),
            district_slug=str(data.get("district_slug") or ""), neighborhood=str(data.get("neighborhood") or ""),
            lng=float(data["lng"]), lat=float(data["lat"]),
            metadata={
                "code": str(data.get("code") or ""), "voltage_kv": float(data.get("voltage_kv") or 0.0),
                "capacity_mva": float(data.get("capacity_mva") or 0.0), "faulted": node_id in self.faulted_nodes,
            },
        )

    def _edge_to_ref(self, u: str, v: str, e_data: dict[str, Any]) -> EntityRef:
        lng, lat = midpoint(e_data.get("coordinates"))
        return EntityRef(
            id=str(e_data["id"]), domain="energy", entity_type=str(e_data["edge_type"]), name=str(e_data["name"]),
            district_slug=str(e_data.get("district_slug") or ""), neighborhood=str(e_data.get("corridor") or ""),
            lng=lng, lat=lat,
            metadata={
                "code": str(e_data.get("code") or ""), "voltage_kv": float(e_data.get("voltage_kv") or 0.0),
                "capacity_mva": float(e_data.get("capacity_mva") or 0.0), "source_node_id": u, "target_node_id": v,
            },
        )

    def get_entity(self, entity_id: str) -> EntityRef | None:
        if entity_id in self.graph:
            return self._node_to_ref(entity_id, self.graph.nodes[entity_id])
        pair = self.edges_by_id.get(entity_id)
        return self._edge_to_ref(pair[0], pair[1], self.graph.edges[pair[0], pair[1]]) if pair is not None else None

    def find_entities(
        self, *, entity_type: str | None = None, district: str | None = None,
        name_contains: str | None = None, kind: str | None = None,
        district_slug: str | None = None, name_hints: Sequence[str] | str | None = None,
    ) -> list[EntityRef]:
        """Read-only `EntityQueryPort` lookup across substations, transformers, and lines."""
        raw_kind = (kind or entity_type or "").strip().lower() or None
        target_kind = "main_substation" if raw_kind == "substation" else raw_kind
        raw_dist = (district_slug or district or "").strip().lower()
        target_dist = None if raw_dist in ("", "all") else raw_dist
        hints = _parse_hints(name_hints, name_contains)

        scored: list[tuple[int, str, EntityRef]] = []
        if target_kind in (None, "node", *PILOT_ENERGY_NODE_TYPES):
            for nid, data in self.graph.nodes(data=True):
                if target_kind in PILOT_ENERGY_NODE_TYPES and str(data.get("node_type") or "") != target_kind:
                    continue
                if target_dist and data.get("district_slug") != target_dist:
                    continue
                hay = normalize_tr(f"{data.get('name', '')} {data.get('code', '')} {data.get('neighborhood', '')}")
                rank = _hint_rank(hay, hints)
                if rank is not None:
                    scored.append((rank, str(data.get("name", "")), self._node_to_ref(nid, data)))

        if target_kind in (None, "edge", "line", *PILOT_ENERGY_EDGE_TYPES):
            for u, v, e_data in self.graph.edges(data=True):
                if target_kind in PILOT_ENERGY_EDGE_TYPES and str(e_data.get("edge_type") or "") != target_kind:
                    continue
                if target_dist and e_data.get("district_slug") != target_dist:
                    continue
                hay = normalize_tr(f"{e_data.get('name', '')} {e_data.get('code', '')} {e_data.get('corridor', '')}")
                rank = _hint_rank(hay, hints)
                if rank is not None:
                    scored.append((rank, str(e_data.get("name", "")), self._edge_to_ref(u, v, e_data)))

        scored.sort(key=lambda item: (item[0], item[1]))
        return [ref for _, _, ref in scored]


energy_engines = CityEnginePool(EnergySimulationEngine)
energy_engine = energy_engines.get(DEFAULT_CITY_SLUG)

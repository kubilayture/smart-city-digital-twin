"""Thin TrafficSimulationEngine facade implementing TrafficSpeedPort & EntityQueryPort."""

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
from app.core.simulation.protocols import (
    EducationRushPort,
    EntityRef,
    ResetResult,
    TrafficSpeedContext,
)
from app.core.text import finite_float
from app.modules.traffic.lod import TrafficLodPolicy, traffic_lod_policy
from app.modules.traffic.presenter import (
    edge_to_entity_ref,
    filter_traffic_state_for_district,
    node_to_entity_ref,
    present_full_traffic_state,
    query_traffic_entities,
)
from app.modules.traffic.repository import (
    decode_traffic_state,
    load_traffic_redis_state,
    load_traffic_topology,
    save_traffic_redis_state,
    traffic_redis_key,
)
from app.modules.traffic.schemas import (
    FALLBACK_SPEED_CONTEXT,
    INCIDENT_DEFAULT_CAPACITY_FACTOR,
    INCIDENT_STATUS_MAP,
    MAX_DEMAND_MULTIPLIER,
    MIN_DEMAND_MULTIPLIER,
    TrafficTopology,
)
from app.modules.traffic.solver import compute_baseline_avg_speeds, solve_traffic_flows

logger = logging.getLogger(__name__)

DISTRICT_DISPLAY_NAMES: dict[str, str] = {
    p.slug: p.name for pack in city_registry.list_packs() for p in pack.pilots
}


def _resolve_default_education_rush_port(city_slug: str) -> EducationRushPort | None:
    """Lazy fallback lookup when no `EducationRushPort` was constructor-injected (pre-B4 DI)."""
    try:
        from app.modules.education.engine import education_engines

        return education_engines.get(city_slug)
    except Exception:
        return None


class TrafficSimulationEngine(StateCacheMixin):
    """Facade for BPR traffic congestion, k-shortest diversions, and cross-domain speed port."""

    def __init__(
        self,
        city_slug: str = DEFAULT_CITY_SLUG,
        *,
        education_rush_port: EducationRushPort | None = None,
    ) -> None:
        self.city_slug: str = city_slug
        self.redis_state_key: str = traffic_redis_key(city_slug)
        self.graph: nx.Graph = nx.Graph()
        self.edges_by_id: dict[str, tuple[str, str]] = {}
        self.districts: dict[str, dict[str, Any]] = {}
        self.incidents: dict[str, dict[str, Any]] = {}
        self.demand_multiplier: float = 1.0

        pack = city_registry.get(city_slug)
        self._pilot_slugs: tuple[str, ...] = tuple(p.slug for p in pack.pilots)
        self._default_center: tuple[float, float] = (float(pack.camera.lng), float(pack.camera.lat))
        self.transit_lines: list[dict[str, Any]] = [dict(line) for line in pack.transit_lines]

        self._education_rush_port: EducationRushPort | None = education_rush_port
        self._baseline_avg_speed: dict[str, float] = {}
        self._cached_detour_vh_by_district: dict[str, float] = {}
        self._initialized: bool = False
        self._init_lock = asyncio.Lock()

    def set_education_rush_port(self, port: EducationRushPort | None) -> None:
        """Inject or replace the `EducationRushPort` dependency (DIP)."""
        self._education_rush_port = port
        self.bump_state_version()

    @property
    def valid_districts(self) -> tuple[str, ...]:
        return ("all", *sorted(self.districts.keys())) if self.districts else ("all", *self._pilot_slugs)

    @property
    def is_initialized(self) -> bool:
        return self._initialized

    def bump_state_version(self) -> int:
        self._cached_detour_vh_by_district.clear()
        return super().bump_state_version()

    def load_topology(self, topology: TrafficTopology) -> None:
        """Populate road graph, districts, transit lines, and baselines (DB init & offline tests)."""
        self.districts = dict(topology.districts)
        self.graph = topology.graph
        self.edges_by_id = dict(topology.edges_by_id)
        self.incidents = {k: dict(v) for k, v in topology.initial_incidents.items()}
        self.transit_lines = [dict(line) for line in topology.transit_lines]
        if topology.default_center != (0.0, 0.0):
            self._default_center = topology.default_center
        self.demand_multiplier = 1.0
        self._baseline_avg_speed = compute_baseline_avg_speeds(self.graph, self.valid_districts)
        self._initialized = True
        self.bump_state_version()

    async def initialize(self, session: AsyncSession, force: bool = False) -> None:
        """Load city road graph from PostGIS and restore mutable state from Redis."""
        async with self._init_lock:
            if self._initialized and not force:
                return
            t0 = time.perf_counter()
            self.load_topology(await load_traffic_topology(session, self.city_slug))
            restored = await load_traffic_redis_state(self.city_slug, valid_edge_ids=self.edges_by_id)
            if restored is not None:
                self.incidents, self.demand_multiplier = restored
                self.bump_state_version()
            else:
                await self.sync_state_to_redis()
            logger.info(
                "TrafficSimulationEngine(%s) ready in %.1fms (%d nodes, %d roads, %d incidents).",
                self.city_slug, (time.perf_counter() - t0) * 1000.0,
                self.graph.number_of_nodes(), self.graph.number_of_edges(), len(self.incidents),
            )

    async def sync_state_to_redis(self) -> None:
        await save_traffic_redis_state(self.city_slug, self.incidents, self.demand_multiplier)

    def export_mutable_state(self) -> dict[str, Any]:
        return {"incidents": {k: dict(v) for k, v in self.incidents.items()}, "demand_multiplier": self.demand_multiplier}

    def import_mutable_state(self, payload: dict[str, Any]) -> None:
        self.incidents, self.demand_multiplier = decode_traffic_state(payload, valid_edge_ids=self.edges_by_id)
        self.bump_state_version()

    def get_edge(self, edge_id: str) -> dict[str, Any] | None:
        pair = self.edges_by_id.get(edge_id)
        return dict(self.graph.edges[pair[0], pair[1]]) if pair is not None else None

    def set_incident(
        self, edge_id: str, incident_type: str, capacity_factor: float | None = None,
    ) -> dict[str, Any] | None:
        """Apply or clear a road incident on `edge_id`."""
        if incident_type == "clear":
            self.incidents.pop(edge_id, None)
            self.bump_state_version()
            return None
        default_cf = INCIDENT_DEFAULT_CAPACITY_FACTOR[incident_type]
        cf = max(0.0, min(1.0, default_cf if capacity_factor is None else float(capacity_factor)))
        entry = {"incident_type": incident_type, "capacity_factor": round(cf, 3)}
        self.incidents[edge_id] = entry
        self.bump_state_version()
        return dict(entry)

    def set_road_incident(
        self, edge_id: str, incident_type: str, capacity_factor: float | None = None,
    ) -> dict[str, Any] | None:
        """Alias for `set_incident` preserving interface consistency."""
        return self.set_incident(edge_id, incident_type, capacity_factor)

    def set_demand_multiplier(self, multiplier: float) -> float:
        clamped = round(max(MIN_DEMAND_MULTIPLIER, min(MAX_DEMAND_MULTIPLIER, float(multiplier))), 2)
        self.demand_multiplier = clamped
        self.bump_state_version()
        return clamped

    def reset_state(self, district: str | None = None) -> list[str]:
        """Clear incidents (all or one district) and reset demand to 1.0; return cleared edge IDs."""
        target = (district or "all").strip().lower()
        cleared: list[str] = []
        for eid in list(self.incidents.keys()):
            pair = self.edges_by_id.get(eid)
            if pair is None:
                self.incidents.pop(eid, None)
            elif target == "all" or self.graph.edges[pair[0], pair[1]]["district_slug"] == target:
                self.incidents.pop(eid, None)
                cleared.append(eid)
        self.demand_multiplier = 1.0
        self.bump_state_version()
        return cleared

    def reset_state_result(self, district: str | None = None) -> ResetResult:
        target = (district or "all").strip().lower()
        cleared = self.reset_state(target)
        return ResetResult(
            domain="traffic", city_slug=self.city_slug, district=target,
            cleared_items=len(cleared), details={"cleared_edge_ids": cleared},
        )

    # -- EducationRushPort consumption & TrafficSpeedPort --------------------

    def _read_education_rush_context(self) -> tuple[str, int]:
        port = self._education_rush_port or _resolve_default_education_rush_port(self.city_slug)
        if port is None or not bool(getattr(port, "is_initialized", True)):
            return ("normal", 0)
        mode_fn = getattr(port, "get_rush_hour_mode", None)
        mode = str(mode_fn() if callable(mode_fn) else getattr(port, "rush_hour_mode", "normal"))
        ver_fn = getattr(port, "get_state_version", None)
        ver = int(ver_fn() if callable(ver_fn) else getattr(port, "state_version", 0))
        return (mode, ver)

    def get_speed_context(self, district: str = "all") -> TrafficSpeedContext:
        if not self._initialized or self.graph.number_of_edges() == 0:
            return FALLBACK_SPEED_CONTEXT
        d_key = (district or "all").strip().lower()
        summary = self.compute_state(district=d_key if d_key in self.valid_districts else "all").get("summary") or {}
        avg_speed = finite_float(summary.get("avg_speed_kmh"), 0.0)
        base_speed = finite_float(summary.get("baseline_avg_speed_kmh"), 0.0)
        congestion = finite_float(summary.get("congestion_index"), 45.0)
        if avg_speed > 0.0 and base_speed > 0.0:
            return TrafficSpeedContext(
                speed_factor=round(max(0.45, min(1.15, avg_speed / base_speed)), 3),
                congestion_index=round(congestion, 1),
                avg_speed_kmh=round(avg_speed, 1),
                baseline_speed_kmh=round(base_speed, 1),
            )
        return FALLBACK_SPEED_CONTEXT

    def get_state_version(self) -> int:
        return int(self.state_version)

    # -- EntityQueryPort -----------------------------------------------------

    def get_entity(self, entity_id: str) -> EntityRef | None:
        pair = self.edges_by_id.get(entity_id)
        if pair is not None:
            return edge_to_entity_ref(self.graph.edges[pair[0], pair[1]], self._default_center)
        return node_to_entity_ref(self.graph.nodes[entity_id]) if entity_id in self.graph.nodes else None

    def find_entities(
        self, *, entity_type: str | None = None, district: str | None = None,
        name_contains: str | None = None, kind: str | None = None,
        district_slug: str | None = None, name_hints: Sequence[str] | None = None,
    ) -> list[EntityRef]:
        """Query road segments or intersections without exposing NetworkX internals."""
        return query_traffic_entities(
            self.graph, self._default_center,
            entity_type=entity_type or kind,
            district=district or district_slug,
            name_contains=name_contains,
            name_hints=name_hints,
        )

    # -- State Computation ---------------------------------------------------

    def _compute_full_state(self, rush_mode: str) -> dict[str, Any]:
        flow_res = solve_traffic_flows(
            graph=self.graph, edges_by_id=self.edges_by_id, incidents=self.incidents,
            demand_multiplier=self.demand_multiplier, education_rush_mode=rush_mode,
            default_center=self._default_center,
        )
        full_state, detour_by_dist = present_full_traffic_state(
            city_slug=self.city_slug, demand_multiplier=self.demand_multiplier, graph=self.graph,
            incidents=self.incidents, flow_result=flow_res, baseline_avg_speeds=self._baseline_avg_speed,
            transit_lines=self.transit_lines, default_center=self._default_center,
        )
        self._cached_detour_vh_by_district = detour_by_dist
        return full_state

    def compute_state(self, district: str = "all", district_filter: str | None = None) -> dict[str, Any]:
        """Run BPR flow redistribution & k-shortest diversion with O(1) versioned caching."""
        raw_filter = district_filter if district_filter is not None else district
        d_filter = (raw_filter or "all").strip().lower()
        if d_filter not in self.valid_districts:
            d_filter = "all"
        rush_mode, ed_version = self._read_education_rush_context()
        full_state = self.get_or_compute_full_state((ed_version,), lambda: self._compute_full_state(rush_mode))
        if d_filter == "all":
            return full_state
        return self.get_or_compute_district_state(
            d_filter, (ed_version,),
            lambda: filter_traffic_state_for_district(
                full_state=full_state, district_filter=d_filter,
                baseline_avg_speeds=self._baseline_avg_speed,
                detour_vh_by_district=self._cached_detour_vh_by_district,
            ),
        )


traffic_engines = CityEnginePool(TrafficSimulationEngine)
traffic_engine = traffic_engines.get(DEFAULT_CITY_SLUG)

__all__ = [
    "DISTRICT_DISPLAY_NAMES", "INCIDENT_DEFAULT_CAPACITY_FACTOR", "INCIDENT_STATUS_MAP",
    "MAX_DEMAND_MULTIPLIER", "MIN_DEMAND_MULTIPLIER", "TrafficLodPolicy",
    "TrafficSimulationEngine", "traffic_engine", "traffic_engines", "traffic_lod_policy",
]

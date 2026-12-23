"""In-memory NetworkX BPR Congestion & k-Shortest Route Diversion Engine for İBB Mobilite.

Features:
- Loads pilot district road meshes (Kadıköy, Beşiktaş, Fatih) from PostGIS `infra_nodes` + `infra_edges`
- Runs Bureau of Public Roads (BPR) travel-time/speed congestion calculation + k-shortest-path
  vehicle flow redistribution in <15ms
- Syncs mutable incidents & demand multiplier to Redis key `istanbul:sim:traffic:state`
- Returns full road state, stitched diversion route polylines, gridlocked streets, transit corridors, and KPIs
"""

from __future__ import annotations

import asyncio
import itertools
import json
import logging
import math
import time
from typing import Any

import networkx as nx
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.cities.registry import DEFAULT_CITY_SLUG, city_registry
from app.core.city_pool import CityEnginePool
from app.core.models import District, InfraEdge, InfraNode
from app.core.redis_ws import get_redis
from app.modules.traffic.seed import (
    ISTANBUL_TRANSIT_LINES,
    PILOT_TRAFFIC_EDGE_TYPES,
    PILOT_TRAFFIC_NODE_TYPES,
)

logger = logging.getLogger(__name__)

KEY_TRAFFIC_SIM_STATE = "istanbul:sim:traffic:state"

VALID_DISTRICTS = ("all", "kadikoy", "besiktas", "fatih")
DISTRICT_DISPLAY_NAMES = {
    "kadikoy": "Kadıköy",
    "besiktas": "Beşiktaş",
    "fatih": "Fatih",
}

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
ROUTE_RANK_BIAS = (1.0, 0.55, 0.28)


def _haversine_km(p1: tuple[float, float], p2: tuple[float, float]) -> float:
    lng1, lat1 = math.radians(p1[0]), math.radians(p1[1])
    lng2, lat2 = math.radians(p2[0]), math.radians(p2[1])
    dlat = lat2 - lat1
    dlng = lng2 - lng1
    a = (
        math.sin(dlat / 2.0) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin(dlng / 2.0) ** 2
    )
    return 6371.0 * 2.0 * math.asin(min(1.0, math.sqrt(a)))


def _polyline_length_km(coords: list[list[float]]) -> float:
    if len(coords) < 2:
        return 0.35
    total = 0.0
    for i in range(len(coords) - 1):
        total += _haversine_km(
            (coords[i][0], coords[i][1]), (coords[i + 1][0], coords[i + 1][1])
        )
    return round(max(0.15, total), 3)


def _midpoint(coords: list[list[float]]) -> list[float]:
    if not coords:
        return [29.0, 41.0]
    mid = coords[len(coords) // 2]
    return [round(float(mid[0]), 6), round(float(mid[1]), 6)]


def _bpr_metrics(
    length_km: float,
    free_flow_speed_kmh: float,
    flow_vph: float,
    effective_capacity_vph: float,
) -> tuple[float, float, float, float, float]:
    """Compute BPR (t0_min, vc_ratio, travel_time_min, speed_kmh, delay_min)."""
    v_free = max(MIN_SPEED_KMH, float(free_flow_speed_kmh))
    t0_min = (length_km / v_free) * 60.0
    vc = flow_vph / max(effective_capacity_vph, 1.0)
    vc_clamped = min(vc, 6.0)
    raw_t_min = t0_min * (1.0 + BPR_ALPHA * (vc_clamped ** BPR_BETA))
    speed_kmh = max(MIN_SPEED_KMH, min(v_free, length_km / max(raw_t_min / 60.0, 1e-6)))
    t_min = (length_km / speed_kmh) * 60.0
    delay_min = max(0.0, t_min - t0_min)
    return t0_min, vc, t_min, speed_kmh, delay_min


def _classify_vc_status(vc_ratio: float) -> str:
    if vc_ratio >= 1.05:
        return "gridlock"
    if vc_ratio >= 0.85:
        return "congested"
    if vc_ratio >= 0.65:
        return "moderate"
    return "free"


class TrafficSimulationEngine:
    """Fast in-memory BPR traffic congestion & k-shortest diversion engine."""

    def __init__(self, city_slug: str = DEFAULT_CITY_SLUG) -> None:
        self.city_slug: str = city_slug
        self.redis_state_key: str = f"twin:sim:{city_slug}:traffic:state"
        self.graph: nx.Graph = nx.Graph()
        self.edges_by_id: dict[str, tuple[str, str]] = {}
        self._baseline_avg_speed: dict[str, float] = {}

        # Mutable simulation state (synced to Redis)
        self.incidents: dict[str, dict[str, Any]] = {}
        self.demand_multiplier: float = 1.0

        self._initialized: bool = False
        self._init_lock = asyncio.Lock()

    @property
    def valid_districts(self) -> tuple[str, ...]:
        pack = city_registry.get(self.city_slug)
        return ("all", *[p.slug for p in pack.pilots])

    @property
    def is_initialized(self) -> bool:
        return self._initialized

    async def initialize(self, session: AsyncSession, force: bool = False) -> None:
        """Load pilot traffic road graphs from PostGIS and restore Redis simulation state."""
        async with self._init_lock:
            if self._initialized and not force:
                return

            t0 = time.perf_counter()
            graph = nx.Graph()
            edges_by_id: dict[str, tuple[str, str]] = {}
            incidents: dict[str, dict[str, Any]] = {}

            d_rows = (
                await session.execute(
                    select(District.id, District.slug).where(
                        District.city_slug == self.city_slug
                    )
                )
            ).all()
            district_slug_by_id = {int(r.id): str(r.slug) for r in d_rows}

            # 1. Load pilot intersections (scoped to city_slug)
            node_stmt = select(
                InfraNode.id,
                InfraNode.node_type,
                InfraNode.name,
                InfraNode.district_id,
                InfraNode.status,
                InfraNode.properties,
                func.ST_X(InfraNode.geom).label("lng"),
                func.ST_Y(InfraNode.geom).label("lat"),
            ).where(
                InfraNode.city_slug == self.city_slug,
                InfraNode.domain == "traffic",
                InfraNode.node_type.in_(PILOT_TRAFFIC_NODE_TYPES),
            )
            node_rows = (await session.execute(node_stmt)).all()

            for row in node_rows:
                node_id = str(row.id)
                props = dict(row.properties or {})
                d_slug = str(
                    props.get("district_slug")
                    or district_slug_by_id.get(row.district_id or -1, "unknown")
                )
                neighborhood = str(props.get("neighborhood") or "")

                graph.add_node(
                    node_id,
                    id=node_id,
                    name=row.name,
                    node_type=row.node_type,
                    district_slug=d_slug,
                    neighborhood=neighborhood,
                    lng=round(float(row.lng), 6),
                    lat=round(float(row.lat), 6),
                    properties=props,
                )

            # 2. Load pilot road segments
            edge_stmt = select(
                InfraEdge.id,
                InfraEdge.edge_type,
                InfraEdge.name,
                InfraEdge.source_node_id,
                InfraEdge.target_node_id,
                InfraEdge.capacity,
                InfraEdge.current_load,
                InfraEdge.status,
                InfraEdge.properties,
                func.ST_AsGeoJSON(InfraEdge.geom).label("geojson"),
            ).where(
                InfraEdge.city_slug == self.city_slug,
                InfraEdge.domain == "traffic",
                InfraEdge.edge_type.in_(PILOT_TRAFFIC_EDGE_TYPES),
            )
            edge_rows = (await session.execute(edge_stmt)).all()

            for row in edge_rows:
                if row.source_node_id is None or row.target_node_id is None:
                    continue
                src_id = str(row.source_node_id)
                dst_id = str(row.target_node_id)
                if src_id not in graph or dst_id not in graph:
                    continue

                edge_id = str(row.id)
                props = dict(row.properties or {})
                geom_obj = json.loads(row.geojson)
                coords: list[list[float]] = [
                    [round(float(c[0]), 6), round(float(c[1]), 6)]
                    for c in geom_obj.get("coordinates", [])
                ]

                d_slug = str(
                    props.get("district_slug") or graph.nodes[src_id]["district_slug"]
                )
                neighborhood = str(
                    props.get("neighborhood") or graph.nodes[src_id]["neighborhood"]
                )
                road_name = str(props.get("road_name") or row.name)
                road_class = str(props.get("road_class") or row.edge_type)
                lanes = int(props.get("lanes") or (4 if road_class == "highway" else 2))
                capacity_vph = float(props.get("capacity_vph") or row.capacity or 1800.0)
                base_flow_vph = float(props.get("base_flow_vph") or row.current_load or 1100.0)
                free_flow_speed_kmh = float(
                    props.get(
                        "free_flow_speed_kmh",
                        80.0 if road_class == "highway" else (55.0 if road_class == "arterial" else 42.0),
                    )
                )
                length_km = float(props.get("length_km") or _polyline_length_km(coords))

                # Restore DB-level incident status if persisted
                if row.status in ("closed", "closure", "roadwork", "accident"):
                    inc_type = "closure" if row.status in ("closed", "closure") else row.status
                    default_cf = INCIDENT_DEFAULT_CAPACITY_FACTOR[inc_type]
                    cf = float(props.get("capacity_factor", default_cf))
                    incidents[edge_id] = {
                        "incident_type": inc_type,
                        "capacity_factor": max(0.0, min(1.0, cf)),
                    }

                graph.add_edge(
                    src_id,
                    dst_id,
                    id=edge_id,
                    edge_id=edge_id,
                    name=road_name,
                    road_name=road_name,
                    road_class=road_class,
                    lanes=lanes,
                    source_node_id=src_id,
                    target_node_id=dst_id,
                    district_slug=d_slug,
                    neighborhood=neighborhood,
                    length_km=round(length_km, 3),
                    capacity_vph=round(capacity_vph, 1),
                    base_flow_vph=round(base_flow_vph, 1),
                    free_flow_speed_kmh=round(free_flow_speed_kmh, 1),
                    coordinates=coords,
                    properties=props,
                )
                edges_by_id[edge_id] = (src_id, dst_id)

            self.graph = graph
            self.edges_by_id = edges_by_id
            self.incidents = incidents
            self.demand_multiplier = 1.0
            self._precompute_baselines()

            await self._load_or_sync_redis_state()

            self._initialized = True
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            logger.info(
                "TrafficSimulationEngine initialized in %.1fms (%d intersections, %d roads, %d active incidents).",
                elapsed_ms,
                self.graph.number_of_nodes(),
                self.graph.number_of_edges(),
                len(self.incidents),
            )

    def _precompute_baselines(self) -> None:
        """Cache baseline average speeds (demand=1.0, zero incidents) per district filter."""
        baselines: dict[str, float] = {}
        for d_filter in self.valid_districts:
            weighted_speed_sum = 0.0
            weight_sum = 0.0
            for _, _, e_data in self.graph.edges(data=True):
                if d_filter != "all" and e_data["district_slug"] != d_filter:
                    continue
                _, _, _, speed_kmh, _ = _bpr_metrics(
                    e_data["length_km"],
                    e_data["free_flow_speed_kmh"],
                    e_data["base_flow_vph"],
                    e_data["capacity_vph"],
                )
                w = e_data["length_km"]
                weighted_speed_sum += speed_kmh * w
                weight_sum += w
            baselines[d_filter] = round(weighted_speed_sum / weight_sum, 1) if weight_sum > 0 else 0.0
        self._baseline_avg_speed = baselines

    async def _load_or_sync_redis_state(self) -> None:
        """Restore valid traffic simulation state from Redis, or seed Redis from current state."""
        try:
            raw = await get_redis().get(self.redis_state_key)
            if raw:
                saved = json.loads(raw)
                saved_inc = saved.get("incidents", {})
                if isinstance(saved_inc, dict):
                    restored: dict[str, dict[str, Any]] = {}
                    for eid, meta in saved_inc.items():
                        eid_s = str(eid)
                        if eid_s not in self.edges_by_id or not isinstance(meta, dict):
                            continue
                        inc_type = str(meta.get("incident_type", "roadwork"))
                        if inc_type not in INCIDENT_DEFAULT_CAPACITY_FACTOR:
                            continue
                        cf = float(
                            meta.get(
                                "capacity_factor",
                                INCIDENT_DEFAULT_CAPACITY_FACTOR[inc_type],
                            )
                        )
                        restored[eid_s] = {
                            "incident_type": inc_type,
                            "capacity_factor": round(max(0.0, min(1.0, cf)), 3),
                        }
                    self.incidents = restored
                if "demand_multiplier" in saved:
                    self.demand_multiplier = round(
                        max(
                            MIN_DEMAND_MULTIPLIER,
                            min(MAX_DEMAND_MULTIPLIER, float(saved["demand_multiplier"])),
                        ),
                        2,
                    )
                return
        except Exception as exc:
            logger.debug("Could not read traffic sim state from Redis: %s", exc)

        await self.sync_state_to_redis()

    async def sync_state_to_redis(self) -> None:
        """Persist current incidents & demand multiplier to Redis `istanbul:sim:traffic:state`."""
        payload = {
            "incidents": self.incidents,
            "demand_multiplier": self.demand_multiplier,
        }
        try:
            await get_redis().set(self.redis_state_key, json.dumps(payload))
        except Exception as exc:
            logger.warning("Failed to sync traffic simulation state to Redis: %s", exc)

    def get_edge(self, edge_id: str) -> dict[str, Any] | None:
        pair = self.edges_by_id.get(edge_id)
        if pair is None:
            return None
        return dict(self.graph.edges[pair[0], pair[1]])

    def set_incident(
        self,
        edge_id: str,
        incident_type: str,
        capacity_factor: float | None = None,
    ) -> dict[str, Any] | None:
        """Apply or clear a road incident on `edge_id`."""
        if incident_type == "clear":
            self.incidents.pop(edge_id, None)
            return None

        default_cf = INCIDENT_DEFAULT_CAPACITY_FACTOR[incident_type]
        cf = default_cf if capacity_factor is None else float(capacity_factor)
        if incident_type == "closure":
            cf = 0.0 if capacity_factor is None else max(0.0, min(1.0, cf))
        else:
            cf = max(0.0, min(1.0, cf))
        entry = {
            "incident_type": incident_type,
            "capacity_factor": round(cf, 3),
        }
        self.incidents[edge_id] = entry
        return entry

    def set_demand_multiplier(self, multiplier: float) -> float:
        clamped = round(
            max(MIN_DEMAND_MULTIPLIER, min(MAX_DEMAND_MULTIPLIER, float(multiplier))),
            2,
        )
        self.demand_multiplier = clamped
        return clamped

    def reset_state(self, district: str | None = None) -> list[str]:
        """Clear incidents (all or single district) and reset demand_multiplier to 1.0.

        Returns list of cleared edge_ids.
        """
        target_district = (district or "all").strip().lower()
        cleared: list[str] = []

        for eid in list(self.incidents.keys()):
            pair = self.edges_by_id.get(eid)
            if pair is None:
                self.incidents.pop(eid, None)
                continue
            edge_district = self.graph.edges[pair[0], pair[1]]["district_slug"]
            if target_district == "all" or edge_district == target_district:
                self.incidents.pop(eid, None)
                cleared.append(eid)

        self.demand_multiplier = 1.0
        return cleared

    def _stitch_path_coordinates(self, path_nodes: list[str]) -> list[list[float]]:
        """Stitch multi-vertex edge coordinates continuously along `path_nodes`."""
        stitched: list[list[float]] = []
        for i in range(len(path_nodes) - 1):
            u, v = path_nodes[i], path_nodes[i + 1]
            e_data = self.graph.edges[u, v]
            coords: list[list[float]] = e_data["coordinates"]
            if not coords:
                u_n = self.graph.nodes[u]
                v_n = self.graph.nodes[v]
                seg = [[u_n["lng"], u_n["lat"]], [v_n["lng"], v_n["lat"]]]
            elif e_data["source_node_id"] == u:
                seg = list(coords)
            else:
                seg = list(reversed(coords))

            if stitched:
                stitched.extend(seg[1:])
            else:
                stitched.extend(seg)
        return stitched

    def compute_state(self, district: str = "all") -> dict[str, Any]:
        """Run BPR flow redistribution & k-shortest route diversion and return API payload."""
        district_filter = (district or "all").strip().lower()
        if district_filter not in self.valid_districts:
            district_filter = "all"

        # 1. Initialize baseline scaled flows & effective capacities on all edges
        edge_flow: dict[str, float] = {}
        edge_diverted: dict[str, float] = {}
        edge_eff_cap: dict[str, float] = {}
        edge_original_flow: dict[str, float] = {}
        edge_t0: dict[str, float] = {}

        # Couple active Education school-shuttle rush hour (+8% effective road demand)
        effective_demand_mult = self.demand_multiplier
        try:
            from app.modules.education.engine import education_engines
            ed_eng = education_engines.get(self.city_slug)
            if ed_eng.is_initialized and ed_eng.rush_hour_mode != "normal":
                effective_demand_mult = round(effective_demand_mult * 1.08, 3)
        except Exception:
            pass

        for _, _, e_data in self.graph.edges(data=True):
            eid = e_data["id"]
            init_flow = float(e_data["base_flow_vph"]) * effective_demand_mult
            edge_original_flow[eid] = init_flow
            edge_diverted[eid] = 0.0
            edge_t0[eid] = (float(e_data["length_km"]) / max(float(e_data["free_flow_speed_kmh"]), MIN_SPEED_KMH)) * 60.0

            inc = self.incidents.get(eid)
            if inc is not None:
                cf = float(inc["capacity_factor"])
                eff_cap = float(e_data["capacity_vph"]) * cf
                edge_eff_cap[eid] = eff_cap
                edge_flow[eid] = min(init_flow, eff_cap) if cf > 0.0 else 0.0
            else:
                edge_eff_cap[eid] = float(e_data["capacity_vph"])
                edge_flow[eid] = init_flow

        # 2. Redistribute displaced vehicles from every incident edge via k-shortest alternative paths
        raw_diversions: list[dict[str, Any]] = []
        incident_stats: dict[str, dict[str, Any]] = {}

        for inc_eid, inc_meta in self.incidents.items():
            pair = self.edges_by_id.get(inc_eid)
            if pair is None:
                continue
            u, v = pair
            inc_edge = self.graph.edges[u, v]
            cf = float(inc_meta["capacity_factor"])
            init_flow = edge_original_flow[inc_eid]
            eff_cap = edge_eff_cap[inc_eid]
            passable_flow = min(init_flow, eff_cap) if cf > 0.0 else 0.0
            displaced_vph = max(0.0, init_flow - passable_flow)

            # Build temporary routing graph excluding closed edges & the incident edge itself
            routing_g = nx.Graph()
            for a, b, e_data in self.graph.edges(data=True):
                eid = e_data["id"]
                if eid == inc_eid:
                    continue
                other_inc = self.incidents.get(eid)
                if other_inc is not None and float(other_inc["capacity_factor"]) <= 0.0:
                    continue

                cur_cap = max(edge_eff_cap[eid], 1.0)
                _, _, cur_t_min, _, _ = _bpr_metrics(
                    e_data["length_km"],
                    e_data["free_flow_speed_kmh"],
                    edge_flow[eid],
                    cur_cap,
                )
                weight = max(0.05, cur_t_min)
                if other_inc is not None:
                    # Heavily penalize routing through another partial incident (roadwork/accident)
                    weight *= 8.0 / max(float(other_inc["capacity_factor"]), 0.08)

                routing_g.add_edge(a, b, weight=weight, edge_id=eid)

            alt_paths: list[tuple[list[str], float]] = []
            if displaced_vph > 0.0 and u in routing_g and v in routing_g:
                try:
                    path_gen = nx.shortest_simple_paths(routing_g, u, v, weight="weight")
                    for path in itertools.islice(path_gen, K_ALTERNATIVE_ROUTES):
                        path_cost = sum(
                            float(routing_g.edges[path[i], path[i + 1]]["weight"])
                            for i in range(len(path) - 1)
                        )
                        alt_paths.append((path, max(0.1, path_cost)))
                except (nx.NetworkXNoPath, nx.NodeNotFound):
                    alt_paths = []

            diversion_count = len(alt_paths)
            if alt_paths and displaced_vph > 0.0:
                min_cost = min(c for _, c in alt_paths)
                raw_weights: list[float] = []
                for idx, (_, cost) in enumerate(alt_paths):
                    rank_bias = ROUTE_RANK_BIAS[idx] if idx < len(ROUTE_RANK_BIAS) else 0.15
                    raw_weights.append(rank_bias * ((min_cost / cost) ** 1.5))
                w_sum = sum(raw_weights) or 1.0

                for idx, ((path, _), rw) in enumerate(zip(alt_paths, raw_weights)):
                    share = rw / w_sum
                    route_vph = displaced_vph * share
                    path_edge_ids: list[str] = []
                    streets: list[str] = []
                    base_route_t0 = 0.0
                    route_len_km = 0.0

                    for i in range(len(path) - 1):
                        e_data = self.graph.edges[path[i], path[i + 1]]
                        peid = e_data["id"]
                        edge_flow[peid] += route_vph
                        edge_diverted[peid] += route_vph
                        path_edge_ids.append(peid)
                        if not streets or streets[-1] != e_data["road_name"]:
                            streets.append(e_data["road_name"])
                        base_route_t0 += edge_t0[peid]
                        route_len_km += float(e_data["length_km"])

                    raw_diversions.append(
                        {
                            "id": f"{inc_eid}_alt_{idx + 1}",
                            "incident_edge_id": inc_eid,
                            "incident_road_name": inc_edge["road_name"],
                            "district_slug": inc_edge["district_slug"],
                            "rank": idx + 1,
                            "share_pct": round(share * 100.0, 1),
                            "diverted_vph": round(route_vph, 0),
                            "edge_ids": path_edge_ids,
                            "streets": streets,
                            "length_km": round(route_len_km, 2),
                            "detour_base_overhead_min": max(0.0, base_route_t0 - edge_t0[inc_eid]),
                            "coordinates": self._stitch_path_coordinates(path),
                        }
                    )

            inc_mid = _midpoint(inc_edge["coordinates"])
            incident_stats[inc_eid] = {
                "edge_id": inc_eid,
                "road_name": inc_edge["road_name"],
                "road_class": inc_edge["road_class"],
                "district_slug": inc_edge["district_slug"],
                "neighborhood": inc_edge["neighborhood"],
                "incident_type": inc_meta["incident_type"],
                "capacity_factor": cf,
                "original_flow_vph": round(init_flow, 0),
                "passable_flow_vph": round(passable_flow, 0),
                "displaced_vph": round(displaced_vph, 0),
                "diversion_count": diversion_count,
                "lng": inc_mid[0],
                "lat": inc_mid[1],
                "center": inc_mid,
                "coordinates": inc_edge["coordinates"],
            }

        # 3. Compute final BPR travel time, speed, v/c ratio, and status for all edges
        final_t_min: dict[str, float] = {}
        final_vc: dict[str, float] = {}
        final_status: dict[str, str] = {}
        edges_out: list[dict[str, Any]] = []
        gridlocked_streets: list[dict[str, Any]] = []

        # Track node worst status for visual intersection coloring
        node_worst_rank: dict[str, int] = {n: 0 for n in self.graph.nodes}
        status_to_node_rank = {
            "free": 0,
            "moderate": 0,
            "congested": 1,
            "gridlock": 2,
            "accident": 3,
            "roadwork": 3,
            "closed": 3,
        }
        rank_to_node_status = {0: "normal", 1: "congested", 2: "gridlock", 3: "incident"}

        gridlocked_roads_count = 0
        congested_roads_count = 0
        speed_weighted_sum = 0.0
        free_speed_weighted_sum = 0.0
        vc_weighted_sum = 0.0
        open_length_sum = 0.0
        edge_delay_vh = 0.0

        for u, v, e_data in self.graph.edges(data=True):
            eid = e_data["id"]
            d_slug = e_data["district_slug"]
            inc = self.incidents.get(eid)
            flow = edge_flow[eid]
            diverted = edge_diverted[eid]
            cap = float(e_data["capacity_vph"])
            eff_cap = edge_eff_cap[eid]
            length_km = float(e_data["length_km"])
            v_free = float(e_data["free_flow_speed_kmh"])
            t0_min = edge_t0[eid]

            if inc is not None:
                inc_type = inc["incident_type"]
                cf = float(inc["capacity_factor"])
                e_status = INCIDENT_STATUS_MAP[inc_type]
                if cf <= 0.0:
                    vc = 0.0
                    speed_kmh = 0.0
                    t_min = 0.0
                    delay_min = 0.0
                else:
                    # Partial bottleneck (roadwork/accident): bottleneck queue degrades speed sharply
                    _, _, t_min_bpr, speed_bpr, _ = _bpr_metrics(
                        length_km, v_free, edge_original_flow[eid], eff_cap
                    )
                    speed_cap = max(MIN_SPEED_KMH, v_free * max(0.22, cf * 1.15))
                    speed_kmh = round(min(speed_bpr, speed_cap), 1)
                    t_min = (length_km / max(speed_kmh, MIN_SPEED_KMH)) * 60.0
                    delay_min = max(0.0, t_min - t0_min)
                    vc = flow / max(eff_cap, 1.0)
            else:
                inc_type = None
                cf = 1.0
                _, vc, t_min, speed_kmh, delay_min = _bpr_metrics(
                    length_km, v_free, flow, eff_cap
                )
                e_status = _classify_vc_status(vc)

            final_t_min[eid] = t_min
            final_vc[eid] = vc
            final_status[eid] = e_status

            n_rank = status_to_node_rank.get(e_status, 0)
            if n_rank > node_worst_rank[u]:
                node_worst_rank[u] = n_rank
            if n_rank > node_worst_rank[v]:
                node_worst_rank[v] = n_rank

            if district_filter != "all" and d_slug != district_filter:
                continue

            if e_status == "gridlock":
                gridlocked_roads_count += 1
            elif e_status == "congested":
                congested_roads_count += 1

            if e_status != "closed":
                speed_weighted_sum += speed_kmh * length_km
                free_speed_weighted_sum += v_free * length_km
                vc_weighted_sum += min(vc, 2.0) * length_km
                open_length_sum += length_km
                edge_delay_vh += (flow * delay_min) / 60.0

            edge_item = {
                "id": eid,
                "name": e_data["road_name"],
                "road_name": e_data["road_name"],
                "road_class": e_data["road_class"],
                "lanes": e_data["lanes"],
                "source_node_id": e_data["source_node_id"],
                "target_node_id": e_data["target_node_id"],
                "district_slug": d_slug,
                "neighborhood": e_data["neighborhood"],
                "length_km": round(length_km, 2),
                "capacity_vph": round(cap, 0),
                "effective_capacity_vph": round(eff_cap, 0),
                "base_flow_vph": round(float(e_data["base_flow_vph"]), 0),
                "current_flow_vph": round(flow, 0),
                "diverted_added_vph": round(diverted, 0),
                "free_flow_speed_kmh": round(v_free, 1),
                "current_speed_kmh": round(speed_kmh, 1),
                "free_flow_time_min": round(t0_min, 2),
                "travel_time_min": round(t_min, 2),
                "delay_min": round(delay_min, 2),
                "vc_ratio": round(vc, 2),
                "status": e_status,
                "incident_type": inc_type,
                "capacity_factor": cf,
                "coordinates": e_data["coordinates"],
            }
            edges_out.append(edge_item)

            if e_status == "gridlock" or (diverted > 100.0 and e_status == "congested"):
                gs_mid = _midpoint(e_data["coordinates"])
                gridlocked_streets.append(
                    {
                        "edge_id": eid,
                        "road_name": e_data["road_name"],
                        "road_class": e_data["road_class"],
                        "district_slug": d_slug,
                        "neighborhood": e_data["neighborhood"],
                        "vc_ratio": round(vc, 2),
                        "current_flow_vph": round(flow, 0),
                        "capacity_vph": round(cap, 0),
                        "diverted_added_vph": round(diverted, 0),
                        "current_speed_kmh": round(speed_kmh, 1),
                        "free_flow_speed_kmh": round(v_free, 1),
                        "delay_min": round(delay_min, 2),
                        "status": e_status,
                        "lng": gs_mid[0],
                        "lat": gs_mid[1],
                        "center": gs_mid,
                    }
                )

        gridlocked_streets.sort(key=lambda s: (-s["vc_ratio"], -s["diverted_added_vph"]))

        # 4. Finalize diversion routes with congested travel times & extra delay
        diversion_routes: list[dict[str, Any]] = []
        detour_overhead_vh = 0.0
        for r in raw_diversions:
            if district_filter != "all" and r["district_slug"] != district_filter:
                continue
            route_t_min = sum(final_t_min.get(peid, 0.0) for peid in r["edge_ids"])
            orig_t0 = edge_t0.get(r["incident_edge_id"], 1.0)
            extra_delay = max(0.3, route_t_min - orig_t0)
            max_vc = max((final_vc.get(peid, 0.0) for peid in r["edge_ids"]), default=0.0)
            detour_overhead_vh += (r["diverted_vph"] * r["detour_base_overhead_min"]) / 60.0

            diversion_routes.append(
                {
                    "id": r["id"],
                    "incident_edge_id": r["incident_edge_id"],
                    "incident_road_name": r["incident_road_name"],
                    "district_slug": r["district_slug"],
                    "rank": r["rank"],
                    "route_rank": r["rank"],
                    "share_pct": r["share_pct"],
                    "diverted_vph": r["diverted_vph"],
                    "extra_delay_min": round(extra_delay, 1),
                    "travel_time_min": round(route_t_min, 1),
                    "length_km": r["length_km"],
                    "max_vc_ratio": round(max_vc, 2),
                    "streets": r["streets"],
                    "edge_ids": r["edge_ids"],
                    "coordinates": r["coordinates"],
                }
            )

        # 5. Filter active incidents & serialize nodes
        active_incidents = [
            inc
            for inc in incident_stats.values()
            if district_filter == "all" or inc["district_slug"] == district_filter
        ]
        active_incidents.sort(key=lambda i: (-i["displaced_vph"], i["road_name"]))

        nodes_out: list[dict[str, Any]] = []
        for node_id, data in self.graph.nodes(data=True):
            if district_filter != "all" and data["district_slug"] != district_filter:
                continue
            nodes_out.append(
                {
                    "id": node_id,
                    "name": data["name"],
                    "node_type": data["node_type"],
                    "district_slug": data["district_slug"],
                    "neighborhood": data["neighborhood"],
                    "lng": data["lng"],
                    "lat": data["lat"],
                    "degree": int(self.graph.degree(node_id)),
                    "status": rank_to_node_status.get(node_worst_rank.get(node_id, 0), "normal"),
                    "properties": dict(data["properties"]),
                }
            )

        # 6. Compute summary KPIs
        avg_speed_kmh = (
            round(speed_weighted_sum / open_length_sum, 1) if open_length_sum > 0 else 0.0
        )
        avg_free_speed = (
            free_speed_weighted_sum / open_length_sum if open_length_sum > 0 else 50.0
        )
        avg_vc = vc_weighted_sum / open_length_sum if open_length_sum > 0 else 0.0

        vc_component = min(1.0, avg_vc / 1.15) * 65.0
        speed_drop_component = max(0.0, 1.0 - (avg_speed_kmh / max(avg_free_speed, 1.0))) * 35.0
        incident_bonus = min(15.0, len(active_incidents) * 4.5)
        congestion_index = round(
            min(100.0, max(0.0, vc_component + speed_drop_component + incident_bonus)),
            1,
        )

        diverted_vehicles_vph = int(round(sum(i["displaced_vph"] for i in active_incidents)))
        affected_nhs = {
            (i["district_slug"], i["neighborhood"]) for i in active_incidents
        } | {
            (s["district_slug"], s["neighborhood"]) for s in gridlocked_streets
        }

        summary = {
            "total_roads": len(edges_out),
            "active_incidents_count": len(active_incidents),
            "gridlocked_roads_count": gridlocked_roads_count,
            "congested_roads_count": congested_roads_count,
            "diverted_vehicles_vph": diverted_vehicles_vph,
            "avg_speed_kmh": avg_speed_kmh,
            "baseline_avg_speed_kmh": self._baseline_avg_speed.get(district_filter, avg_speed_kmh),
            "congestion_index": congestion_index,
            "total_delay_vehicle_hours": round(edge_delay_vh + detour_overhead_vh, 1),
            "affected_neighborhoods_count": len(affected_nhs),
        }

        return {
            "district": district_filter,
            "demand_multiplier": self.demand_multiplier,
            "nodes": nodes_out,
            "edges": edges_out,
            "transit_lines": city_registry.get(self.city_slug).transit_lines or ISTANBUL_TRANSIT_LINES,
            "active_incidents": active_incidents,
            "diversion_routes": diversion_routes,
            "gridlocked_streets": gridlocked_streets,
            "summary": summary,
        }


traffic_engines = CityEnginePool(TrafficSimulationEngine)
traffic_engine = traffic_engines.get(DEFAULT_CITY_SLUG)

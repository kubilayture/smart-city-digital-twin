"""In-memory NetworkX Hydraulic Graph Simulation Engine for Istanbul (İSKİ) Water Digital Twin.

Features:
- Loads pilot district hydraulic DAGs (Kadıköy, Beşiktaş, Fatih) from PostGIS `infra_nodes` + `infra_edges`
- Runs max-pressure hydraulic propagation in <5ms (handling valve throttling, closures, pipe bursts, and backup loops)
- Syncs mutable valve/burst state to Redis key `istanbul:sim:water:state`
- Computes affected neighborhoods (with PostGIS polygon GeoJSON), affected streets, affected facilities, and summary KPIs
"""

from __future__ import annotations

import asyncio
import heapq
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
from app.core.models import District, Facility, InfraEdge, InfraNode, Neighborhood
from app.core.redis_ws import get_redis
from app.core.state_cache import StateCacheMixin

logger = logging.getLogger(__name__)

KEY_WATER_SIM_STATE = "istanbul:sim:water:state"

PILOT_NODE_TYPES = ("reservoir", "pump", "main_valve", "zone_valve", "junction")
PILOT_EDGE_TYPES = ("transmission", "distribution", "street_feeder")
VALVE_NODE_TYPES = ("main_valve", "zone_valve")
SOURCE_NODE_TYPES = ("reservoir", "pump")
VALID_DISTRICTS = ("all", "kadikoy", "besiktas", "fatih")

DISTRICT_DISPLAY_NAMES = {
    "kadikoy": "Kadıköy",
    "besiktas": "Beşiktaş",
    "fatih": "Fatih",
}


def _haversine_km(p1: tuple[float, float], p2: tuple[float, float]) -> float:
    """Great-circle distance in km between two (lng, lat) points."""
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
        return 0.25
    total = 0.0
    for i in range(len(coords) - 1):
        total += _haversine_km(
            (coords[i][0], coords[i][1]), (coords[i + 1][0], coords[i + 1][1])
        )
    return max(0.05, total)


def _compute_friction_loss(length_km: float, diameter_mm: int, edge_type: str) -> float:
    """Compute realistic hydraulic head loss (bar) along a pipe segment."""
    if edge_type == "transmission" or diameter_mm >= 800:
        return round(max(0.12, min(0.38, 0.10 + length_km * 0.14)), 3)
    if edge_type == "distribution" or diameter_mm >= 400:
        return round(max(0.18, min(0.52, 0.16 + length_km * 0.24)), 3)
    return round(max(0.20, min(0.58, 0.20 + length_km * 0.28)), 3)


def _classify_pressure(pressure_bar: float) -> str:
    if pressure_bar < 0.5:
        return "no_water"
    if pressure_bar < 2.5:
        return "low_pressure"
    return "normal"


class WaterSimulationEngine(StateCacheMixin):
    """Fast in-memory hydraulic simulation engine backed by PostGIS topology & Redis state."""

    def __init__(self, city_slug: str = DEFAULT_CITY_SLUG) -> None:
        self.city_slug: str = city_slug
        self.redis_state_key: str = f"twin:sim:{city_slug}:water:state"
        self.graph: nx.DiGraph = nx.DiGraph()
        self.edges_by_id: dict[str, tuple[str, str]] = {}
        self.districts: dict[str, dict[str, Any]] = {}
        self.district_names: dict[str, str] = {}
        self.neighborhoods: dict[tuple[str, str], dict[str, Any]] = {}
        self.facilities: list[dict[str, Any]] = []

        # Mutable simulation state
        self.valve_open_ratios: dict[str, float] = {}
        self.burst_edges: set[str] = set()

        # Per-edge accounting cached alongside full state for O(N) district filtering
        self._last_edge_losses: dict[str, float] = {}
        self._last_affected_edge_ids: set[str] = set()

        self._initialized: bool = False
        self._init_lock = asyncio.Lock()

    @property
    def valid_districts(self) -> tuple[str, ...]:
        if self.districts:
            return ("all", *sorted(self.districts.keys()))
        pack = city_registry.get(self.city_slug)
        return ("all", *[p.slug for p in pack.pilots])

    @property
    def is_initialized(self) -> bool:
        return self._initialized

    async def initialize(self, session: AsyncSession, force: bool = False) -> None:
        """Load hydraulic graph, neighborhood polygons, and linked facilities from PostGIS."""
        async with self._init_lock:
            if self._initialized and not force:
                return

            t0 = time.perf_counter()
            graph = nx.DiGraph()
            edges_by_id: dict[str, tuple[str, str]] = {}
            valve_open_ratios: dict[str, float] = {}
            burst_edges: set[str] = set()

            # 1. Load districts map (scoped to city_slug — unlocks ALL city districts)
            d_rows = (
                await session.execute(
                    select(
                        District.id,
                        District.slug,
                        District.name,
                        District.population,
                        District.center_lng,
                        District.center_lat,
                    ).where(District.city_slug == self.city_slug)
                )
            ).all()
            district_slug_by_id: dict[int, str] = {}
            districts: dict[str, dict[str, Any]] = {}
            district_names: dict[str, str] = {}
            for r in d_rows:
                slug = str(r.slug).strip().lower()
                name = str(r.name)
                district_slug_by_id[int(r.id)] = slug
                district_names[slug] = name
                districts[slug] = {
                    "id": int(r.id),
                    "slug": slug,
                    "name": name,
                    "population": int(r.population or 0),
                    "center_lng": float(r.center_lng or 0.0),
                    "center_lat": float(r.center_lat or 0.0),
                }

            # 2. Load pilot water nodes (scoped to city_slug)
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
                InfraNode.domain == "water",
                InfraNode.node_type.in_(PILOT_NODE_TYPES),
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
                base_pressure = float(
                    props.get(
                        "base_pressure_bar",
                        5.8 if row.node_type == "reservoir" else (5.6 if row.node_type == "pump" else 0.0),
                    )
                )

                open_ratio = 1.0
                if row.node_type in VALVE_NODE_TYPES:
                    if row.status == "closed":
                        open_ratio = 0.0
                    else:
                        open_ratio = float(props.get("open_ratio", 1.0))
                    open_ratio = max(0.0, min(1.0, open_ratio))
                    valve_open_ratios[node_id] = open_ratio

                graph.add_node(
                    node_id,
                    id=node_id,
                    name=row.name,
                    node_type=row.node_type,
                    district_slug=d_slug,
                    neighborhood=neighborhood,
                    lng=round(float(row.lng), 6),
                    lat=round(float(row.lat), 6),
                    base_pressure_bar=base_pressure,
                    properties=props,
                )

            # 3. Load pilot water edges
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
                InfraEdge.domain == "water",
                InfraEdge.edge_type.in_(PILOT_EDGE_TYPES),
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
                    props.get("district_slug") or graph.nodes[dst_id]["district_slug"]
                )
                neighborhood = str(
                    props.get("neighborhood") or graph.nodes[dst_id]["neighborhood"]
                )
                street_name = str(props.get("street_name") or row.name)
                diameter_mm = int(props.get("diameter_mm") or 350)
                base_flow_ls = float(props.get("base_flow_ls") or row.current_load or 120.0)
                is_backup = bool(props.get("is_backup", False))
                length_km = _polyline_length_km(coords)
                friction_loss = _compute_friction_loss(length_km, diameter_mm, row.edge_type)

                if row.status == "burst":
                    burst_edges.add(edge_id)

                graph.add_edge(
                    src_id,
                    dst_id,
                    id=edge_id,
                    name=row.name,
                    street_name=street_name,
                    edge_type=row.edge_type,
                    diameter_mm=diameter_mm,
                    source_node_id=src_id,
                    target_node_id=dst_id,
                    district_slug=d_slug,
                    neighborhood=neighborhood,
                    base_flow_ls=base_flow_ls,
                    is_backup=is_backup,
                    length_km=round(length_km, 3),
                    friction_loss_bar=friction_loss,
                    coordinates=coords,
                    properties=props,
                )
                edges_by_id[edge_id] = (src_id, dst_id)

            # 4. Load ALL city neighborhoods (using fast LOD1 polygon fallback to geom)
            nh_geom_expr = func.coalesce(Neighborhood.geom_lod1, Neighborhood.geom)
            n_stmt = (
                select(
                    Neighborhood.id,
                    Neighborhood.district_id,
                    Neighborhood.name,
                    Neighborhood.population,
                    func.ST_AsGeoJSON(nh_geom_expr, 5).label("geojson"),
                )
                .where(
                    Neighborhood.city_slug == self.city_slug,
                )
            )
            n_rows = (await session.execute(n_stmt)).all()
            neighborhoods: dict[tuple[str, str], dict[str, Any]] = {}
            for row in n_rows:
                d_slug = district_slug_by_id.get(int(row.district_id), "")
                if not d_slug:
                    continue
                neighborhoods[(d_slug, row.name)] = {
                    "id": int(row.id),
                    "district_slug": d_slug,
                    "name": row.name,
                    "population": int(row.population or 0),
                    "geometry": json.loads(row.geojson),
                }

            # 5. Load facilities linked to water nodes
            f_stmt = select(
                Facility.id,
                Facility.domain,
                Facility.facility_type,
                Facility.name,
                Facility.district_id,
                Facility.water_node_id,
                Facility.properties,
                func.ST_X(Facility.geom).label("lng"),
                func.ST_Y(Facility.geom).label("lat"),
            ).where(
                Facility.city_slug == self.city_slug,
                Facility.water_node_id.is_not(None),
            )
            f_rows = (await session.execute(f_stmt)).all()

            facilities: list[dict[str, Any]] = []
            for row in f_rows:
                wn_id = str(row.water_node_id)
                if wn_id not in graph:
                    continue
                props = dict(row.properties or {})
                node_meta = graph.nodes[wn_id]
                d_slug = str(
                    props.get("district_slug")
                    or district_slug_by_id.get(row.district_id or -1, node_meta["district_slug"])
                )
                neighborhood = str(props.get("neighborhood") or node_meta["neighborhood"])
                facilities.append(
                    {
                        "id": str(row.id),
                        "name": row.name,
                        "facility_type": row.facility_type,
                        "domain": row.domain,
                        "district_slug": d_slug,
                        "neighborhood": neighborhood,
                        "water_node_id": wn_id,
                        "lng": round(float(row.lng), 6),
                        "lat": round(float(row.lat), 6),
                    }
                )

            self.graph = graph
            self.edges_by_id = edges_by_id
            self.districts = districts
            self.district_names = district_names
            self.neighborhoods = neighborhoods
            self.facilities = facilities
            self.valve_open_ratios = valve_open_ratios
            self.burst_edges = burst_edges

            # 6. Restore persisted Redis simulation state if present, otherwise seed Redis
            await self._load_or_sync_redis_state()
            self.bump_state_version()

            self._initialized = True
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            logger.info(
                "WaterSimulationEngine initialized in %.1fms (%d districts, %d nodes, %d pipes, %d valves, %d facilities, %d neighborhoods).",
                elapsed_ms,
                len(self.districts),
                self.graph.number_of_nodes(),
                self.graph.number_of_edges(),
                len(self.valve_open_ratios),
                len(self.facilities),
                len(self.neighborhoods),
            )

    async def _load_or_sync_redis_state(self) -> None:
        """Restore valid simulation state from Redis, or write current DB-derived state."""
        try:
            raw = await get_redis().get(self.redis_state_key)
            if raw:
                saved = json.loads(raw)
                saved_valves = saved.get("valve_open_ratios", {})
                if isinstance(saved_valves, dict):
                    for vid, ratio in saved_valves.items():
                        if vid in self.valve_open_ratios:
                            self.valve_open_ratios[vid] = max(0.0, min(1.0, float(ratio)))
                saved_bursts = saved.get("burst_edges", [])
                if isinstance(saved_bursts, list):
                    self.burst_edges = {
                        str(eid) for eid in saved_bursts if str(eid) in self.edges_by_id
                    }
                self.bump_state_version()
                return
        except Exception as exc:
            logger.debug("Could not read water sim state from Redis: %s", exc)

        await self.sync_state_to_redis()

    async def sync_state_to_redis(self) -> None:
        """Persist current mutable valve & burst state to Redis key `twin:sim:{city}:water:state`."""
        payload = {
            "valve_open_ratios": self.valve_open_ratios,
            "burst_edges": sorted(self.burst_edges),
        }
        try:
            await get_redis().set(self.redis_state_key, json.dumps(payload))
        except Exception as exc:
            logger.warning("Failed to sync water simulation state to Redis: %s", exc)

    def get_node(self, node_id: str) -> dict[str, Any] | None:
        if node_id not in self.graph:
            return None
        return dict(self.graph.nodes[node_id])

    def get_edge(self, edge_id: str) -> dict[str, Any] | None:
        pair = self.edges_by_id.get(edge_id)
        if pair is None:
            return None
        return dict(self.graph.edges[pair[0], pair[1]])

    def set_valve_open_ratio(self, valve_id: str, open_ratio: float) -> float:
        clamped = round(max(0.0, min(1.0, float(open_ratio))), 3)
        self.valve_open_ratios[valve_id] = clamped
        self.bump_state_version()
        return clamped

    def set_burst_edge(self, edge_id: str, active: bool) -> None:
        if active:
            self.burst_edges.add(edge_id)
        else:
            self.burst_edges.discard(edge_id)
        self.bump_state_version()

    def reset_state(self, district: str | None = None) -> tuple[list[str], list[str]]:
        """Reset valves to 1.0 and clear burst edges (all or filtered by district).

        Returns (reset_valve_ids, cleared_burst_edge_ids).
        """
        target_district = (district or "all").strip().lower()
        reset_valves: list[str] = []
        cleared_bursts: list[str] = []

        for vid in list(self.valve_open_ratios.keys()):
            node_district = self.graph.nodes[vid]["district_slug"]
            if target_district == "all" or node_district == target_district:
                self.valve_open_ratios[vid] = 1.0
                reset_valves.append(vid)

        for eid in list(self.burst_edges):
            pair = self.edges_by_id.get(eid)
            if pair is None:
                self.burst_edges.discard(eid)
                continue
            edge_district = self.graph.edges[pair[0], pair[1]]["district_slug"]
            if target_district == "all" or edge_district == target_district:
                self.burst_edges.discard(eid)
                cleared_bursts.append(eid)

        self.bump_state_version()
        return reset_valves, cleared_bursts

    def compute_state(self, district: str = "all") -> dict[str, Any]:
        """Return memoized citywide hydraulic state or fast-filtered single-district state."""
        district_filter = (district or "all").strip().lower()
        if district_filter not in self.valid_districts:
            district_filter = "all"

        full_state = self.get_or_compute_full_state((), self._compute_all_state)
        if district_filter == "all":
            return dict(full_state)
        return self._filter_state_for_district(full_state, district_filter)

    def _filter_state_for_district(
        self, full_state: dict[str, Any], district_filter: str
    ) -> dict[str, Any]:
        """Derive single-district payload in O(N) from cached full city state."""
        nodes_out = [n for n in full_state["nodes"] if n["district_slug"] == district_filter]
        edges_out = [e for e in full_state["edges"] if e["district_slug"] == district_filter]
        affected_neighborhoods = [
            nh for nh in full_state["affected_neighborhoods"] if nh["district_slug"] == district_filter
        ]
        geojson_features = [
            feat
            for feat in full_state["affected_neighborhood_geojson"]["features"]
            if feat["properties"]["district_slug"] == district_filter
        ]
        affected_streets = [
            s for s in full_state["affected_streets"] if s["district_slug"] == district_filter
        ]
        affected_facilities = [
            f for f in full_state["affected_facilities"] if f["district_slug"] == district_filter
        ]

        total_valves = 0
        closed_valves = 0
        throttled_valves = 0
        pressure_samples: list[float] = []
        for n in nodes_out:
            if n["node_type"] in VALVE_NODE_TYPES:
                total_valves += 1
                if n["status"] == "closed":
                    closed_valves += 1
                elif n["status"] == "throttled":
                    throttled_valves += 1
            else:
                pressure_samples.append(float(n["pressure_bar"]))

        burst_pipes = 0
        affected_pipes = 0
        flow_loss_ls = 0.0
        for e in edges_out:
            eid = e["id"]
            if e["status"] == "burst":
                burst_pipes += 1
            if eid in self._last_affected_edge_ids:
                affected_pipes += 1
            flow_loss_ls += self._last_edge_losses.get(eid, 0.0)

        total_affected_population = sum(
            int(nh["affected_population"]) for nh in affected_neighborhoods
        )
        affected_hospitals_count = sum(
            1
            for f in affected_facilities
            if f["domain"] == "health" or "hospital" in str(f["facility_type"])
        )
        affected_schools_count = sum(
            1
            for f in affected_facilities
            if f["domain"] == "education"
            or f["facility_type"] in ("high_school", "university", "school")
        )
        avg_pressure = (
            round(sum(pressure_samples) / len(pressure_samples), 2)
            if pressure_samples
            else 0.0
        )

        return {
            "city": self.city_slug,
            "district": district_filter,
            "nodes": nodes_out,
            "edges": edges_out,
            "summary": {
                "total_nodes": len(nodes_out),
                "total_pipes": len(edges_out),
                "total_valves": total_valves,
                "closed_valves": closed_valves,
                "throttled_valves": throttled_valves,
                "burst_pipes": burst_pipes,
                "affected_pipes": affected_pipes,
                "affected_neighborhoods_count": len(affected_neighborhoods),
                "affected_streets_count": len(affected_streets),
                "affected_population": total_affected_population,
                "affected_hospitals_count": affected_hospitals_count,
                "affected_schools_count": affected_schools_count,
                "avg_pressure_bar": avg_pressure,
                "flow_loss_ls": round(flow_loss_ls, 1),
            },
            "affected_neighborhoods": affected_neighborhoods,
            "affected_neighborhood_geojson": {
                "type": "FeatureCollection",
                "features": geojson_features,
            },
            "affected_streets": affected_streets,
            "affected_facilities": affected_facilities,
        }

    def _compute_all_state(self) -> dict[str, Any]:
        """Run fast max-pressure hydraulic propagation across the entire city graph."""
        district_filter = "all"

        # 1. Identify nodes directly upstream of any active pipe burst (depressurization zone)
        burst_source_nodes: set[str] = set()
        for eid in self.burst_edges:
            pair = self.edges_by_id.get(eid)
            if pair is not None:
                burst_source_nodes.add(pair[0])

        # 2. Max-pressure Dijkstra propagation from all reservoir & pump source nodes
        incoming_pressure: dict[str, float] = {n: 0.0 for n in self.graph.nodes}
        outgoing_pressure: dict[str, float] = {n: 0.0 for n in self.graph.nodes}
        settled: set[str] = set()
        heap: list[tuple[float, str]] = []

        for node_id, data in self.graph.nodes(data=True):
            if data["node_type"] in SOURCE_NODE_TYPES:
                p0 = float(data["base_pressure_bar"])
                incoming_pressure[node_id] = p0
                heapq.heappush(heap, (-p0, node_id))

        while heap:
            neg_p, u = heapq.heappop(heap)
            if u in settled:
                continue
            settled.add(u)

            in_p = max(0.0, -neg_p)
            incoming_pressure[u] = in_p

            u_data = self.graph.nodes[u]
            open_ratio = self.valve_open_ratios.get(u, 1.0) if u_data["node_type"] in VALVE_NODE_TYPES else 1.0

            # Effective pass-through pressure across node (valves throttle or shut off flow)
            if open_ratio <= 0.0:
                out_p = 0.0
            elif open_ratio < 0.99:
                # Non-linear valve orifice head-loss curve for intuitive slider response
                out_p = in_p * (open_ratio ** 0.85)
            else:
                out_p = in_p

            # Active pipe burst at an outgoing edge causes severe local depressurization
            if u in burst_source_nodes and out_p > 0.0:
                out_p = max(0.75, min(2.15, out_p * 0.42))

            outgoing_pressure[u] = out_p
            if out_p <= 0.0:
                continue

            for _, v, e_data in self.graph.out_edges(u, data=True):
                if e_data["id"] in self.burst_edges:
                    # Burst pipe loses hydraulic continuity downstream
                    continue

                if e_data["is_backup"]:
                    # Smaller Ø200mm redundant cross-tie carries redirected load at reduced head
                    delivered_p = min(2.15, max(0.0, out_p * 0.40 - 0.15))
                else:
                    delivered_p = max(0.0, out_p - float(e_data["friction_loss_bar"]))

                if delivered_p > incoming_pressure[v]:
                    incoming_pressure[v] = delivered_p
                    heapq.heappush(heap, (-delivered_p, v))

        # 3. Classify nodes & build serialized node list (filtered by district)
        node_statuses: dict[str, str] = {}
        node_pressures: dict[str, float] = {}
        nodes_out: list[dict[str, Any]] = []

        total_valves = 0
        closed_valves = 0
        throttled_valves = 0
        pressure_samples: list[float] = []

        for node_id, data in self.graph.nodes(data=True):
            is_valve = data["node_type"] in VALVE_NODE_TYPES
            open_ratio = self.valve_open_ratios.get(node_id, 1.0) if is_valve else 1.0

            # Reported pressure reflects hydraulic head leaving the node (0.0 when closed)
            eff_p = round(outgoing_pressure.get(node_id, 0.0), 2)
            node_pressures[node_id] = eff_p

            if is_valve and open_ratio <= 0.0:
                status = "closed"
            elif is_valve and open_ratio < 0.99:
                status = "throttled"
            else:
                status = _classify_pressure(eff_p)
            node_statuses[node_id] = status

            if district_filter != "all" and data["district_slug"] != district_filter:
                continue

            if is_valve:
                total_valves += 1
                if status == "closed":
                    closed_valves += 1
                elif status == "throttled":
                    throttled_valves += 1
            else:
                pressure_samples.append(eff_p)

            props = dict(data["properties"])
            props["open_ratio"] = open_ratio
            props["incoming_pressure_bar"] = round(incoming_pressure.get(node_id, 0.0), 2)

            nodes_out.append(
                {
                    "id": node_id,
                    "name": data["name"],
                    "node_type": data["node_type"],
                    "district_slug": data["district_slug"],
                    "neighborhood": data["neighborhood"],
                    "open_ratio": open_ratio,
                    "pressure_bar": eff_p,
                    "status": status,
                    "lng": data["lng"],
                    "lat": data["lat"],
                    "properties": props,
                }
            )

        # 4. Classify edges, calculate delivered flow & flow loss
        edges_out: list[dict[str, Any]] = []
        affected_pipes = 0
        burst_pipes = 0
        flow_loss_ls = 0.0
        edge_losses: dict[str, float] = {}
        affected_edge_ids: set[str] = set()

        # Track per-neighborhood & per-street impacts inside selected district filter
        # key: (district_slug, street_name, neighborhood)
        street_impacts: dict[tuple[str, str, str], dict[str, Any]] = {}
        edge_impacts_by_nh: dict[tuple[str, str], list[dict[str, Any]]] = {}

        for u, v, e_data in self.graph.edges(data=True):
            edge_id = e_data["id"]
            d_slug = e_data["district_slug"]
            if district_filter != "all" and d_slug != district_filter:
                continue

            base_flow = float(e_data["base_flow_ls"])
            is_backup = bool(e_data["is_backup"])
            u_out_p = outgoing_pressure.get(u, 0.0)
            v_in_p = incoming_pressure.get(v, 0.0)
            v_status = node_statuses.get(v, "normal")
            edge_loss = 0.0
            edge_affected = False

            if edge_id in self.burst_edges:
                e_status = "burst"
                e_pressure = 0.0
                e_flow = 0.0
                burst_pipes += 1
                edge_affected = True
                # Active main rupture leaks proportional to upstream pressure; closing upstream valve stops leak!
                if u_out_p > 0.1:
                    edge_loss = base_flow * 1.65 * min(1.0, u_out_p / 3.5)
            elif is_backup:
                # Standby redundant loop with one-way check valve:
                # stays normal whenever target is healthy via its primary line; activates when target relies on it
                if v_in_p >= 2.5:
                    e_pressure = round(
                        min(u_out_p, v_in_p) if u_out_p >= 2.5 else max(2.5, v_in_p * 0.85),
                        2,
                    )
                    e_status = "normal"
                    e_flow = round(base_flow * 0.25, 1) if u_out_p >= 2.5 else 0.0
                elif u_out_p > 0.0 and v_in_p >= 0.5:
                    e_pressure = round(v_in_p, 2)
                    e_status = "low_pressure"
                    e_flow = round(base_flow * 0.95, 1)
                    edge_affected = True
                else:
                    e_pressure = 0.0
                    e_status = "no_water"
                    e_flow = 0.0
                    edge_affected = True
                    edge_loss = base_flow * 0.25
            else:
                transmitted_p = max(0.0, u_out_p - float(e_data["friction_loss_bar"]))
                e_pressure = round(transmitted_p, 2)
                e_status = _classify_pressure(e_pressure)

                if e_status == "no_water":
                    e_flow = 0.0
                    edge_affected = True
                    edge_loss = base_flow
                elif v_status == "closed":
                    # Pipe upstream of a closed valve holds static head, zero forward flow
                    e_flow = 0.0
                elif v_status == "throttled":
                    ratio = self.valve_open_ratios.get(v, 1.0)
                    e_flow = round(base_flow * ratio, 1)
                    edge_loss = base_flow * (1.0 - ratio) * 0.5
                    if e_status == "low_pressure":
                        edge_affected = True
                elif e_status == "low_pressure":
                    scale = max(0.25, min(0.85, e_pressure / 3.5))
                    e_flow = round(base_flow * scale, 1)
                    edge_affected = True
                    edge_loss = base_flow * (1.0 - scale)
                else:
                    e_flow = round(base_flow, 1)

            if edge_affected:
                affected_pipes += 1
                affected_edge_ids.add(edge_id)
            if edge_loss > 0.0:
                flow_loss_ls += edge_loss
                edge_losses[edge_id] = edge_loss

            edge_item = {
                "id": edge_id,
                "name": e_data["name"],
                "street_name": e_data["street_name"],
                "edge_type": e_data["edge_type"],
                "diameter_mm": e_data["diameter_mm"],
                "source_node_id": u,
                "target_node_id": v,
                "district_slug": d_slug,
                "neighborhood": e_data["neighborhood"],
                "flow_ls": e_flow,
                "base_flow_ls": base_flow,
                "pressure_bar": e_pressure,
                "status": e_status,
                "coordinates": e_data["coordinates"],
            }
            edges_out.append(edge_item)

            if e_status in ("no_water", "low_pressure", "burst"):
                nh_key = (d_slug, e_data["neighborhood"])
                edge_impacts_by_nh.setdefault(nh_key, []).append(edge_item)

                st_key = (d_slug, e_data["street_name"], e_data["neighborhood"])
                existing_st = street_impacts.get(st_key)
                severity_rank = {"burst": 3, "no_water": 2, "low_pressure": 1}
                if existing_st is None or severity_rank[e_status] > severity_rank[existing_st["status"]]:
                    street_impacts[st_key] = {
                        "street_name": e_data["street_name"],
                        "district_slug": d_slug,
                        "neighborhood": e_data["neighborhood"],
                        "status": e_status,
                        "pressure_bar": e_pressure,
                        "diameter_mm": e_data["diameter_mm"],
                    }

        # 5. Aggregate affected neighborhoods (with PostGIS polygons)
        # Group non-source nodes by (district_slug, neighborhood)
        junctions_by_nh: dict[tuple[str, str], list[dict[str, Any]]] = {}
        all_nodes_by_nh: dict[tuple[str, str], list[dict[str, Any]]] = {}
        for n_item in nodes_out:
            nh_key = (n_item["district_slug"], n_item["neighborhood"])
            all_nodes_by_nh.setdefault(nh_key, []).append(n_item)
            if n_item["node_type"] == "junction":
                junctions_by_nh.setdefault(nh_key, []).append(n_item)

        affected_neighborhoods: list[dict[str, Any]] = []
        geojson_features: list[dict[str, Any]] = []
        total_affected_population = 0

        candidate_nhs = set(all_nodes_by_nh.keys()) | set(edge_impacts_by_nh.keys())
        for nh_key in sorted(candidate_nhs):
            d_slug, nh_name = nh_key
            j_nodes = junctions_by_nh.get(nh_key, [])
            nh_edges = edge_impacts_by_nh.get(nh_key, [])
            nh_nodes = all_nodes_by_nh.get(nh_key, [])

            # Primary service continuity is determined by the neighborhood's distribution junctions
            # (so a backup loop feeding the junction yields `low_pressure`, not false `no_water`).
            has_cut_junction = any(n["status"] == "no_water" for n in j_nodes)
            has_low_junction = any(n["status"] == "low_pressure" for n in j_nodes)
            has_burst_edge = any(e["status"] == "burst" for e in nh_edges)

            # Fallback if a neighborhood has no junction nodes
            if not j_nodes:
                has_cut_junction = any(n["status"] == "no_water" for n in nh_nodes)
                has_low_junction = any(n["status"] == "low_pressure" for n in nh_nodes)

            if not (has_cut_junction or has_low_junction or has_burst_edge or nh_edges):
                continue

            if has_cut_junction:
                impact_level = "no_water"
            elif has_low_junction or has_burst_edge:
                impact_level = "low_pressure"
            else:
                # Edge affected inside neighborhood while junction stays healthy -> only mark if edge is no_water/burst
                if any(e["status"] in ("no_water", "low_pressure", "burst") for e in nh_edges):
                    impact_level = "low_pressure"
                else:
                    continue

            nh_meta = self.neighborhoods.get(nh_key)
            total_pop = int(nh_meta["population"]) if nh_meta else 15000
            affected_pop = total_pop if impact_level == "no_water" else int(round(total_pop * 0.45))
            total_affected_population += affected_pop

            # Representative neighborhood pressure from its distribution junctions (or affected edges)
            if j_nodes:
                nh_pressure = round(min(n["pressure_bar"] for n in j_nodes), 2)
            elif nh_edges:
                nh_pressure = round(min(e["pressure_bar"] for e in nh_edges), 2)
            else:
                nh_pressure = 0.0

            affected_streets_in_nh = sorted({e["street_name"] for e in nh_edges})
            if not affected_streets_in_nh:
                affected_streets_in_nh = sorted(
                    {
                        str(n["properties"].get("street_name"))
                        for n in j_nodes
                        if n["properties"].get("street_name")
                    }
                )

            geom = nh_meta["geometry"] if nh_meta else None
            affected_neighborhoods.append(
                {
                    "name": nh_name,
                    "district_slug": d_slug,
                    "impact_level": impact_level,
                    "affected_population": affected_pop,
                    "total_population": total_pop,
                    "pressure_bar": nh_pressure,
                    "affected_streets": affected_streets_in_nh,
                    "geometry": geom,
                }
            )

            if geom is not None:
                geojson_features.append(
                    {
                        "type": "Feature",
                        "geometry": geom,
                        "properties": {
                            "name": nh_name,
                            "district_slug": d_slug,
                            "impact_level": impact_level,
                            "affected_population": affected_pop,
                            "pressure_bar": nh_pressure,
                            "affected_streets": affected_streets_in_nh,
                        },
                    }
                )

        # Sort neighborhoods by severity (no_water first) then population desc
        affected_neighborhoods.sort(
            key=lambda x: (0 if x["impact_level"] == "no_water" else 1, -x["affected_population"])
        )

        # 6. Aggregate affected critical facilities linked via water_node_id
        affected_facilities: list[dict[str, Any]] = []
        affected_hospitals_count = 0
        affected_schools_count = 0

        for fac in self.facilities:
            if district_filter != "all" and fac["district_slug"] != district_filter:
                continue
            wn_status = node_statuses.get(fac["water_node_id"], "normal")
            if wn_status not in ("no_water", "low_pressure"):
                continue

            if fac["domain"] == "health" or "hospital" in fac["facility_type"]:
                affected_hospitals_count += 1
            elif fac["domain"] == "education" or fac["facility_type"] in ("high_school", "university", "school"):
                affected_schools_count += 1

            affected_facilities.append(
                {
                    "id": fac["id"],
                    "name": fac["name"],
                    "facility_type": fac["facility_type"],
                    "domain": fac["domain"],
                    "district_slug": fac["district_slug"],
                    "neighborhood": fac["neighborhood"],
                    "impact_level": wn_status,
                    "pressure_bar": node_pressures.get(fac["water_node_id"], 0.0),
                    "lng": fac["lng"],
                    "lat": fac["lat"],
                }
            )

        affected_facilities.sort(
            key=lambda f: (0 if f["impact_level"] == "no_water" else 1, 0 if f["domain"] == "health" else 1, f["name"])
        )

        # 7. Sort unique affected streets
        severity_order = {"burst": 0, "no_water": 1, "low_pressure": 2}
        affected_streets = sorted(
            street_impacts.values(),
            key=lambda s: (severity_order.get(s["status"], 3), s["district_slug"], s["street_name"]),
        )

        avg_pressure = (
            round(sum(pressure_samples) / len(pressure_samples), 2)
            if pressure_samples
            else 0.0
        )

        summary = {
            "total_nodes": len(nodes_out),
            "total_pipes": len(edges_out),
            "total_valves": total_valves,
            "closed_valves": closed_valves,
            "throttled_valves": throttled_valves,
            "burst_pipes": burst_pipes,
            "affected_pipes": affected_pipes,
            "affected_neighborhoods_count": len(affected_neighborhoods),
            "affected_streets_count": len(affected_streets),
            "affected_population": total_affected_population,
            "affected_hospitals_count": affected_hospitals_count,
            "affected_schools_count": affected_schools_count,
            "avg_pressure_bar": avg_pressure,
            "flow_loss_ls": round(flow_loss_ls, 1),
        }

        self._last_edge_losses = edge_losses
        self._last_affected_edge_ids = affected_edge_ids

        return {
            "city": self.city_slug,
            "district": district_filter,
            "nodes": nodes_out,
            "edges": edges_out,
            "summary": summary,
            "affected_neighborhoods": affected_neighborhoods,
            "affected_neighborhood_geojson": {
                "type": "FeatureCollection",
                "features": geojson_features,
            },
            "affected_streets": affected_streets,
            "affected_facilities": affected_facilities,
        }


water_engines = CityEnginePool(WaterSimulationEngine)
water_engine = water_engines.get(DEFAULT_CITY_SLUG)

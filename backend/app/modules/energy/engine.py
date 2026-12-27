"""In-memory NetworkX Load-Flow, Outage & Auto Load-Transfer Engine for Istanbul Power Grid.

Features:
- Loads pilot 154 kV / 34.5 kV grids (Kadıköy, Beşiktaş, Fatih) from PostGIS `infra_nodes` + `infra_edges`
- Runs real-time substation/transformer outage propagation & automatic 34.5 kV backup-tie load transfer in <5ms
- Syncs mutable fault, peak-load multiplier, and auto-transfer state to Redis `istanbul:sim:energy:state`
- Computes affected neighborhoods (with PostGIS polygon GeoJSON + explicit lng/lat), affected facilities
  (with hospital backup generator flags + explicit lng/lat), load transfers, generation mix, and summary KPIs
"""

from __future__ import annotations

import asyncio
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
from app.modules.energy.seed import (
    ISTANBUL_GENERATION_MIX,
    PILOT_ENERGY_EDGE_TYPES,
    PILOT_ENERGY_NODE_TYPES,
)

logger = logging.getLogger(__name__)

KEY_ENERGY_SIM_STATE = "istanbul:sim:energy:state"

VALID_DISTRICTS = ("all", "kadikoy", "besiktas", "fatih")
DISTRICT_DISPLAY_NAMES = {
    "kadikoy": "Kadıköy",
    "besiktas": "Beşiktaş",
    "fatih": "Fatih",
}

MIN_LOAD_MULTIPLIER = 0.7
MAX_LOAD_MULTIPLIER = 1.6
OVERLOAD_THRESHOLD_PCT = 92.0
BACKUP_HEADROOM_LIMIT = 1.12


def _finite_float(val: Any, fallback: float) -> float:
    try:
        f = float(val)
        if math.isfinite(f):
            return round(f, 6)
    except (TypeError, ValueError):
        pass
    return round(float(fallback), 6)


class EnergySimulationEngine(StateCacheMixin):
    """Fast in-memory electrical load-flow, outage & backup load-transfer engine."""

    def __init__(self, city_slug: str = DEFAULT_CITY_SLUG) -> None:
        self.city_slug: str = city_slug
        self.redis_state_key: str = f"twin:sim:{city_slug}:energy:state"
        self.graph: nx.Graph = nx.Graph()
        self.edges_by_id: dict[str, tuple[str, str]] = {}
        self.primary_substation_by_transformer: dict[str, str] = {}
        self.transformers_by_substation: dict[str, list[str]] = {}
        self.districts: dict[str, dict[str, Any]] = {}
        self.district_names: dict[str, str] = {}
        self.neighborhoods: dict[tuple[str, str], dict[str, Any]] = {}
        self.facilities: list[dict[str, Any]] = []
        self.hospital_transformers: set[str] = set()

        # Mutable simulation state (synced to Redis)
        self.faulted_nodes: set[str] = set()
        self.load_multiplier: float = 1.0
        self.auto_load_transfer: bool = True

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
        """Load 154 kV / 34.5 kV energy topology, neighborhoods, and linked facilities from PostGIS."""
        async with self._init_lock:
            if self._initialized and not force:
                return

            t0 = time.perf_counter()
            graph = nx.Graph()
            edges_by_id: dict[str, tuple[str, str]] = {}
            primary_substation_by_transformer: dict[str, str] = {}
            transformers_by_substation: dict[str, list[str]] = {}
            faulted_nodes: set[str] = set()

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

            # 2. Load pilot energy nodes (scoped to city_slug)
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
                InfraNode.domain == "energy",
                InfraNode.node_type.in_(PILOT_ENERGY_NODE_TYPES),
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
                served_nhs = props.get("served_neighborhoods")
                if not isinstance(served_nhs, list) or not served_nhs:
                    served_nhs = [neighborhood] if neighborhood else []
                else:
                    served_nhs = [str(x) for x in served_nhs if x]

                voltage_kv = float(
                    props.get("voltage_kv", 154.0 if row.node_type == "main_substation" else 34.5)
                )
                capacity_mva = float(
                    props.get("capacity_mva", 150.0 if row.node_type == "main_substation" else 38.0)
                )
                base_load_mw = float(
                    props.get("base_load_mw", 0.0 if row.node_type == "main_substation" else 22.0)
                )
                served_customers = int(props.get("served_customers") or 0)
                lng = _finite_float(row.lng, 29.0)
                lat = _finite_float(row.lat, 41.0)

                if row.status in ("fault", "faulted", "outage"):
                    faulted_nodes.add(node_id)

                graph.add_node(
                    node_id,
                    id=node_id,
                    code=str(props.get("code") or node_id),
                    name=row.name,
                    node_type=row.node_type,
                    district_slug=d_slug,
                    neighborhood=neighborhood,
                    served_neighborhoods=served_nhs,
                    voltage_kv=voltage_kv,
                    capacity_mva=capacity_mva,
                    base_load_mw=base_load_mw,
                    served_customers=served_customers,
                    nearby_water_nodes=list(props.get("nearby_water_nodes") or []),
                    operator=str(props.get("operator") or "BEDAŞ / AYEDAŞ"),
                    lng=lng,
                    lat=lat,
                    properties=props,
                )

            # 3. Load pilot energy edges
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
                InfraEdge.domain == "energy",
                InfraEdge.edge_type.in_(PILOT_ENERGY_EDGE_TYPES),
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
                    [_finite_float(c[0], 29.0), _finite_float(c[1], 41.0)]
                    for c in geom_obj.get("coordinates", [])
                ]

                d_slug = str(
                    props.get("district_slug") or graph.nodes[src_id]["district_slug"]
                )
                voltage_kv = float(
                    props.get("voltage_kv", 154.0 if row.edge_type == "hv_line" else 34.5)
                )
                capacity_mva = float(props.get("capacity_mva") or row.capacity or 45.0)

                if row.edge_type == "mv_feeder":
                    if graph.nodes[src_id]["node_type"] == "main_substation":
                        primary_substation_by_transformer[dst_id] = src_id
                        transformers_by_substation.setdefault(src_id, []).append(dst_id)
                    elif graph.nodes[dst_id]["node_type"] == "main_substation":
                        primary_substation_by_transformer[src_id] = dst_id
                        transformers_by_substation.setdefault(dst_id, []).append(src_id)

                graph.add_edge(
                    src_id,
                    dst_id,
                    id=edge_id,
                    code=str(props.get("code") or edge_id),
                    name=row.name,
                    edge_type=row.edge_type,
                    source_node_id=src_id,
                    target_node_id=dst_id,
                    district_slug=d_slug,
                    voltage_kv=voltage_kv,
                    capacity_mva=capacity_mva,
                    corridor=str(props.get("corridor") or ""),
                    coordinates=coords,
                    properties=props,
                )
                edges_by_id[edge_id] = (src_id, dst_id)

            # 4. Load ALL city neighborhoods (fast LOD1 polygon fallback to geom + centroids)
            nh_geom_expr = func.coalesce(Neighborhood.geom_lod1, Neighborhood.geom)
            n_stmt = select(
                Neighborhood.id,
                Neighborhood.district_id,
                Neighborhood.name,
                Neighborhood.population,
                Neighborhood.center_lng,
                Neighborhood.center_lat,
                func.ST_AsGeoJSON(nh_geom_expr, 5).label("geojson"),
            ).where(
                Neighborhood.city_slug == self.city_slug,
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
                    "lng": _finite_float(row.center_lng, 29.0),
                    "lat": _finite_float(row.center_lat, 41.0),
                    "geometry": json.loads(row.geojson),
                }

            # 5. Load facilities linked via energy_node_id
            f_stmt = select(
                Facility.id,
                Facility.domain,
                Facility.facility_type,
                Facility.name,
                Facility.district_id,
                Facility.energy_node_id,
                Facility.properties,
                func.ST_X(Facility.geom).label("lng"),
                func.ST_Y(Facility.geom).label("lat"),
            ).where(
                Facility.city_slug == self.city_slug,
                Facility.energy_node_id.is_not(None),
            )
            f_rows = (await session.execute(f_stmt)).all()

            facilities: list[dict[str, Any]] = []
            hospital_transformers: set[str] = set()
            for row in f_rows:
                en_id = str(row.energy_node_id)
                if en_id not in graph:
                    continue
                props = dict(row.properties or {})
                node_meta = graph.nodes[en_id]
                d_slug = str(
                    props.get("district_slug")
                    or district_slug_by_id.get(row.district_id or -1, node_meta["district_slug"])
                )
                neighborhood = str(props.get("neighborhood") or node_meta["neighborhood"])
                is_hospital = row.domain == "health" or "hospital" in str(row.facility_type)
                if is_hospital:
                    hospital_transformers.add(en_id)

                facilities.append(
                    {
                        "id": str(row.id),
                        "name": row.name,
                        "facility_type": row.facility_type,
                        "domain": row.domain,
                        "district_slug": d_slug,
                        "neighborhood": neighborhood,
                        "energy_node_id": en_id,
                        "energy_node_name": node_meta["name"],
                        "is_hospital": is_hospital,
                        "lng": _finite_float(row.lng, node_meta["lng"]),
                        "lat": _finite_float(row.lat, node_meta["lat"]),
                    }
                )

            self.graph = graph
            self.edges_by_id = edges_by_id
            self.primary_substation_by_transformer = primary_substation_by_transformer
            self.transformers_by_substation = transformers_by_substation
            self.districts = districts
            self.district_names = district_names
            self.neighborhoods = neighborhoods
            self.facilities = facilities
            self.hospital_transformers = hospital_transformers
            self.faulted_nodes = faulted_nodes
            self.load_multiplier = 1.0
            self.auto_load_transfer = True

            # 6. Restore persisted Redis state or sync current DB-derived state
            await self._load_or_sync_redis_state()
            self.bump_state_version()

            self._initialized = True
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            logger.info(
                "EnergySimulationEngine initialized in %.1fms (%d districts, %d nodes, %d edges, %d facilities, %d neighborhoods).",
                elapsed_ms,
                len(self.districts),
                self.graph.number_of_nodes(),
                self.graph.number_of_edges(),
                len(self.facilities),
                len(self.neighborhoods),
            )

    async def _load_or_sync_redis_state(self) -> None:
        """Restore valid simulation state from Redis, or write current DB-derived state."""
        try:
            raw = await get_redis().get(self.redis_state_key)
            if raw:
                saved = json.loads(raw)
                saved_faults = saved.get("faulted_nodes", [])
                if isinstance(saved_faults, list):
                    self.faulted_nodes = {
                        str(nid) for nid in saved_faults if str(nid) in self.graph
                    }
                if "load_multiplier" in saved:
                    self.load_multiplier = round(
                        max(
                            MIN_LOAD_MULTIPLIER,
                            min(MAX_LOAD_MULTIPLIER, float(saved["load_multiplier"])),
                        ),
                        2,
                    )
                if "auto_load_transfer" in saved:
                    self.auto_load_transfer = bool(saved["auto_load_transfer"])
                self.bump_state_version()
                return
        except Exception as exc:
            logger.debug("Could not read energy sim state from Redis: %s", exc)

        await self.sync_state_to_redis()

    async def sync_state_to_redis(self) -> None:
        """Persist current mutable energy simulation state to Redis `twin:sim:{city}:energy:state`."""
        payload = {
            "faulted_nodes": sorted(self.faulted_nodes),
            "load_multiplier": self.load_multiplier,
            "auto_load_transfer": self.auto_load_transfer,
        }
        try:
            await get_redis().set(self.redis_state_key, json.dumps(payload))
        except Exception as exc:
            logger.warning("Failed to sync energy simulation state to Redis: %s", exc)

    def get_node(self, node_id: str) -> dict[str, Any] | None:
        if node_id not in self.graph:
            return None
        return dict(self.graph.nodes[node_id])

    def set_node_fault(self, node_id: str, faulted: bool) -> bool:
        if faulted:
            self.faulted_nodes.add(node_id)
        else:
            self.faulted_nodes.discard(node_id)
        self.bump_state_version()
        return node_id in self.faulted_nodes

    def set_peak_load(
        self,
        load_multiplier: float,
        auto_load_transfer: bool | None = None,
    ) -> tuple[float, bool]:
        clamped = round(
            max(MIN_LOAD_MULTIPLIER, min(MAX_LOAD_MULTIPLIER, float(load_multiplier))),
            2,
        )
        self.load_multiplier = clamped
        if auto_load_transfer is not None:
            self.auto_load_transfer = bool(auto_load_transfer)
        self.bump_state_version()
        return self.load_multiplier, self.auto_load_transfer

    def reset_state(self, district: str | None = None) -> list[str]:
        """Clear faulted nodes (all or filtered by district) and reset peak load & auto transfer.

        Returns list of cleared node IDs.
        """
        target_district = (district or "all").strip().lower()
        cleared: list[str] = []

        for nid in list(self.faulted_nodes):
            if nid not in self.graph:
                self.faulted_nodes.discard(nid)
                continue
            node_district = self.graph.nodes[nid]["district_slug"]
            if target_district == "all" or node_district == target_district:
                self.faulted_nodes.discard(nid)
                cleared.append(nid)

        self.load_multiplier = 1.0
        self.auto_load_transfer = True
        self.bump_state_version()
        return cleared

    def compute_state(self, district_filter: str = "all") -> dict[str, Any]:
        """Return memoized citywide grid state or fast-filtered single-district state."""
        d_filter = (district_filter or "all").strip().lower()
        if d_filter not in self.valid_districts:
            d_filter = "all"

        full_state = self.get_or_compute_full_state((), self._compute_all_state)
        if d_filter == "all":
            return dict(full_state)
        return self._filter_state_for_district(full_state, d_filter)

    def _filter_state_for_district(
        self, full_state: dict[str, Any], d_filter: str
    ) -> dict[str, Any]:
        """Derive single-district grid payload in O(N) from cached full city state."""
        nodes_out = [n for n in full_state["nodes"] if n["district_slug"] == d_filter]
        transfers_out = [
            x for x in full_state["load_transfers"] if x["district_slug"] == d_filter
        ]
        active_transfer_edge_ids = {x["edge_id"] for x in transfers_out}

        edges_out: list[dict[str, Any]] = []
        for e in full_state["edges"]:
            if e["district_slug"] == d_filter or e["id"] in active_transfer_edge_ids:
                edges_out.append(e)
            elif e["edge_type"] in ("hv_line", "backup_tie"):
                src_d = self.graph.nodes[e["source_node_id"]]["district_slug"]
                dst_d = self.graph.nodes[e["target_node_id"]]["district_slug"]
                if src_d == d_filter or dst_d == d_filter:
                    edges_out.append(e)

        affected_neighborhoods = [
            nh for nh in full_state["affected_neighborhoods"] if nh["district_slug"] == d_filter
        ]
        geojson_features = [
            feat
            for feat in full_state["affected_neighborhood_geojson"]["features"]
            if feat["properties"]["district_slug"] == d_filter
        ]
        affected_facilities = [
            f for f in full_state["affected_facilities"] if f["district_slug"] == d_filter
        ]

        total_substations = 0
        total_transformers = 0
        faulted_count = 0
        overloaded_count = 0
        backup_powered_count = 0
        total_load_mw = 0.0
        total_capacity_mw = 0.0
        total_shed_mw = 0.0
        active_substation_utils: list[float] = []

        for n in nodes_out:
            st = n["status"]
            if n["node_type"] == "main_substation":
                total_substations += 1
                total_capacity_mw += float(n["capacity_mva"])
                if st != "fault":
                    total_load_mw += float(n["current_load_mw"])
                    active_substation_utils.append(float(n["utilization_pct"]))
            else:
                total_transformers += 1
                total_shed_mw += float(n["shed_mw"])

            if st == "fault":
                faulted_count += 1
            elif st == "overload":
                overloaded_count += 1
            elif st == "backup_powered":
                backup_powered_count += 1

        blackout_neighborhoods_count = sum(
            1 for nh in affected_neighborhoods if nh["impact_level"] == "blackout"
        )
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
        avg_util = (
            round(sum(active_substation_utils) / len(active_substation_utils), 1)
            if active_substation_utils
            else 0.0
        )

        return {
            "city": self.city_slug,
            "district": d_filter,
            "load_multiplier": full_state["load_multiplier"],
            "auto_load_transfer": full_state["auto_load_transfer"],
            "nodes": nodes_out,
            "edges": edges_out,
            "load_transfers": transfers_out,
            "generation_mix": full_state["generation_mix"],
            "affected_neighborhoods": affected_neighborhoods,
            "affected_neighborhood_geojson": {
                "type": "FeatureCollection",
                "features": geojson_features,
            },
            "affected_facilities": affected_facilities,
            "summary": {
                "total_nodes": len(nodes_out),
                "total_substations": total_substations,
                "total_transformers": total_transformers,
                "faulted_count": faulted_count,
                "overloaded_count": overloaded_count,
                "blackout_neighborhoods_count": blackout_neighborhoods_count,
                "backup_powered_count": backup_powered_count,
                "affected_population": total_affected_population,
                "shed_mw": round(total_shed_mw, 1),
                "total_load_mw": round(total_load_mw, 1),
                "total_capacity_mw": round(total_capacity_mw, 1),
                "avg_utilization_pct": avg_util,
                "affected_hospitals_count": affected_hospitals_count,
                "affected_schools_count": affected_schools_count,
                "active_transfers_count": len(transfers_out),
            },
        }

    def _compute_all_state(self) -> dict[str, Any]:
        """Run electrical load-flow, outage propagation & backup load transfer across the full city."""
        d_filter = "all"

        # 1. Compute scaled transformer demands & initial substation allocation
        substation_load_mw: dict[str, float] = {}
        transformer_demand_mw: dict[str, float] = {}
        transformer_state: dict[str, str] = {}
        transformer_powered_by: dict[str, str | None] = {}
        transformer_shed_mw: dict[str, float] = {}
        unserved_candidates: list[str] = []

        for nid, data in self.graph.nodes(data=True):
            if data["node_type"] == "main_substation":
                substation_load_mw[nid] = 0.0
            elif data["node_type"] == "transformer":
                demand = round(float(data["base_load_mw"]) * self.load_multiplier, 2)
                transformer_demand_mw[nid] = demand

                if nid in self.faulted_nodes:
                    transformer_state[nid] = "fault"
                    transformer_powered_by[nid] = None
                    transformer_shed_mw[nid] = demand
                else:
                    primary_sub = self.primary_substation_by_transformer.get(nid)
                    if primary_sub and primary_sub not in self.faulted_nodes:
                        transformer_state[nid] = "energized"
                        transformer_powered_by[nid] = primary_sub
                        transformer_shed_mw[nid] = 0.0
                        substation_load_mw[primary_sub] = (
                            substation_load_mw.get(primary_sub, 0.0) + demand
                        )
                    else:
                        transformer_state[nid] = "unserved_candidate"
                        transformer_powered_by[nid] = None
                        transformer_shed_mw[nid] = demand
                        unserved_candidates.append(nid)

        # Guard: ensure no healthy main_substation without attached MV transformers shows 0.0 MW / 0%
        for nid, data in self.graph.nodes(data=True):
            if data["node_type"] != "main_substation" or nid in self.faulted_nodes:
                continue
            if not self.transformers_by_substation.get(nid) and substation_load_mw.get(nid, 0.0) <= 0.0:
                fallback_base = (
                    float(data["base_load_mw"])
                    if float(data["base_load_mw"]) > 0.0
                    else round(float(data["capacity_mva"]) * 0.54, 1)
                )
                substation_load_mw[nid] = round(fallback_base * self.load_multiplier, 2)

        # 2. Automatic 34.5 kV Backup Load-Transfer (Yedek Fider) for upstream substation outages
        # Prioritize hospital-serving transformers deterministically when backup headroom is tight.
        unserved_candidates.sort(
            key=lambda tid: (
                0 if tid in self.hospital_transformers else 1,
                self.graph.nodes[tid]["code"],
            )
        )

        active_transfers: list[dict[str, Any]] = []
        edge_transfer_info: dict[str, dict[str, Any]] = {}

        for tid in unserved_candidates:
            demand = transformer_demand_mw[tid]
            primary_sub = self.primary_substation_by_transformer.get(tid)
            best_candidate: tuple[float, str, str, str, dict[str, Any]] | None = None

            if self.auto_load_transfer:
                for neighbor_id in self.graph.neighbors(tid):
                    e_data = self.graph.edges[tid, neighbor_id]
                    if e_data["edge_type"] != "backup_tie":
                        continue
                    neighbor_node = self.graph.nodes[neighbor_id]
                    if neighbor_node["node_type"] != "transformer":
                        continue
                    if neighbor_id in self.faulted_nodes:
                        continue
                    # Neighbor must be energized by a healthy primary substation
                    if transformer_state.get(neighbor_id) != "energized":
                        continue
                    backup_sub = transformer_powered_by.get(neighbor_id)
                    if not backup_sub or backup_sub == primary_sub or backup_sub in self.faulted_nodes:
                        continue

                    tie_cap_mw = float(e_data.get("capacity_mva", 48.0)) * 0.92
                    if demand > tie_cap_mw:
                        continue

                    backup_cap_mw = float(self.graph.nodes[backup_sub]["capacity_mva"]) * 0.92
                    projected_load = substation_load_mw.get(backup_sub, 0.0) + demand
                    projected_util = projected_load / max(backup_cap_mw, 1.0)

                    if projected_util <= BACKUP_HEADROOM_LIMIT:
                        if best_candidate is None or projected_util < best_candidate[0]:
                            best_candidate = (
                                projected_util,
                                backup_sub,
                                neighbor_id,
                                e_data["id"],
                                e_data,
                            )

            if best_candidate is not None:
                _, backup_sub, via_tr_id, tie_edge_id, tie_edge = best_candidate
                substation_load_mw[backup_sub] = (
                    substation_load_mw.get(backup_sub, 0.0) + demand
                )
                transformer_state[tid] = "backup_powered"
                transformer_powered_by[tid] = backup_sub
                transformer_shed_mw[tid] = 0.0

                t_node = self.graph.nodes[tid]
                via_node = self.graph.nodes[via_tr_id]
                bsub_node = self.graph.nodes[backup_sub]

                transfer_rec = {
                    "id": f"xfer_{tie_edge_id}_{tid}",
                    "edge_id": tie_edge_id,
                    "edge_name": tie_edge["name"],
                    "district_slug": t_node["district_slug"],
                    "from_substation_id": backup_sub,
                    "from_substation_name": bsub_node["name"],
                    "via_transformer_id": via_tr_id,
                    "via_transformer_name": via_node["name"],
                    "to_transformer_id": tid,
                    "to_transformer_name": t_node["name"],
                    "neighborhood": t_node["neighborhood"],
                    "transferred_mw": round(demand, 2),
                    "backup_substation_util_pct": 0.0,  # populated once all transfers settle
                    "coordinates": tie_edge["coordinates"],
                }
                edge_transfer_info[tie_edge_id] = transfer_rec
                active_transfers.append(transfer_rec)
            else:
                transformer_state[tid] = "blackout"
                transformer_powered_by[tid] = None
                transformer_shed_mw[tid] = demand

        # 3. Classify final node statuses & utilization metrics
        node_status: dict[str, str] = {}
        node_load_mw: dict[str, float] = {}
        node_util_pct: dict[str, float] = {}

        for nid, data in self.graph.nodes(data=True):
            cap = max(float(data["capacity_mva"]), 1.0)
            if data["node_type"] == "main_substation":
                if nid in self.faulted_nodes:
                    node_status[nid] = "fault"
                    node_load_mw[nid] = 0.0
                    node_util_pct[nid] = 0.0
                else:
                    load = round(substation_load_mw.get(nid, 0.0), 2)
                    util = round((load / cap) * 100.0, 1)
                    node_load_mw[nid] = load
                    node_util_pct[nid] = util
                    node_status[nid] = "overload" if util >= OVERLOAD_THRESHOLD_PCT else "normal"
            else:
                t_state = transformer_state.get(nid, "blackout")
                if t_state in ("fault", "blackout"):
                    node_status[nid] = t_state
                    node_load_mw[nid] = 0.0
                    node_util_pct[nid] = 0.0
                elif t_state == "backup_powered":
                    load = round(transformer_demand_mw[nid], 2)
                    util = round((load / cap) * 100.0, 1)
                    node_load_mw[nid] = load
                    node_util_pct[nid] = util
                    node_status[nid] = "backup_powered"
                else:
                    load = round(transformer_demand_mw[nid], 2)
                    util = round((load / cap) * 100.0, 1)
                    node_load_mw[nid] = load
                    node_util_pct[nid] = util
                    node_status[nid] = "overload" if util >= OVERLOAD_THRESHOLD_PCT else "normal"

        # Finalize settled backup substation utilization on transfer records
        for xfer in active_transfers:
            xfer["backup_substation_util_pct"] = node_util_pct.get(xfer["from_substation_id"], 0.0)

        # 4. Serialize nodes (filtered by district) and accumulate KPI counters
        nodes_out: list[dict[str, Any]] = []
        total_substations = 0
        total_transformers = 0
        faulted_count = 0
        overloaded_count = 0
        backup_powered_count = 0
        total_load_mw = 0.0
        total_capacity_mw = 0.0
        total_shed_mw = 0.0
        active_substation_utils: list[float] = []

        # Map (district_slug, neighborhood) -> list of serving transformer IDs
        transformers_by_nh: dict[tuple[str, str], list[str]] = {}

        for nid, data in self.graph.nodes(data=True):
            d_slug = data["district_slug"]
            if d_filter != "all" and d_slug != d_filter:
                continue

            status = node_status[nid]
            load = node_load_mw[nid]
            util = node_util_pct[nid]
            cap = float(data["capacity_mva"])
            is_faulted = nid in self.faulted_nodes

            if data["node_type"] == "main_substation":
                total_substations += 1
                total_capacity_mw += cap
                if status != "fault":
                    total_load_mw += load
                    active_substation_utils.append(util)
            else:
                total_transformers += 1
                total_shed_mw += transformer_shed_mw.get(nid, 0.0)
                for nh_name in data["served_neighborhoods"]:
                    transformers_by_nh.setdefault((d_slug, nh_name), []).append(nid)

            if status == "fault":
                faulted_count += 1
            elif status == "overload":
                overloaded_count += 1
            elif status == "backup_powered":
                backup_powered_count += 1

            powered_by_id = transformer_powered_by.get(nid)
            powered_by_name = (
                self.graph.nodes[powered_by_id]["name"]
                if powered_by_id and powered_by_id in self.graph
                else None
            )

            props = dict(data["properties"])
            props["utilization_pct"] = util
            props["current_load_mw"] = load
            props["powered_by_substation_id"] = powered_by_id
            props["powered_by_substation_name"] = powered_by_name
            props["is_faulted"] = is_faulted

            nodes_out.append(
                {
                    "id": nid,
                    "code": data["code"],
                    "name": data["name"],
                    "node_type": data["node_type"],
                    "district_slug": d_slug,
                    "neighborhood": data["neighborhood"],
                    "served_neighborhoods": data["served_neighborhoods"],
                    "voltage_kv": data["voltage_kv"],
                    "capacity_mva": cap,
                    "base_load_mw": data["base_load_mw"],
                    "current_load_mw": load,
                    "demand_mw": transformer_demand_mw.get(nid, load),
                    "shed_mw": round(transformer_shed_mw.get(nid, 0.0), 2),
                    "utilization_pct": util,
                    "served_customers": data["served_customers"],
                    "nearby_water_nodes": data["nearby_water_nodes"],
                    "operator": data["operator"],
                    "powered_by_substation_id": powered_by_id,
                    "powered_by_substation_name": powered_by_name,
                    "faulted": is_faulted,
                    "status": status,
                    "lng": _finite_float(data["lng"], 29.0),
                    "lat": _finite_float(data["lat"], 41.0),
                    "properties": props,
                }
            )

        # Sort substations first, then transformers by district & name
        nodes_out.sort(
            key=lambda n: (
                0 if n["node_type"] == "main_substation" else 1,
                n["district_slug"],
                n["name"],
            )
        )

        # 5. Classify & serialize edges (filtered by district)
        edges_out: list[dict[str, Any]] = []
        for u, v, e_data in self.graph.edges(data=True):
            d_slug = e_data["district_slug"]
            if d_filter != "all" and d_slug != d_filter:
                continue

            eid = e_data["id"]
            e_type = e_data["edge_type"]
            src_id = e_data["source_node_id"]
            dst_id = e_data["target_node_id"]
            cap = max(float(e_data["capacity_mva"]), 1.0)

            if e_type == "hv_line":
                if node_status[src_id] == "fault" or node_status[dst_id] == "fault":
                    e_status = "de_energized"
                    flow_mw = 0.0
                    util_pct = 0.0
                else:
                    flow_mw = round(
                        abs(node_load_mw[src_id] - node_load_mw[dst_id]) * 0.35
                        + 18.0 * self.load_multiplier,
                        1,
                    )
                    util_pct = round((flow_mw / cap) * 100.0, 1)
                    e_status = (
                        "overload"
                        if (
                            util_pct >= OVERLOAD_THRESHOLD_PCT
                            or node_status[src_id] == "overload"
                            or node_status[dst_id] == "overload"
                        )
                        else "normal"
                    )
            elif e_type == "mv_feeder":
                sub_id = src_id if self.graph.nodes[src_id]["node_type"] == "main_substation" else dst_id
                tr_id = dst_id if sub_id == src_id else src_id
                if node_status[sub_id] == "fault" or node_status[tr_id] in ("fault", "blackout", "backup_powered"):
                    e_status = "de_energized"
                    flow_mw = 0.0
                    util_pct = 0.0
                else:
                    flow_mw = round(node_load_mw[tr_id], 2)
                    util_pct = round((flow_mw / cap) * 100.0, 1)
                    e_status = (
                        "overload"
                        if (util_pct >= OVERLOAD_THRESHOLD_PCT or node_status[tr_id] == "overload")
                        else "normal"
                    )
            else:  # backup_tie
                if eid in edge_transfer_info:
                    e_status = "backup_transfer"
                    flow_mw = round(float(edge_transfer_info[eid]["transferred_mw"]), 2)
                    util_pct = round((flow_mw / cap) * 100.0, 1)
                elif node_status[src_id] in ("fault", "blackout") and node_status[dst_id] in ("fault", "blackout"):
                    e_status = "de_energized"
                    flow_mw = 0.0
                    util_pct = 0.0
                else:
                    e_status = "standby"
                    flow_mw = 0.0
                    util_pct = 0.0

            edges_out.append(
                {
                    "id": eid,
                    "code": e_data["code"],
                    "name": e_data["name"],
                    "edge_type": e_type,
                    "source_node_id": src_id,
                    "target_node_id": dst_id,
                    "district_slug": d_slug,
                    "neighborhood": str(e_data.get("neighborhood") or e_data.get("corridor") or ""),
                    "voltage_kv": e_data["voltage_kv"],
                    "capacity_mva": cap,
                    "capacity_mw": cap,
                    "flow_mw": flow_mw,
                    "current_load_mw": flow_mw,
                    "utilization_pct": util_pct,
                    "corridor": e_data["corridor"],
                    "status": e_status,
                    "coordinates": e_data["coordinates"],
                }
            )

        # 6. Aggregate affected neighborhoods & GeoJSON FeatureCollection
        affected_neighborhoods: list[dict[str, Any]] = []
        geojson_features: list[dict[str, Any]] = []
        blackout_neighborhoods_count = 0
        total_affected_population = 0

        for nh_key in sorted(transformers_by_nh.keys()):
            d_slug, nh_name = nh_key
            t_ids = transformers_by_nh[nh_key]
            statuses = [node_status[tid] for tid in t_ids]

            if any(st in ("fault", "blackout") for st in statuses):
                impact_level = "blackout"
            elif any(st == "backup_powered" for st in statuses):
                impact_level = "backup_powered"
            elif any(st == "overload" for st in statuses):
                impact_level = "overload"
            else:
                continue

            nh_meta = self.neighborhoods.get(nh_key)
            first_tr = self.graph.nodes[t_ids[0]]
            nh_lng = _finite_float(nh_meta["lng"] if nh_meta else first_tr["lng"], first_tr["lng"])
            nh_lat = _finite_float(nh_meta["lat"] if nh_meta else first_tr["lat"], first_tr["lat"])
            total_pop = int(nh_meta["population"]) if nh_meta else 15000

            # Allocate shed MW proportionally if a transformer covers multiple neighborhoods
            nh_shed_mw = 0.0
            for tid in t_ids:
                t_shed = transformer_shed_mw.get(tid, 0.0)
                if t_shed > 0.0:
                    n_served = max(1, len(self.graph.nodes[tid]["served_neighborhoods"]))
                    nh_shed_mw += t_shed / n_served
            nh_shed_mw = round(nh_shed_mw, 2)

            if impact_level == "blackout":
                affected_pop = total_pop
                blackout_neighborhoods_count += 1
            elif impact_level == "overload":
                affected_pop = int(round(total_pop * 0.30))
            else:
                # Rescued via backup tie: zero sustained outage population
                affected_pop = 0

            total_affected_population += affected_pop
            geom = nh_meta["geometry"] if nh_meta else None
            max_util = max((node_util_pct.get(tid, 0.0) for tid in t_ids), default=0.0)

            affected_neighborhoods.append(
                {
                    "name": nh_name,
                    "district_slug": d_slug,
                    "impact_level": impact_level,
                    "affected_population": affected_pop,
                    "total_population": total_pop,
                    "shed_mw": nh_shed_mw,
                    "utilization_pct": max_util,
                    "transformer_ids": t_ids,
                    "lng": nh_lng,
                    "lat": nh_lat,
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
                            "total_population": total_pop,
                            "shed_mw": nh_shed_mw,
                            "lng": nh_lng,
                            "lat": nh_lat,
                        },
                    }
                )

        severity_rank = {"blackout": 0, "overload": 1, "backup_powered": 2}
        affected_neighborhoods.sort(
            key=lambda x: (
                severity_rank.get(x["impact_level"], 3),
                -x["affected_population"],
                x["name"],
            )
        )

        # 7. Aggregate affected critical facilities (with hospital backup generator indicator)
        affected_facilities: list[dict[str, Any]] = []
        affected_hospitals_count = 0
        affected_schools_count = 0

        for fac in self.facilities:
            if d_filter != "all" and fac["district_slug"] != d_filter:
                continue
            tr_id = fac["energy_node_id"]
            tr_status = node_status.get(tr_id, "normal")
            if tr_status not in ("fault", "blackout", "overload", "backup_powered"):
                continue

            is_outage = tr_status in ("fault", "blackout")
            impact_level = "blackout" if is_outage else tr_status
            generator_active = bool(fac["is_hospital"] and is_outage)

            if fac["is_hospital"]:
                affected_hospitals_count += 1
            elif fac["domain"] == "education" or fac["facility_type"] in (
                "high_school",
                "university",
                "school",
            ):
                affected_schools_count += 1

            affected_facilities.append(
                {
                    "id": fac["id"],
                    "name": fac["name"],
                    "facility_type": fac["facility_type"],
                    "domain": fac["domain"],
                    "district_slug": fac["district_slug"],
                    "neighborhood": fac["neighborhood"],
                    "energy_node_id": tr_id,
                    "energy_node_name": fac["energy_node_name"],
                    "transformer_status": tr_status,
                    "impact_level": impact_level,
                    "generator_active": generator_active,
                    "lng": _finite_float(fac["lng"], 29.0),
                    "lat": _finite_float(fac["lat"], 41.0),
                }
            )

        affected_facilities.sort(
            key=lambda f: (
                0 if f["generator_active"] else 1,
                severity_rank.get(f["impact_level"], 3),
                0 if f["domain"] == "health" else 1,
                f["name"],
            )
        )

        # 8. Filter load transfers for requested district & assemble summary
        transfers_out = [
            {
                **x,
                "from_node_id": x["from_substation_id"],
                "from_name": x["from_substation_name"],
                "to_node_id": x["to_transformer_id"],
                "to_name": x["to_transformer_name"],
                "backup_utilization_pct": round(node_util_pct.get(x["from_substation_id"], 0.0), 1),
            }
            for x in active_transfers
            if d_filter == "all" or x["district_slug"] == d_filter
        ]

        avg_util = (
            round(sum(active_substation_utils) / len(active_substation_utils), 1)
            if active_substation_utils
            else 0.0
        )

        summary = {
            "total_nodes": len(nodes_out),
            "total_substations": total_substations,
            "total_transformers": total_transformers,
            "faulted_count": faulted_count,
            "overloaded_count": overloaded_count,
            "blackout_neighborhoods_count": blackout_neighborhoods_count,
            "backup_powered_count": backup_powered_count,
            "affected_population": total_affected_population,
            "shed_mw": round(total_shed_mw, 1),
            "total_load_mw": round(total_load_mw, 1),
            "total_capacity_mw": round(total_capacity_mw, 1),
            "avg_utilization_pct": avg_util,
            "affected_hospitals_count": affected_hospitals_count,
            "affected_schools_count": affected_schools_count,
            "active_transfers_count": len(transfers_out),
        }

        pack = city_registry.get(self.city_slug)
        base_mix = pack.generation_mix or ISTANBUL_GENERATION_MIX
        city_base_mw = float(
            pack.demo_presets.get("energy_base_mw") or pack.resolve_kpi_profile().default_mw
        )
        mix_total_mw = max(total_load_mw, city_base_mw * self.load_multiplier)
        enriched_mix = [
            {
                **item,
                "mw": round(mix_total_mw * float(item.get("share_pct", 0.0)) / 100.0, 1),
            }
            for item in base_mix
        ]

        return {
            "city": self.city_slug,
            "district": d_filter,
            "load_multiplier": self.load_multiplier,
            "auto_load_transfer": self.auto_load_transfer,
            "nodes": nodes_out,
            "edges": edges_out,
            "load_transfers": transfers_out,
            "generation_mix": enriched_mix,
            "affected_neighborhoods": affected_neighborhoods,
            "affected_neighborhood_geojson": {
                "type": "FeatureCollection",
                "features": geojson_features,
            },
            "affected_facilities": affected_facilities,
            "summary": summary,
        }


energy_engines = CityEnginePool(EnergySimulationEngine)
energy_engine = energy_engines.get(DEFAULT_CITY_SLUG)

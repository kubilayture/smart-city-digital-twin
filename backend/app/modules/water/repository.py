"""PostGIS topology loader, DB persistence helpers, and Redis codec for Water Digital Twin.

Strictly IO-bound data access only — zero hydraulic physics.
"""

from __future__ import annotations

import json
import logging
import uuid
from collections.abc import Mapping, Sequence
from collections.abc import Set as AbstractSet
from typing import Any

import networkx as nx
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models import District, Facility, InfraEdge, InfraNode, Neighborhood
from app.core.redis_ws import get_redis
from app.core.spatial.geo_math import polyline_length_km
from app.core.text import finite_float
from app.modules.water.schemas import (
    PILOT_EDGE_TYPES,
    PILOT_NODE_TYPES,
    VALVE_NODE_TYPES,
    WaterTopology,
)

logger = logging.getLogger(__name__)


def _parse_uuids(raw_ids: Sequence[str]) -> list[uuid.UUID]:
    parsed: list[uuid.UUID] = []
    for raw in raw_ids:
        try:
            parsed.append(uuid.UUID(raw))
        except ValueError:
            continue
    return parsed


async def load_water_topology(session: AsyncSession, city_slug: str) -> WaterTopology:
    """Load city hydraulic graph, neighborhoods, and linked facilities from PostGIS."""
    graph = nx.DiGraph()
    edges_by_id: dict[str, tuple[str, str]] = {}
    valve_open_ratios: dict[str, float] = {}
    burst_edges: set[str] = set()

    # 1. Districts map (scoped to city_slug)
    d_rows = (
        await session.execute(
            select(
                District.id, District.slug, District.name,
                District.population, District.center_lng, District.center_lat,
            ).where(District.city_slug == city_slug)
        )
    ).all()
    district_slug_by_id: dict[int, str] = {}
    districts: dict[str, dict[str, Any]] = {}
    district_names: dict[str, str] = {}
    for row in d_rows:
        slug, name = str(row.slug).strip().lower(), str(row.name)
        district_slug_by_id[int(row.id)] = slug
        district_names[slug] = name
        districts[slug] = {
            "id": int(row.id), "slug": slug, "name": name,
            "population": int(row.population or 0),
            "center_lng": finite_float(row.center_lng, 0.0),
            "center_lat": finite_float(row.center_lat, 0.0),
        }

    # 2. Water nodes
    node_stmt = select(
        InfraNode.id, InfraNode.node_type, InfraNode.name, InfraNode.district_id,
        InfraNode.status, InfraNode.properties,
        func.ST_X(InfraNode.geom).label("lng"), func.ST_Y(InfraNode.geom).label("lat"),
    ).where(
        InfraNode.city_slug == city_slug,
        InfraNode.domain == "water",
        InfraNode.node_type.in_(PILOT_NODE_TYPES),
    )
    for row in (await session.execute(node_stmt)).all():
        node_id = str(row.id)
        props = dict(row.properties or {})
        d_slug = str(props.get("district_slug") or district_slug_by_id.get(row.district_id or -1, "unknown"))
        neighborhood = str(props.get("neighborhood") or "")
        default_p = 5.8 if row.node_type == "reservoir" else (5.6 if row.node_type == "pump" else 0.0)
        base_pressure = finite_float(props.get("base_pressure_bar", default_p), default_p)

        if row.node_type in VALVE_NODE_TYPES:
            raw_ratio = 0.0 if row.status == "closed" else finite_float(props.get("open_ratio", 1.0), 1.0)
            valve_open_ratios[node_id] = max(0.0, min(1.0, raw_ratio))

        graph.add_node(
            node_id, id=node_id, name=row.name, node_type=row.node_type,
            district_slug=d_slug, neighborhood=neighborhood,
            lng=round(finite_float(row.lng, 0.0), 6), lat=round(finite_float(row.lat, 0.0), 6),
            base_pressure_bar=base_pressure, properties=props,
        )

    # 3. Water pipe edges
    edge_stmt = select(
        InfraEdge.id, InfraEdge.edge_type, InfraEdge.name,
        InfraEdge.source_node_id, InfraEdge.target_node_id,
        InfraEdge.capacity, InfraEdge.current_load, InfraEdge.status, InfraEdge.properties,
        func.ST_AsGeoJSON(InfraEdge.geom).label("geojson"),
    ).where(
        InfraEdge.city_slug == city_slug,
        InfraEdge.domain == "water",
        InfraEdge.edge_type.in_(PILOT_EDGE_TYPES),
    )
    for row in (await session.execute(edge_stmt)).all():
        if row.source_node_id is None or row.target_node_id is None:
            continue
        src_id, dst_id = str(row.source_node_id), str(row.target_node_id)
        if src_id not in graph or dst_id not in graph:
            continue

        edge_id = str(row.id)
        props = dict(row.properties or {})
        geom_obj = json.loads(row.geojson)
        coords: list[list[float]] = [
            [round(finite_float(c[0], 0.0), 6), round(finite_float(c[1], 0.0), 6)]
            for c in geom_obj.get("coordinates", [])
        ]
        d_slug = str(props.get("district_slug") or graph.nodes[dst_id]["district_slug"])
        neighborhood = str(props.get("neighborhood") or graph.nodes[dst_id]["neighborhood"])
        street_name = str(props.get("street_name") or row.name)
        diameter_mm = int(props.get("diameter_mm") or 350)
        base_flow_ls = finite_float(props.get("base_flow_ls") or row.current_load or 120.0, 120.0)
        is_backup = bool(props.get("is_backup", False))
        length_km = polyline_length_km(coords, min_km=0.05) if len(coords) >= 2 else 0.25

        if row.status == "burst":
            burst_edges.add(edge_id)

        graph.add_edge(
            src_id, dst_id, id=edge_id, name=row.name, street_name=street_name,
            edge_type=row.edge_type, diameter_mm=diameter_mm,
            source_node_id=src_id, target_node_id=dst_id,
            district_slug=d_slug, neighborhood=neighborhood,
            base_flow_ls=base_flow_ls, is_backup=is_backup,
            length_km=round(length_km, 3), coordinates=coords, properties=props,
        )
        edges_by_id[edge_id] = (src_id, dst_id)

    # 4. City neighborhoods (fast LOD1 polygon with geom fallback)
    nh_geom_expr = func.coalesce(Neighborhood.geom_lod1, Neighborhood.geom)
    n_stmt = select(
        Neighborhood.id, Neighborhood.district_id, Neighborhood.name,
        Neighborhood.population, func.ST_AsGeoJSON(nh_geom_expr, 5).label("geojson"),
    ).where(Neighborhood.city_slug == city_slug)
    neighborhoods: dict[tuple[str, str], dict[str, Any]] = {}
    for row in (await session.execute(n_stmt)).all():
        d_slug = district_slug_by_id.get(int(row.district_id), "")
        if d_slug:
            neighborhoods[(d_slug, row.name)] = {
                "id": int(row.id), "district_slug": d_slug, "name": row.name,
                "population": int(row.population or 0), "geometry": json.loads(row.geojson),
            }

    # 5. Facilities linked via water_node_id
    f_stmt = select(
        Facility.id, Facility.domain, Facility.facility_type, Facility.name,
        Facility.district_id, Facility.water_node_id, Facility.properties,
        func.ST_X(Facility.geom).label("lng"), func.ST_Y(Facility.geom).label("lat"),
    ).where(Facility.city_slug == city_slug, Facility.water_node_id.is_not(None))
    facilities: list[dict[str, Any]] = []
    for row in (await session.execute(f_stmt)).all():
        wn_id = str(row.water_node_id)
        if wn_id not in graph:
            continue
        props = dict(row.properties or {})
        node_meta = graph.nodes[wn_id]
        d_slug = str(props.get("district_slug") or district_slug_by_id.get(row.district_id or -1, node_meta["district_slug"]))
        facilities.append(
            {
                "id": str(row.id), "name": row.name, "facility_type": row.facility_type,
                "domain": row.domain, "district_slug": d_slug,
                "neighborhood": str(props.get("neighborhood") or node_meta["neighborhood"]),
                "water_node_id": wn_id,
                "lng": round(finite_float(row.lng, node_meta["lng"]), 6),
                "lat": round(finite_float(row.lat, node_meta["lat"]), 6),
            }
        )

    return WaterTopology(
        city_slug=city_slug, graph=graph, edges_by_id=edges_by_id,
        districts=districts, district_names=district_names,
        neighborhoods=neighborhoods, facilities=facilities,
        default_valve_open_ratios=valve_open_ratios, default_burst_edges=burst_edges,
    )


async def load_water_dams(session: AsyncSession, city_slug: str) -> list[Any]:
    """Query water dam `InfraNode` rows for `city_slug` ordered by name."""
    stmt = (
        select(
            InfraNode.id, InfraNode.name, InfraNode.status, InfraNode.properties,
            func.ST_X(InfraNode.geom).label("lng"), func.ST_Y(InfraNode.geom).label("lat"),
        )
        .where(
            InfraNode.city_slug == city_slug,
            InfraNode.domain == "water",
            InfraNode.node_type == "dam",
        )
        .order_by(InfraNode.name.asc())
    )
    return list((await session.execute(stmt)).all())


async def persist_valve_ratio(session: AsyncSession, valve_id: str, open_ratio: float) -> None:
    """Stage valve status & `open_ratio` property update on `InfraNode` (uncommitted)."""
    try:
        node_uuid = uuid.UUID(valve_id)
    except ValueError:
        return
    db_node = await session.get(InfraNode, node_uuid)
    if db_node is not None:
        db_node.status = "closed" if open_ratio <= 0.0 else ("throttled" if open_ratio < 0.99 else "operational")
        props = dict(db_node.properties or {})
        props["open_ratio"] = open_ratio
        db_node.properties = props


async def persist_pipe_burst(session: AsyncSession, edge_id: str, active: bool) -> None:
    """Stage pipe burst status update on `InfraEdge` (uncommitted)."""
    try:
        edge_uuid = uuid.UUID(edge_id)
    except ValueError:
        return
    db_edge = await session.get(InfraEdge, edge_uuid)
    if db_edge is not None:
        db_edge.status = "burst" if active else "operational"


async def persist_water_reset(
    session: AsyncSession,
    reset_valve_ids: Sequence[str],
    cleared_burst_ids: Sequence[str],
) -> None:
    """Stage operational status restoration for reset valves and cleared pipe bursts."""
    valve_uuids = _parse_uuids(reset_valve_ids)
    if valve_uuids:
        db_nodes = (await session.scalars(select(InfraNode).where(InfraNode.id.in_(valve_uuids)))).all()
        for node in db_nodes:
            node.status = "operational"
            props = dict(node.properties or {})
            props["open_ratio"] = 1.0
            node.properties = props

    edge_uuids = _parse_uuids(cleared_burst_ids)
    if edge_uuids:
        db_edges = (await session.scalars(select(InfraEdge).where(InfraEdge.id.in_(edge_uuids)))).all()
        for edge in db_edges:
            edge.status = "operational"


async def load_water_redis_state(
    redis_state_key: str,
    valid_valve_ids: AbstractSet[str],
    valid_edge_ids: AbstractSet[str],
) -> tuple[dict[str, float], set[str]] | None:
    """Read persisted mutable water valve/burst state from Redis, or return `None`."""
    try:
        raw = await get_redis().get(redis_state_key)
        if not raw:
            return None
        saved = json.loads(raw)
        valve_updates: dict[str, float] = {}
        saved_valves = saved.get("valve_open_ratios", {})
        if isinstance(saved_valves, dict):
            for vid, ratio in saved_valves.items():
                if vid in valid_valve_ids:
                    valve_updates[vid] = max(0.0, min(1.0, finite_float(ratio, 1.0)))
        saved_bursts = saved.get("burst_edges", [])
        burst_set = (
            {str(eid) for eid in saved_bursts if str(eid) in valid_edge_ids}
            if isinstance(saved_bursts, list)
            else set()
        )
        return valve_updates, burst_set
    except Exception as exc:
        logger.debug("Could not read water sim state from Redis: %s", exc)
        return None


async def save_water_redis_state(
    redis_state_key: str,
    valve_open_ratios: Mapping[str, float],
    burst_edges: AbstractSet[str],
) -> None:
    """Persist mutable water valve & burst state to Redis."""
    payload = {"valve_open_ratios": dict(valve_open_ratios), "burst_edges": sorted(burst_edges)}
    try:
        await get_redis().set(redis_state_key, json.dumps(payload))
    except Exception as exc:
        logger.warning("Failed to sync water simulation state to Redis: %s", exc)

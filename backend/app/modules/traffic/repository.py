"""PostGIS road-mesh loader and Redis state codec for the Traffic domain."""

from __future__ import annotations

import json
import logging
import uuid
from collections.abc import Mapping, Sequence
from typing import Any

import networkx as nx
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.cities.registry import city_registry
from app.core.models import District, InfraEdge, InfraNode
from app.core.redis_ws import get_redis
from app.core.spatial.geo_math import polyline_length_km
from app.core.text import finite_float
from app.modules.traffic.schemas import (
    INCIDENT_DEFAULT_CAPACITY_FACTOR,
    INCIDENT_STATUS_MAP,
    MAX_DEMAND_MULTIPLIER,
    MIN_DEMAND_MULTIPLIER,
    TRAFFIC_EDGE_TYPES,
    TRAFFIC_NODE_TYPES,
    TrafficTopology,
)

logger = logging.getLogger(__name__)


def traffic_redis_key(city_slug: str) -> str:
    """Return the city-scoped Redis key storing mutable traffic simulation state."""
    return f"twin:sim:{city_slug}:traffic:state"


async def load_traffic_topology(session: AsyncSession, city_slug: str) -> TrafficTopology:
    """Load districts, road intersections/segments, and pack transit lines for `city_slug`."""
    pack = city_registry.get(city_slug)
    default_center = (float(pack.camera.lng), float(pack.camera.lat))
    transit_lines = [dict(line) for line in pack.transit_lines]

    graph = nx.Graph()
    edges_by_id: dict[str, tuple[str, str]] = {}
    incidents: dict[str, dict[str, Any]] = {}

    d_rows = (
        await session.execute(
            select(District.id, District.slug, District.name, District.side).where(
                District.city_slug == city_slug
            )
        )
    ).all()
    district_slug_by_id: dict[int, str] = {}
    districts_map: dict[str, dict[str, Any]] = {}
    for row in d_rows:
        slug = str(row.slug)
        district_slug_by_id[int(row.id)] = slug
        districts_map[slug] = {
            "id": int(row.id),
            "slug": slug,
            "name": str(row.name),
            "side": str(row.side),
        }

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
        InfraNode.city_slug == city_slug,
        InfraNode.domain == "traffic",
        InfraNode.node_type.in_(TRAFFIC_NODE_TYPES),
    )
    for row in (await session.execute(node_stmt)).all():
        node_id = str(row.id)
        props = dict(row.properties or {})
        d_slug = str(
            props.get("district_slug") or district_slug_by_id.get(row.district_id or -1, "unknown")
        )
        graph.add_node(
            node_id,
            id=node_id,
            name=row.name,
            node_type=row.node_type,
            district_slug=d_slug,
            neighborhood=str(props.get("neighborhood") or ""),
            lng=round(finite_float(row.lng, default_center[0]), 6),
            lat=round(finite_float(row.lat, default_center[1]), 6),
            properties=props,
        )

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
        InfraEdge.city_slug == city_slug,
        InfraEdge.domain == "traffic",
        InfraEdge.edge_type.in_(TRAFFIC_EDGE_TYPES),
    )
    for row in (await session.execute(edge_stmt)).all():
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

        d_slug = str(props.get("district_slug") or graph.nodes[src_id]["district_slug"])
        neighborhood = str(props.get("neighborhood") or graph.nodes[src_id]["neighborhood"])
        road_name = str(props.get("road_name") or row.name)
        road_class = str(props.get("road_class") or row.edge_type)
        lanes = int(props.get("lanes") or (4 if road_class == "highway" else 2))
        capacity_vph = float(props.get("capacity_vph") or row.capacity or 1800.0)
        base_flow_vph = float(props.get("base_flow_vph") or row.current_load or 1100.0)
        default_free_speed = (
            80.0 if road_class == "highway" else (55.0 if road_class == "arterial" else 42.0)
        )
        free_flow_speed_kmh = float(props.get("free_flow_speed_kmh", default_free_speed))
        computed_len = 0.35 if len(coords) < 2 else round(polyline_length_km(coords, min_km=0.15), 3)
        length_km = float(props.get("length_km") or computed_len)

        if row.status in ("closed", "closure", "roadwork", "accident"):
            inc_type = "closure" if row.status in ("closed", "closure") else str(row.status)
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

    return TrafficTopology(
        city_slug=city_slug,
        graph=graph,
        edges_by_id=edges_by_id,
        districts=districts_map,
        initial_incidents=incidents,
        transit_lines=transit_lines,
        default_center=default_center,
    )


def encode_traffic_state(incidents: dict[str, dict[str, Any]], demand_multiplier: float) -> str:
    """Serialize mutable traffic simulation state to JSON."""
    return json.dumps({"incidents": incidents, "demand_multiplier": demand_multiplier})


def decode_traffic_state(
    payload: dict[str, Any],
    *,
    valid_edge_ids: set[str] | dict[str, Any],
) -> tuple[dict[str, dict[str, Any]], float]:
    """Sanitize a deserialized traffic state dict into `(incidents, demand_multiplier)`."""
    restored: dict[str, dict[str, Any]] = {}
    saved_inc = payload.get("incidents", {})
    if isinstance(saved_inc, dict):
        for eid, meta in saved_inc.items():
            eid_s = str(eid)
            if eid_s not in valid_edge_ids or not isinstance(meta, dict):
                continue
            inc_type = str(meta.get("incident_type", "roadwork"))
            if inc_type not in INCIDENT_DEFAULT_CAPACITY_FACTOR:
                continue
            cf = finite_float(
                meta.get("capacity_factor"),
                INCIDENT_DEFAULT_CAPACITY_FACTOR[inc_type],
            )
            restored[eid_s] = {
                "incident_type": inc_type,
                "capacity_factor": round(max(0.0, min(1.0, cf)), 3),
            }

    raw_mult = finite_float(payload.get("demand_multiplier"), 1.0)
    demand_mult = round(max(MIN_DEMAND_MULTIPLIER, min(MAX_DEMAND_MULTIPLIER, raw_mult)), 2)
    return restored, demand_mult


async def load_traffic_redis_state(
    city_slug: str,
    *,
    valid_edge_ids: set[str] | dict[str, Any],
) -> tuple[dict[str, dict[str, Any]], float] | None:
    """Fetch and decode persisted traffic simulation state from Redis if present."""
    try:
        raw = await get_redis().get(traffic_redis_key(city_slug))
        if not raw:
            return None
        saved = json.loads(raw)
        if not isinstance(saved, dict):
            return None
        return decode_traffic_state(saved, valid_edge_ids=valid_edge_ids)
    except Exception as exc:
        logger.debug("Could not read traffic sim state from Redis: %s", exc)
        return None


async def persist_road_incident(
    session: AsyncSession,
    edge_id: str,
    incident_entry: Mapping[str, Any] | None,
) -> None:
    """Stage road incident status & properties update on `InfraEdge` (uncommitted)."""
    try:
        edge_uuid = uuid.UUID(edge_id)
    except ValueError:
        return
    db_edge = await session.get(InfraEdge, edge_uuid)
    if db_edge is None:
        return
    props = dict(db_edge.properties or {})
    if incident_entry is None:
        db_edge.status = "operational"
        props.pop("incident_type", None)
        props.pop("capacity_factor", None)
    else:
        inc_type = str(incident_entry["incident_type"])
        db_edge.status = INCIDENT_STATUS_MAP[inc_type]
        props["incident_type"] = inc_type
        props["capacity_factor"] = incident_entry["capacity_factor"]
    db_edge.properties = props


async def persist_traffic_reset(
    session: AsyncSession,
    cleared_edge_ids: Sequence[str],
) -> None:
    """Stage operational status restoration for cleared traffic incident edges."""
    edge_uuids: list[uuid.UUID] = []
    for eid in cleared_edge_ids:
        try:
            edge_uuids.append(uuid.UUID(eid))
        except ValueError:
            continue
    if not edge_uuids:
        return
    db_edges = (await session.scalars(select(InfraEdge).where(InfraEdge.id.in_(edge_uuids)))).all()
    for edge in db_edges:
        edge.status = "operational"
        props = dict(edge.properties or {})
        props.pop("incident_type", None)
        props.pop("capacity_factor", None)
        edge.properties = props


async def save_traffic_redis_state(
    city_slug: str,
    incidents: dict[str, dict[str, Any]],
    demand_multiplier: float,
) -> None:
    """Persist mutable traffic simulation state to Redis."""
    try:
        await get_redis().set(
            traffic_redis_key(city_slug),
            encode_traffic_state(incidents, demand_multiplier),
        )
    except Exception as exc:
        logger.warning("Failed to sync traffic simulation state to Redis: %s", exc)

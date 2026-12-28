"""PostGIS 154kV/34.5kV topology loader and Redis persistence codec for Energy Grid.

Strictly IO-bound data access only — zero electrical load-flow physics.
"""

from __future__ import annotations

import json
import logging
import uuid
from collections.abc import Sequence
from collections.abc import Set as AbstractSet
from typing import Any

import networkx as nx
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.cities.registry import city_registry
from app.core.models import District, Facility, InfraEdge, InfraNode, Neighborhood
from app.core.redis_ws import get_redis
from app.core.text import finite_float
from app.modules.energy.schemas import (
    MAX_LOAD_MULTIPLIER,
    MIN_LOAD_MULTIPLIER,
    PILOT_ENERGY_EDGE_TYPES,
    PILOT_ENERGY_NODE_TYPES,
    EnergyTopology,
)

logger = logging.getLogger(__name__)


def _round_finite(val: Any, fallback: float) -> float:
    return round(finite_float(val, fallback), 6)


async def load_energy_topology(session: AsyncSession, city_slug: str) -> EnergyTopology:
    """Load city 154 kV / 34.5 kV topology, neighborhoods, and linked facilities from PostGIS."""
    pack = city_registry.get(city_slug)
    fb_lng, fb_lat = float(pack.camera.lng), float(pack.camera.lat)
    default_operator = str(pack.branding.get("energy_agency") or "EDAŞ")

    graph = nx.Graph()
    edges_by_id: dict[str, tuple[str, str]] = {}
    primary_sub_by_tr: dict[str, str] = {}
    trs_by_sub: dict[str, list[str]] = {}
    faulted_nodes: set[str] = set()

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
            "center_lng": finite_float(row.center_lng, fb_lng),
            "center_lat": finite_float(row.center_lat, fb_lat),
        }

    # 2. Energy nodes (154 kV substations & 34.5 kV transformers)
    node_stmt = select(
        InfraNode.id, InfraNode.node_type, InfraNode.name, InfraNode.district_id,
        InfraNode.status, InfraNode.properties,
        func.ST_X(InfraNode.geom).label("lng"), func.ST_Y(InfraNode.geom).label("lat"),
    ).where(
        InfraNode.city_slug == city_slug,
        InfraNode.domain == "energy",
        InfraNode.node_type.in_(PILOT_ENERGY_NODE_TYPES),
    )
    for row in (await session.execute(node_stmt)).all():
        node_id = str(row.id)
        props = dict(row.properties or {})
        d_slug = str(props.get("district_slug") or district_slug_by_id.get(row.district_id or -1, "unknown"))
        neighborhood = str(props.get("neighborhood") or "")
        raw_served = props.get("served_neighborhoods")
        served_nhs = (
            [str(x) for x in raw_served if x]
            if isinstance(raw_served, list) and raw_served
            else ([neighborhood] if neighborhood else [])
        )
        is_sub = row.node_type == "main_substation"
        if row.status in ("fault", "faulted", "outage"):
            faulted_nodes.add(node_id)

        graph.add_node(
            node_id, id=node_id, code=str(props.get("code") or node_id), name=row.name,
            node_type=row.node_type, district_slug=d_slug, neighborhood=neighborhood,
            served_neighborhoods=served_nhs,
            voltage_kv=finite_float(props.get("voltage_kv"), 154.0 if is_sub else 34.5),
            capacity_mva=finite_float(props.get("capacity_mva"), 150.0 if is_sub else 38.0),
            base_load_mw=finite_float(props.get("base_load_mw"), 0.0 if is_sub else 22.0),
            served_customers=int(props.get("served_customers") or 0),
            nearby_water_nodes=list(props.get("nearby_water_nodes") or []),
            operator=str(props.get("operator") or default_operator),
            lng=_round_finite(row.lng, fb_lng), lat=_round_finite(row.lat, fb_lat),
            properties=props,
        )

    # 3. Energy edges (hv_line, mv_feeder, backup_tie)
    edge_stmt = select(
        InfraEdge.id, InfraEdge.edge_type, InfraEdge.name,
        InfraEdge.source_node_id, InfraEdge.target_node_id,
        InfraEdge.capacity, InfraEdge.current_load, InfraEdge.status, InfraEdge.properties,
        func.ST_AsGeoJSON(InfraEdge.geom).label("geojson"),
    ).where(
        InfraEdge.city_slug == city_slug,
        InfraEdge.domain == "energy",
        InfraEdge.edge_type.in_(PILOT_ENERGY_EDGE_TYPES),
    )
    for row in (await session.execute(edge_stmt)).all():
        if row.source_node_id is None or row.target_node_id is None:
            continue
        src_id, dst_id = str(row.source_node_id), str(row.target_node_id)
        if src_id not in graph or dst_id not in graph:
            continue

        edge_id = str(row.id)
        props = dict(row.properties or {})
        coords = [
            [_round_finite(c[0], fb_lng), _round_finite(c[1], fb_lat)]
            for c in json.loads(row.geojson).get("coordinates", [])
        ]
        if row.edge_type == "mv_feeder":
            if graph.nodes[src_id]["node_type"] == "main_substation":
                primary_sub_by_tr[dst_id] = src_id
                trs_by_sub.setdefault(src_id, []).append(dst_id)
            elif graph.nodes[dst_id]["node_type"] == "main_substation":
                primary_sub_by_tr[src_id] = dst_id
                trs_by_sub.setdefault(dst_id, []).append(src_id)

        graph.add_edge(
            src_id, dst_id, id=edge_id, code=str(props.get("code") or edge_id), name=row.name,
            edge_type=row.edge_type, source_node_id=src_id, target_node_id=dst_id,
            district_slug=str(props.get("district_slug") or graph.nodes[src_id]["district_slug"]),
            voltage_kv=finite_float(props.get("voltage_kv"), 154.0 if row.edge_type == "hv_line" else 34.5),
            capacity_mva=finite_float(props.get("capacity_mva") or row.capacity or 45.0, 45.0),
            corridor=str(props.get("corridor") or ""), coordinates=coords, properties=props,
        )
        edges_by_id[edge_id] = (src_id, dst_id)

    # 4. City neighborhoods (LOD1 polygon with geom fallback + centroids)
    nh_geom_expr = func.coalesce(Neighborhood.geom_lod1, Neighborhood.geom)
    n_stmt = select(
        Neighborhood.id, Neighborhood.district_id, Neighborhood.name,
        Neighborhood.population, Neighborhood.center_lng, Neighborhood.center_lat,
        func.ST_AsGeoJSON(nh_geom_expr, 5).label("geojson"),
    ).where(Neighborhood.city_slug == city_slug)
    neighborhoods: dict[tuple[str, str], dict[str, Any]] = {}
    for row in (await session.execute(n_stmt)).all():
        d_slug = district_slug_by_id.get(int(row.district_id), "")
        if d_slug:
            neighborhoods[(d_slug, row.name)] = {
                "id": int(row.id), "district_slug": d_slug, "name": row.name,
                "population": int(row.population or 0),
                "lng": _round_finite(row.center_lng, fb_lng),
                "lat": _round_finite(row.center_lat, fb_lat),
                "geometry": json.loads(row.geojson),
            }

    # 5. Facilities linked via energy_node_id
    f_stmt = select(
        Facility.id, Facility.domain, Facility.facility_type, Facility.name,
        Facility.district_id, Facility.energy_node_id, Facility.properties,
        func.ST_X(Facility.geom).label("lng"), func.ST_Y(Facility.geom).label("lat"),
    ).where(Facility.city_slug == city_slug, Facility.energy_node_id.is_not(None))
    facilities: list[dict[str, Any]] = []
    hospital_transformers: set[str] = set()
    for row in (await session.execute(f_stmt)).all():
        en_id = str(row.energy_node_id)
        if en_id not in graph:
            continue
        props = dict(row.properties or {})
        node_meta = graph.nodes[en_id]
        d_slug = str(props.get("district_slug") or district_slug_by_id.get(row.district_id or -1, node_meta["district_slug"]))
        is_hospital = row.domain == "health" or "hospital" in str(row.facility_type)
        if is_hospital:
            hospital_transformers.add(en_id)
        facilities.append(
            {
                "id": str(row.id), "name": row.name, "facility_type": row.facility_type,
                "domain": row.domain, "district_slug": d_slug,
                "neighborhood": str(props.get("neighborhood") or node_meta["neighborhood"]),
                "energy_node_id": en_id, "energy_node_name": node_meta["name"],
                "is_hospital": is_hospital,
                "lng": _round_finite(row.lng, node_meta["lng"]),
                "lat": _round_finite(row.lat, node_meta["lat"]),
            }
        )

    return EnergyTopology(
        city_slug=city_slug, graph=graph, edges_by_id=edges_by_id,
        primary_substation_by_transformer=primary_sub_by_tr,
        transformers_by_substation=trs_by_sub, districts=districts,
        district_names=district_names, neighborhoods=neighborhoods,
        facilities=facilities, hospital_transformers=hospital_transformers,
        default_faulted_nodes=faulted_nodes,
    )


async def load_energy_redis_state(
    redis_state_key: str,
    valid_node_ids: AbstractSet[str],
) -> tuple[set[str], float, bool] | None:
    """Read persisted mutable energy simulation state from Redis, or return `None`."""
    try:
        raw = await get_redis().get(redis_state_key)
        if not raw:
            return None
        saved = json.loads(raw)
        raw_faults = saved.get("faulted_nodes", [])
        faults = {str(nid) for nid in raw_faults if str(nid) in valid_node_ids} if isinstance(raw_faults, list) else set()
        mult = round(
            max(MIN_LOAD_MULTIPLIER, min(MAX_LOAD_MULTIPLIER, finite_float(saved.get("load_multiplier", 1.0), 1.0))),
            2,
        )
        return faults, mult, bool(saved.get("auto_load_transfer", True))
    except Exception as exc:
        logger.debug("Could not read energy sim state from Redis: %s", exc)
        return None


async def persist_substation_fault(
    session: AsyncSession,
    node_id: str,
    is_faulted: bool,
) -> None:
    """Stage substation/transformer fault status update on `InfraNode` (uncommitted)."""
    try:
        node_uuid = uuid.UUID(node_id)
    except ValueError:
        return
    db_node = await session.get(InfraNode, node_uuid)
    if db_node is not None:
        db_node.status = "fault" if is_faulted else "operational"


async def persist_energy_reset(
    session: AsyncSession,
    cleared_node_ids: Sequence[str],
) -> None:
    """Stage operational status restoration for cleared faulted energy nodes."""
    node_uuids: list[uuid.UUID] = []
    for nid in cleared_node_ids:
        try:
            node_uuids.append(uuid.UUID(nid))
        except ValueError:
            continue
    if not node_uuids:
        return
    db_nodes = (await session.scalars(select(InfraNode).where(InfraNode.id.in_(node_uuids)))).all()
    for node in db_nodes:
        node.status = "operational"


async def save_energy_redis_state(
    redis_state_key: str,
    faulted_nodes: AbstractSet[str],
    load_multiplier: float,
    auto_load_transfer: bool,
) -> None:
    """Persist mutable energy fault, peak-load, and backup-transfer state to Redis."""
    payload = {
        "faulted_nodes": sorted(faulted_nodes),
        "load_multiplier": load_multiplier,
        "auto_load_transfer": auto_load_transfer,
    }
    try:
        await get_redis().set(redis_state_key, json.dumps(payload))
    except Exception as exc:
        logger.warning("Failed to sync energy simulation state to Redis: %s", exc)

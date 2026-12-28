"""Idempotent seeder for Ankara (06) districts, pilot neighborhoods, and 5-domain networks."""

from __future__ import annotations

import logging
import random

from geoalchemy2.shape import from_shape
from shapely.geometry import Point, Polygon
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.cities.ankara.data import (
    ANKARA_BOUNDARY_COORDS,
    ANKARA_DISTRICTS,
    ANKARA_EDUCATION_FACILITIES,
    ANKARA_ENERGY_EDGES,
    ANKARA_ENERGY_NODES,
    ANKARA_HEALTH_FACILITIES,
    ANKARA_INITIAL_ALERTS,
    ANKARA_KPI_PROFILE,
    ANKARA_PILOT_NEIGHBORHOODS,
    ANKARA_TRAFFIC_EDGES,
    ANKARA_TRAFFIC_NODES,
    ANKARA_WATER_EDGES,
    ANKARA_WATER_NODES,
    CITY_SLUG,
)
from app.cities.seeding_helpers import seed_baseline_telemetry_24h, seed_initial_alerts
from app.core.models import District, Facility, InfraEdge, InfraNode, Neighborhood
from app.core.spatial.geometry_ops import curved_line, partition_voronoi

logger = logging.getLogger(__name__)


async def _seed_water(session: AsyncSession, d_map: dict[str, District]) -> dict[str, InfraNode]:
    nodes: dict[str, InfraNode] = {}
    coords = {c: (lng, lat) for c, _, _, _, _, lng, lat in ANKARA_WATER_NODES}
    for code, ntype, name, dslug, nh, lng, lat in ANKARA_WATER_NODES:
        n = InfraNode(
            city_slug=CITY_SLUG, domain="water", node_type=ntype, name=name,
            district_id=d_map[dslug].id, status="operational",
            properties={
                "code": code, "district_slug": dslug, "neighborhood": nh,
                "pilot_network": True, "open_ratio": 1.0,
                "base_pressure_bar": 5.6 if ntype == "reservoir" else 5.0,
            },
            geom=from_shape(Point(lng, lat), srid=4326),
        )
        session.add(n)
        nodes[code] = n
    await session.flush()

    for src, dst, etype, name, street, dslug, nh, diam, flow in ANKARA_WATER_EDGES:
        session.add(
            InfraEdge(
                city_slug=CITY_SLUG, domain="water", edge_type=etype, name=name,
                source_node_id=nodes[src].id, target_node_id=nodes[dst].id,
                capacity=float(flow), current_load=float(flow * 0.85), status="operational",
                properties={
                    "district_slug": dslug, "neighborhood": nh, "street_name": street,
                    "diameter_mm": diam, "base_flow_ls": flow,
                    "is_backup": "Yedek" in name, "pilot_network": True,
                },
                geom=from_shape(curved_line(coords[src], coords[dst], bend=0.05), srid=4326),
            )
        )
    return nodes


async def _seed_traffic(session: AsyncSession, d_map: dict[str, District]) -> None:
    nodes: dict[str, InfraNode] = {}
    coords = {c: (lng, lat) for c, _, _, _, lng, lat in ANKARA_TRAFFIC_NODES}
    for code, name, dslug, nh, lng, lat in ANKARA_TRAFFIC_NODES:
        n = InfraNode(
            city_slug=CITY_SLUG, domain="traffic", node_type="intersection", name=name,
            district_id=d_map[dslug].id, status="operational",
            properties={"code": code, "district_slug": dslug, "neighborhood": nh, "pilot_network": True},
            geom=from_shape(Point(lng, lat), srid=4326),
        )
        session.add(n)
        nodes[code] = n
    await session.flush()

    for src, dst, rname, rclass, lanes, cap, flow, ff, dslug, nh in ANKARA_TRAFFIC_EDGES:
        session.add(
            InfraEdge(
                city_slug=CITY_SLUG, domain="traffic", edge_type=rclass, name=rname,
                source_node_id=nodes[src].id, target_node_id=nodes[dst].id,
                capacity=float(cap), current_load=float(flow), status="operational",
                properties={
                    "district_slug": dslug, "neighborhood": nh, "road_name": rname,
                    "road_class": rclass, "lanes": lanes, "capacity_vph": cap,
                    "base_flow_vph": flow, "free_flow_speed_kmh": ff, "pilot_network": True,
                },
                geom=from_shape(curved_line(coords[src], coords[dst], bend=0.02), srid=4326),
            )
        )


async def _seed_energy(session: AsyncSession, d_map: dict[str, District]) -> dict[str, InfraNode]:
    nodes: dict[str, InfraNode] = {}
    coords = {c: (lng, lat) for c, *_, lng, lat in ANKARA_ENERGY_NODES}
    for code, ntype, name, dslug, nh, served, kv, cap, load, cust, lng, lat in ANKARA_ENERGY_NODES:
        n = InfraNode(
            city_slug=CITY_SLUG, domain="energy", node_type=ntype, name=name,
            district_id=d_map[dslug].id, status="operational",
            properties={
                "code": code, "district_slug": dslug, "neighborhood": nh,
                "served_neighborhoods": served, "voltage_kv": kv, "capacity_mva": cap,
                "base_load_mw": load, "served_customers": cust,
                "operator": "TEİAŞ / Başkent EDAŞ", "pilot_network": True,
            },
            geom=from_shape(Point(lng, lat), srid=4326),
        )
        session.add(n)
        nodes[code] = n
    await session.flush()

    for src, dst, etype, name, kv, cap, dslug, nh in ANKARA_ENERGY_EDGES:
        session.add(
            InfraEdge(
                city_slug=CITY_SLUG, domain="energy", edge_type=etype, name=name,
                source_node_id=nodes[src].id, target_node_id=nodes[dst].id,
                capacity=cap, current_load=cap * 0.62 if etype != "backup_tie" else 0.0,
                status="operational",
                properties={
                    "code": f"{src}_{dst}", "district_slug": dslug, "neighborhood": nh,
                    "voltage_kv": kv, "capacity_mva": cap, "pilot_network": True,
                },
                geom=from_shape(curved_line(coords[src], coords[dst], bend=0.03), srid=4326),
            )
        )
    return nodes


def _seed_facilities(
    session: AsyncSession, d_map: dict[str, District],
    w_nodes: dict[str, InfraNode], e_nodes: dict[str, InfraNode],
) -> None:
    for name, ftype, dslug, nh, beds, er, icu, er_o, icu_o, amb, tr, wn, en, lng, lat in ANKARA_HEALTH_FACILITIES:
        session.add(
            Facility(
                city_slug=CITY_SLUG, domain="health", facility_type=ftype, name=name,
                district_id=d_map[dslug].id, capacity=beds, current_occupancy=int(beds * er_o / 100),
                water_node_id=w_nodes[wn].id, energy_node_id=e_nodes[en].id,
                properties={
                    "district_slug": dslug, "neighborhood": nh, "bed_capacity": beds,
                    "er_beds": er, "icu_beds": icu, "base_er_occupancy_pct": float(er_o),
                    "base_icu_occupancy_pct": float(icu_o), "ambulances_available": amb,
                    "trauma_level": tr, "is_pilot_district": True,
                },
                geom=from_shape(Point(lng, lat), srid=4326),
            )
        )
    for name, ftype, dslug, nh, cap, enr, rooms, shuttles, wn, en, lng, lat in ANKARA_EDUCATION_FACILITIES:
        session.add(
            Facility(
                city_slug=CITY_SLUG, domain="education", facility_type=ftype, name=name,
                district_id=d_map[dslug].id, capacity=cap, current_occupancy=enr,
                water_node_id=w_nodes[wn].id, energy_node_id=e_nodes[en].id,
                properties={
                    "district_slug": dslug, "neighborhood": nh, "student_capacity": cap,
                    "enrolled_students": enr, "classrooms": rooms, "shuttle_buses": shuttles,
                    "is_pilot_district": True,
                },
                geom=from_shape(Point(lng, lat), srid=4326),
            )
        )


async def seed_ankara_city(session: AsyncSession) -> None:
    """Idempotently seed all 25 Ankara districts, 2 pilot districts, and 5-domain networks."""
    existing = await session.scalar(select(func.count(District.id)).where(District.city_slug == CITY_SLUG))
    if existing and int(existing) >= 20:
        logger.info("Ankara seed skipped: %d districts already present.", int(existing))
        return

    logger.info("Seeding Ankara (06) City Pack (25 districts + Çankaya & Yenimahalle pilots)...")
    rng = random.Random(20260606)
    polys = partition_voronoi(
        Polygon(ANKARA_BOUNDARY_COORDS),
        [(d["lng"], d["lat"]) for d in ANKARA_DISTRICTS],
        smooth_interior=False,
        envelope_buffer=0.6,
    )
    d_map: dict[str, District] = {}
    poly_by_slug: dict[str, object] = {}

    for d_info, poly in zip(ANKARA_DISTRICTS, polys, strict=False):
        pop = d_info["population"]
        t_idx = int(min(84, max(22, 34 + (pop / 24_000) + rng.uniform(-5, 7))))
        dist = District(
            city_slug=CITY_SLUG, slug=d_info["slug"], name=d_info["name"], side=d_info["side"],
            population=pop, area_km2=d_info["area_km2"], is_pilot=d_info["is_pilot"],
            center_lng=d_info["lng"], center_lat=d_info["lat"],
            metrics={
                "traffic_index": t_idx, "avg_speed_kmh": round(max(24.0, 62.0 - t_idx * 0.42), 1),
                "energy_load_mw": round(max(8.0, pop / 1000.0 * 0.40), 1),
                "energy_mw": round(max(8.0, pop / 1000.0 * 0.40), 1),
                "water_usage_m3": int(round(pop * 0.185)),
                "water_pressure_bar": round(rng.uniform(4.4, 5.2), 2),
                "er_occupancy_pct": round(rng.uniform(62.0, 81.0), 1),
                "hospital_count": max(1, round(pop / 65_000) + (3 if d_info["is_pilot"] else 0)),
                "school_count": max(6, round(pop / 4_100)),
            },
            geom=from_shape(poly, srid=4326),
        )
        session.add(dist)
        d_map[d_info["slug"]] = dist
        poly_by_slug[d_info["slug"]] = poly
    await session.flush()

    for p_slug, nh_list in ANKARA_PILOT_NEIGHBORHOODS.items():
        nh_polys = partition_voronoi(
            poly_by_slug[p_slug], [(n["lng"], n["lat"]) for n in nh_list],
            smooth_interior=False, envelope_buffer=0.2,
        )
        for n_info, n_poly in zip(nh_list, nh_polys, strict=False):
            session.add(
                Neighborhood(
                    city_slug=CITY_SLUG, district_id=d_map[p_slug].id, name=n_info["name"],
                    population=n_info["population"], is_pilot=True,
                    center_lng=n_info["lng"], center_lat=n_info["lat"],
                    metrics={"water_pressure_bar": 4.9, "traffic_index": 54},
                    geom=from_shape(n_poly, srid=4326),
                )
            )

    w_nodes = await _seed_water(session, d_map)
    await _seed_traffic(session, d_map)
    e_nodes = await _seed_energy(session, d_map)
    _seed_facilities(session, d_map, w_nodes, e_nodes)
    await seed_baseline_telemetry_24h(session, CITY_SLUG, ANKARA_KPI_PROFILE, seed=20260606)
    await seed_initial_alerts(session, CITY_SLUG, ANKARA_INITIAL_ALERTS)
    await session.commit()
    logger.info("Ankara (06) City Pack seeded cleanly: 25 districts, 12 pilot neighborhoods, 5-domain networks.")

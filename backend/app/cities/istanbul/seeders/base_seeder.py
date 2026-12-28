"""Idempotent base seeder for Istanbul's 39 districts, 30 pilot neighborhoods, telemetry, and alerts."""

from __future__ import annotations

import logging
import random
from typing import Any

from geoalchemy2.shape import from_shape
from shapely.geometry import LineString, Point, Polygon
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.cities.istanbul.data.districts_catalog import (
    ADALAR_POLYGON_COORDS,
    ASIA_COASTLINE,
    BASE_INFRA_EDGES,
    BASE_INFRA_NODES,
    CITY_SLUG,
    EUROPE_COASTLINE,
    ISTANBUL_DISTRICTS,
    ISTANBUL_INITIAL_ALERTS,
    ISTANBUL_KPI_PROFILE,
    PILOT_NEIGHBORHOODS,
)
from app.cities.seeding_helpers import (
    seed_baseline_telemetry_24h,
    seed_initial_alerts,
)
from app.core.models import District, InfraEdge, InfraNode, Neighborhood
from app.core.spatial.geometry_ops import partition_voronoi

logger = logging.getLogger(__name__)

_CENTRAL_SLUGS = frozenset(
    {
        "kadikoy",
        "besiktas",
        "fatih",
        "sisli",
        "beyoglu",
        "uskudar",
        "atasehir",
        "bakirkoy",
        "umraniye",
    }
)
_HOTSPOT_NEIGHBORHOODS = frozenset(
    {
        "Caferağa",
        "Osmanağa (Moda)",
        "Sinanpaşa",
        "Ortaköy",
        "Aksaray",
        "Rüstempaşa (Eminönü)",
    }
)


def _build_district_metrics(item: dict[str, Any], rng: random.Random) -> dict[str, Any]:
    is_central = item["slug"] in _CENTRAL_SLUGS
    density = item["population"] / max(item["area_km2"], 1.0)
    congestion = min(
        92,
        max(18, int((56 if is_central else 36) + min(density / 900, 22) + rng.randint(-6, 8))),
    )
    er_occ = round(rng.uniform(62.0, 84.0) if is_central else rng.uniform(48.0, 74.0), 1)
    health_score = round(100.0 - (congestion * 0.22 + max(0.0, er_occ - 65.0) * 0.45), 1)
    return {
        "water_pressure_bar": round(rng.uniform(3.4, 5.1), 2),
        "water_loss_pct": round(rng.uniform(14.5, 22.8), 1),
        "traffic_index": congestion,
        "avg_speed_kmh": round(max(16.0, 62.0 - congestion * 0.48), 1),
        "energy_load_mw": round(item["population"] * rng.uniform(0.00036, 0.00048), 1),
        "energy_utilization_pct": round(rng.uniform(62.0, 84.5), 1),
        "er_occupancy_pct": er_occ,
        "ambulance_eta_min": round(rng.uniform(5.8, 9.4), 1),
        "school_active_pct": round(rng.uniform(95.0, 99.4), 1),
        "digital_twin_health_score": max(45.0, min(98.0, health_score)),
    }


def _build_neighborhood_metrics(
    district_slug: str, name: str, population: int, rng: random.Random
) -> dict[str, Any]:
    busy = name in _HOTSPOT_NEIGHBORHOODS
    return {
        "district_slug": district_slug,
        "water_pressure_bar": round(rng.uniform(3.2, 4.9), 2),
        "traffic_index": rng.randint(62, 86) if busy else rng.randint(38, 66),
        "energy_load_mw": round(max(2.4, population * rng.uniform(0.00042, 0.00058)), 2),
        "transformer_load_pct": round(
            rng.uniform(68.0, 89.0) if busy else rng.uniform(52.0, 76.0), 1
        ),
        "er_access_min": round(rng.uniform(4.8, 8.6), 1),
        "schools_count": rng.randint(4, 14),
        "smart_sensors": rng.randint(18, 64),
    }


async def _seed_base_infrastructure(
    session: AsyncSession, districts_by_slug: dict[str, District]
) -> None:
    nodes_by_name: dict[str, InfraNode] = {}
    for domain, node_type, name, d_slug, status, lng, lat, props in BASE_INFRA_NODES:
        district = districts_by_slug.get(d_slug)
        node = InfraNode(
            city_slug=CITY_SLUG,
            domain=domain,
            node_type=node_type,
            name=name,
            district_id=district.id if district else None,
            status=status,
            properties=dict(props),
            geom=from_shape(Point(lng, lat), srid=4326),
        )
        session.add(node)
        nodes_by_name[name] = node
    await session.flush()

    for domain, edge_type, name, src_name, dst_name, cap, load, status, coords in BASE_INFRA_EDGES:
        src = nodes_by_name.get(src_name)
        dst = nodes_by_name.get(dst_name)
        session.add(
            InfraEdge(
                city_slug=CITY_SLUG,
                domain=domain,
                edge_type=edge_type,
                name=name,
                source_node_id=src.id if src else None,
                target_node_id=dst.id if dst else None,
                capacity=cap,
                current_load=load,
                status=status,
                properties={"utilization_pct": round((load / cap) * 100.0, 1)},
                geom=from_shape(LineString(coords), srid=4326),
            )
        )


async def seed_istanbul_base(session: AsyncSession) -> bool:
    """Idempotently populate Istanbul's 39 districts, 30 pilot neighborhoods, telemetry, and alerts."""
    existing = await session.scalar(
        select(func.count(District.id)).where(District.city_slug == CITY_SLUG)
    )
    if existing and int(existing) > 0:
        logger.info("Istanbul base seed skipped: %d districts already present.", int(existing))
        return False

    logger.info("Seeding Istanbul base database (39 districts + 30 pilot neighborhoods)...")
    rng = random.Random(20250529)

    europe_poly = Polygon(EUROPE_COASTLINE).buffer(0)
    asia_poly = Polygon(ASIA_COASTLINE).buffer(0)
    adalar_poly = Polygon(ADALAR_POLYGON_COORDS).buffer(0)

    europe_items = [d for d in ISTANBUL_DISTRICTS if d["side"] == "europe"]
    asia_items = [d for d in ISTANBUL_DISTRICTS if d["side"] == "asia" and d["slug"] != "adalar"]

    europe_polys = partition_voronoi(
        europe_poly,
        [(d["center_lng"], d["center_lat"]) for d in europe_items],
        smooth_interior=False,
        envelope_buffer=0.25,
    )
    asia_polys = partition_voronoi(
        asia_poly,
        [(d["center_lng"], d["center_lat"]) for d in asia_items],
        smooth_interior=False,
        envelope_buffer=0.25,
    )

    district_geoms: dict[str, Any] = {"adalar": adalar_poly}
    for item, poly in zip(europe_items, europe_polys, strict=False):
        district_geoms[item["slug"]] = poly
    for item, poly in zip(asia_items, asia_polys, strict=False):
        district_geoms[item["slug"]] = poly

    districts_by_slug: dict[str, District] = {}
    for item in ISTANBUL_DISTRICTS:
        district = District(
            city_slug=CITY_SLUG,
            slug=item["slug"],
            name=item["name"],
            side=item["side"],
            population=item["population"],
            area_km2=item["area_km2"],
            is_pilot=item["is_pilot"],
            center_lng=item["center_lng"],
            center_lat=item["center_lat"],
            metrics=_build_district_metrics(item, rng),
            geom=from_shape(district_geoms[item["slug"]], srid=4326),
        )
        session.add(district)
        districts_by_slug[item["slug"]] = district
    await session.flush()

    neighborhood_count = 0
    for pilot_slug, n_items in PILOT_NEIGHBORHOODS.items():
        parent = districts_by_slug[pilot_slug]
        n_polys = partition_voronoi(
            district_geoms[pilot_slug],
            [(n["center_lng"], n["center_lat"]) for n in n_items],
            smooth_interior=False,
            envelope_buffer=0.25,
        )
        for n_item, n_poly in zip(n_items, n_polys, strict=False):
            rep = n_poly.representative_point()
            session.add(
                Neighborhood(
                    city_slug=CITY_SLUG,
                    district_id=parent.id,
                    name=n_item["name"],
                    population=n_item["population"],
                    is_pilot=True,
                    center_lng=round(float(rep.x), 5),
                    center_lat=round(float(rep.y), 5),
                    metrics=_build_neighborhood_metrics(
                        pilot_slug, n_item["name"], n_item["population"], rng
                    ),
                    geom=from_shape(n_poly, srid=4326),
                )
            )
            neighborhood_count += 1

    await _seed_base_infrastructure(session, districts_by_slug)
    await seed_baseline_telemetry_24h(session, CITY_SLUG, ISTANBUL_KPI_PROFILE, seed=20250529)
    await seed_initial_alerts(session, CITY_SLUG, ISTANBUL_INITIAL_ALERTS)

    await session.commit()
    logger.info(
        "Istanbul base seed completed: %d districts, %d pilot neighborhoods, 24h telemetry, %d alerts.",
        len(districts_by_slug),
        neighborhood_count,
        len(ISTANBUL_INITIAL_ALERTS),
    )
    return True

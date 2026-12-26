"""Idempotent 39-district Istanbul İSKİ water hydraulic network generator.

Preserves existing Kadıköy, Beşiktaş, and Fatih pilot hydraulic networks verbatim.
Seeds the 6 real İSKİ regional drinking-water treatment hubs (`code="ist_basin_*"`)
and generates a complete, hydraulically connected transmission -> main_valve ->
2 zone_valves -> neighborhood junctions + redundant Ø250mm backup ring-tie DAG
for every remaining Istanbul district.
"""

from __future__ import annotations

import json
import logging
import math
from pathlib import Path
from typing import Any

from geoalchemy2.shape import from_shape
from shapely.geometry import LineString, MultiPolygon, Point, Polygon, shape
from shapely.geometry.base import BaseGeometry
from shapely.ops import nearest_points
from shapely.validation import make_valid
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.cities.istanbul.catalog import ISKI_BASIN_HUBS, ISTANBUL_39_CATALOG
from app.core.models import District, Facility, InfraEdge, InfraNode

logger = logging.getLogger(__name__)

CITY_SLUG = "istanbul"
DISTRICTS_GEOJSON_PATH = Path(__file__).resolve().parent.parent / "districts.geojson"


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


def _primary_polygon(geom: BaseGeometry) -> BaseGeometry:
    if isinstance(geom, MultiPolygon):
        polys = [p for p in geom.geoms if not p.is_empty]
        if polys:
            return max(polys, key=lambda p: p.area)
    return geom


def _clamp_inside(
    lng: float,
    lat: float,
    poly: BaseGeometry,
    *,
    inward_buf: float = 0.0012,
) -> tuple[float, float]:
    """Guarantee a (lng, lat) coordinate sits cleanly inside `poly`."""
    pt = Point(lng, lat)
    if poly.covers(pt):
        return (round(lng, 6), round(lat, 6))
    eroded = poly.buffer(-inward_buf)
    target = eroded if (not eroded.is_empty and eroded.area > 1e-9) else poly
    snapped, _ = nearest_points(target, pt)
    return (round(float(snapped.x), 6), round(float(snapped.y), 6))


def _separate_if_close(
    coord: tuple[float, float],
    existing: list[tuple[float, float]],
    poly: BaseGeometry,
    min_deg: float = 0.0022,
) -> tuple[float, float]:
    """Nudge a point slightly inside `poly` if it overlaps another node in the same district."""
    x, y = coord
    for attempt in range(8):
        if all(math.hypot(x - ex, y - ey) >= min_deg for ex, ey in existing):
            return (round(x, 6), round(y, 6))
        angle = attempt * (math.pi / 4.0) + 0.4
        cand = (
            coord[0] + math.cos(angle) * min_deg * 1.15,
            coord[1] + math.sin(angle) * min_deg * 1.15,
        )
        x, y = _clamp_inside(cand[0], cand[1], poly, inward_buf=0.0008)
    return (round(x, 6), round(y, 6))


def _curved_line(
    p1: tuple[float, float],
    p2: tuple[float, float],
    bend: float = 0.08,
) -> LineString:
    """Create a 3-vertex gently arched LineString between two points."""
    dx = p2[0] - p1[0]
    dy = p2[1] - p1[1]
    mid_x = (p1[0] + p2[0]) * 0.5 - dy * bend
    mid_y = (p1[1] + p2[1]) * 0.5 + dx * bend
    return LineString([p1, (round(mid_x, 6), round(mid_y, 6)), p2])


def _load_adm2_fallback_geoms() -> dict[str, BaseGeometry]:
    if not DISTRICTS_GEOJSON_PATH.exists():
        return {}
    try:
        raw = json.loads(DISTRICTS_GEOJSON_PATH.read_text(encoding="utf-8"))
        return {
            str((f.get("properties") or {}).get("slug") or "").strip().lower(): make_valid(
                shape(f["geometry"])
            )
            for f in (raw.get("features") or [])
            if f.get("geometry")
        }
    except Exception:
        return {}


async def link_unlinked_water_facilities(session: AsyncSession) -> int:
    """Link any Istanbul Facility with `water_node_id IS NULL` to its nearest district junction."""
    unlinked_rows = (
        await session.execute(
            select(
                Facility,
                func.ST_X(Facility.geom).label("lng"),
                func.ST_Y(Facility.geom).label("lat"),
            ).where(
                Facility.city_slug == CITY_SLUG,
                Facility.water_node_id.is_(None),
            )
        )
    ).all()
    if not unlinked_rows:
        return 0

    d_rows = (
        await session.execute(
            select(District.id, District.slug).where(District.city_slug == CITY_SLUG)
        )
    ).all()
    slug_by_id = {int(r.id): str(r.slug).strip().lower() for r in d_rows}

    j_rows = (
        await session.execute(
            select(
                InfraNode.id,
                InfraNode.district_id,
                InfraNode.properties,
                func.ST_X(InfraNode.geom).label("lng"),
                func.ST_Y(InfraNode.geom).label("lat"),
            ).where(
                InfraNode.city_slug == CITY_SLUG,
                InfraNode.domain == "water",
                InfraNode.node_type == "junction",
            )
        )
    ).all()
    if not j_rows:
        return 0

    junctions_by_district: dict[str, list[tuple[Any, str, float, float]]] = {}
    all_junctions: list[tuple[Any, str, float, float]] = []
    for row in j_rows:
        props = row.properties or {}
        d_slug = str(props.get("district_slug") or slug_by_id.get(row.district_id or -1, ""))
        nh = str(props.get("neighborhood") or "")
        entry = (row.id, nh, float(row.lng), float(row.lat))
        junctions_by_district.setdefault(d_slug, []).append(entry)
        all_junctions.append(entry)

    linked = 0
    for fac, lng, lat in unlinked_rows:
        props = fac.properties or {}
        d_slug = str(props.get("district_slug") or slug_by_id.get(fac.district_id or -1, ""))
        fac_nh = str(props.get("neighborhood") or "")
        candidates = junctions_by_district.get(d_slug) or all_junctions
        if not candidates:
            continue
        best = min(
            candidates,
            key=lambda c: (
                0 if fac_nh and c[1] == fac_nh else 1,
                _haversine_km((float(lng), float(lat)), (c[2], c[3])),
            ),
        )
        fac.water_node_id = best[0]
        linked += 1

    if linked > 0:
        await session.flush()
    return linked


async def seed_istanbul_water_full(session: AsyncSession) -> dict[str, int]:
    """Idempotently seed 6 İSKİ regional hubs and hydraulic DAGs for all uncovered Istanbul districts."""
    # 1. Load Istanbul districts + ADM2 geometries
    d_rows = (
        await session.execute(
            select(
                District.id,
                District.slug,
                District.name,
                District.population,
                District.center_lng,
                District.center_lat,
                District.geom_lod2.is_not(None).label("has_lod2"),
                func.ST_AsGeoJSON(func.coalesce(District.geom_lod2, District.geom)).label(
                    "geojson"
                ),
            )
            .where(District.city_slug == CITY_SLUG)
            .order_by(District.slug.asc())
        )
    ).all()

    if not d_rows:
        logger.warning("No Istanbul districts found; skipping water full-coverage seed.")
        return {"hubs": 0, "nodes": 0, "edges": 0, "districts": 0}

    districts_by_slug: dict[str, Any] = {}
    slug_by_id: dict[int, str] = {}
    district_geoms: dict[str, BaseGeometry] = {}
    adm2_fallback: dict[str, BaseGeometry] | None = None

    for row in d_rows:
        slug = str(row.slug).strip().lower()
        districts_by_slug[slug] = row
        slug_by_id[int(row.id)] = slug
        if row.has_lod2:
            district_geoms[slug] = make_valid(shape(json.loads(row.geojson)))
        else:
            if adm2_fallback is None:
                adm2_fallback = _load_adm2_fallback_geoms()
            district_geoms[slug] = adm2_fallback.get(slug) or make_valid(
                shape(json.loads(row.geojson))
            )

    # 2. Identify districts that ALREADY have water `main_valve` nodes (preserves 3 pilots!)
    existing_mv_rows = (
        await session.execute(
            select(InfraNode.district_id, InfraNode.properties).where(
                InfraNode.city_slug == CITY_SLUG,
                InfraNode.domain == "water",
                InfraNode.node_type == "main_valve",
            )
        )
    ).all()
    covered_slugs: set[str] = set()
    for row in existing_mv_rows:
        props = row.properties or {}
        d_slug = str(props.get("district_slug") or slug_by_id.get(row.district_id or -1, ""))
        if d_slug:
            covered_slugs.add(d_slug)

    # 3. Ensure all 6 İSKİ regional treatment hubs (`code="ist_basin_*"`) exist
    existing_res_rows = (
        await session.execute(
            select(
                InfraNode,
                func.ST_X(InfraNode.geom).label("lng"),
                func.ST_Y(InfraNode.geom).label("lat"),
            ).where(
                InfraNode.city_slug == CITY_SLUG,
                InfraNode.domain == "water",
                InfraNode.node_type == "reservoir",
            )
        )
    ).all()
    hubs_by_basin: dict[str, tuple[InfraNode, tuple[float, float]]] = {}
    existing_hub_by_code: dict[str, tuple[InfraNode, tuple[float, float]]] = {}
    for node, lng, lat in existing_res_rows:
        code = str((node.properties or {}).get("code") or "")
        if code.startswith("ist_basin_"):
            existing_hub_by_code[code] = (node, (float(lng), float(lat)))

    hubs_created = 0
    for basin_key, hub_spec in ISKI_BASIN_HUBS.items():
        code = hub_spec["code"]
        if code in existing_hub_by_code:
            hubs_by_basin[basin_key] = existing_hub_by_code[code]
            continue

        d_row = districts_by_slug.get(hub_spec["district_slug"])
        hub_poly = district_geoms.get(hub_spec["district_slug"])
        h_coord = (float(hub_spec["lng"]), float(hub_spec["lat"]))
        if hub_poly is not None:
            h_coord = _clamp_inside(h_coord[0], h_coord[1], hub_poly)

        hub_node = InfraNode(
            city_slug=CITY_SLUG,
            domain="water",
            node_type="reservoir",
            name=hub_spec["name"],
            district_id=int(d_row.id) if d_row else None,
            status="operational",
            properties={
                "code": code,
                "district_slug": hub_spec["district_slug"],
                "neighborhood": hub_spec["neighborhood"],
                "open_ratio": 1.0,
                "base_pressure_bar": float(hub_spec["base_pressure_bar"]),
                "elevation_m": int(hub_spec["elevation_m"]),
                "capacity_m3_day": int(hub_spec["capacity_m3_day"]),
                "is_backup": False,
                "pilot_network": True,
                "regional_hub": True,
            },
            geom=from_shape(Point(h_coord[0], h_coord[1]), srid=4326),
        )
        session.add(hub_node)
        hubs_by_basin[basin_key] = (hub_node, h_coord)
        hubs_created += 1

    uncovered_slugs = [
        slug for slug in sorted(ISTANBUL_39_CATALOG.keys()) if slug not in covered_slugs
    ]

    if not uncovered_slugs and hubs_created == 0:
        linked = await link_unlinked_water_facilities(session)
        if linked > 0:
            await session.commit()
        logger.info(
            "Istanbul 39-district water expansion skipped (%d districts already have main valves; linked=%d).",
            len(covered_slugs),
            linked,
        )
        return {"hubs": 0, "nodes": 0, "edges": 0, "districts": 0}

    await session.flush()

    nodes_created = 0
    edges_created = 0
    districts_created = 0

    for slug in uncovered_slugs:
        d_row = districts_by_slug.get(slug)
        if d_row is None:
            continue
        spec = ISTANBUL_39_CATALOG[slug]
        d_name = str(spec["name"])
        d_pop = max(15_000, int(d_row.population or 150_000))
        nhs = list(spec["neighborhoods"])
        main_artery = str(spec.get("main_artery") or f"{d_name} Ana Caddesi")

        poly = district_geoms[slug]
        primary_poly = _primary_polygon(poly)
        rep_pt = primary_poly.representative_point()

        basin_key = str(spec["water_basin"])
        hub_node, hub_coord = hubs_by_basin[basin_key]
        hub_short = ISKI_BASIN_HUBS[basin_key]["name"].split(" İSKİ")[0]

        placed_coords: list[tuple[float, float]] = []

        # Junction coordinates: anchored strictly to the real neighborhood coordinates
        junction_specs: list[tuple[dict[str, Any], tuple[float, float]]] = []
        for nh in nhs:
            jc = _clamp_inside(float(nh["lng"]), float(nh["lat"]), poly, inward_buf=0.0005)
            junction_specs.append((nh, jc))
            placed_coords.append(jc)

        # Split neighborhoods into 2 balanced hydraulic zones
        split_idx = max(1, len(junction_specs) // 2)
        zone1_items = junction_specs[:split_idx]
        zone2_items = junction_specs[split_idx:]

        # Local Pump / Booster Station: slightly toward the regional basin hub inside primary_poly
        vec_x = hub_coord[0] - rep_pt.x
        vec_y = hub_coord[1] - rep_pt.y
        vec_len = math.hypot(vec_x, vec_y) or 1.0
        step = min(0.012, vec_len * 0.25)
        raw_pump = (rep_pt.x + (vec_x / vec_len) * step, rep_pt.y + (vec_y / vec_len) * step)
        pump_coord = _separate_if_close(
            _clamp_inside(raw_pump[0], raw_pump[1], primary_poly),
            placed_coords,
            primary_poly,
        )
        placed_coords.append(pump_coord)

        # Main Valve (Ø800-1000mm): near district core between pump and neighborhoods
        nh_cx = sum(c[0] for _, c in junction_specs) / len(junction_specs)
        nh_cy = sum(c[1] for _, c in junction_specs) / len(junction_specs)
        raw_mv = (pump_coord[0] * 0.35 + nh_cx * 0.65, pump_coord[1] * 0.35 + nh_cy * 0.65)
        mv_coord = _separate_if_close(
            _clamp_inside(raw_mv[0], raw_mv[1], primary_poly),
            placed_coords,
            primary_poly,
        )
        placed_coords.append(mv_coord)

        # Zone Valve 1 & Zone Valve 2 (Ø400-500mm)
        z1_cx = sum(c[0] for _, c in zone1_items) / len(zone1_items)
        z1_cy = sum(c[1] for _, c in zone1_items) / len(zone1_items)
        z1_poly = primary_poly if primary_poly.covers(Point(z1_cx, z1_cy)) else poly
        zv1_coord = _separate_if_close(
            _clamp_inside(mv_coord[0] * 0.42 + z1_cx * 0.58, mv_coord[1] * 0.42 + z1_cy * 0.58, z1_poly),
            placed_coords,
            z1_poly,
        )
        placed_coords.append(zv1_coord)

        z2_cx = sum(c[0] for _, c in zone2_items) / len(zone2_items)
        z2_cy = sum(c[1] for _, c in zone2_items) / len(zone2_items)
        z2_poly = primary_poly if primary_poly.covers(Point(z2_cx, z2_cy)) else poly
        zv2_coord = _separate_if_close(
            _clamp_inside(mv_coord[0] * 0.42 + z2_cx * 0.58, mv_coord[1] * 0.42 + z2_cy * 0.58, z2_poly),
            placed_coords,
            z2_poly,
        )
        placed_coords.append(zv2_coord)

        # Realistic pipe diameters & hydraulic flow scaled by district population
        trunk_diam = 1200 if d_pop >= 500_000 else (1100 if d_pop >= 300_000 else 1000)
        mv_diam = 1000 if d_pop >= 450_000 else (900 if d_pop >= 250_000 else 800)
        zv1_diam = 500 if d_pop >= 450_000 else (450 if d_pop >= 220_000 else 400)
        zv2_diam = 450 if d_pop >= 380_000 else 400
        trunk_flow = round(max(210.0, min(920.0, d_pop * 0.0013)), 1)

        # Create nodes
        pump_node = InfraNode(
            city_slug=CITY_SLUG,
            domain="water",
            node_type="pump",
            name=f"{d_name} İSKİ Terfi Merkezi",
            district_id=int(d_row.id),
            status="operational",
            properties={
                "code": f"{slug}_w_pump",
                "district_slug": slug,
                "neighborhood": str(nhs[0]["name"]),
                "street_name": main_artery,
                "open_ratio": 1.0,
                "base_pressure_bar": 5.6,
                "diameter_mm": trunk_diam,
                "is_backup": False,
                "pilot_network": True,
            },
            geom=from_shape(Point(pump_coord[0], pump_coord[1]), srid=4326),
        )
        mv_node = InfraNode(
            city_slug=CITY_SLUG,
            domain="water",
            node_type="main_valve",
            name=f"{d_name} Ana İsale Vanası (Ø{mv_diam})",
            district_id=int(d_row.id),
            status="operational",
            properties={
                "code": f"{slug}_w_mv",
                "district_slug": slug,
                "neighborhood": str(nhs[0]["name"]),
                "street_name": main_artery,
                "open_ratio": 1.0,
                "base_pressure_bar": 0.0,
                "diameter_mm": mv_diam,
                "is_backup": False,
                "pilot_network": True,
            },
            geom=from_shape(Point(mv_coord[0], mv_coord[1]), srid=4326),
        )
        zv1_node = InfraNode(
            city_slug=CITY_SLUG,
            domain="water",
            node_type="zone_valve",
            name=f"{d_name} – {zone1_items[0][0]['name']} Bölge Vanası (Ø{zv1_diam})",
            district_id=int(d_row.id),
            status="operational",
            properties={
                "code": f"{slug}_w_zv1",
                "district_slug": slug,
                "neighborhood": str(zone1_items[0][0]["name"]),
                "street_name": str(zone1_items[0][0]["street"]),
                "open_ratio": 1.0,
                "base_pressure_bar": 0.0,
                "diameter_mm": zv1_diam,
                "is_backup": False,
                "pilot_network": True,
            },
            geom=from_shape(Point(zv1_coord[0], zv1_coord[1]), srid=4326),
        )
        zv2_node = InfraNode(
            city_slug=CITY_SLUG,
            domain="water",
            node_type="zone_valve",
            name=f"{d_name} – {zone2_items[0][0]['name']} Bölge Vanası (Ø{zv2_diam})",
            district_id=int(d_row.id),
            status="operational",
            properties={
                "code": f"{slug}_w_zv2",
                "district_slug": slug,
                "neighborhood": str(zone2_items[0][0]["name"]),
                "street_name": str(zone2_items[0][0]["street"]),
                "open_ratio": 1.0,
                "base_pressure_bar": 0.0,
                "diameter_mm": zv2_diam,
                "is_backup": False,
                "pilot_network": True,
            },
            geom=from_shape(Point(zv2_coord[0], zv2_coord[1]), srid=4326),
        )

        session.add_all([pump_node, mv_node, zv1_node, zv2_node])
        nodes_created += 4

        z1_junctions: list[tuple[InfraNode, dict[str, Any], tuple[float, float]]] = []
        z2_junctions: list[tuple[InfraNode, dict[str, Any], tuple[float, float]]] = []

        for idx, (nh, jc) in enumerate(junction_specs, start=1):
            j_node = InfraNode(
                city_slug=CITY_SLUG,
                domain="water",
                node_type="junction",
                name=f"{nh['name']} Şebeke Kavşağı ({d_name})",
                district_id=int(d_row.id),
                status="operational",
                properties={
                    "code": f"{slug}_w_j{idx}",
                    "district_slug": slug,
                    "neighborhood": str(nh["name"]),
                    "street_name": str(nh["street"]),
                    "open_ratio": 1.0,
                    "base_pressure_bar": 0.0,
                    "diameter_mm": 350,
                    "is_backup": False,
                    "pilot_network": True,
                },
                geom=from_shape(Point(jc[0], jc[1]), srid=4326),
            )
            session.add(j_node)
            nodes_created += 1
            if idx <= split_idx:
                z1_junctions.append((j_node, nh, jc))
            else:
                z2_junctions.append((j_node, nh, jc))

        await session.flush()

        # 1. Regional Hub -> Local Pump transmission trunk (Ø1000-1200mm)
        edges_to_add: list[InfraEdge] = [
            InfraEdge(
                city_slug=CITY_SLUG,
                domain="water",
                edge_type="transmission",
                name=f"{hub_short} – {d_name} Ana İsale Hattı (Ø{trunk_diam})",
                source_node_id=hub_node.id,
                target_node_id=pump_node.id,
                capacity=round(trunk_flow * 1.35, 1),
                current_load=trunk_flow,
                status="operational",
                properties={
                    "code": f"{slug}_w_e_trunk",
                    "district_slug": slug,
                    "neighborhood": str(nhs[0]["name"]),
                    "street_name": f"{hub_short}–{d_name} İsale Koridoru",
                    "diameter_mm": trunk_diam,
                    "base_flow_ls": trunk_flow,
                    "open_ratio": 1.0,
                    "base_pressure_bar": float(ISKI_BASIN_HUBS[basin_key]["base_pressure_bar"]),
                    "is_backup": False,
                    "pilot_network": True,
                },
                geom=from_shape(_curved_line(hub_coord, pump_coord, bend=0.06), srid=4326),
            ),
            # 2. Local Pump -> Main Valve transmission pipe (Ø800-1000mm)
            InfraEdge(
                city_slug=CITY_SLUG,
                domain="water",
                edge_type="transmission",
                name=f"{d_name} {main_artery} Ana İsale (Ø{mv_diam})",
                source_node_id=pump_node.id,
                target_node_id=mv_node.id,
                capacity=round(trunk_flow * 1.25, 1),
                current_load=round(trunk_flow * 0.92, 1),
                status="operational",
                properties={
                    "code": f"{slug}_w_e_main",
                    "district_slug": slug,
                    "neighborhood": str(nhs[0]["name"]),
                    "street_name": main_artery,
                    "diameter_mm": mv_diam,
                    "base_flow_ls": round(trunk_flow * 0.92, 1),
                    "open_ratio": 1.0,
                    "base_pressure_bar": 5.6,
                    "is_backup": False,
                    "pilot_network": True,
                },
                geom=from_shape(_curved_line(pump_coord, mv_coord, bend=0.05), srid=4326),
            ),
        ]

        # 3. Main Valve -> Zone Valves distribution pipes (Ø400-500mm)
        z1_share = sum(float(nh["pop_share"]) for _, nh, _ in z1_junctions)
        z2_share = sum(float(nh["pop_share"]) for _, nh, _ in z2_junctions)
        z1_flow = round(max(95.0, trunk_flow * z1_share * 0.92), 1)
        z2_flow = round(max(95.0, trunk_flow * z2_share * 0.92), 1)

        edges_to_add.append(
            InfraEdge(
                city_slug=CITY_SLUG,
                domain="water",
                edge_type="distribution",
                name=f"{d_name} – {zone1_items[0][0]['name']} Dağıtım Hattı",
                source_node_id=mv_node.id,
                target_node_id=zv1_node.id,
                capacity=round(z1_flow * 1.35, 1),
                current_load=z1_flow,
                status="operational",
                properties={
                    "code": f"{slug}_w_e_d1",
                    "district_slug": slug,
                    "neighborhood": str(zone1_items[0][0]["name"]),
                    "street_name": str(zone1_items[0][0]["street"]),
                    "diameter_mm": zv1_diam,
                    "base_flow_ls": z1_flow,
                    "open_ratio": 1.0,
                    "base_pressure_bar": 5.2,
                    "is_backup": False,
                    "pilot_network": True,
                },
                geom=from_shape(_curved_line(mv_coord, zv1_coord, bend=0.06), srid=4326),
            )
        )
        edges_to_add.append(
            InfraEdge(
                city_slug=CITY_SLUG,
                domain="water",
                edge_type="distribution",
                name=f"{d_name} – {zone2_items[0][0]['name']} Dağıtım Hattı",
                source_node_id=mv_node.id,
                target_node_id=zv2_node.id,
                capacity=round(z2_flow * 1.35, 1),
                current_load=z2_flow,
                status="operational",
                properties={
                    "code": f"{slug}_w_e_d2",
                    "district_slug": slug,
                    "neighborhood": str(zone2_items[0][0]["name"]),
                    "street_name": str(zone2_items[0][0]["street"]),
                    "diameter_mm": zv2_diam,
                    "base_flow_ls": z2_flow,
                    "open_ratio": 1.0,
                    "base_pressure_bar": 5.2,
                    "is_backup": False,
                    "pilot_network": True,
                },
                geom=from_shape(_curved_line(mv_coord, zv2_coord, bend=-0.06), srid=4326),
            )
        )

        # 4. Zone Valves -> Neighborhood Junction street feeders (Ø300-350mm)
        for z_idx, (zv_node, zv_coord, z_juncs) in enumerate(
            [(zv1_node, zv1_coord, z1_junctions), (zv2_node, zv2_coord, z2_junctions)],
            start=1,
        ):
            for j_idx, (j_node, nh, jc) in enumerate(z_juncs, start=1):
                f_flow = round(max(65.0, trunk_flow * float(nh["pop_share"]) * 0.88), 1)
                f_diam = 350 if float(nh["pop_share"]) >= 0.22 else 300
                edges_to_add.append(
                    InfraEdge(
                        city_slug=CITY_SLUG,
                        domain="water",
                        edge_type="street_feeder",
                        name=f"{nh['street']} Besleme Hattı ({nh['name']})",
                        source_node_id=zv_node.id,
                        target_node_id=j_node.id,
                        capacity=round(f_flow * 1.35, 1),
                        current_load=f_flow,
                        status="operational",
                        properties={
                            "code": f"{slug}_w_e_z{z_idx}_f{j_idx}",
                            "district_slug": slug,
                            "neighborhood": str(nh["name"]),
                            "street_name": str(nh["street"]),
                            "diameter_mm": f_diam,
                            "base_flow_ls": f_flow,
                            "open_ratio": 1.0,
                            "base_pressure_bar": 4.8,
                            "is_backup": False,
                            "pilot_network": True,
                        },
                        geom=from_shape(_curved_line(zv_coord, jc, bend=0.04), srid=4326),
                    )
                )

        # 5. Redundant Ø250mm Backup Ring Tie between closest Zone 1 and Zone 2 junctions
        best_pair = min(
            ((a, b) for a in z1_junctions for b in z2_junctions),
            key=lambda pair: _haversine_km(pair[0][2], pair[1][2]),
        )
        (j1_node, j1_nh, j1_c), (j2_node, j2_nh, j2_c) = best_pair
        edges_to_add.append(
            InfraEdge(
                city_slug=CITY_SLUG,
                domain="water",
                edge_type="street_feeder",
                name=f"{j1_nh['name']} – {j2_nh['name']} Yedek Ring Hattı (Ø250)",
                source_node_id=j1_node.id,
                target_node_id=j2_node.id,
                capacity=105.0,
                current_load=75.0,
                status="operational",
                properties={
                    "code": f"{slug}_w_e_backup",
                    "district_slug": slug,
                    "neighborhood": str(j2_nh["name"]),
                    "street_name": f"{j1_nh['street']} – {j2_nh['street']} Ringi",
                    "diameter_mm": 250,
                    "base_flow_ls": 75.0,
                    "open_ratio": 1.0,
                    "base_pressure_bar": 4.2,
                    "is_backup": True,
                    "pilot_network": True,
                },
                geom=from_shape(_curved_line(j1_c, j2_c, bend=-0.08), srid=4326),
            )
        )

        session.add_all(edges_to_add)
        edges_created += len(edges_to_add)
        districts_created += 1

    await session.flush()
    linked_facs = await link_unlinked_water_facilities(session)
    await session.commit()

    logger.info(
        "Istanbul 39-district water network seeded: +%d regional hubs, +%d nodes, +%d pipes across %d districts (facilities linked=%d).",
        hubs_created,
        nodes_created,
        edges_created,
        districts_created,
        linked_facs,
    )
    return {
        "hubs": hubs_created,
        "nodes": nodes_created,
        "edges": edges_created,
        "districts": districts_created,
    }

"""Idempotent 39-district Istanbul TEİAŞ / BEDAŞ / AYEDAŞ power grid generator.

Preserves existing Kadıköy, Beşiktaş, and Fatih pilot power grids verbatim.
For every remaining Istanbul district, seeds:
- 1 real named 154 kV `main_substation` (`voltage_kv: 154`, `capacity_mva: 140-160`)
- 3 neighborhood 34.5 kV `transformer`s (`voltage_kv: 34.5`, `capacity_mva: 36-48`,
  realistic `base_load_mw: 18-32`) covering 100% of the district's neighborhoods
- 3 `mv_feeder` edges from the substation to its 3 transformers
Plus inter-district 154 kV `hv_line` backbone links and 34.5 kV `backup_tie` links
connecting neighboring districts across ALL 39 Istanbul districts (including Bosphorus
crossings and Adalar submarine cables) so automatic N-1 backup load transfer works citywide.
"""

from __future__ import annotations

import json
import logging
import math
from pathlib import Path
from typing import Any

from geoalchemy2.shape import from_shape
from shapely.geometry import LineString, MultiPolygon, Point, shape
from shapely.geometry.base import BaseGeometry
from shapely.ops import nearest_points
from shapely.validation import make_valid
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.cities.istanbul.catalog import (
    ISTANBUL_39_CATALOG,
    ISTANBUL_ENERGY_INTER_DISTRICT_PAIRS,
)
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
    inward_buf: float = 0.0010,
) -> tuple[float, float]:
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
    min_deg: float = 0.0025,
) -> tuple[float, float]:
    x, y = coord
    for attempt in range(8):
        if all(math.hypot(x - ex, y - ey) >= min_deg for ex, ey in existing):
            return (round(x, 6), round(y, 6))
        angle = attempt * (math.pi / 4.0) + 0.35
        cand = (
            coord[0] + math.cos(angle) * min_deg * 1.2,
            coord[1] + math.sin(angle) * min_deg * 1.2,
        )
        x, y = _clamp_inside(cand[0], cand[1], poly, inward_buf=0.0008)
    return (round(x, 6), round(y, 6))


def _curved_line(
    p1: tuple[float, float],
    p2: tuple[float, float],
    bend: float = 0.07,
) -> LineString:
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


def _partition_into_3_groups(nhs: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    """Partition 3-5 neighborhoods into exactly 3 non-empty transformer service groups."""
    n = len(nhs)
    if n <= 3:
        groups = [[nh] for nh in nhs]
        while len(groups) < 3:
            groups.append([nhs[-1]])
        return groups
    if n == 4:
        return [[nhs[0], nhs[1]], [nhs[2]], [nhs[3]]]
    # n >= 5
    return [[nhs[0], nhs[1]], [nhs[2], nhs[3]], nhs[4:]]


async def link_unlinked_energy_facilities(session: AsyncSession) -> int:
    """Link any Istanbul Facility with `energy_node_id IS NULL` to its nearest district transformer."""
    unlinked_rows = (
        await session.execute(
            select(
                Facility,
                func.ST_X(Facility.geom).label("lng"),
                func.ST_Y(Facility.geom).label("lat"),
            ).where(
                Facility.city_slug == CITY_SLUG,
                Facility.energy_node_id.is_(None),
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

    tr_rows = (
        await session.execute(
            select(
                InfraNode.id,
                InfraNode.district_id,
                InfraNode.properties,
                func.ST_X(InfraNode.geom).label("lng"),
                func.ST_Y(InfraNode.geom).label("lat"),
            ).where(
                InfraNode.city_slug == CITY_SLUG,
                InfraNode.domain == "energy",
                InfraNode.node_type == "transformer",
            )
        )
    ).all()
    if not tr_rows:
        return 0

    tr_by_district: dict[str, list[tuple[Any, list[str], float, float]]] = {}
    all_trs: list[tuple[Any, list[str], float, float]] = []
    for row in tr_rows:
        props = row.properties or {}
        d_slug = str(props.get("district_slug") or slug_by_id.get(row.district_id or -1, ""))
        served = props.get("served_neighborhoods") or [props.get("neighborhood")]
        served_list = [str(s) for s in served if s]
        entry = (row.id, served_list, float(row.lng), float(row.lat))
        tr_by_district.setdefault(d_slug, []).append(entry)
        all_trs.append(entry)

    linked = 0
    for fac, lng, lat in unlinked_rows:
        props = fac.properties or {}
        d_slug = str(props.get("district_slug") or slug_by_id.get(fac.district_id or -1, ""))
        fac_nh = str(props.get("neighborhood") or "")
        candidates = tr_by_district.get(d_slug) or all_trs
        if not candidates:
            continue
        best = min(
            candidates,
            key=lambda c: (
                0 if fac_nh and fac_nh in c[1] else 1,
                _haversine_km((float(lng), float(lat)), (c[2], c[3])),
            ),
        )
        fac.energy_node_id = best[0]
        linked += 1

    if linked > 0:
        await session.flush()
    return linked


async def seed_istanbul_energy_full(session: AsyncSession) -> dict[str, int]:
    """Idempotently seed 154 kV substations, 34.5 kV transformers, MV feeders, and
    inter-district HV backbone + backup ties across all 39 Istanbul districts.
    """
    # 1. Load Istanbul districts + ADM2 polygons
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
        logger.warning("No Istanbul districts found; skipping energy full-coverage seed.")
        return {"substations": 0, "transformers": 0, "mv_feeders": 0, "hv_lines": 0, "backup_ties": 0}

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

    # 2. Load existing energy nodes (substations & transformers) across Istanbul
    existing_nodes = (
        await session.execute(
            select(
                InfraNode,
                func.ST_X(InfraNode.geom).label("lng"),
                func.ST_Y(InfraNode.geom).label("lat"),
            ).where(
                InfraNode.city_slug == CITY_SLUG,
                InfraNode.domain == "energy",
                InfraNode.node_type.in_(["main_substation", "transformer"]),
            )
        )
    ).all()

    subs_by_district: dict[str, list[tuple[InfraNode, tuple[float, float]]]] = {}
    trs_by_district: dict[str, list[tuple[InfraNode, tuple[float, float]]]] = {}

    for node, lng, lat in existing_nodes:
        props = node.properties or {}
        d_slug = str(props.get("district_slug") or slug_by_id.get(node.district_id or -1, ""))
        if not d_slug:
            continue
        coord = (float(lng), float(lat))
        if node.node_type == "main_substation":
            subs_by_district.setdefault(d_slug, []).append((node, coord))
        elif node.node_type == "transformer":
            trs_by_district.setdefault(d_slug, []).append((node, coord))

    covered_slugs = set(subs_by_district.keys())
    uncovered_slugs = [
        slug for slug in sorted(ISTANBUL_39_CATALOG.keys()) if slug not in covered_slugs
    ]

    # Track existing edge codes & endpoints for idempotent inter-district edge creation
    existing_edges = (
        await session.execute(
            select(
                InfraEdge.edge_type,
                InfraEdge.source_node_id,
                InfraEdge.target_node_id,
                InfraEdge.properties,
            ).where(
                InfraEdge.city_slug == CITY_SLUG,
                InfraEdge.domain == "energy",
            )
        )
    ).all()
    existing_edge_codes: set[str] = set()
    existing_pairs: set[tuple[str, str, str]] = set()
    backup_degree: dict[Any, int] = {}

    for row in existing_edges:
        code = str((row.properties or {}).get("code") or "")
        if code:
            existing_edge_codes.add(code)
        if row.source_node_id and row.target_node_id:
            a, b = sorted([str(row.source_node_id), str(row.target_node_id)])
            existing_pairs.add((row.edge_type, a, b))
            if row.edge_type == "backup_tie":
                backup_degree[row.source_node_id] = backup_degree.get(row.source_node_id, 0) + 1
                backup_degree[row.target_node_id] = backup_degree.get(row.target_node_id, 0) + 1

    substations_created = 0
    transformers_created = 0
    mv_feeders_created = 0

    # 3. Seed 1 main_substation + 3 transformers + 3 mv_feeders for every uncovered district
    for slug in uncovered_slugs:
        d_row = districts_by_slug.get(slug)
        if d_row is None:
            continue
        spec = ISTANBUL_39_CATALOG[slug]
        d_name = str(spec["name"])
        d_pop = max(15_000, int(d_row.population or 150_000))
        operator = str(spec["energy_operator"])
        sub_name = str(spec["substation_name"])
        nhs = list(spec["neighborhoods"])
        all_nh_names = [str(n["name"]) for n in nhs]

        poly = district_geoms[slug]
        primary_poly = _primary_polygon(poly)
        rep_pt = primary_poly.representative_point()

        # Substation capacity in 140-160 MVA range
        if d_pop >= 550_000:
            sub_cap_mva = 160.0
        elif d_pop >= 400_000:
            sub_cap_mva = 155.0
        elif d_pop >= 250_000:
            sub_cap_mva = 150.0
        elif d_pop >= 120_000:
            sub_cap_mva = 145.0
        else:
            sub_cap_mva = 140.0

        # Target district load across 3 transformers (58-90 MW -> ~41-58% substation utilization)
        district_target_mw = max(60.0, min(90.0, 58.0 + (d_pop / 1_000_000.0) * 34.0))

        # Place substation near district geometric core inside primary_poly
        sub_coord = _clamp_inside(float(rep_pt.x), float(rep_pt.y), primary_poly)
        placed_coords: list[tuple[float, float]] = [sub_coord]

        sub_node = InfraNode(
            city_slug=CITY_SLUG,
            domain="energy",
            node_type="main_substation",
            name=sub_name,
            district_id=int(d_row.id),
            status="operational",
            properties={
                "code": f"{slug}_e_sub_01",
                "district_slug": slug,
                "neighborhood": all_nh_names[0],
                "served_neighborhoods": all_nh_names,
                "voltage_kv": 154,
                "capacity_mva": sub_cap_mva,
                "base_load_mw": 0.0,
                "served_customers": 0,
                "nearby_water_nodes": [f"{d_name} İSKİ Terfi Merkezi"],
                "operator": f"TEİAŞ / {operator}",
                "pilot_network": True,
            },
            geom=from_shape(Point(sub_coord[0], sub_coord[1]), srid=4326),
        )
        session.add(sub_node)
        subs_by_district.setdefault(slug, []).append((sub_node, sub_coord))
        substations_created += 1

        # Partition neighborhoods into 3 transformer groups so 100% of neighborhoods are served
        groups = _partition_into_3_groups(nhs)
        new_transformers: list[tuple[InfraNode, tuple[float, float], dict[str, Any], float, float]] = []

        for idx, group in enumerate(groups, start=1):
            primary_nh = group[0]
            group_nh_names = [str(g["name"]) for g in group]
            group_share = sum(float(g["pop_share"]) for g in group)

            # Anchor transformer inside its neighborhood (offset cleanly if overlapping substation)
            raw_tr_c = (float(primary_nh["lng"]), float(primary_nh["lat"]))
            tr_poly = primary_poly if primary_poly.covers(Point(raw_tr_c)) else poly
            tr_coord = _separate_if_close(
                _clamp_inside(raw_tr_c[0], raw_tr_c[1], tr_poly, inward_buf=0.0005),
                placed_coords,
                tr_poly,
            )
            placed_coords.append(tr_coord)

            # Realistic 34.5 kV transformer load (18-32 MW) & capacity (36-48 MVA)
            base_load_mw = round(max(18.0, min(32.0, district_target_mw * group_share)), 1)
            tr_cap_mva = round(max(36.0, min(48.0, base_load_mw * 1.48)), 1)
            served_customers = max(3_500, int(round((d_pop * group_share) / 2.8)))

            tr_node = InfraNode(
                city_slug=CITY_SLUG,
                domain="energy",
                node_type="transformer",
                name=f"{primary_nh['name']} DM-0{idx} ({d_name})",
                district_id=int(d_row.id),
                status="operational",
                properties={
                    "code": f"{slug}_e_tr_0{idx}",
                    "district_slug": slug,
                    "neighborhood": str(primary_nh["name"]),
                    "served_neighborhoods": group_nh_names,
                    "voltage_kv": 34.5,
                    "capacity_mva": tr_cap_mva,
                    "base_load_mw": base_load_mw,
                    "served_customers": served_customers,
                    "nearby_water_nodes": [f"{d_name} İSKİ Terfi Merkezi"] if idx == 1 else [],
                    "operator": operator,
                    "pilot_network": True,
                },
                geom=from_shape(Point(tr_coord[0], tr_coord[1]), srid=4326),
            )
            session.add(tr_node)
            trs_by_district.setdefault(slug, []).append((tr_node, tr_coord))
            new_transformers.append((tr_node, tr_coord, primary_nh, base_load_mw, tr_cap_mva))
            transformers_created += 1

        await session.flush()

        # Create 3 MV feeders (34.5 kV) from substation to each transformer
        for idx, (tr_node, tr_coord, primary_nh, base_load_mw, tr_cap_mva) in enumerate(
            new_transformers, start=1
        ):
            feeder_cap = round(min(54.0, tr_cap_mva + 6.0), 1)
            feeder_code = f"{slug}_e_mv_0{idx}"
            session.add(
                InfraEdge(
                    city_slug=CITY_SLUG,
                    domain="energy",
                    edge_type="mv_feeder",
                    name=f"{d_name} – {primary_nh['name']} 34.5kV Fideri",
                    source_node_id=sub_node.id,
                    target_node_id=tr_node.id,
                    capacity=feeder_cap,
                    current_load=base_load_mw,
                    status="operational",
                    properties={
                        "code": feeder_code,
                        "district_slug": slug,
                        "neighborhood": str(primary_nh["name"]),
                        "voltage_kv": 34.5,
                        "capacity_mva": feeder_cap,
                        "corridor": str(primary_nh["street"]),
                        "pilot_network": True,
                    },
                    geom=from_shape(
                        _curved_line(sub_coord, tr_coord, bend=0.05 if idx % 2 else -0.05),
                        srid=4326,
                    ),
                )
            )
            existing_edge_codes.add(feeder_code)
            mv_feeders_created += 1

    await session.flush()

    # 4. Inter-District 154 kV HV Backbone & 34.5 kV Backup Tie Mesh across ALL 39 districts
    hv_lines_created = 0
    backup_ties_created = 0

    for d_a, d_b, corridor in ISTANBUL_ENERGY_INTER_DISTRICT_PAIRS:
        subs_a = subs_by_district.get(d_a) or []
        subs_b = subs_by_district.get(d_b) or []
        trs_a = trs_by_district.get(d_a) or []
        trs_b = trs_by_district.get(d_b) or []

        # 4a. 154 kV Inter-District HV Backbone Link (closest substation pair)
        if subs_a and subs_b:
            hv_code = f"ist_hv_{d_a}_{d_b}"
            (sub_a, c_a), (sub_b, c_b) = min(
                ((sa, sb) for sa in subs_a for sb in subs_b),
                key=lambda pair: _haversine_km(pair[0][1], pair[1][1]),
            )
            pair_key = ("hv_line", *sorted([str(sub_a.id), str(sub_b.id)]))
            if hv_code not in existing_edge_codes and pair_key not in existing_pairs:
                name_a = districts_by_slug[d_a].name if d_a in districts_by_slug else d_a.title()
                name_b = districts_by_slug[d_b].name if d_b in districts_by_slug else d_b.title()
                owner_slug = d_a if d_a in ISTANBUL_39_CATALOG else d_b
                session.add(
                    InfraEdge(
                        city_slug=CITY_SLUG,
                        domain="energy",
                        edge_type="hv_line",
                        name=f"{name_a} – {name_b} 154kV İletim Hattı",
                        source_node_id=sub_a.id,
                        target_node_id=sub_b.id,
                        capacity=185.0,
                        current_load=32.0,
                        status="operational",
                        properties={
                            "code": hv_code,
                            "district_slug": owner_slug,
                            "peer_district_slug": d_b if owner_slug == d_a else d_a,
                            "voltage_kv": 154,
                            "capacity_mva": 185.0,
                            "corridor": corridor,
                            "inter_district": True,
                            "pilot_network": True,
                        },
                        geom=from_shape(_curved_line(c_a, c_b, bend=0.05), srid=4326),
                    )
                )
                existing_edge_codes.add(hv_code)
                existing_pairs.add(pair_key)
                hv_lines_created += 1

        # 4b. 34.5 kV Inter-District Standby Backup Tie (prefer lowest-degree transformers so all get N-1 backup)
        if trs_a and trs_b:
            bt_code = f"ist_bt_{d_a}_{d_b}"
            best_tr_pair = min(
                ((ta, tb) for ta in trs_a for tb in trs_b),
                key=lambda pair: (
                    backup_degree.get(pair[0][0].id, 0) + backup_degree.get(pair[1][0].id, 0),
                    max(backup_degree.get(pair[0][0].id, 0), backup_degree.get(pair[1][0].id, 0)),
                    _haversine_km(pair[0][1], pair[1][1]),
                ),
            )
            (tr_a, tc_a), (tr_b, tc_b) = best_tr_pair
            pair_key = ("backup_tie", *sorted([str(tr_a.id), str(tr_b.id)]))
            if bt_code not in existing_edge_codes and pair_key not in existing_pairs:
                name_a = districts_by_slug[d_a].name if d_a in districts_by_slug else d_a.title()
                name_b = districts_by_slug[d_b].name if d_b in districts_by_slug else d_b.title()
                owner_slug = d_a if d_a in ISTANBUL_39_CATALOG else d_b
                session.add(
                    InfraEdge(
                        city_slug=CITY_SLUG,
                        domain="energy",
                        edge_type="backup_tie",
                        name=f"{name_a} – {name_b} 34.5kV Yedek Fideri",
                        source_node_id=tr_a.id,
                        target_node_id=tr_b.id,
                        capacity=48.0,
                        current_load=0.0,
                        status="operational",
                        properties={
                            "code": bt_code,
                            "district_slug": owner_slug,
                            "peer_district_slug": d_b if owner_slug == d_a else d_a,
                            "voltage_kv": 34.5,
                            "capacity_mva": 48.0,
                            "corridor": corridor,
                            "inter_district": True,
                            "pilot_network": True,
                        },
                        geom=from_shape(_curved_line(tc_a, tc_b, bend=-0.07), srid=4326),
                    )
                )
                existing_edge_codes.add(bt_code)
                existing_pairs.add(pair_key)
                backup_degree[tr_a.id] = backup_degree.get(tr_a.id, 0) + 1
                backup_degree[tr_b.id] = backup_degree.get(tr_b.id, 0) + 1
                backup_ties_created += 1

    # 4c. Guarantee every non-pilot district has at least 2 backup-tied transformers
    # (important for edge districts like Tuzla that border only 1 neighboring district).
    neighbors_map: dict[str, list[tuple[str, str]]] = {}
    for d_a, d_b, corridor in ISTANBUL_ENERGY_INTER_DISTRICT_PAIRS:
        neighbors_map.setdefault(d_a, []).append((d_b, corridor))
        neighbors_map.setdefault(d_b, []).append((d_a, corridor))

    for slug in sorted(ISTANBUL_39_CATALOG.keys()):
        my_trs = trs_by_district.get(slug) or []
        tied_count = sum(1 for tr_n, _ in my_trs if backup_degree.get(tr_n.id, 0) > 0)
        if tied_count >= 2 or not my_trs:
            continue
        untied = [item for item in my_trs if backup_degree.get(item[0].id, 0) == 0]
        nbrs = neighbors_map.get(slug) or []
        for idx, (tr_a, tc_a) in enumerate(untied):
            if tied_count >= 2 or not nbrs:
                break
            peer_slug, corridor = nbrs[idx % len(nbrs)]
            peer_trs = trs_by_district.get(peer_slug) or []
            if not peer_trs:
                continue
            tr_b, tc_b = min(
                peer_trs,
                key=lambda item: (
                    backup_degree.get(item[0].id, 0),
                    _haversine_km(tc_a, item[1]),
                ),
            )
            pair_key = ("backup_tie", *sorted([str(tr_a.id), str(tr_b.id)]))
            bt_code = f"ist_bt_extra_{slug}_{peer_slug}_{idx}"
            if bt_code in existing_edge_codes or pair_key in existing_pairs:
                continue
            name_a = districts_by_slug[slug].name if slug in districts_by_slug else slug.title()
            name_b = (
                districts_by_slug[peer_slug].name
                if peer_slug in districts_by_slug
                else peer_slug.title()
            )
            session.add(
                InfraEdge(
                    city_slug=CITY_SLUG,
                    domain="energy",
                    edge_type="backup_tie",
                    name=f"{name_a} – {name_b} 34.5kV Yedek Ring-2",
                    source_node_id=tr_a.id,
                    target_node_id=tr_b.id,
                    capacity=48.0,
                    current_load=0.0,
                    status="operational",
                    properties={
                        "code": bt_code,
                        "district_slug": slug,
                        "peer_district_slug": peer_slug,
                        "voltage_kv": 34.5,
                        "capacity_mva": 48.0,
                        "corridor": corridor,
                        "inter_district": True,
                        "pilot_network": True,
                    },
                    geom=from_shape(_curved_line(tc_a, tc_b, bend=0.09), srid=4326),
                )
            )
            existing_edge_codes.add(bt_code)
            existing_pairs.add(pair_key)
            backup_degree[tr_a.id] = backup_degree.get(tr_a.id, 0) + 1
            backup_degree[tr_b.id] = backup_degree.get(tr_b.id, 0) + 1
            backup_ties_created += 1
            tied_count += 1

    await session.flush()
    linked_facs = await link_unlinked_energy_facilities(session)
    await session.commit()

    logger.info(
        "Istanbul 39-district energy grid seeded: +%d substations, +%d transformers, +%d MV feeders, +%d HV lines, +%d backup ties (facilities linked=%d).",
        substations_created,
        transformers_created,
        mv_feeders_created,
        hv_lines_created,
        backup_ties_created,
        linked_facs,
    )
    return {
        "substations": substations_created,
        "transformers": transformers_created,
        "mv_feeders": mv_feeders_created,
        "hv_lines": hv_lines_created,
        "backup_ties": backup_ties_created,
    }

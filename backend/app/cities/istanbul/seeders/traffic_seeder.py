"""Unified idempotent Istanbul İBB Mobilite traffic seeder (3 pilots + 36 districts + backbones)."""

from __future__ import annotations

import logging
import uuid
from pathlib import Path
from typing import Any

from geoalchemy2.shape import from_shape
from shapely.geometry import LineString, Point
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.cities.istanbul.data.districts_catalog import CITY_SLUG
from app.cities.istanbul.data.traffic_backbones import METROPOLITAN_BACKBONE_EDGES, PILOT_CORRIDOR_ANCHORS
from app.cities.istanbul.data.traffic_districts import DISTRICT_TRAFFIC_SPECS
from app.cities.istanbul.data.traffic_pilots import PILOT_TRAFFIC_NETWORKS, PILOT_TRAFFIC_NODE_TYPES
from app.cities.seeding_helpers import load_city_district_geoms
from app.core.models import District, InfraEdge, InfraNode
from app.core.spatial.geo_math import haversine_km, polyline_length_km
from app.core.spatial.geometry_ops import clamp_inside, curved_line, primary_polygon

logger = logging.getLogger(__name__)
DISTRICTS_GEOJSON_PATH = Path(__file__).resolve().parent.parent / "districts.geojson"
_DIR_VECTORS: dict[str, tuple[float, float]] = {"n": (0.12, 1.0), "e": (1.0, 0.08), "s": (-0.10, -1.0), "w": (-1.0, -0.06)}


async def seed_traffic_pilot_network(session: AsyncSession) -> bool:
    """Idempotently seed Kadıköy, Beşiktaş, and Fatih pilot street meshes."""
    d_rows = (await session.scalars(select(District).where(District.city_slug == CITY_SLUG))).all()
    d_by_slug = {str(d.slug).lower(): d for d in d_rows}
    pilot_ids = [d_by_slug[s].id for s in PILOT_TRAFFIC_NETWORKS if s in d_by_slug]
    if not pilot_ids:
        return False

    existing = int(
        await session.scalar(
            select(func.count(InfraNode.id)).where(
                InfraNode.city_slug == CITY_SLUG, InfraNode.domain == "traffic",
                InfraNode.node_type.in_(PILOT_TRAFFIC_NODE_TYPES), InfraNode.district_id.in_(pilot_ids),
            )
        )
        or 0
    )
    if existing > 0:
        return False

    nodes: dict[str, InfraNode] = {}
    coords: dict[str, tuple[float, float]] = {}
    for d_slug, spec in PILOT_TRAFFIC_NETWORKS.items():
        dist = d_by_slug.get(d_slug)
        for code, ntype, name, nh, lng, lat in spec["nodes"]:
            n = InfraNode(
                city_slug=CITY_SLUG, domain="traffic", node_type=ntype, name=name,
                district_id=dist.id if dist else None, status="operational",
                properties={"code": code, "district_slug": d_slug, "neighborhood": nh, "pilot_network": True},
                geom=from_shape(Point(lng, lat), srid=4326),
            )
            session.add(n)
            nodes[code], coords[code] = n, (lng, lat)
    await session.flush()

    for d_slug, spec in PILOT_TRAFFIC_NETWORKS.items():
        for code, rcls, rname, nh, sc, dc, lanes, cap, flow, ff, wps in spec["edges"]:
            line = [coords[sc], *wps, coords[dc]]
            session.add(
                InfraEdge(
                    city_slug=CITY_SLUG, domain="traffic", edge_type=rcls, name=rname,
                    source_node_id=nodes[sc].id, target_node_id=nodes[dc].id,
                    capacity=float(cap), current_load=float(flow), status="operational",
                    properties={
                        "code": code, "district_slug": d_slug, "neighborhood": nh, "road_name": rname,
                        "road_class": rcls, "lanes": lanes, "length_km": round(polyline_length_km(line, min_km=0.15), 3),
                        "capacity_vph": cap, "base_flow_vph": flow, "free_flow_speed_kmh": ff, "pilot_network": True,
                    },
                    geom=from_shape(LineString(line), srid=4326),
                )
            )
    await session.commit()
    logger.info("Istanbul pilot traffic mesh seeded (%d intersections).", len(nodes))
    return True


def _resolve_spec(d_slug: str, d_row: Any, geom: Any) -> tuple[tuple[float, float], tuple[float, float], str, str, list[Any], list[str]]:
    spec = DISTRICT_TRAFFIC_SPECS.get(d_slug)
    if spec is not None:
        return spec["core"], spec["spread"], spec["neighborhood"], spec["hub"], spec["satellites"], spec["roads"]
    minx, miny, maxx, maxy = geom.bounds if (geom is not None and not geom.is_empty) else (0, 0, 0.05, 0.04)
    nm = str(d_row.name)
    sats = [(k, "interchange" if k == "n" else "intersection", f"{nm} {lbl} Kavşağı", f"{nm} {lbl}") for k, lbl in (("n", "Kuzey"), ("e", "Doğu"), ("s", "Güney"), ("w", "Batı"))]
    roads = [f"{nm} Ana Caddesi {i}" for i in range(1, 9)]
    return (float(d_row.center_lng), float(d_row.center_lat)), (max(0.008, min(0.028, (maxx - minx) * 0.28)), max(0.007, min(0.022, (maxy - miny) * 0.28))), f"{nm} Merkez", f"{nm} Meydan Kavşağı", sats, roads


def _resolve_ep(
    d_slug: str, hint: str, target_c: tuple[float, float] | None,
    by_code: dict[str, tuple[uuid.UUID, float, float]],
    by_dist: dict[str, list[tuple[uuid.UUID, str, float, float]]],
) -> tuple[uuid.UUID, float, float] | None:
    for code in (*PILOT_CORRIDOR_ANCHORS.get(d_slug, {}).get(hint, ()), f"{d_slug}_t_{hint}", f"{d_slug}_t_c"):
        if code in by_code:
            return by_code[code]
    pool = by_dist.get(d_slug) or []
    if not pool:
        return None
    best = min(pool, key=lambda n: haversine_km((n[2], n[3]), target_c)) if target_c else pool[0]
    return (best[0], best[2], best[3])


def _t_edge(
    code: str, rcls: str, rname: str, sid: uuid.UUID, did: uuid.UUID, cap: float, flow: float,
    ls: LineString, props: dict[str, Any],
) -> InfraEdge:
    return InfraEdge(
        city_slug=CITY_SLUG, domain="traffic", edge_type=rcls, name=rname,
        source_node_id=sid, target_node_id=did, capacity=cap, current_load=flow, status="operational",
        properties={**props, "code": code, "road_name": rname, "road_class": rcls, "length_km": round(polyline_length_km(list(ls.coords), min_km=0.18), 3), "capacity_vph": cap, "base_flow_vph": flow, "pilot_network": True},
        geom=from_shape(ls, srid=4326),
    )


async def seed_istanbul_traffic(session: AsyncSession) -> dict[str, int]:
    """Idempotently seed pilot meshes, 36-district road rings, and metropolitan backbones."""
    await seed_traffic_pilot_network(session)

    d_by_slug, slug_by_id, d_geoms = await load_city_district_geoms(session, CITY_SLUG, DISTRICTS_GEOJSON_PATH)
    if not d_by_slug:
        return {"districts_generated": 0, "nodes_created": 0, "edges_created": 0, "backbone_edges_created": 0}

    n_rows = (await session.execute(select(InfraNode.id, InfraNode.district_id, InfraNode.properties, func.ST_X(InfraNode.geom).label("lng"), func.ST_Y(InfraNode.geom).label("lat")).where(InfraNode.city_slug == CITY_SLUG, InfraNode.domain == "traffic", InfraNode.node_type.in_(PILOT_TRAFFIC_NODE_TYPES)))).all()
    existing_d: set[str] = set()
    by_code: dict[str, tuple[uuid.UUID, float, float]] = {}
    by_dist: dict[str, list[tuple[uuid.UUID, str, float, float]]] = {}
    for r in n_rows:
        props = r.properties or {}
        ds = str(props.get("district_slug") or slug_by_id.get(r.district_id or -1, ""))
        if not ds:
            continue
        existing_d.add(ds)
        code = str(props.get("code") or "")
        by_dist.setdefault(ds, []).append((r.id, code, float(r.lng), float(r.lat)))
        if code:
            by_code[code] = (r.id, float(r.lng), float(r.lat))

    e_rows = (await session.execute(select(InfraEdge.source_node_id, InfraEdge.target_node_id, InfraEdge.properties).where(InfraEdge.city_slug == CITY_SLUG, InfraEdge.domain == "traffic"))).all()
    edge_codes = {str((r.properties or {}).get("code") or "") for r in e_rows if (r.properties or {}).get("code")}
    used_pairs = {frozenset((r.source_node_id, r.target_node_id)) for r in e_rows if r.source_node_id and r.target_node_id}

    dists_c = nodes_c = edges_c = 0
    for ds, d_row in sorted(d_by_slug.items()):
        if ds in existing_d:
            continue
        geom, ppoly = d_geoms[ds], primary_polygon(d_geoms[ds])
        pf = max(0.55, min(1.35, int(d_row.population or 150_000) / 420_000.0))
        (cl, cla), (sl, sla), nh_def, hub_nm, sats, r_names = _resolve_spec(ds, d_row, geom)
        hl, hla = clamp_inside(cl, cla, ppoly)

        hub = InfraNode(
            city_slug=CITY_SLUG, domain="traffic", node_type="hub", name=hub_nm, district_id=int(d_row.id), status="operational",
            properties={"code": f"{ds}_t_c", "district_slug": ds, "neighborhood": nh_def, "pilot_network": True},
            geom=from_shape(Point(hl, hla), srid=4326),
        )
        session.add(hub)
        local: dict[str, tuple[InfraNode, str, float, float]] = {"c": (hub, nh_def, hl, hla)}
        nodes_c += 1
        sat_order: list[str] = []

        for dk, nt, nn, nhn in sats:
            vx, vy = _DIR_VECTORS.get(dk, (0.5, 0.5))
            pl, pla = clamp_inside(hl + vx * sl, hla + vy * sla, geom)
            if haversine_km((hl, hla), (pl, pla)) < 0.18:
                pl, pla = round(hl + vx * 0.0032, 6), round(hla + vy * 0.0024, 6)
            n = InfraNode(
                city_slug=CITY_SLUG, domain="traffic", node_type=nt, name=nn, district_id=int(d_row.id), status="operational",
                properties={"code": f"{ds}_t_{dk}", "district_slug": ds, "neighborhood": nhn, "pilot_network": True},
                geom=from_shape(Point(pl, pla), srid=4326),
            )
            session.add(n)
            local[dk] = (n, nhn, pl, pla)
            sat_order.append(dk)
            nodes_c += 1
        await session.flush()

        for dk, (no, _, nl, nla) in local.items():
            code = f"{ds}_t_{dk}"
            by_code[code] = (no.id, nl, nla)
            by_dist.setdefault(ds, []).append((no.id, code, nl, nla))

        specs: list[tuple[str, str, str, int, float, float, float]] = []
        for sc in sat_order:
            art = ds != "adalar"
            ln = 3 if (art and pf >= 0.85) else 2
            cap = round((2950.0 if ln == 3 else 2050.0) * (0.72 if ds == "adalar" else 1.0), 0)
            specs.append(("c", sc, "arterial" if art else "collector", ln, cap, round(cap * (0.58 + 0.16 * min(1.0, pf)), 0), 55.0 if art else 35.0))
        for i in range(len(sat_order)):
            rc = "arterial" if (i % 2 == 0 and pf >= 0.95 and ds != "adalar") else "collector"
            cap = 1950.0 if rc == "arterial" else (1150.0 if ds == "adalar" else 1550.0)
            specs.append((sat_order[i], sat_order[(i + 1) % len(sat_order)], rc, 2, cap, round(cap * (0.52 + 0.14 * min(1.0, pf)), 0), 50.0 if rc == "arterial" else (32.0 if ds == "adalar" else 45.0)))

        for i, (sk, dk, rc, ln, cap, fl, ff) in enumerate(specs):
            sn, snh, sln, slt = local[sk]
            dn, dnh, dln, dlt = local[dk]
            pair = frozenset((sn.id, dn.id))
            if sn.id == dn.id or pair in used_pairs:
                continue
            rn = r_names[i] if i < len(r_names) else f"{d_row.name} Caddesi {i + 1}"
            ec = f"{ds}_r_{i + 1:02d}"
            ls = curved_line((sln, slt), (dln, dlt), bend=0.07 if i % 2 == 0 else -0.07)
            session.add(_t_edge(ec, rc, rn, sn.id, dn.id, cap, fl, ls, {"district_slug": ds, "neighborhood": snh if sk != "c" else dnh, "lanes": ln, "free_flow_speed_kmh": ff}))
            used_pairs.add(pair)
            edge_codes.add(ec)
            edges_c += 1
        dists_c += 1

    bb_c = 0
    for code, corr, rc, rn, sd, dd, ln, cap, fl, ff, sh, dh, wps in METROPOLITAN_BACKBONE_EDGES:
        if code in edge_codes or sd not in by_dist or dd not in by_dist:
            continue
        dc_pt = (float(d_by_slug[dd].center_lng), float(d_by_slug[dd].center_lat)) if dd in d_by_slug else None
        sc_pt = (float(d_by_slug[sd].center_lng), float(d_by_slug[sd].center_lat)) if sd in d_by_slug else None
        sep = _resolve_ep(sd, sh, dc_pt, by_code, by_dist)
        dep = _resolve_ep(dd, dh, sc_pt, by_code, by_dist)
        if sep is None or dep is None:
            continue
        pair = frozenset((sep[0], dep[0]))
        if sep[0] == dep[0] or pair in used_pairs:
            cands = [(haversine_km((sn[2], sn[3]), (dn[2], dn[3])), (sn[0], sn[2], sn[3]), (dn[0], dn[2], dn[3])) for sn in by_dist[sd] for dn in by_dist[dd] if sn[0] != dn[0] and frozenset((sn[0], dn[0])) not in used_pairs]
            if not cands:
                continue
            _, sep, dep = min(cands, key=lambda x: x[0])
            pair = frozenset((sep[0], dep[0]))

        ls = LineString([(sep[1], sep[2]), *wps, (dep[1], dep[2])]) if wps else curved_line((sep[1], sep[2]), (dep[1], dep[2]), bend=0.05)
        snm = d_by_slug[sd].name if sd in d_by_slug else sd.title()
        dnm = d_by_slug[dd].name if dd in d_by_slug else dd.title()
        session.add(_t_edge(code, rc, rn, sep[0], dep[0], float(cap), float(fl), ls, {"corridor": corr, "is_backbone": True, "district_slug": sd, "to_district_slug": dd, "neighborhood": f"{snm} – {dnm}", "lanes": int(ln), "free_flow_speed_kmh": float(ff)}))
        used_pairs.add(pair)
        edge_codes.add(code)
        bb_c += 1

    if dists_c > 0 or bb_c > 0:
        await session.commit()
    logger.info("Istanbul traffic seeded: +%d districts, +%d nodes, +%d roads, +%d backbones.", dists_c, nodes_c, edges_c, bb_c)
    return {"districts_generated": dists_c, "nodes_created": nodes_c, "edges_created": edges_c, "backbone_edges_created": bb_c}

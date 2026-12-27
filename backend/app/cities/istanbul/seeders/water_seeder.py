"""Unified idempotent Istanbul İSKİ water seeder (7 dams + 3 pilot DAGs + 36-district DAGs)."""

from __future__ import annotations

import logging
import math
from pathlib import Path
from typing import Any

from geoalchemy2.shape import from_shape
from shapely.geometry import LineString, Point
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.cities.istanbul.data.districts_catalog import CITY_SLUG
from app.cities.istanbul.data.neighborhoods_catalog import ISKI_BASIN_HUBS, ISTANBUL_39_CATALOG
from app.cities.istanbul.data.water_pilots import ISTANBUL_DAMS, PILOT_WATER_NETWORKS
from app.cities.seeding_helpers import load_city_district_geoms
from app.core.models import District, InfraEdge, InfraNode
from app.core.spatial.geo_math import haversine_km
from app.core.spatial.geometry_ops import clamp_inside, curved_line, primary_polygon, separate_if_close

logger = logging.getLogger(__name__)
DISTRICTS_GEOJSON_PATH = Path(__file__).resolve().parent.parent / "districts.geojson"


def _dam_status(fill_pct: float) -> str:
    return "critical" if fill_pct < 40.0 else ("warning" if fill_pct < 60.0 else "normal")


async def _ensure_dams(session: AsyncSession, d_by_slug: dict[str, Any]) -> int:
    existing = (
        await session.scalars(
            select(InfraNode).where(
                InfraNode.city_slug == CITY_SLUG, InfraNode.domain == "water", InfraNode.node_type == "dam"
            )
        )
    ).all()
    by_name = {n.name: n for n in existing}
    added = 0
    for spec in ISTANBUL_DAMS:
        status = _dam_status(spec["fill_pct"])
        props = {
            "dam_key": spec["key"], "side": spec["side"], "fill_pct": spec["fill_pct"],
            "capacity_mcm": spec["capacity_mcm"],
            "current_mcm": round(spec["capacity_mcm"] * spec["fill_pct"] / 100.0, 2),
            "daily_supply_m3": spec["daily_supply_m3"],
        }
        d_row = d_by_slug.get(spec["district_slug"])
        if spec["name"] in by_name:
            node = by_name[spec["name"]]
            node.properties = {**(node.properties or {}), **props}
            node.status = status
            if d_row is not None and node.district_id is None:
                node.district_id = int(d_row.id)
        else:
            session.add(
                InfraNode(
                    city_slug=CITY_SLUG, domain="water", node_type="dam", name=spec["name"],
                    district_id=int(d_row.id) if d_row else None, status=status, properties=props,
                    geom=from_shape(Point(spec["lng"], spec["lat"]), srid=4326),
                )
            )
            added += 1
    return added


async def seed_water_pilot_network(session: AsyncSession) -> bool:
    """Idempotently seed 7 Istanbul dams and Kadıköy/Beşiktaş/Fatih pilot hydraulic DAGs."""
    d_rows = (await session.scalars(select(District).where(District.city_slug == CITY_SLUG))).all()
    d_by_slug = {str(d.slug).lower(): d for d in d_rows}
    if not d_by_slug:
        return False

    dams_added = await _ensure_dams(session, d_by_slug)
    pilot_ids = [d_by_slug[s].id for s in PILOT_WATER_NETWORKS if s in d_by_slug]
    existing_mv = int(
        await session.scalar(
            select(func.count(InfraNode.id)).where(
                InfraNode.city_slug == CITY_SLUG, InfraNode.domain == "water",
                InfraNode.node_type == "main_valve", InfraNode.district_id.in_(pilot_ids),
            )
        )
        or 0
    )
    if existing_mv > 0:
        if dams_added > 0:
            await session.commit()
        return False

    nodes: dict[str, InfraNode] = {}
    coords: dict[str, tuple[float, float]] = {}
    for d_slug, spec in PILOT_WATER_NETWORKS.items():
        dist = d_by_slug.get(d_slug)
        for code, ntype, name, nh, lng, lat, extra in spec["nodes"]:
            n = InfraNode(
                city_slug=CITY_SLUG, domain="water", node_type=ntype, name=name,
                district_id=dist.id if dist else None, status="operational",
                properties={"code": code, "district_slug": d_slug, "neighborhood": nh, "open_ratio": 1.0, "pilot_network": True, **extra},
                geom=from_shape(Point(lng, lat), srid=4326),
            )
            session.add(n)
            nodes[code], coords[code] = n, (lng, lat)
    await session.flush()

    for d_slug, spec in PILOT_WATER_NETWORKS.items():
        for code, etype, name, street, nh, sc, dc, diam, flow, wps, extra in spec["edges"]:
            session.add(
                InfraEdge(
                    city_slug=CITY_SLUG, domain="water", edge_type=etype, name=name,
                    source_node_id=nodes[sc].id, target_node_id=nodes[dc].id,
                    capacity=float(flow * 1.35), current_load=float(flow), status="operational",
                    properties={
                        "code": code, "district_slug": d_slug, "neighborhood": nh, "street_name": street,
                        "diameter_mm": diam, "base_flow_ls": flow, "is_backup": bool(extra.get("is_backup", False)),
                        "pilot_network": True, **extra,
                    },
                    geom=from_shape(LineString([coords[sc], *wps, coords[dc]]), srid=4326),
                )
            )
    await session.commit()
    logger.info("Istanbul pilot water DAG seeded (+%d dams, %d nodes).", dams_added, len(nodes))
    return True


def _w_node(d_id: int, ntype: str, code: str, name: str, slug: str, nh: str, st: str, diam: int, p: float, c: tuple[float, float]) -> InfraNode:
    return InfraNode(
        city_slug=CITY_SLUG, domain="water", node_type=ntype, name=name, district_id=d_id, status="operational",
        properties={"code": code, "district_slug": slug, "neighborhood": nh, "street_name": st, "open_ratio": 1.0, "base_pressure_bar": p, "diameter_mm": diam, "is_backup": False, "pilot_network": True},
        geom=from_shape(Point(c[0], c[1]), srid=4326),
    )


def _w_edge(etype: str, code: str, name: str, sid: Any, did: Any, slug: str, nh: str, st: str, diam: int, flow: float, p: float, p1: tuple[float, float], p2: tuple[float, float], *, bend: float = 0.05, backup: bool = False, mult: float = 1.35) -> InfraEdge:
    return InfraEdge(
        city_slug=CITY_SLUG, domain="water", edge_type=etype, name=name,
        source_node_id=sid, target_node_id=did, capacity=round(flow * mult, 1), current_load=flow, status="operational",
        properties={"code": code, "district_slug": slug, "neighborhood": nh, "street_name": st, "diameter_mm": diam, "base_flow_ls": flow, "open_ratio": 1.0, "base_pressure_bar": p, "is_backup": backup, "pilot_network": True},
        geom=from_shape(curved_line(p1, p2, bend=bend), srid=4326),
    )


async def seed_istanbul_water(session: AsyncSession) -> dict[str, int]:
    """Idempotently seed pilot DAGs, 6 İSKİ basin hubs, and 36 non-pilot district water DAGs."""
    await seed_water_pilot_network(session)

    d_by_slug, slug_by_id, d_geoms = await load_city_district_geoms(session, CITY_SLUG, DISTRICTS_GEOJSON_PATH)
    if not d_by_slug:
        return {"hubs": 0, "nodes": 0, "edges": 0, "districts": 0}

    mv_rows = (await session.execute(select(InfraNode.district_id, InfraNode.properties).where(InfraNode.city_slug == CITY_SLUG, InfraNode.domain == "water", InfraNode.node_type == "main_valve"))).all()
    covered = {str((r.properties or {}).get("district_slug") or slug_by_id.get(r.district_id or -1, "")) for r in mv_rows}

    res_rows = (await session.execute(select(InfraNode, func.ST_X(InfraNode.geom).label("lng"), func.ST_Y(InfraNode.geom).label("lat")).where(InfraNode.city_slug == CITY_SLUG, InfraNode.domain == "water", InfraNode.node_type == "reservoir"))).all()
    existing_hubs = {str((n.properties or {}).get("code")): (n, (float(lng), float(lat))) for n, lng, lat in res_rows if str((n.properties or {}).get("code") or "").startswith("ist_basin_")}

    hubs_by_basin: dict[str, tuple[InfraNode, tuple[float, float]]] = {}
    hubs_c = 0
    for key, spec in ISKI_BASIN_HUBS.items():
        if spec["code"] in existing_hubs:
            hubs_by_basin[key] = existing_hubs[spec["code"]]
            continue
        d_row, poly = d_by_slug.get(spec["district_slug"]), d_geoms.get(spec["district_slug"])
        c = clamp_inside(float(spec["lng"]), float(spec["lat"]), poly) if poly else (float(spec["lng"]), float(spec["lat"]))
        hub = InfraNode(
            city_slug=CITY_SLUG, domain="water", node_type="reservoir", name=spec["name"],
            district_id=int(d_row.id) if d_row else None, status="operational",
            properties={"code": spec["code"], "district_slug": spec["district_slug"], "neighborhood": spec["neighborhood"], "open_ratio": 1.0, "base_pressure_bar": float(spec["base_pressure_bar"]), "elevation_m": int(spec["elevation_m"]), "capacity_m3_day": int(spec["capacity_m3_day"]), "is_backup": False, "pilot_network": True, "regional_hub": True},
            geom=from_shape(Point(c[0], c[1]), srid=4326),
        )
        session.add(hub)
        hubs_by_basin[key] = (hub, c)
        hubs_c += 1

    uncovered = [s for s in sorted(ISTANBUL_39_CATALOG) if s not in covered]
    if not uncovered and hubs_c == 0:
        return {"hubs": 0, "nodes": 0, "edges": 0, "districts": 0}
    await session.flush()

    nodes_c = edges_c = dists_c = 0
    for slug in uncovered:
        d_row = d_by_slug.get(slug)
        if d_row is None:
            continue
        spec = ISTANBUL_39_CATALOG[slug]
        d_name, d_pop, nhs = str(spec["name"]), max(15_000, int(d_row.population or 150_000)), list(spec["neighborhoods"])
        artery = str(spec.get("main_artery") or f"{d_name} Ana Caddesi")
        poly, ppoly = d_geoms[slug], primary_polygon(d_geoms[slug])
        rep = ppoly.representative_point()
        hub_n, hub_c = hubs_by_basin[str(spec["water_basin"])]
        hub_short = ISKI_BASIN_HUBS[str(spec["water_basin"])]["name"].split(" İSKİ")[0]

        j_specs = [(nh, clamp_inside(float(nh["lng"]), float(nh["lat"]), poly, inward_buf=0.0005)) for nh in nhs]
        placed = [c for _, c in j_specs]
        split = max(1, len(j_specs) // 2)
        z1_it, z2_it = j_specs[:split], j_specs[split:]

        vx, vy = hub_c[0] - rep.x, hub_c[1] - rep.y
        vlen = math.hypot(vx, vy) or 1.0
        step = min(0.012, vlen * 0.25)
        pump_c = separate_if_close(clamp_inside(rep.x + vx / vlen * step, rep.y + vy / vlen * step, ppoly), placed, ppoly)
        placed.append(pump_c)
        ncx, ncy = sum(c[0] for _, c in j_specs) / len(j_specs), sum(c[1] for _, c in j_specs) / len(j_specs)
        mv_c = separate_if_close(clamp_inside(pump_c[0] * 0.35 + ncx * 0.65, pump_c[1] * 0.35 + ncy * 0.65, ppoly), placed, ppoly)
        placed.append(mv_c)

        zv_c: list[tuple[float, float]] = []
        for z_it in (z1_it, z2_it):
            zcx, zcy = sum(c[0] for _, c in z_it) / len(z_it), sum(c[1] for _, c in z_it) / len(z_it)
            zp = ppoly if ppoly.covers(Point(zcx, zcy)) else poly
            c = separate_if_close(clamp_inside(mv_c[0] * 0.42 + zcx * 0.58, mv_c[1] * 0.42 + zcy * 0.58, zp), placed, zp)
            placed.append(c)
            zv_c.append(c)

        td = 1200 if d_pop >= 500_000 else (1100 if d_pop >= 300_000 else 1000)
        md = 1000 if d_pop >= 450_000 else (900 if d_pop >= 250_000 else 800)
        z1d = 500 if d_pop >= 450_000 else (450 if d_pop >= 220_000 else 400)
        z2d = 450 if d_pop >= 380_000 else 400
        tf = round(max(210.0, min(920.0, d_pop * 0.0013)), 1)

        pump_n = _w_node(int(d_row.id), "pump", f"{slug}_w_pump", f"{d_name} İSKİ Terfi Merkezi", slug, str(nhs[0]["name"]), artery, td, 5.6, pump_c)
        mv_n = _w_node(int(d_row.id), "main_valve", f"{slug}_w_mv", f"{d_name} Ana İsale Vanası (Ø{md})", slug, str(nhs[0]["name"]), artery, md, 0.0, mv_c)
        zv1_n = _w_node(int(d_row.id), "zone_valve", f"{slug}_w_zv1", f"{d_name} – {z1_it[0][0]['name']} Bölge Vanası (Ø{z1d})", slug, str(z1_it[0][0]["name"]), str(z1_it[0][0]["street"]), z1d, 0.0, zv_c[0])
        zv2_n = _w_node(int(d_row.id), "zone_valve", f"{slug}_w_zv2", f"{d_name} – {z2_it[0][0]['name']} Bölge Vanası (Ø{z2d})", slug, str(z2_it[0][0]["name"]), str(z2_it[0][0]["street"]), z2d, 0.0, zv_c[1])
        session.add_all([pump_n, mv_n, zv1_n, zv2_n])
        nodes_c += 4

        z1_j, z2_j = [], []
        for idx, (nh, jc) in enumerate(j_specs, start=1):
            jn = _w_node(int(d_row.id), "junction", f"{slug}_w_j{idx}", f"{nh['name']} Şebeke Kavşağı ({d_name})", slug, str(nh["name"]), str(nh["street"]), 350, 0.0, jc)
            session.add(jn)
            nodes_c += 1
            (z1_j if idx <= split else z2_j).append((jn, nh, jc))
        await session.flush()

        z1f = round(max(95.0, tf * sum(float(n["pop_share"]) for _, n, _ in z1_j) * 0.92), 1)
        z2f = round(max(95.0, tf * sum(float(n["pop_share"]) for _, n, _ in z2_j) * 0.92), 1)
        edges = [
            _w_edge("transmission", f"{slug}_w_e_trunk", f"{hub_short} – {d_name} Ana İsale Hattı (Ø{td})", hub_n.id, pump_n.id, slug, str(nhs[0]["name"]), f"{hub_short}–{d_name} İsale Koridoru", td, tf, float(ISKI_BASIN_HUBS[str(spec["water_basin"])]["base_pressure_bar"]), hub_c, pump_c, bend=0.06),
            _w_edge("transmission", f"{slug}_w_e_main", f"{d_name} {artery} Ana İsale (Ø{md})", pump_n.id, mv_n.id, slug, str(nhs[0]["name"]), artery, md, round(tf * 0.92, 1), 5.6, pump_c, mv_c, bend=0.05, mult=1.25),
            _w_edge("distribution", f"{slug}_w_e_d1", f"{d_name} – {z1_it[0][0]['name']} Dağıtım Hattı", mv_n.id, zv1_n.id, slug, str(z1_it[0][0]["name"]), str(z1_it[0][0]["street"]), z1d, z1f, 5.2, mv_c, zv_c[0], bend=0.06),
            _w_edge("distribution", f"{slug}_w_e_d2", f"{d_name} – {z2_it[0][0]['name']} Dağıtım Hattı", mv_n.id, zv2_n.id, slug, str(z2_it[0][0]["name"]), str(z2_it[0][0]["street"]), z2d, z2f, 5.2, mv_c, zv_c[1], bend=-0.06),
        ]
        for z_i, (zvn, zvc, zj) in enumerate([(zv1_n, zv_c[0], z1_j), (zv2_n, zv_c[1], z2_j)], start=1):
            for j_i, (jn, nh, jc) in enumerate(zj, start=1):
                ff = round(max(65.0, tf * float(nh["pop_share"]) * 0.88), 1)
                edges.append(_w_edge("street_feeder", f"{slug}_w_e_z{z_i}_f{j_i}", f"{nh['street']} Besleme Hattı ({nh['name']})", zvn.id, jn.id, slug, str(nh["name"]), str(nh["street"]), 350 if float(nh["pop_share"]) >= 0.22 else 300, ff, 4.8, zvc, jc, bend=0.04))

        (j1n, j1h, j1c), (j2n, j2h, j2c) = min(((a, b) for a in z1_j for b in z2_j), key=lambda pr: haversine_km(pr[0][2], pr[1][2]))
        edges.append(_w_edge("street_feeder", f"{slug}_w_e_backup", f"{j1h['name']} – {j2h['name']} Yedek Ring Hattı (Ø250)", j1n.id, j2n.id, slug, str(j2h["name"]), f"{j1h['street']} – {j2h['street']} Ringi", 250, 75.0, 4.2, j1c, j2c, bend=-0.08, backup=True, mult=1.4))
        session.add_all(edges)
        edges_c += len(edges)
        dists_c += 1

    await session.commit()
    logger.info("Istanbul water seeded: +%d hubs, +%d nodes, +%d pipes across %d districts.", hubs_c, nodes_c, edges_c, dists_c)
    return {"hubs": hubs_c, "nodes": nodes_c, "edges": edges_c, "districts": dists_c}

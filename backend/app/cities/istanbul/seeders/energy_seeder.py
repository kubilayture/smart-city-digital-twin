"""Unified idempotent Istanbul TEİAŞ/BEDAŞ/AYEDAŞ power grid seeder (3 pilots + 36 districts + HV/backup mesh)."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from geoalchemy2.shape import from_shape
from shapely.geometry import LineString, Point
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.cities.istanbul.data.districts_catalog import CITY_SLUG
from app.cities.istanbul.data.energy_pairs import ISTANBUL_ENERGY_INTER_DISTRICT_PAIRS
from app.cities.istanbul.data.energy_pilots import PILOT_ENERGY_NETWORKS
from app.cities.istanbul.data.neighborhoods_catalog import ISTANBUL_39_CATALOG
from app.cities.seeding_helpers import load_city_district_geoms
from app.core.models import District, InfraEdge, InfraNode
from app.core.spatial.geo_math import haversine_km
from app.core.spatial.geometry_ops import clamp_inside, curved_line, primary_polygon, separate_if_close

logger = logging.getLogger(__name__)
DISTRICTS_GEOJSON_PATH = Path(__file__).resolve().parent.parent / "districts.geojson"


def _partition_3(nhs: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    if len(nhs) <= 3:
        groups = [[nh] for nh in nhs]
        while len(groups) < 3:
            groups.append([nhs[-1]])
        return groups
    return [[nhs[0], nhs[1]], [nhs[2]], [nhs[3]]] if len(nhs) == 4 else [[nhs[0], nhs[1]], [nhs[2], nhs[3]], nhs[4:]]


def _sub_mva(pop: int) -> float:
    for thresh, mva in ((550_000, 160.0), (400_000, 155.0), (250_000, 150.0), (120_000, 145.0)):
        if pop >= thresh:
            return mva
    return 140.0


async def seed_energy_pilot_network(session: AsyncSession) -> bool:
    """Idempotently seed Kadıköy, Beşiktaş, and Fatih 154kV/34.5kV pilot grids."""
    d_rows = (await session.scalars(select(District).where(District.city_slug == CITY_SLUG))).all()
    d_by_slug = {str(d.slug).lower(): d for d in d_rows}
    pilot_ids = [d_by_slug[s].id for s in PILOT_ENERGY_NETWORKS if s in d_by_slug]
    if not pilot_ids:
        return False

    existing = int(
        await session.scalar(
            select(func.count(InfraNode.id)).where(
                InfraNode.city_slug == CITY_SLUG, InfraNode.domain == "energy",
                InfraNode.node_type == "main_substation", InfraNode.district_id.in_(pilot_ids),
            )
        )
        or 0
    )
    if existing > 0:
        return False

    nodes: dict[str, InfraNode] = {}
    coords: dict[str, tuple[float, float]] = {}
    for ds, spec in PILOT_ENERGY_NETWORKS.items():
        dist = d_by_slug.get(ds)
        for code, ntype, name, nh, lng, lat, extra in spec["nodes"]:
            n = InfraNode(
                city_slug=CITY_SLUG, domain="energy", node_type=ntype, name=name,
                district_id=dist.id if dist else None, status="operational",
                properties={"code": code, "district_slug": ds, "neighborhood": nh, "pilot_network": True, **extra},
                geom=from_shape(Point(lng, lat), srid=4326),
            )
            session.add(n)
            nodes[code], coords[code] = n, (lng, lat)
    await session.flush()

    for ds, spec in PILOT_ENERGY_NETWORKS.items():
        for code, etype, name, sc, dc, kv, cap, wps, extra in spec["edges"]:
            src, dst = nodes[sc], nodes[dc]
            load = float((dst.properties or {}).get("base_load_mw", 22.0)) if etype == "mv_feeder" else (24.0 if etype == "hv_line" else 0.0)
            session.add(
                InfraEdge(
                    city_slug=CITY_SLUG, domain="energy", edge_type=etype, name=name,
                    source_node_id=src.id, target_node_id=dst.id, capacity=float(cap), current_load=load, status="operational",
                    properties={"code": code, "district_slug": ds, "voltage_kv": kv, "capacity_mva": cap, "pilot_network": True, **extra},
                    geom=from_shape(LineString([coords[sc], *wps, coords[dc]]), srid=4326),
                )
            )
    await session.commit()
    logger.info("Istanbul pilot energy grid seeded (%d nodes).", len(nodes))
    return True


def _try_add_inter_edge(
    session: AsyncSession, etype: str, code: str, name: str,
    sa: InfraNode, ca: tuple[float, float], sb: InfraNode, cb: tuple[float, float],
    owner: str, peer: str, kv: float, cap: float, load: float, corr: str, bend: float,
    codes: set[str], pairs: set[tuple[str, str, str]], bdeg: dict[Any, int],
) -> bool:
    pk = (etype, *sorted([str(sa.id), str(sb.id)]))
    if code in codes or pk in pairs:
        return False
    session.add(
        InfraEdge(
            city_slug=CITY_SLUG, domain="energy", edge_type=etype, name=name,
            source_node_id=sa.id, target_node_id=sb.id, capacity=cap, current_load=load, status="operational",
            properties={"code": code, "district_slug": owner, "peer_district_slug": peer, "voltage_kv": kv, "capacity_mva": cap, "corridor": corr, "inter_district": True, "pilot_network": True},
            geom=from_shape(curved_line(ca, cb, bend=bend), srid=4326),
        )
    )
    codes.add(code)
    pairs.add(pk)
    if etype == "backup_tie":
        bdeg[sa.id] = bdeg.get(sa.id, 0) + 1
        bdeg[sb.id] = bdeg.get(sb.id, 0) + 1
    return True


async def seed_istanbul_energy(session: AsyncSession) -> dict[str, int]:
    """Idempotently seed pilot grids, 36-district substations/transformers, and 78 inter-district links."""
    await seed_energy_pilot_network(session)

    d_by_slug, slug_by_id, d_geoms = await load_city_district_geoms(session, CITY_SLUG, DISTRICTS_GEOJSON_PATH)
    if not d_by_slug:
        return {"substations": 0, "transformers": 0, "mv_feeders": 0, "hv_lines": 0, "backup_ties": 0}

    n_rows = (await session.execute(select(InfraNode, func.ST_X(InfraNode.geom).label("lng"), func.ST_Y(InfraNode.geom).label("lat")).where(InfraNode.city_slug == CITY_SLUG, InfraNode.domain == "energy", InfraNode.node_type.in_(["main_substation", "transformer"])))).all()
    subs_by_d: dict[str, list[tuple[InfraNode, tuple[float, float]]]] = {}
    trs_by_d: dict[str, list[tuple[InfraNode, tuple[float, float]]]] = {}
    for n, lng, lat in n_rows:
        ds = str((n.properties or {}).get("district_slug") or slug_by_id.get(n.district_id or -1, ""))
        if ds:
            (subs_by_d if n.node_type == "main_substation" else trs_by_d).setdefault(ds, []).append((n, (float(lng), float(lat))))

    e_rows = (await session.execute(select(InfraEdge.edge_type, InfraEdge.source_node_id, InfraEdge.target_node_id, InfraEdge.properties).where(InfraEdge.city_slug == CITY_SLUG, InfraEdge.domain == "energy"))).all()
    codes = {str((r.properties or {}).get("code") or "") for r in e_rows if (r.properties or {}).get("code")}
    pairs = {(r.edge_type, *sorted([str(r.source_node_id), str(r.target_node_id)])) for r in e_rows if r.source_node_id and r.target_node_id}
    bdeg: dict[Any, int] = {}
    for r in e_rows:
        if r.edge_type == "backup_tie" and r.source_node_id and r.target_node_id:
            bdeg[r.source_node_id] = bdeg.get(r.source_node_id, 0) + 1
            bdeg[r.target_node_id] = bdeg.get(r.target_node_id, 0) + 1

    subs_c = trs_c = mv_c = 0
    for slug in sorted(ISTANBUL_39_CATALOG):
        if slug in subs_by_d or slug not in d_by_slug:
            continue
        d_row, spec = d_by_slug[slug], ISTANBUL_39_CATALOG[slug]
        d_name, d_pop, op, nhs = str(spec["name"]), max(15_000, int(d_row.population or 150_000)), str(spec["energy_operator"]), list(spec["neighborhoods"])
        poly, ppoly = d_geoms[slug], primary_polygon(d_geoms[slug])
        rep = ppoly.representative_point()
        sub_c = clamp_inside(float(rep.x), float(rep.y), ppoly, inward_buf=0.0010)
        placed = [sub_c]

        sub = InfraNode(
            city_slug=CITY_SLUG, domain="energy", node_type="main_substation", name=str(spec["substation_name"]),
            district_id=int(d_row.id), status="operational",
            properties={"code": f"{slug}_e_sub_01", "district_slug": slug, "neighborhood": str(nhs[0]["name"]), "served_neighborhoods": [str(n["name"]) for n in nhs], "voltage_kv": 154, "capacity_mva": _sub_mva(d_pop), "base_load_mw": 0.0, "served_customers": 0, "nearby_water_nodes": [f"{d_name} İSKİ Terfi Merkezi"], "operator": f"TEİAŞ / {op}", "pilot_network": True},
            geom=from_shape(Point(sub_c[0], sub_c[1]), srid=4326),
        )
        session.add(sub)
        subs_by_d.setdefault(slug, []).append((sub, sub_c))
        subs_c += 1

        target_mw = max(60.0, min(90.0, 58.0 + (d_pop / 1_000_000.0) * 34.0))
        new_trs: list[tuple[InfraNode, tuple[float, float], dict[str, Any], float, float]] = []
        for idx, grp in enumerate(_partition_3(nhs), start=1):
            pnh, share = grp[0], sum(float(g["pop_share"]) for g in grp)
            raw = (float(pnh["lng"]), float(pnh["lat"]))
            tp = ppoly if ppoly.covers(Point(raw)) else poly
            tc = separate_if_close(clamp_inside(raw[0], raw[1], tp, inward_buf=0.0005), placed, tp, min_deg=0.0025)
            placed.append(tc)
            lmw = round(max(18.0, min(32.0, target_mw * share)), 1)
            cmva = round(max(36.0, min(48.0, lmw * 1.48)), 1)
            tr = InfraNode(
                city_slug=CITY_SLUG, domain="energy", node_type="transformer", name=f"{pnh['name']} DM-0{idx} ({d_name})",
                district_id=int(d_row.id), status="operational",
                properties={"code": f"{slug}_e_tr_0{idx}", "district_slug": slug, "neighborhood": str(pnh["name"]), "served_neighborhoods": [str(g["name"]) for g in grp], "voltage_kv": 34.5, "capacity_mva": cmva, "base_load_mw": lmw, "served_customers": max(3_500, int(round((d_pop * share) / 2.8))), "nearby_water_nodes": [f"{d_name} İSKİ Terfi Merkezi"] if idx == 1 else [], "operator": op, "pilot_network": True},
                geom=from_shape(Point(tc[0], tc[1]), srid=4326),
            )
            session.add(tr)
            trs_by_d.setdefault(slug, []).append((tr, tc))
            new_trs.append((tr, tc, pnh, lmw, cmva))
            trs_c += 1
        await session.flush()

        for idx, (tr, tc, pnh, lmw, cmva) in enumerate(new_trs, start=1):
            fcap, fcode = round(min(54.0, cmva + 6.0), 1), f"{slug}_e_mv_0{idx}"
            session.add(
                InfraEdge(
                    city_slug=CITY_SLUG, domain="energy", edge_type="mv_feeder", name=f"{d_name} – {pnh['name']} 34.5kV Fideri",
                    source_node_id=sub.id, target_node_id=tr.id, capacity=fcap, current_load=lmw, status="operational",
                    properties={"code": fcode, "district_slug": slug, "neighborhood": str(pnh["name"]), "voltage_kv": 34.5, "capacity_mva": fcap, "corridor": str(pnh["street"]), "pilot_network": True},
                    geom=from_shape(curved_line(sub_c, tc, bend=0.05 if idx % 2 else -0.05), srid=4326),
                )
            )
            codes.add(fcode)
            mv_c += 1
    await session.flush()

    hv_c = bt_c = 0
    nbrs_map: dict[str, list[tuple[str, str]]] = {}
    for da, db, corr in ISTANBUL_ENERGY_INTER_DISTRICT_PAIRS:
        nbrs_map.setdefault(da, []).append((db, corr))
        nbrs_map.setdefault(db, []).append((da, corr))
        na, nb = d_by_slug[da].name if da in d_by_slug else da.title(), d_by_slug[db].name if db in d_by_slug else db.title()
        owner, peer = (da, db) if da in ISTANBUL_39_CATALOG else (db, da)

        if subs_by_d.get(da) and subs_by_d.get(db):
            (sa, ca), (sb, cb) = min(((a, b) for a in subs_by_d[da] for b in subs_by_d[db]), key=lambda p: haversine_km(p[0][1], p[1][1]))
            if _try_add_inter_edge(session, "hv_line", f"ist_hv_{da}_{db}", f"{na} – {nb} 154kV İletim Hattı", sa, ca, sb, cb, owner, peer, 154, 185.0, 32.0, corr, 0.05, codes, pairs, bdeg):
                hv_c += 1

        if trs_by_d.get(da) and trs_by_d.get(db):
            (ta, tca), (tb, tcb) = min(((a, b) for a in trs_by_d[da] for b in trs_by_d[db]), key=lambda p: (bdeg.get(p[0][0].id, 0) + bdeg.get(p[1][0].id, 0), max(bdeg.get(p[0][0].id, 0), bdeg.get(p[1][0].id, 0)), haversine_km(p[0][1], p[1][1])))
            if _try_add_inter_edge(session, "backup_tie", f"ist_bt_{da}_{db}", f"{na} – {nb} 34.5kV Yedek Fideri", ta, tca, tb, tcb, owner, peer, 34.5, 48.0, 0.0, corr, -0.07, codes, pairs, bdeg):
                bt_c += 1

    for slug in sorted(ISTANBUL_39_CATALOG):
        my_trs = trs_by_d.get(slug) or []
        tied = sum(1 for tr, _ in my_trs if bdeg.get(tr.id, 0) > 0)
        nbrs = nbrs_map.get(slug) or []
        for idx, (ta, tca) in enumerate(t for t in my_trs if bdeg.get(t[0].id, 0) == 0):
            if tied >= 2 or not nbrs:
                break
            ps, corr = nbrs[idx % len(nbrs)]
            p_trs = trs_by_d.get(ps) or []
            if not p_trs:
                continue
            tb, tcb = min(p_trs, key=lambda it: (bdeg.get(it[0].id, 0), haversine_km(tca, it[1])))
            if _try_add_inter_edge(session, "backup_tie", f"ist_bt_extra_{slug}_{ps}_{idx}", f"{d_by_slug[slug].name} – {d_by_slug[ps].name} 34.5kV Yedek Ring-2", ta, tca, tb, tcb, slug, ps, 34.5, 48.0, 0.0, corr, 0.09, codes, pairs, bdeg):
                bt_c += 1
                tied += 1

    if subs_c or trs_c or mv_c or hv_c or bt_c:
        await session.commit()
    logger.info("Istanbul energy seeded: +%d subs, +%d trs, +%d mv, +%d hv, +%d backup.", subs_c, trs_c, mv_c, hv_c, bt_c)
    return {"substations": subs_c, "transformers": trs_c, "mv_feeders": mv_c, "hv_lines": hv_c, "backup_ties": bt_c}

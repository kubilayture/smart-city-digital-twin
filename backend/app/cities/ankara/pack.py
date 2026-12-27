"""Ankara (06) City Pack — self-contained 2nd province plugin proving modular extensibility.

Adding this folder alone registers Ankara across DB, API, all 5 simulation engines,
cross-module cascade drills, and the 3D Command Center HUD with ZERO edits to Istanbul.
"""

from __future__ import annotations

import logging
import math
import random
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from shapely.geometry import LineString, MultiPoint, Point, Polygon
from shapely.ops import voronoi_diagram
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.cities.base import (
    CameraConfig,
    CityGeographyPolicy,
    CityKpiProfile,
    CityPack,
    OpenDataConfig,
    PilotDistrictConfig,
)
from app.core.models import (
    Alert,
    District,
    Facility,
    InfraEdge,
    InfraNode,
    Neighborhood,
    TelemetryTS,
)

logger = logging.getLogger(__name__)

CITY_SLUG = "ankara"

ANKARA_BOUNDARY = Polygon(
    [
        (32.10, 40.45),
        (32.65, 40.55),
        (33.25, 40.42),
        (33.75, 40.05),
        (33.65, 39.45),
        (33.15, 39.05),
        (32.45, 39.12),
        (31.95, 39.48),
        (31.88, 40.05),
    ]
)

ANKARA_DISTRICTS: list[dict[str, Any]] = [
    {"slug": "cankaya", "name": "Çankaya", "side": "merkez", "population": 942_553, "area_km2": 483.0, "lng": 32.854, "lat": 39.903, "is_pilot": True},
    {"slug": "yenimahalle", "name": "Yenimahalle", "side": "merkez", "population": 714_866, "area_km2": 219.0, "lng": 32.785, "lat": 39.968, "is_pilot": True},
    {"slug": "kecioren", "name": "Keçiören", "side": "merkez", "population": 923_404, "area_km2": 159.0, "lng": 32.863, "lat": 40.005, "is_pilot": False},
    {"slug": "mamak", "name": "Mamak", "side": "merkez", "population": 682_279, "area_km2": 321.0, "lng": 32.928, "lat": 39.932, "is_pilot": False},
    {"slug": "etimesgut", "name": "Etimesgut", "side": "merkez", "population": 617_229, "area_km2": 273.0, "lng": 32.668, "lat": 39.946, "is_pilot": False},
    {"slug": "sincan", "name": "Sincan", "side": "merkez", "population": 579_112, "area_km2": 880.0, "lng": 32.575, "lat": 39.972, "is_pilot": False},
    {"slug": "altindag", "name": "Altındağ", "side": "merkez", "population": 412_267, "area_km2": 123.0, "lng": 32.888, "lat": 39.962, "is_pilot": False},
    {"slug": "pursaklar", "name": "Pursaklar", "side": "merkez", "population": 162_389, "area_km2": 169.0, "lng": 32.905, "lat": 40.042, "is_pilot": False},
    {"slug": "golbasi", "name": "Gölbaşı", "side": "guney", "population": 157_605, "area_km2": 1364.0, "lng": 32.805, "lat": 39.782, "is_pilot": False},
    {"slug": "polatli", "name": "Polatlı", "side": "bati", "population": 128_895, "area_km2": 3618.0, "lng": 32.147, "lat": 39.584, "is_pilot": False},
    {"slug": "cubuk", "name": "Çubuk", "side": "kuzey", "population": 99_096, "area_km2": 1198.0, "lng": 33.032, "lat": 40.238, "is_pilot": False},
    {"slug": "kahramankazan", "name": "Kahramankazan", "side": "kuzey", "population": 60_804, "area_km2": 547.0, "lng": 32.684, "lat": 40.205, "is_pilot": False},
    {"slug": "beypazari", "name": "Beypazarı", "side": "bati", "population": 48_558, "area_km2": 1697.0, "lng": 31.922, "lat": 40.168, "is_pilot": False},
    {"slug": "elmadag", "name": "Elmadağ", "side": "dogu", "population": 45_034, "area_km2": 647.0, "lng": 33.232, "lat": 39.921, "is_pilot": False},
    {"slug": "akyurt", "name": "Akyurt", "side": "kuzey", "population": 43_918, "area_km2": 369.0, "lng": 33.086, "lat": 40.134, "is_pilot": False},
    {"slug": "sereflikochisar", "name": "Şereflikoçhisar", "side": "guney", "population": 33_475, "area_km2": 2155.0, "lng": 33.538, "lat": 38.942, "is_pilot": False},
    {"slug": "kizilcahamam", "name": "Kızılcahamam", "side": "kuzey", "population": 28_823, "area_km2": 1623.0, "lng": 32.650, "lat": 40.471, "is_pilot": False},
    {"slug": "haymana", "name": "Haymana", "side": "guney", "population": 27_241, "area_km2": 2164.0, "lng": 32.498, "lat": 39.432, "is_pilot": False},
    {"slug": "nallihan", "name": "Nallıhan", "side": "bati", "population": 26_831, "area_km2": 2079.0, "lng": 31.950, "lat": 40.185, "is_pilot": False},
    {"slug": "bala", "name": "Balâ", "side": "guney", "population": 28_704, "area_km2": 1851.0, "lng": 33.122, "lat": 39.555, "is_pilot": False},
    {"slug": "ayas", "name": "Ayaş", "side": "bati", "population": 13_670, "area_km2": 1041.0, "lng": 32.332, "lat": 40.018, "is_pilot": False},
    {"slug": "kalecik", "name": "Kalecik", "side": "dogu", "population": 13_296, "area_km2": 1110.0, "lng": 33.408, "lat": 40.098, "is_pilot": False},
    {"slug": "gudul", "name": "Güdül", "side": "bati", "population": 8_626, "area_km2": 540.0, "lng": 32.246, "lat": 40.210, "is_pilot": False},
    {"slug": "camlidere", "name": "Çamlıdere", "side": "kuzey", "population": 10_475, "area_km2": 782.0, "lng": 32.475, "lat": 40.489, "is_pilot": False},
    {"slug": "evren", "name": "Evren", "side": "guney", "population": 3_096, "area_km2": 222.0, "lng": 33.805, "lat": 39.022, "is_pilot": False},
]

ANKARA_PILOT_NEIGHBORHOODS: dict[str, list[dict[str, Any]]] = {
    "cankaya": [
        {"name": "Kızılay", "population": 48_200, "lng": 32.854, "lat": 39.920},
        {"name": "Kavaklıdere", "population": 36_400, "lng": 32.861, "lat": 39.905},
        {"name": "Bahçelievler", "population": 54_800, "lng": 32.822, "lat": 39.922},
        {"name": "Dikmen", "population": 62_100, "lng": 32.848, "lat": 39.878},
        {"name": "Oran", "population": 41_900, "lng": 32.862, "lat": 39.856},
        {"name": "Çayyolu", "population": 78_500, "lng": 32.696, "lat": 39.886},
    ],
    "yenimahalle": [
        {"name": "Yenimahalle Merkez", "population": 58_400, "lng": 32.812, "lat": 39.963},
        {"name": "Batıkent", "population": 112_300, "lng": 32.728, "lat": 39.972},
        {"name": "Demetevler", "population": 68_900, "lng": 32.785, "lat": 39.962},
        {"name": "OSTİM", "population": 34_200, "lng": 32.748, "lat": 39.978},
        {"name": "Gazi", "population": 44_600, "lng": 32.815, "lat": 39.942},
        {"name": "Yaşamkent", "population": 51_200, "lng": 32.675, "lat": 39.884},
    ],
}

ANKARA_DAMS: list[dict[str, Any]] = [
    {"id": "ank_camlidere", "name": "Çamlıdere Barajı", "side": "Kuzey", "fill_pct": 54.2, "capacity_mcm": 1220.4, "daily_supply_m3": 740_000, "lng": 32.475, "lat": 40.382},
    {"id": "ank_kurtbogazi", "name": "Kurtboğazı Barajı", "side": "Kuzey", "fill_pct": 61.8, "capacity_mcm": 92.1, "daily_supply_m3": 260_000, "lng": 32.688, "lat": 40.275},
    {"id": "ank_egrekkaya", "name": "Eğrekkaya Barajı", "side": "Kuzey", "fill_pct": 68.4, "capacity_mcm": 112.3, "daily_supply_m3": 215_000, "lng": 32.612, "lat": 40.376},
    {"id": "ank_kesikkopru", "name": "Kesikköprü Barajı", "side": "Güney", "fill_pct": 89.5, "capacity_mcm": 95.0, "daily_supply_m3": 320_000, "lng": 33.428, "lat": 39.376},
    {"id": "ank_kavsakkaya", "name": "Kavşakkaya Barajı", "side": "Kuzey", "fill_pct": 58.9, "capacity_mcm": 85.2, "daily_supply_m3": 145_000, "lng": 32.922, "lat": 40.258},
]

ANKARA_TRANSIT_LINES: list[dict[str, Any]] = [
    {
        "id": "ank_m1_m2_m3",
        "code": "M1-M2-M3",
        "name": "Koru – Kızılay – Batıkent – OSB Metro",
        "mode": "metro",
        "color": "#ef4444",
        "daily_riders": 585_000,
        "coordinates": [[32.685, 39.885], [32.748, 39.908], [32.815, 39.918], [32.854, 39.920], [32.842, 39.942], [32.810, 39.962], [32.748, 39.974], [32.695, 39.978]],
    },
    {
        "id": "ank_ankaray",
        "code": "A1",
        "name": "Ankaray (AŞTİ – Kızılay – Dikimevi)",
        "mode": "tram",
        "color": "#10b981",
        "daily_riders": 195_000,
        "coordinates": [[32.812, 39.918], [32.828, 39.922], [32.842, 39.923], [32.854, 39.920], [32.872, 39.922], [32.885, 39.926]],
    },
    {
        "id": "ank_baskentray",
        "code": "B1",
        "name": "Başkentray (Sincan – Gar – Kayaş)",
        "mode": "baskentray",
        "color": "#38bdf8",
        "daily_riders": 85_000,
        "coordinates": [[32.585, 39.965], [32.675, 39.952], [32.785, 39.942], [32.844, 39.936], [32.915, 39.932], [32.978, 39.926]],
    },
    {
        "id": "ank_m4",
        "code": "M4",
        "name": "Keçiören – Kızılay Metro",
        "mode": "metro",
        "color": "#f59e0b",
        "daily_riders": 210_000,
        "coordinates": [[32.854, 39.920], [32.855, 39.942], [32.862, 39.972], [32.868, 40.005]],
    },
]

ANKARA_GENERATION_MIX: list[dict[str, Any]] = [
    {"key": "natural_gas", "name": "Doğalgaz Çevrim", "share_pct": 42.0, "renewable": False, "color": "#f59e0b"},
    {"key": "national_hydro", "name": "Kızılırmak / Hidro & Ulusal", "share_pct": 28.0, "renewable": True, "color": "#38bdf8"},
    {"key": "solar_ges", "name": "İç Anadolu Güneş GES", "share_pct": 18.0, "renewable": True, "color": "#eab308"},
    {"key": "wind_res", "name": "Rüzgar RES", "share_pct": 8.0, "renewable": True, "color": "#22c55e"},
    {"key": "biomass_lfg", "name": "Mamak Biyokütle / LFG", "share_pct": 4.0, "renewable": True, "color": "#a855f7"},
]

ANKARA_CASCADE_PRESETS: list[dict[str, Any]] = [
    {
        "id": "ankara_cankaya_grid_cascade",
        "name": "Çankaya 154 kV Ana Trafo Arızası — Başkent Zincirleme Krizi",
        "short_title": "Çankaya 154 kV Krizi",
        "description": "Çankaya 154 kV TM arızası → ASKİ Dikmen pompa kaybı → Atatürk Bulvarı sinyalizasyon darboğazı → Bilkent/Hacettepe acil yoğunluğu.",
        "severity": "critical",
        "district_focus": "cankaya",
        "camera": {"lng": 32.854, "lat": 39.912, "zoom": 13.4, "pitch": 55.0, "bearing": -10.0},
        "domains_involved": ["energy", "water", "traffic", "health", "education"],
    },
    {
        "id": "ankara_yenimahalle_water_artery",
        "name": "Yenimahalle İsale Patlağı & İstanbul Yolu Kapanışı",
        "short_title": "Yenimahalle İsale & Yol",
        "description": "İvedik-Batıkent ana isale hattı kesintisi → İstanbul Yolu kapanışı → OSTİM/Demetevler trafik kilitlenmesi → Etlik Şehir Hastanesi sevk.",
        "severity": "critical",
        "district_focus": "yenimahalle",
        "camera": {"lng": 32.775, "lat": 39.964, "zoom": 13.2, "pitch": 54.0, "bearing": 12.0},
        "domains_involved": ["water", "traffic", "health", "education"],
    },
]


def _largest_polygon(geom: Any) -> Polygon:
    if isinstance(geom, Polygon):
        return geom
    if hasattr(geom, "geoms"):
        polys = [g for g in geom.geoms if isinstance(g, Polygon)]
        if polys:
            return max(polys, key=lambda p: p.area)
    return geom.convex_hull


def _partition_voronoi(points: list[tuple[float, float]], boundary: Polygon) -> list[Polygon]:
    mp = MultiPoint([Point(x, y) for x, y in points])
    vor = voronoi_diagram(mp, envelope=boundary.envelope.buffer(0.6))
    raw_cells = list(vor.geoms)
    out: list[Polygon] = []
    for x, y in points:
        pt = Point(x, y)
        cell = None
        for c in raw_cells:
            if c.contains(pt) or c.touches(pt):
                cell = c
                break
        if cell is None:
            cell = min(raw_cells, key=lambda c: c.distance(pt))
        clipped = cell.intersection(boundary)
        if clipped.is_empty:
            clipped = pt.buffer(0.03)
        out.append(_largest_polygon(clipped))
    return out


async def seed_ankara_city(session: AsyncSession) -> None:
    """Idempotently seed all 25 Ankara districts, 2 pilot districts, and 5-domain networks."""
    existing = await session.scalar(
        select(func.count(District.id)).where(District.city_slug == CITY_SLUG)
    )
    if existing and int(existing) >= 20:
        logger.info("Ankara seed skipped: %d districts already present.", int(existing))
        return

    logger.info("Seeding Ankara (06) City Pack (25 districts + Çankaya & Yenimahalle pilots)...")
    rng = random.Random(20260606)

    # 1. Seed 25 Ankara districts
    pts = [(d["lng"], d["lat"]) for d in ANKARA_DISTRICTS]
    polys = _partition_voronoi(pts, ANKARA_BOUNDARY)
    district_by_slug: dict[str, District] = {}

    for d_info, poly in zip(ANKARA_DISTRICTS, polys):
        pop = d_info["population"]
        traffic_idx = int(min(84, max(22, 34 + (pop / 24_000) + rng.uniform(-5, 7))))
        metrics = {
            "traffic_index": traffic_idx,
            "avg_speed_kmh": round(max(24.0, 62.0 - traffic_idx * 0.42), 1),
            "energy_load_mw": round(max(8.0, pop / 1000.0 * 0.40), 1),
            "energy_mw": round(max(8.0, pop / 1000.0 * 0.40), 1),
            "water_usage_m3": int(round(pop * 0.185)),
            "water_pressure_bar": round(rng.uniform(4.4, 5.2), 2),
            "er_occupancy_pct": round(rng.uniform(62.0, 81.0), 1),
            "hospital_count": max(1, round(pop / 65_000) + (3 if d_info["is_pilot"] else 0)),
            "school_count": max(6, round(pop / 4_100)),
        }
        dist = District(
            city_slug=CITY_SLUG,
            slug=d_info["slug"],
            name=d_info["name"],
            side=d_info["side"],
            population=pop,
            area_km2=d_info["area_km2"],
            is_pilot=d_info["is_pilot"],
            center_lng=d_info["lng"],
            center_lat=d_info["lat"],
            metrics=metrics,
            geom=f"SRID=4326;{poly.wkt}",
        )
        session.add(dist)
        district_by_slug[d_info["slug"]] = dist

    await session.flush()

    # 2. Pilot neighborhoods for Çankaya & Yenimahalle
    for p_slug, nh_list in ANKARA_PILOT_NEIGHBORHOODS.items():
        d_obj = district_by_slug[p_slug]
        d_poly = polys[next(i for i, d in enumerate(ANKARA_DISTRICTS) if d["slug"] == p_slug)]
        nh_pts = [(n["lng"], n["lat"]) for n in nh_list]
        nh_polys = _partition_voronoi(nh_pts, d_poly)
        for n_info, n_poly in zip(nh_list, nh_polys):
            session.add(
                Neighborhood(
                    city_slug=CITY_SLUG,
                    district_id=d_obj.id,
                    name=n_info["name"],
                    population=n_info["population"],
                    is_pilot=True,
                    center_lng=n_info["lng"],
                    center_lat=n_info["lat"],
                    metrics={"water_pressure_bar": 4.9, "traffic_index": 54},
                    geom=f"SRID=4326;{n_poly.wkt}",
                )
            )

    # 3. Water Hydraulic DAG (ASKİ Çankaya & Yenimahalle)
    water_nodes_def = [
        # Çankaya
        ("ank_w_res_dikmen", "reservoir", "ASKİ Dikmen Ana Deposu", "cankaya", "Dikmen", 32.848, 39.872),
        ("ank_w_mv_ataturk", "main_valve", "Atatürk Blv. Ana İsale Vanası (Ø1000)", "cankaya", "Kavaklıdere", 32.858, 39.904),
        ("ank_w_zv_kizilay", "zone_valve", "Kızılay Meydan Bölge Vanası (Ø500)", "cankaya", "Kızılay", 32.854, 39.920),
        ("ank_w_zv_bahceli", "zone_valve", "Bahçelievler 7. Cad. Vanası (Ø400)", "cankaya", "Bahçelievler", 32.822, 39.922),
        ("ank_w_zv_oran", "zone_valve", "Oran / Çayyolu Dağıtım Vanası (Ø600)", "cankaya", "Oran", 32.856, 39.860),
        ("ank_w_j_cayyolu", "junction", "Çayyolu Dağıtım Düğümü", "cankaya", "Çayyolu", 32.696, 39.886),
        # Yenimahalle
        ("ank_w_res_ivedik", "reservoir", "ASKİ İvedik Arıtma Terfi Merkezi", "yenimahalle", "OSTİM", 32.752, 39.992),
        ("ank_w_mv_batikent", "main_valve", "İvedik–Batıkent Ana İsale Vanası (Ø1200)", "yenimahalle", "Batıkent", 32.738, 39.974),
        ("ank_w_zv_demet", "zone_valve", "Demetevler Şebeke Vanası (Ø500)", "yenimahalle", "Demetevler", 32.785, 39.962),
        ("ank_w_zv_merkez", "zone_valve", "Yenimahalle Merkez Vanası (Ø400)", "yenimahalle", "Yenimahalle Merkez", 32.812, 39.963),
        ("ank_w_j_gazi", "junction", "Gazi Mahallesi Dağıtım Düğümü", "yenimahalle", "Gazi", 32.815, 39.942),
    ]
    w_node_map: dict[str, InfraNode] = {}
    for code, ntype, name, dslug, nh, lng, lat in water_nodes_def:
        node = InfraNode(
            city_slug=CITY_SLUG,
            domain="water",
            node_type=ntype,
            name=name,
            district_id=district_by_slug[dslug].id,
            status="operational",
            properties={
                "code": code,
                "district_slug": dslug,
                "neighborhood": nh,
                "pilot_network": True,
                "open_ratio": 1.0,
                "base_pressure_bar": 5.6 if ntype == "reservoir" else 5.0,
            },
            geom=f"SRID=4326;POINT({lng} {lat})",
        )
        session.add(node)
        w_node_map[code] = node
    await session.flush()

    water_edges_def = [
        ("ank_w_res_dikmen", "ank_w_mv_ataturk", "transmission", "Dikmen – Atatürk Blv. İsale Hattı", "Dikmen Caddesi", "cankaya", "Dikmen", 1000, 920),
        ("ank_w_mv_ataturk", "ank_w_zv_kizilay", "distribution", "Atatürk Blv. Şebeke Hattı", "Atatürk Bulvarı", "cankaya", "Kızılay", 600, 540),
        ("ank_w_zv_kizilay", "ank_w_zv_bahceli", "street_feeder", "GMK – Bahçelievler Hattı", "GMK Bulvarı", "cankaya", "Bahçelievler", 400, 320),
        ("ank_w_res_dikmen", "ank_w_zv_oran", "transmission", "Dikmen – Oran İsale Hattı", "Turan Güneş Bulvarı", "cankaya", "Oran", 700, 480),
        ("ank_w_zv_oran", "ank_w_j_cayyolu", "distribution", "Oran – Çayyolu Ana Hattı", "Angora Bulvarı", "cankaya", "Çayyolu", 500, 410),
        ("ank_w_zv_bahceli", "ank_w_j_cayyolu", "distribution", "Eskişehir Yolu Yedek Ring Hattı", "Dumlupınar Bulvarı", "cankaya", "Çayyolu", 250, 210),
        ("ank_w_res_ivedik", "ank_w_mv_batikent", "transmission", "İvedik – Batıkent Ana İsale", "Anadolu Bulvarı", "yenimahalle", "Batıkent", 1200, 1150),
        ("ank_w_mv_batikent", "ank_w_zv_demet", "distribution", "Batıkent – Demetevler Hattı", "Bağdat Caddesi (Yenimahalle)", "yenimahalle", "Demetevler", 500, 460),
        ("ank_w_zv_demet", "ank_w_zv_merkez", "distribution", "Demetevler – Merkez Hattı", "İvedik Caddesi", "yenimahalle", "Yenimahalle Merkez", 400, 340),
        ("ank_w_zv_merkez", "ank_w_j_gazi", "street_feeder", "Yenimahalle – Gazi Hattı", "Silahtar Caddesi", "yenimahalle", "Gazi", 300, 240),
    ]
    w_coords = {c: (lng, lat) for c, _, _, _, _, lng, lat in water_nodes_def}
    for src, dst, etype, name, street, dslug, nh, diam, flow in water_edges_def:
        p1, p2 = w_coords[src], w_coords[dst]
        mid = ((p1[0] + p2[0]) / 2 + 0.002, (p1[1] + p2[1]) / 2 - 0.001)
        ls = LineString([p1, mid, p2])
        session.add(
            InfraEdge(
                city_slug=CITY_SLUG,
                domain="water",
                edge_type=etype,
                name=name,
                source_node_id=w_node_map[src].id,
                target_node_id=w_node_map[dst].id,
                capacity=float(flow),
                current_load=float(flow * 0.85),
                status="operational",
                properties={
                    "district_slug": dslug,
                    "neighborhood": nh,
                    "street_name": street,
                    "diameter_mm": diam,
                    "base_flow_ls": flow,
                    "is_backup": "Yedek" in name,
                    "pilot_network": True,
                },
                geom=f"SRID=4326;{ls.wkt}",
            )
        )

    # 4. Traffic Road Mesh (2-edge-connected Çankaya & Yenimahalle road graphs)
    t_nodes_def = [
        # Çankaya
        ("ank_t_kizilay", "Kızılay Kavşağı", "cankaya", "Kızılay", 32.854, 39.920),
        ("ank_t_kugulu", "Kuğulu / Tunalı Kavşağı", "cankaya", "Kavaklıdere", 32.861, 39.903),
        ("ank_t_dikmen", "Dikmen Vadisi Kavşağı", "cankaya", "Dikmen", 32.848, 39.878),
        ("ank_t_oran", "Oran / TRT Kavşağı", "cankaya", "Oran", 32.862, 39.856),
        ("ank_t_asti", "AŞTİ / Konya Yolu Kavşağı", "cankaya", "Bahçelievler", 32.813, 39.916),
        ("ank_t_odtu", "ODTÜ / Eskişehir Yolu Kavşağı", "cankaya", "Çayyolu", 32.780, 39.905),
        # Yenimahalle
        ("ank_t_akkopru", "Akköprü Kavşağı", "yenimahalle", "Gazi", 32.828, 39.951),
        ("ank_t_demet", "Demetevler Kavşağı", "yenimahalle", "Demetevler", 32.785, 39.962),
        ("ank_t_ostim", "OSTİM / Anadolu Blv. Kavşağı", "yenimahalle", "OSTİM", 32.748, 39.978),
        ("ank_t_batikent", "Batıkent / İstanbul Yolu Kavşağı", "yenimahalle", "Batıkent", 32.725, 39.968),
        ("ank_t_merkez", "Yenimahalle Merkez Kavşağı", "yenimahalle", "Yenimahalle Merkez", 32.812, 39.963),
    ]
    t_node_map: dict[str, InfraNode] = {}
    t_coords = {c: (lng, lat) for c, _, _, _, lng, lat in t_nodes_def}
    for code, name, dslug, nh, lng, lat in t_nodes_def:
        n = InfraNode(
            city_slug=CITY_SLUG,
            domain="traffic",
            node_type="intersection",
            name=name,
            district_id=district_by_slug[dslug].id,
            status="operational",
            properties={"code": code, "district_slug": dslug, "neighborhood": nh, "pilot_network": True},
            geom=f"SRID=4326;POINT({lng} {lat})",
        )
        session.add(n)
        t_node_map[code] = n
    await session.flush()

    t_edges_def = [
        # Çankaya connected mesh
        ("ank_t_kizilay", "ank_t_kugulu", "Atatürk Bulvarı (Kızılay–Kuğulu)", "arterial", 3, 2800, 2150, 55, "cankaya", "Kızılay"),
        ("ank_t_kugulu", "ank_t_dikmen", "İran / Hoşdere Caddesi", "collector", 2, 1650, 1180, 45, "cankaya", "Kavaklıdere"),
        ("ank_t_dikmen", "ank_t_oran", "Turan Güneş Bulvarı", "arterial", 3, 2500, 1720, 60, "cankaya", "Oran"),
        ("ank_t_kizilay", "ank_t_asti", "GMK Bulvarı (Kızılay–AŞTİ)", "arterial", 3, 2700, 1980, 55, "cankaya", "Bahçelievler"),
        ("ank_t_asti", "ank_t_odtu", "Eskişehir Yolu (Dumlupınar Blv.)", "highway", 4, 3800, 2850, 80, "cankaya", "Çayyolu"),
        ("ank_t_asti", "ank_t_dikmen", "Mevlâna Bulvarı (Konya Yolu)", "highway", 4, 3600, 2640, 80, "cankaya", "Dikmen"),
        ("ank_t_odtu", "ank_t_oran", "1071 Malazgirt / Çetin Emeç Blv.", "arterial", 3, 2600, 1790, 65, "cankaya", "Dikmen"),
        ("ank_t_kizilay", "ank_t_dikmen", "Dikmen Caddesi", "collector", 2, 1750, 1340, 45, "cankaya", "Dikmen"),
        # Yenimahalle connected mesh
        ("ank_t_akkopru", "ank_t_merkez", "İvedik Caddesi", "arterial", 3, 2400, 1680, 55, "yenimahalle", "Yenimahalle Merkez"),
        ("ank_t_merkez", "ank_t_demet", "Bağdat Caddesi (Yenimahalle)", "collector", 2, 1800, 1320, 45, "yenimahalle", "Demetevler"),
        ("ank_t_demet", "ank_t_ostim", "Vatan / OSTİM Bulvarı", "arterial", 3, 2500, 1760, 60, "yenimahalle", "OSTİM"),
        ("ank_t_ostim", "ank_t_batikent", "Anadolu Bulvarı – Batıkent Bağlantısı", "arterial", 3, 2600, 1840, 65, "yenimahalle", "Batıkent"),
        ("ank_t_akkopru", "ank_t_batikent", "İstanbul Yolu (Fatih Sultan Mehmet Blv.)", "highway", 4, 3900, 2920, 80, "yenimahalle", "Batıkent"),
        ("ank_t_akkopru", "ank_t_demet", "Alparslan Türkeş Caddesi", "collector", 2, 1700, 1190, 50, "yenimahalle", "Gazi"),
        ("ank_t_merkez", "ank_t_ostim", "Anadolu Bulvarı (Kuzey)", "arterial", 3, 2700, 1910, 65, "yenimahalle", "OSTİM"),
    ]
    for src, dst, rname, rclass, lanes, cap, flow, ff, dslug, nh in t_edges_def:
        p1, p2 = t_coords[src], t_coords[dst]
        ls = LineString([p1, ((p1[0] + p2[0]) / 2, (p1[1] + p2[1]) / 2), p2])
        session.add(
            InfraEdge(
                city_slug=CITY_SLUG,
                domain="traffic",
                edge_type=rclass,
                name=rname,
                source_node_id=t_node_map[src].id,
                target_node_id=t_node_map[dst].id,
                capacity=float(cap),
                current_load=float(flow),
                status="operational",
                properties={
                    "district_slug": dslug,
                    "neighborhood": nh,
                    "road_name": rname,
                    "road_class": rclass,
                    "lanes": lanes,
                    "capacity_vph": cap,
                    "base_flow_vph": flow,
                    "free_flow_speed_kmh": ff,
                    "pilot_network": True,
                },
                geom=f"SRID=4326;{ls.wkt}",
            )
        )

    # 5. Energy Grid (Başkent EDAŞ 154 kV Substations + 34.5 kV Transformers + Backup Ties)
    e_nodes_def = [
        ("ank_e_sub_cankaya", "main_substation", "Çankaya 154kV TM", "cankaya", "Kavaklıdere", ["Kızılay", "Kavaklıdere", "Dikmen"], 154, 150.0, 0.0, 0, 32.864, 39.901),
        ("ank_e_sub_cayyolu", "main_substation", "Bilkent–Çayyolu 154kV TM", "cankaya", "Çayyolu", ["Bahçelievler", "Oran", "Çayyolu"], 154, 145.0, 0.0, 0, 32.742, 39.892),
        ("ank_e_tr_kizilay", "transformer", "Kızılay DM-01", "cankaya", "Kızılay", ["Kızılay"], 34.5, 42.0, 29.0, 21000, 32.854, 39.920),
        ("ank_e_tr_dikmen", "transformer", "Dikmen–Kavaklıdere DM-02", "cankaya", "Dikmen", ["Kavaklıdere", "Dikmen"], 34.5, 45.0, 31.0, 24500, 32.850, 39.882),
        ("ank_e_tr_bahceli", "transformer", "Bahçelievler DM-03", "cankaya", "Bahçelievler", ["Bahçelievler"], 34.5, 38.0, 24.0, 18500, 32.822, 39.922),
        ("ank_e_tr_cayyolu", "transformer", "Çayyolu–Oran DM-04", "cankaya", "Çayyolu", ["Oran", "Çayyolu"], 34.5, 44.0, 28.0, 23000, 32.712, 39.885),
        ("ank_e_sub_ostim", "main_substation", "OSTİM 154kV TM", "yenimahalle", "OSTİM", ["OSTİM", "Batıkent", "Demetevler"], 154, 160.0, 0.0, 0, 32.748, 39.978),
        ("ank_e_sub_gazi", "main_substation", "Gazi–Akköprü 154kV TM", "yenimahalle", "Gazi", ["Yenimahalle Merkez", "Gazi", "Yaşamkent"], 154, 140.0, 0.0, 0, 32.818, 39.946),
        ("ank_e_tr_batikent", "transformer", "Batıkent DM-01", "yenimahalle", "Batıkent", ["Batıkent", "OSTİM"], 34.5, 48.0, 34.0, 27500, 32.728, 39.972),
        ("ank_e_tr_demet", "transformer", "Demetevler DM-02", "yenimahalle", "Demetevler", ["Demetevler"], 34.5, 40.0, 26.0, 19800, 32.785, 39.962),
        ("ank_e_tr_merkez", "transformer", "Yenimahalle Merkez DM-03", "yenimahalle", "Yenimahalle Merkez", ["Yenimahalle Merkez", "Gazi", "Yaşamkent"], 34.5, 42.0, 27.0, 21400, 32.812, 39.963),
    ]
    e_node_map: dict[str, InfraNode] = {}
    e_coords = {c: (lng, lat) for c, *_, lng, lat in e_nodes_def}
    for code, ntype, name, dslug, nh, served, kv, cap, load, cust, lng, lat in e_nodes_def:
        n = InfraNode(
            city_slug=CITY_SLUG,
            domain="energy",
            node_type=ntype,
            name=name,
            district_id=district_by_slug[dslug].id,
            status="operational",
            properties={
                "code": code,
                "district_slug": dslug,
                "neighborhood": nh,
                "served_neighborhoods": served,
                "voltage_kv": kv,
                "capacity_mva": cap,
                "base_load_mw": load,
                "served_customers": cust,
                "operator": "TEİAŞ / Başkent EDAŞ",
                "pilot_network": True,
            },
            geom=f"SRID=4326;POINT({lng} {lat})",
        )
        session.add(n)
        e_node_map[code] = n
    await session.flush()

    e_edges_def = [
        ("ank_e_sub_cankaya", "ank_e_sub_cayyolu", "hv_line", "Çankaya–Bilkent 154kV İletim", 154, 150.0, "cankaya", "Kavaklıdere"),
        ("ank_e_sub_cankaya", "ank_e_tr_kizilay", "mv_feeder", "Kızılay 34.5kV Fideri", 34.5, 48.0, "cankaya", "Kızılay"),
        ("ank_e_sub_cankaya", "ank_e_tr_dikmen", "mv_feeder", "Dikmen 34.5kV Fideri", 34.5, 48.0, "cankaya", "Dikmen"),
        ("ank_e_sub_cayyolu", "ank_e_tr_bahceli", "mv_feeder", "Bahçelievler 34.5kV Fideri", 34.5, 45.0, "cankaya", "Bahçelievler"),
        ("ank_e_sub_cayyolu", "ank_e_tr_cayyolu", "mv_feeder", "Çayyolu–Oran 34.5kV Fideri", 34.5, 48.0, "cankaya", "Çayyolu"),
        ("ank_e_tr_kizilay", "ank_e_tr_bahceli", "backup_tie", "Kızılay–Bahçelievler Yedek Ring", 34.5, 38.0, "cankaya", "Kızılay"),
        ("ank_e_sub_ostim", "ank_e_sub_gazi", "hv_line", "OSTİM–Gazi 154kV İletim", 154, 155.0, "yenimahalle", "OSTİM"),
        ("ank_e_sub_ostim", "ank_e_tr_batikent", "mv_feeder", "Batıkent 34.5kV Fideri", 34.5, 52.0, "yenimahalle", "Batıkent"),
        ("ank_e_sub_ostim", "ank_e_tr_demet", "mv_feeder", "Demetevler 34.5kV Fideri", 34.5, 45.0, "yenimahalle", "Demetevler"),
        ("ank_e_sub_gazi", "ank_e_tr_merkez", "mv_feeder", "Yenimahalle Merkez 34.5kV Fideri", 34.5, 48.0, "yenimahalle", "Yenimahalle Merkez"),
        ("ank_e_tr_demet", "ank_e_tr_merkez", "backup_tie", "Demetevler–Merkez Yedek Ring", 34.5, 38.0, "yenimahalle", "Demetevler"),
    ]
    for src, dst, etype, name, kv, cap, dslug, nh in e_edges_def:
        p1, p2 = e_coords[src], e_coords[dst]
        ls = LineString([p1, ((p1[0] + p2[0]) / 2, (p1[1] + p2[1]) / 2), p2])
        session.add(
            InfraEdge(
                city_slug=CITY_SLUG,
                domain="energy",
                edge_type=etype,
                name=name,
                source_node_id=e_node_map[src].id,
                target_node_id=e_node_map[dst].id,
                capacity=cap,
                current_load=cap * 0.62 if etype != "backup_tie" else 0.0,
                status="operational",
                properties={
                    "code": f"{src}_{dst}",
                    "district_slug": dslug,
                    "neighborhood": nh,
                    "voltage_kv": kv,
                    "capacity_mva": cap,
                    "pilot_network": True,
                },
                geom=f"SRID=4326;{ls.wkt}",
            )
        )

    # 6. Health & Education Facilities (real Ankara hospitals, universities, schools, Milli Kütüphane)
    ankara_health = [
        ("Ankara Bilkent Şehir Hastanesi", "city_hospital", "cankaya", "Çayyolu", 3704, 140, 210, 74, 79, 14, 1, "ank_w_j_cayyolu", "ank_e_tr_cayyolu", 32.753, 39.903),
        ("Hacettepe Üniversitesi Tıp Fakültesi Hastanesi", "training_hospital", "cankaya", "Kızılay", 1200, 82, 110, 78, 81, 9, 1, "ank_w_zv_kizilay", "ank_e_tr_kizilay", 32.862, 39.932),
        ("Ankara Üniversitesi İbni Sina Hastanesi", "training_hospital", "cankaya", "Kızılay", 980, 68, 88, 75, 78, 8, 1, "ank_w_zv_kizilay", "ank_e_tr_kizilay", 32.858, 39.934),
        ("Gazi Üniversitesi Tıp Fakültesi Hastanesi", "training_hospital", "yenimahalle", "Gazi", 1040, 74, 92, 76, 80, 9, 1, "ank_w_j_gazi", "ank_e_tr_merkez", 32.821, 39.938),
        ("Ankara Etlik Şehir Hastanesi", "city_hospital", "yenimahalle", "Yenimahalle Merkez", 4050, 150, 230, 71, 76, 15, 1, "ank_w_zv_merkez", "ank_e_tr_merkez", 32.832, 39.963),
        ("Dr. Abdurrahman Yurtaslan Onkoloji EAH", "training_hospital", "yenimahalle", "Demetevler", 620, 48, 54, 72, 74, 6, 2, "ank_w_zv_demet", "ank_e_tr_demet", 32.783, 39.966),
        ("Çankaya Bahçelievler ASM", "asm", "cankaya", "Bahçelievler", 18, 6, 0, 62, 0, 2, 3, "ank_w_zv_bahceli", "ank_e_tr_bahceli", 32.823, 39.921),
    ]
    for name, ftype, dslug, nh, beds, er, icu, er_occ, icu_occ, amb, trauma, wn, en, lng, lat in ankara_health:
        session.add(
            Facility(
                city_slug=CITY_SLUG,
                domain="health",
                facility_type=ftype,
                name=name,
                district_id=district_by_slug[dslug].id,
                capacity=beds,
                current_occupancy=int(beds * er_occ / 100),
                water_node_id=w_node_map[wn].id,
                energy_node_id=e_node_map[en].id,
                properties={
                    "district_slug": dslug,
                    "neighborhood": nh,
                    "bed_capacity": beds,
                    "er_beds": er,
                    "icu_beds": icu,
                    "base_er_occupancy_pct": float(er_occ),
                    "base_icu_occupancy_pct": float(icu_occ),
                    "ambulances_available": amb,
                    "trauma_level": trauma,
                    "is_pilot_district": True,
                },
                geom=f"SRID=4326;POINT({lng} {lat})",
            )
        )

    ankara_edu = [
        ("Orta Doğu Teknik Üniversitesi (ODTÜ)", "university", "cankaya", "Çayyolu", 28000, 27400, 420, 65, "ank_w_j_cayyolu", "ank_e_tr_cayyolu", 32.784, 39.891),
        ("Ankara Atatürk Anadolu Lisesi", "high_school", "yenimahalle", "Gazi", 1200, 1410, 34, 28, "ank_w_j_gazi", "ank_e_tr_merkez", 32.810, 39.940),
        ("Ankara Fen Lisesi", "high_school", "cankaya", "Dikmen", 600, 680, 18, 16, "ank_w_res_dikmen", "ank_e_tr_dikmen", 32.815, 39.896),
        ("Milli Kütüphane (Bahçelievler)", "library", "cankaya", "Bahçelievler", 1800, 1420, 12, 0, "ank_w_zv_bahceli", "ank_e_tr_bahceli", 32.827, 39.916),
        ("Ankara Atatürk Lisesi (Sıhhiye)", "high_school", "cankaya", "Kızılay", 1350, 1590, 38, 32, "ank_w_zv_kizilay", "ank_e_tr_kizilay", 32.852, 39.927),
        ("Batıkent Şehit Demet Sezen İlkokulu", "primary_school", "yenimahalle", "Batıkent", 920, 1140, 28, 34, "ank_w_mv_batikent", "ank_e_tr_batikent", 32.732, 39.974),
        ("Demetevler İlkokulu", "primary_school", "yenimahalle", "Demetevler", 860, 1050, 26, 29, "ank_w_zv_demet", "ank_e_tr_demet", 32.786, 39.961),
        ("Gazi Üniversitesi Merkez Kampüs", "university", "yenimahalle", "Gazi", 34000, 33100, 480, 48, "ank_w_j_gazi", "ank_e_tr_merkez", 32.822, 39.939),
    ]
    for name, ftype, dslug, nh, cap, enrolled, rooms, shuttles, wn, en, lng, lat in ankara_edu:
        session.add(
            Facility(
                city_slug=CITY_SLUG,
                domain="education",
                facility_type=ftype,
                name=name,
                district_id=district_by_slug[dslug].id,
                capacity=cap,
                current_occupancy=enrolled,
                water_node_id=w_node_map[wn].id,
                energy_node_id=e_node_map[en].id,
                properties={
                    "district_slug": dslug,
                    "neighborhood": nh,
                    "student_capacity": cap,
                    "enrolled_students": enrolled,
                    "classrooms": rooms,
                    "shuttle_buses": shuttles,
                    "is_pilot_district": True,
                },
                geom=f"SRID=4326;POINT({lng} {lat})",
            )
        )

    # 7. 24h Historical Telemetry for Ankara (`entity_id='ankara'`)
    now = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    for h in range(24):
        ts = now - timedelta(hours=23 - h)
        wave = math.sin((h - 6) / 24.0 * 2 * math.pi)
        rows = [
            TelemetryTS(time=ts, domain="water", entity_id=CITY_SLUG, metric="dam_fill_pct", value=round(57.4 + wave * 0.3, 2)),
            TelemetryTS(time=ts, domain="water", entity_id=CITY_SLUG, metric="supply_flow_m3s", value=round(18.4 + max(0.0, wave) * 4.2, 2)),
            TelemetryTS(time=ts, domain="traffic", entity_id=CITY_SLUG, metric="congestion_index", value=round(46.0 + max(-12.0, wave * 24.0), 1)),
            TelemetryTS(time=ts, domain="traffic", entity_id=CITY_SLUG, metric="avg_speed_kmh", value=round(44.0 - max(-6.0, wave * 12.0), 1)),
            TelemetryTS(time=ts, domain="energy", entity_id=CITY_SLUG, metric="grid_load_mw", value=round(2840.0 + wave * 420.0, 1)),
            TelemetryTS(time=ts, domain="health", entity_id=CITY_SLUG, metric="er_occupancy_pct", value=round(71.5 + wave * 4.5, 1)),
            TelemetryTS(time=ts, domain="education", entity_id=CITY_SLUG, metric="school_active_pct", value=97.2),
        ]
        session.add_all(rows)

    # 8. Initial Ankara Operational Alerts
    session.add_all(
        [
            Alert(
                city_slug=CITY_SLUG,
                severity="warning",
                domain="water",
                title="Çamlıdere Barajı Seviye İzleme",
                message="ASKİ Çamlıdere Barajı doluluk oranı %54.2 seviyesinde izleniyor; Kesikköprü desteği aktif.",
                district="Çamlıdere / Ankara Geneli",
                affected_summary={"dam": "Çamlıdere Barajı", "fill_pct": 54.2},
            ),
            Alert(
                city_slug=CITY_SLUG,
                severity="info",
                domain="traffic",
                title="Eskişehir Yolu Akşam Yoğunluğu",
                message="ODTÜ – AŞTİ aksında akşam pik saat yoğunluğu artış gösteriyor.",
                district="Çankaya",
                affected_summary={"artery": "Eskişehir Yolu", "congestion_pct": 64},
            ),
        ]
    )

    await session.commit()
    logger.info("Ankara (06) City Pack seeded cleanly: 25 districts, 12 pilot neighborhoods, 5-domain networks.")


CITY_PACK = CityPack(
    slug=CITY_SLUG,
    name="Ankara",
    plate_code="06",
    region="İç Anadolu",
    population=5_803_482,
    camera=CameraConfig(
        lng=32.83,
        lat=39.93,
        zoom=10.8,
        pitch=48.0,
        bearing=-8.0,
        duration=1600,
    ),
    bbox=[31.85, 38.90, 33.85, 40.55],
    branding={
        "title": "ANKARA DİJİTAL İKİZ",
        "subtitle": "Başkent Akıllı Şehir Kontrol Merkezi",
        "water_agency": "ASKİ",
        "transit_agency": "ABB Mobilite / EGO",
        "energy_agency": "Başkent EDAŞ",
        "health_agency": "112 Acil / Ankara Sağlık",
        "education_agency": "Ankara MEM / Milli Kütüphane",
    },
    pilots=[
        PilotDistrictConfig(
            slug="cankaya",
            name="Çankaya",
            camera=CameraConfig(lng=32.852, lat=39.910, zoom=13.5, pitch=56.0, bearing=10.0, duration=1700),
            default_water_demo_label="Atatürk Blv. Ana İsale",
            default_traffic_demo_label="Atatürk Bulvarı",
            default_energy_demo_label="Çankaya 154kV TM",
        ),
        PilotDistrictConfig(
            slug="yenimahalle",
            name="Yenimahalle",
            camera=CameraConfig(lng=32.780, lat=39.965, zoom=13.4, pitch=56.0, bearing=-12.0, duration=1700),
            default_water_demo_label="İvedik–Batıkent İsale",
            default_traffic_demo_label="İstanbul Yolu",
            default_energy_demo_label="OSTİM 154kV TM",
        ),
    ],
    open_data=OpenDataConfig(
        portal_name="ABB Açık Veri Portalı",
        portal_type="static",
        base_url="https://acikveri.ankara.bel.tr",
        domain_queries={"water": "aski", "traffic": "ego", "energy": "enerji", "health": "saglik", "education": "egitim"},
    ),
    kpi_profile=CityKpiProfile(
        peak_cap_mw=3400.0,
        default_mw=2420.0,
        default_flow_m3s=17.1,
        default_dam_pct=54.8,
        default_traffic_idx=46.0,
        default_er_pct=70.5,
        default_edu_pct=97.4,
        ambulance_eta_min=6.6,
        schools_secondary="1.412 Okul Aktif · 1.04M öğrenci",
    ),
    geography_policy=CityGeographyPolicy(
        has_strait_crossing=False,
        strait_name="",
        strait_sides=(),
        strait_detour_factor=1.0,
        strait_extra_km=0.0,
        strait_overhead_min=0.0,
        coastline_attenuation=False,
        hydrology_basin_label="Kuzey Baraj Havzaları (Çamlıdere/Kurtboğazı · Kızılırmak-Çubuk)",
        hydrology_basin_offset_lat=0.35,
        hydrology_basin_offset_lng=-0.15,
        fallback_temp_c=6.8,
        fallback_apparent_c=4.9,
    ),
    dams=ANKARA_DAMS,
    transit_lines=ANKARA_TRANSIT_LINES,
    generation_mix=ANKARA_GENERATION_MIX,
    cascade_presets=ANKARA_CASCADE_PRESETS,
    weather_coords=(39.9334, 32.8597),
    seismic_bbox={"minlat": 38.8, "maxlat": 41.0, "minlon": 31.3, "maxlon": 34.2},
    seed_fn=seed_ankara_city,
)

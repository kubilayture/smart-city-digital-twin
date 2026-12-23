"""Idempotent realistic Istanbul geospatial, infrastructure, telemetry, and alert seeder."""

from __future__ import annotations

import logging
import math
import random
from datetime import datetime, timedelta, timezone
from typing import Any

from geoalchemy2.shape import from_shape
from shapely.geometry import (
    GeometryCollection,
    LineString,
    MultiPoint,
    MultiPolygon,
    Point,
    Polygon,
)
from shapely.ops import voronoi_diagram
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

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

# Detailed coastline polygons for Istanbul's European side, Asian side, and Adalar
EUROPE_COASTLINE: list[tuple[float, float]] = [
    # Western Marmara coast (Silivri -> Büyükçekmece -> Avcılar -> Bakırköy -> Fatih)
    (28.050, 41.060),
    (28.140, 41.055),
    (28.245, 41.068),
    (28.360, 41.045),
    (28.470, 41.015),
    (28.565, 41.018),
    (28.605, 40.985),
    (28.655, 40.962),
    (28.720, 40.968),
    (28.770, 40.978),
    (28.820, 40.960),
    (28.885, 40.972),
    (28.925, 40.990),
    (28.960, 41.000),
    (28.986, 41.006),
    # Sarayburnu & Golden Horn (Haliç) southern shore
    (28.988, 41.016),
    (28.972, 41.018),
    (28.959, 41.024),
    (28.947, 41.034),
    (28.938, 41.045),
    (28.946, 41.053),
    # Golden Horn northern shore back to Karaköy
    (28.949, 41.042),
    (28.962, 41.031),
    (28.976, 41.022),
    # Bosphorus European shore (Karaköy -> Beşiktaş -> Ortaköy -> Bebek -> Sarıyer -> Rumeli Feneri)
    (28.993, 41.034),
    (29.007, 41.042),
    (29.027, 41.047),
    (29.039, 41.062),
    (29.046, 41.077),
    (29.056, 41.086),
    (29.057, 41.106),
    (29.069, 41.122),
    (29.058, 41.140),
    (29.047, 41.160),
    (29.065, 41.175),
    (29.085, 41.195),
    (29.113, 41.235),
    # Black Sea coast westwards (Kilyos -> Eyüpsultan -> Arnavutköy -> Çatalca)
    (29.040, 41.252),
    (28.955, 41.268),
    (28.865, 41.298),
    (28.760, 41.325),
    (28.640, 41.345),
    (28.500, 41.405),
    (28.340, 41.460),
    (28.200, 41.430),
    # Western provincial border down to Silivri
    (28.080, 41.320),
    (28.020, 41.190),
    (28.050, 41.060),
]

ASIA_COASTLINE: list[tuple[float, float]] = [
    # Bosphorus Asian shore (Anadolu Feneri -> Beykoz -> Üsküdar -> Kadıköy)
    (29.155, 41.219),
    (29.092, 41.175),
    (29.091, 41.134),
    (29.094, 41.116),
    (29.067, 41.098),
    (29.066, 41.081),
    (29.054, 41.064),
    (29.051, 41.049),
    (29.035, 41.038),
    (29.013, 41.026),
    (29.010, 41.007),
    (29.018, 40.995),
    (29.022, 40.979),
    # Marmara Asian coast (Moda -> Fenerbahçe -> Caddebostan -> Bostancı -> Maltepe -> Kartal -> Pendik -> Tuzla)
    (29.035, 40.967),
    (29.062, 40.961),
    (29.095, 40.952),
    (29.132, 40.922),
    (29.188, 40.888),
    (29.240, 40.872),
    (29.285, 40.835),
    (29.315, 40.812),
    # Eastern Kocaeli provincial border north to Şile / Ağva
    (29.405, 40.840),
    (29.430, 40.935),
    (29.520, 40.985),
    (29.660, 41.015),
    (29.830, 41.055),
    (29.895, 41.135),
    # Black Sea coast westwards (Ağva -> Şile -> Riva -> Anadolu Feneri)
    (29.780, 41.150),
    (29.615, 41.180),
    (29.440, 41.195),
    (29.265, 41.228),
    (29.155, 41.219),
]

# Büyükada / Princes' Islands footprint polygon
ADALAR_POLYGON_COORDS: list[tuple[float, float]] = [
    (29.104, 40.876),
    (29.118, 40.882),
    (29.138, 40.878),
    (29.144, 40.863),
    (29.135, 40.846),
    (29.116, 40.844),
    (29.102, 40.858),
    (29.104, 40.876),
]

# All 39 official Istanbul districts with 2024/2025 TÜİK populations & real centroids
ISTANBUL_DISTRICTS: list[dict[str, Any]] = [
    # European Side (25)
    {"slug": "arnavutkoy", "name": "Arnavutköy", "side": "europe", "population": 344868, "area_km2": 450.3, "is_pilot": False, "center_lng": 28.7405, "center_lat": 41.1845},
    {"slug": "avcilar", "name": "Avcılar", "side": "europe", "population": 440934, "area_km2": 42.0, "is_pilot": False, "center_lng": 28.7214, "center_lat": 40.9896},
    {"slug": "bagcilar", "name": "Bağcılar", "side": "europe", "population": 713594, "area_km2": 22.4, "is_pilot": False, "center_lng": 28.8567, "center_lat": 41.0390},
    {"slug": "bahcelievler", "name": "Bahçelievler", "side": "europe", "population": 560086, "area_km2": 16.7, "is_pilot": False, "center_lng": 28.8505, "center_lat": 41.0018},
    {"slug": "bakirkoy", "name": "Bakırköy", "side": "europe", "population": 219893, "area_km2": 29.6, "is_pilot": False, "center_lng": 28.8721, "center_lat": 40.9805},
    {"slug": "basaksehir", "name": "Başakşehir", "side": "europe", "population": 520467, "area_km2": 104.3, "is_pilot": False, "center_lng": 28.8020, "center_lat": 41.0938},
    {"slug": "bayrampasa", "name": "Bayrampaşa", "side": "europe", "population": 268303, "area_km2": 9.6, "is_pilot": False, "center_lng": 28.9020, "center_lat": 41.0468},
    {"slug": "besiktas", "name": "Beşiktaş", "side": "europe", "population": 167264, "area_km2": 18.0, "is_pilot": True, "center_lng": 29.0195, "center_lat": 41.0645},
    {"slug": "beylikduzu", "name": "Beylikdüzü", "side": "europe", "population": 415290, "area_km2": 37.7, "is_pilot": False, "center_lng": 28.6410, "center_lat": 40.9910},
    {"slug": "beyoglu", "name": "Beyoğlu", "side": "europe", "population": 216688, "area_km2": 8.9, "is_pilot": False, "center_lng": 28.9720, "center_lat": 41.0365},
    {"slug": "buyukcekmece", "name": "Büyükçekmece", "side": "europe", "population": 280528, "area_km2": 157.7, "is_pilot": False, "center_lng": 28.5780, "center_lat": 41.0380},
    {"slug": "catalca", "name": "Çatalca", "side": "europe", "population": 80399, "area_km2": 1115.1, "is_pilot": False, "center_lng": 28.4590, "center_lat": 41.1950},
    {"slug": "esenler", "name": "Esenler", "side": "europe", "population": 423625, "area_km2": 18.4, "is_pilot": False, "center_lng": 28.8760, "center_lat": 41.0530},
    {"slug": "esenyurt", "name": "Esenyurt", "side": "europe", "population": 988369, "area_km2": 43.1, "is_pilot": False, "center_lng": 28.6765, "center_lat": 41.0345},
    {"slug": "eyupsultan", "name": "Eyüpsultan", "side": "europe", "population": 420706, "area_km2": 228.4, "is_pilot": False, "center_lng": 28.9210, "center_lat": 41.1250},
    {"slug": "fatih", "name": "Fatih", "side": "europe", "population": 354472, "area_km2": 15.6, "is_pilot": True, "center_lng": 28.9495, "center_lat": 41.0155},
    {"slug": "gaziosmanpasa", "name": "Gaziosmanpaşa", "side": "europe", "population": 479931, "area_km2": 11.8, "is_pilot": False, "center_lng": 28.9125, "center_lat": 41.0695},
    {"slug": "gungoren", "name": "Güngören", "side": "europe", "population": 264831, "area_km2": 7.2, "is_pilot": False, "center_lng": 28.8790, "center_lat": 41.0220},
    {"slug": "kagithane", "name": "Kağıthane", "side": "europe", "population": 444820, "area_km2": 14.8, "is_pilot": False, "center_lng": 28.9740, "center_lat": 41.0805},
    {"slug": "kucukcekmece", "name": "Küçükçekmece", "side": "europe", "population": 789033, "area_km2": 37.5, "is_pilot": False, "center_lng": 28.7820, "center_lat": 41.0180},
    {"slug": "sariyer", "name": "Sarıyer", "side": "europe", "population": 342582, "area_km2": 175.4, "is_pilot": False, "center_lng": 29.0380, "center_lat": 41.1580},
    {"slug": "silivri", "name": "Silivri", "side": "europe", "population": 232156, "area_km2": 869.5, "is_pilot": False, "center_lng": 28.2465, "center_lat": 41.1250},
    {"slug": "sultangazi", "name": "Sultangazi", "side": "europe", "population": 532601, "area_km2": 36.3, "is_pilot": False, "center_lng": 28.8720, "center_lat": 41.1060},
    {"slug": "sisli", "name": "Şişli", "side": "europe", "population": 263063, "area_km2": 10.7, "is_pilot": False, "center_lng": 28.9865, "center_lat": 41.0600},
    {"slug": "zeytinburnu", "name": "Zeytinburnu", "side": "europe", "population": 278344, "area_km2": 11.6, "is_pilot": False, "center_lng": 28.9045, "center_lat": 40.9965},
    # Asian Side (14)
    {"slug": "adalar", "name": "Adalar", "side": "asia", "population": 16979, "area_km2": 11.0, "is_pilot": False, "center_lng": 29.1245, "center_lat": 40.8650},
    {"slug": "atasehir", "name": "Ataşehir", "side": "asia", "population": 414866, "area_km2": 25.2, "is_pilot": False, "center_lng": 29.1255, "center_lat": 40.9850},
    {"slug": "beykoz", "name": "Beykoz", "side": "asia", "population": 245440, "area_km2": 310.4, "is_pilot": False, "center_lng": 29.1650, "center_lat": 41.1380},
    {"slug": "cekmekoy", "name": "Çekmeköy", "side": "asia", "population": 306739, "area_km2": 148.1, "is_pilot": False, "center_lng": 29.2450, "center_lat": 41.0680},
    {"slug": "kadikoy", "name": "Kadıköy", "side": "asia", "population": 462189, "area_km2": 25.1, "is_pilot": True, "center_lng": 29.0585, "center_lat": 40.9795},
    {"slug": "kartal", "name": "Kartal", "side": "asia", "population": 475859, "area_km2": 38.5, "is_pilot": False, "center_lng": 29.1930, "center_lat": 40.9080},
    {"slug": "maltepe", "name": "Maltepe", "side": "asia", "population": 524921, "area_km2": 53.0, "is_pilot": False, "center_lng": 29.1460, "center_lat": 40.9410},
    {"slug": "pendik", "name": "Pendik", "side": "asia", "population": 749356, "area_km2": 180.2, "is_pilot": False, "center_lng": 29.2650, "center_lat": 40.9150},
    {"slug": "sancaktepe", "name": "Sancaktepe", "side": "asia", "population": 502077, "area_km2": 62.4, "is_pilot": False, "center_lng": 29.2340, "center_lat": 41.0050},
    {"slug": "sultanbeyli", "name": "Sultanbeyli", "side": "asia", "population": 369193, "area_km2": 29.1, "is_pilot": False, "center_lng": 29.2680, "center_lat": 40.9685},
    {"slug": "sile", "name": "Şile", "side": "asia", "population": 48936, "area_km2": 781.7, "is_pilot": False, "center_lng": 29.5850, "center_lat": 41.1150},
    {"slug": "tuzla", "name": "Tuzla", "side": "asia", "population": 301400, "area_km2": 123.6, "is_pilot": False, "center_lng": 29.3380, "center_lat": 40.8650},
    {"slug": "umraniye", "name": "Ümraniye", "side": "asia", "population": 727819, "area_km2": 45.3, "is_pilot": False, "center_lng": 29.1180, "center_lat": 41.0280},
    {"slug": "uskudar", "name": "Üsküdar", "side": "asia", "population": 512981, "area_km2": 35.3, "is_pilot": False, "center_lng": 29.0460, "center_lat": 41.0290},
]

# Iconic real neighborhoods for the 3 pilot districts
PILOT_NEIGHBORHOODS: dict[str, list[dict[str, Any]]] = {
    "kadikoy": [
        {"name": "Caferağa", "population": 23410, "center_lng": 29.0265, "center_lat": 40.9865},
        {"name": "Osmanağa (Moda)", "population": 14820, "center_lng": 29.0320, "center_lat": 40.9905},
        {"name": "Fenerbahçe", "population": 20540, "center_lng": 29.0410, "center_lat": 40.9715},
        {"name": "Göztepe", "population": 39850, "center_lng": 29.0595, "center_lat": 40.9790},
        {"name": "Caddebostan", "population": 21240, "center_lng": 29.0645, "center_lat": 40.9675},
        {"name": "Suadiye", "population": 26780, "center_lng": 29.0810, "center_lat": 40.9635},
        {"name": "Bostancı", "population": 33420, "center_lng": 29.0915, "center_lat": 40.9600},
        {"name": "Kozyatağı", "population": 36910, "center_lng": 29.0905, "center_lat": 40.9745},
        {"name": "Acıbadem", "population": 30180, "center_lng": 29.0445, "center_lat": 40.9985},
        {"name": "Rasimpaşa", "population": 13640, "center_lng": 29.0285, "center_lat": 40.9955},
    ],
    "besiktas": [
        {"name": "Sinanpaşa", "population": 6240, "center_lng": 29.0060, "center_lat": 41.0455},
        {"name": "Abbasağa", "population": 8910, "center_lng": 29.0070, "center_lat": 41.0505},
        {"name": "Yıldız", "population": 9430, "center_lng": 29.0135, "center_lat": 41.0525},
        {"name": "Ortaköy", "population": 11280, "center_lng": 29.0255, "center_lat": 41.0535},
        {"name": "Bebek", "population": 5680, "center_lng": 29.0410, "center_lat": 41.0770},
        {"name": "Etiler", "population": 14120, "center_lng": 29.0315, "center_lat": 41.0810},
        {"name": "Levent", "population": 18350, "center_lng": 29.0160, "center_lat": 41.0785},
        {"name": "Dikilitaş", "population": 17640, "center_lng": 29.0065, "center_lat": 41.0585},
        {"name": "Gayrettepe", "population": 15290, "center_lng": 29.0105, "center_lat": 41.0665},
        {"name": "Akat", "population": 15840, "center_lng": 29.0285, "center_lat": 41.0855},
    ],
    "fatih": [
        {"name": "Cankurtaran (Sultanahmet)", "population": 4210, "center_lng": 28.9780, "center_lat": 41.0075},
        {"name": "Aksaray", "population": 10840, "center_lng": 28.9520, "center_lat": 41.0070},
        {"name": "Mesihpaşa (Laleli)", "population": 6920, "center_lng": 28.9585, "center_lat": 41.0110},
        {"name": "Balat", "population": 14380, "center_lng": 28.9485, "center_lat": 41.0305},
        {"name": "Fener", "population": 11750, "center_lng": 28.9525, "center_lat": 41.0270},
        {"name": "Karagümrük", "population": 17960, "center_lng": 28.9385, "center_lat": 41.0245},
        {"name": "Şehremini (Çapa)", "population": 22480, "center_lng": 28.9340, "center_lat": 41.0125},
        {"name": "Haseki Sultan", "population": 12650, "center_lng": 28.9435, "center_lat": 41.0095},
        {"name": "Rüstempaşa (Eminönü)", "population": 5490, "center_lng": 28.9690, "center_lat": 41.0160},
        {"name": "Kocamustafapaşa", "population": 26140, "center_lng": 28.9330, "center_lat": 41.0035},
    ],
}


def _extract_best_polygon(geom: Any, anchor: Point, clip_poly: Polygon) -> Polygon:
    """Guarantee a single valid Polygon from a Voronoi intersection."""
    if isinstance(geom, Polygon) and not geom.is_empty:
        return geom
    if isinstance(geom, (MultiPolygon, GeometryCollection)):
        polys = [g for g in geom.geoms if isinstance(g, Polygon) and not g.is_empty]
        if polys:
            for poly in polys:
                if poly.covers(anchor):
                    return poly
            return max(polys, key=lambda p: p.area)
    # Fallback: small circular buffer around anchor clipped to boundary
    fallback = anchor.buffer(0.008).intersection(clip_poly)
    if isinstance(fallback, Polygon) and not fallback.is_empty:
        return fallback
    if isinstance(fallback, (MultiPolygon, GeometryCollection)):
        polys = [g for g in fallback.geoms if isinstance(g, Polygon) and not g.is_empty]
        if polys:
            return max(polys, key=lambda p: p.area)
    return clip_poly.representative_point().buffer(0.003)


def _voronoi_partition(
    items: list[dict[str, Any]],
    clip_poly: Polygon,
) -> list[Polygon]:
    """Partition `clip_poly` cleanly into non-overlapping Voronoi polygons for `items`."""
    if len(items) == 1:
        return [clip_poly]

    anchors: list[Point] = []
    for item in items:
        pt = Point(item["center_lng"], item["center_lat"])
        if not clip_poly.covers(pt):
            # Pull slightly inside clip_poly if a point sits right on the outer edge
            rep = clip_poly.representative_point()
            pt = Point(
                pt.x * 0.75 + rep.x * 0.25,
                pt.y * 0.75 + rep.y * 0.25,
            )
        anchors.append(pt)

    envelope = clip_poly.envelope.buffer(0.25)
    vor = voronoi_diagram(MultiPoint(anchors), envelope=envelope)
    cells = [g for g in vor.geoms if isinstance(g, Polygon)]

    polygons: list[Polygon] = []
    for anchor in anchors:
        matched = None
        for cell in cells:
            if cell.covers(anchor):
                matched = cell
                break
        if matched is None:
            matched = min(cells, key=lambda c: c.distance(anchor))
        clipped = matched.intersection(clip_poly)
        polygons.append(_extract_best_polygon(clipped, anchor, clip_poly))

    return polygons


def _build_district_metrics(item: dict[str, Any], rng: random.Random) -> dict[str, Any]:
    """Generate realistic baseline domain KPIs for an Istanbul district."""
    is_central = item["slug"] in {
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
    density = item["population"] / max(item["area_km2"], 1.0)
    congestion = min(
        92,
        max(18, int((56 if is_central else 36) + min(density / 900, 22) + rng.randint(-6, 8))),
    )
    water_pressure = round(rng.uniform(3.4, 5.1), 2)
    energy_load_mw = round(item["population"] * rng.uniform(0.00036, 0.00048), 1)
    er_occupancy = round(rng.uniform(62.0, 84.0) if is_central else rng.uniform(48.0, 74.0), 1)
    school_active_pct = round(rng.uniform(95.0, 99.4), 1)
    health_score = round(
        100.0 - (congestion * 0.22 + max(0.0, er_occupancy - 65.0) * 0.45),
        1,
    )
    return {
        "water_pressure_bar": water_pressure,
        "water_loss_pct": round(rng.uniform(14.5, 22.8), 1),
        "traffic_index": congestion,
        "avg_speed_kmh": round(max(16.0, 62.0 - congestion * 0.48), 1),
        "energy_load_mw": energy_load_mw,
        "energy_utilization_pct": round(rng.uniform(62.0, 84.5), 1),
        "er_occupancy_pct": er_occupancy,
        "ambulance_eta_min": round(rng.uniform(5.8, 9.4), 1),
        "school_active_pct": school_active_pct,
        "digital_twin_health_score": max(45.0, min(98.0, health_score)),
    }


def _build_neighborhood_metrics(
    district_slug: str, name: str, population: int, rng: random.Random
) -> dict[str, Any]:
    """Generate realistic pilot neighborhood metrics."""
    hotspots = {"Caferağa", "Osmanağa (Moda)", "Sinanpaşa", "Ortaköy", "Aksaray", "Rüstempaşa (Eminönü)"}
    busy = name in hotspots
    traffic_idx = rng.randint(62, 86) if busy else rng.randint(38, 66)
    return {
        "district_slug": district_slug,
        "water_pressure_bar": round(rng.uniform(3.2, 4.9), 2),
        "traffic_index": traffic_idx,
        "energy_load_mw": round(max(2.4, population * rng.uniform(0.00042, 0.00058)), 2),
        "transformer_load_pct": round(rng.uniform(68.0, 89.0) if busy else rng.uniform(52.0, 76.0), 1),
        "er_access_min": round(rng.uniform(4.8, 8.6), 1),
        "schools_count": rng.randint(4, 14),
        "smart_sensors": rng.randint(18, 64),
    }


async def _seed_infrastructure(
    session: AsyncSession, districts_by_slug: dict[str, District]
) -> None:
    """Seed core Istanbul water, energy, health, and education nodes, edges, and facilities."""
    # Major İSKİ Dams, Pump Stations, and Energy Substations
    nodes_spec = [
        # Water reservoirs / dams
        ("water", "dam", "Ömerli Barajı", "cekmekoy", "warning", 29.355, 41.062, {"fill_pct": 64.2, "capacity_mcm": 235.4}),
        ("water", "dam", "Terkos (Durusu) Barajı", "arnavutkoy", "operational", 28.615, 41.325, {"fill_pct": 71.8, "capacity_mcm": 162.2}),
        ("water", "dam", "Büyükçekmece Barajı", "buyukcekmece", "operational", 28.560, 41.055, {"fill_pct": 62.5, "capacity_mcm": 148.9}),
        ("water", "dam", "Darlık Barajı", "sile", "operational", 29.560, 41.105, {"fill_pct": 74.1, "capacity_mcm": 107.5}),
        ("water", "dam", "Alibeyköy Barajı", "eyupsultan", "operational", 28.918, 41.102, {"fill_pct": 58.6, "capacity_mcm": 34.1}),
        ("water", "treatment_plant", "Kağıthane İSKİ Arıtma Tesisi", "kagithane", "operational", 28.965, 41.088, {"flow_m3_day": 720000}),
        ("water", "pump_station", "Kadıköy İSKİ Terfi Merkezi", "kadikoy", "operational", 29.051, 40.985, {"pressure_bar": 4.2}),
        ("water", "pump_station", "Fatih İSKİ Dağıtım İstasyonu", "fatih", "operational", 28.944, 41.016, {"pressure_bar": 3.9}),
        # Energy substations (TEİAŞ / BEDAŞ / AYEDAŞ)
        ("energy", "substation", "Ümraniye 380kV Trafo Merkezi", "umraniye", "operational", 29.132, 41.030, {"load_mw": 485, "capacity_mw": 620}),
        ("energy", "substation", "Beşiktaş 154kV Trafo Merkezi", "besiktas", "warning", 29.014, 41.068, {"load_mw": 214, "capacity_mw": 240}),
        ("energy", "substation", "Kadıköy Göztepe 154kV TM", "kadikoy", "operational", 29.066, 40.980, {"load_mw": 196, "capacity_mw": 250}),
        ("energy", "substation", "Fatih Davutpaşa 154kV TM", "fatih", "operational", 28.926, 41.014, {"load_mw": 182, "capacity_mw": 240}),
        # Traffic corridors / hubs
        ("traffic", "junction", "15 Temmuz Şehitler Köprüsü Batı", "besiktas", "warning", 29.032, 41.046, {"speed_kmh": 24, "flow_vph": 8420}),
        ("traffic", "junction", "D-100 Kadıköy Uzunçayır Kavşağı", "kadikoy", "warning", 29.055, 40.998, {"speed_kmh": 21, "flow_vph": 7910}),
        ("traffic", "junction", "Fatih Aksaray Meydanı", "fatih", "operational", 28.952, 41.006, {"speed_kmh": 29, "flow_vph": 5120}),
    ]

    nodes_by_name: dict[str, InfraNode] = {}
    for domain, node_type, name, d_slug, status, lng, lat, props in nodes_spec:
        district = districts_by_slug.get(d_slug)
        node = InfraNode(
            domain=domain,
            node_type=node_type,
            name=name,
            district_id=district.id if district else None,
            status=status,
            properties=props,
            geom=from_shape(Point(lng, lat), srid=4326),
        )
        session.add(node)
        nodes_by_name[name] = node

    await session.flush()

    edges_spec = [
        ("water", "transmission_main", "Ömerli – Kadıköy İsale Hattı", "Ömerli Barajı", "Kadıköy İSKİ Terfi Merkezi", 420000.0, 345000.0, "operational", [(29.355, 41.062), (29.210, 41.022), (29.110, 40.996), (29.051, 40.985)]),
        ("water", "transmission_main", "Terkos – Kağıthane Ana İsale", "Terkos (Durusu) Barajı", "Kağıthane İSKİ Arıtma Tesisi", 680000.0, 560000.0, "operational", [(28.615, 41.325), (28.780, 41.210), (28.895, 41.135), (28.965, 41.088)]),
        ("water", "transmission_main", "Kağıthane – Fatih Haliç Geçişi", "Kağıthane İSKİ Arıtma Tesisi", "Fatih İSKİ Dağıtım İstasyonu", 310000.0, 268000.0, "operational", [(28.965, 41.088), (28.955, 41.045), (28.944, 41.016)]),
        ("energy", "hv_line", "Boğaziçi 380kV Enterkonnekte Hattı", "Ümraniye 380kV Trafo Merkezi", "Beşiktaş 154kV Trafo Merkezi", 500.0, 438.0, "warning", [(29.132, 41.030), (29.072, 41.052), (29.014, 41.068)]),
        ("energy", "hv_line", "Ümraniye – Kadıköy 154kV Ring", "Ümraniye 380kV Trafo Merkezi", "Kadıköy Göztepe 154kV TM", 280.0, 212.0, "operational", [(29.132, 41.030), (29.104, 41.002), (29.066, 40.980)]),
        ("traffic", "arterial", "D-100 Boğaziçi – Uzunçayır Koridoru", "15 Temmuz Şehitler Köprüsü Batı", "D-100 Kadıköy Uzunçayır Kavşağı", 100.0, 82.0, "warning", [(29.032, 41.046), (29.044, 41.028), (29.051, 41.010), (29.055, 40.998)]),
    ]

    for domain, edge_type, name, src_name, dst_name, cap, load, status, coords in edges_spec:
        src = nodes_by_name.get(src_name)
        dst = nodes_by_name.get(dst_name)
        session.add(
            InfraEdge(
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

    facilities_spec = [
        ("health", "city_hospital", "Göztepe Prof. Dr. Süleyman Yalçın Şehir Hastanesi", "kadikoy", 780, 612, "Kadıköy İSKİ Terfi Merkezi", "Kadıköy Göztepe 154kV TM", 29.058, 40.986, {"er_wait_min": 14, "icu_beds": 96}),
        ("health", "university_hospital", "İstanbul Tıp Fakültesi (Çapa)", "fatih", 1120, 918, "Fatih İSKİ Dağıtım İstasyonu", "Fatih Davutpaşa 154kV TM", 28.934, 41.018, {"er_wait_min": 19, "icu_beds": 124}),
        ("health", "training_hospital", "Haseki Eğitim ve Araştırma Hastanesi", "fatih", 540, 446, "Fatih İSKİ Dağıtım İstasyonu", "Fatih Davutpaşa 154kV TM", 28.943, 41.008, {"er_wait_min": 17, "icu_beds": 62}),
        ("health", "hospital", "Beşiktaş Sait Çiftçi Devlet Hastanesi", "besiktas", 240, 178, "Kağıthane İSKİ Arıtma Tesisi", "Beşiktaş 154kV Trafo Merkezi", 29.005, 41.053, {"er_wait_min": 11, "icu_beds": 28}),
        ("education", "high_school", "Kadıköy Anadolu Lisesi", "kadikoy", 1450, 1390, "Kadıköy İSKİ Terfi Merkezi", "Kadıköy Göztepe 154kV TM", 29.025, 40.982, {"shift": "normal", "smart_classrooms": 42}),
        ("education", "university", "Boğaziçi Üniversitesi Güney Kampüs", "besiktas", 16200, 15100, "Kağıthane İSKİ Arıtma Tesisi", "Beşiktaş 154kV Trafo Merkezi", 29.051, 41.084, {"faculties": 6, "energy_solar_kw": 480}),
        ("education", "university", "İstanbul Üniversitesi Beyazıt Kampüsü", "fatih", 28500, 26900, "Fatih İSKİ Dağıtım İstasyonu", "Fatih Davutpaşa 154kV TM", 28.964, 41.012, {"faculties": 12, "historic": True}),
        ("education", "high_school", "Kabataş Erkek Lisesi", "besiktas", 920, 895, "Kağıthane İSKİ Arıtma Tesisi", "Beşiktaş 154kV Trafo Merkezi", 29.023, 41.046, {"boarding": True, "smart_classrooms": 28}),
    ]

    for domain, ftype, name, d_slug, cap, occ, w_name, e_name, lng, lat, props in facilities_spec:
        district = districts_by_slug.get(d_slug)
        w_node = nodes_by_name.get(w_name)
        e_node = nodes_by_name.get(e_name)
        session.add(
            Facility(
                domain=domain,
                facility_type=ftype,
                name=name,
                district_id=district.id if district else None,
                capacity=cap,
                current_occupancy=occ,
                water_node_id=w_node.id if w_node else None,
                energy_node_id=e_node.id if e_node else None,
                properties=props,
                geom=from_shape(Point(lng, lat), srid=4326),
            )
        )


async def _seed_telemetry_history(session: AsyncSession, rng: random.Random) -> None:
    """Seed 24 hours of realistic hourly historical telemetry for all 5 domains."""
    now = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    rows: list[TelemetryTS] = []

    for h in range(24, -1, -1):
        ts = now - timedelta(hours=h)
        # Istanbul local hour (UTC+3) for realistic diurnal curves
        local_hour = (ts.hour + 3) % 24
        # Smooth diurnal curve peaks around morning (8-9) & evening (18-19)
        morning_peak = math.exp(-((local_hour - 8.5) ** 2) / 6.0)
        evening_peak = math.exp(-((local_hour - 18.5) ** 2) / 7.5)
        daytime_curve = math.sin(max(0.0, (local_hour - 6.0) / 16.0) * math.pi) if 6 <= local_hour <= 22 else 0.05

        # Water: dam fill % slowly drifts, daily supply flow m3/h follows demand
        dam_fill = round(68.8 - (24 - h) * 0.015 + rng.uniform(-0.08, 0.08), 2)
        water_flow_m3s = round(31.5 + 9.2 * daytime_curve + 2.5 * evening_peak + rng.uniform(-0.6, 0.6), 2)

        # Traffic: congestion index % (peaks in morning & evening rush)
        traffic_idx = round(
            min(94.0, max(16.0, 22.0 + 46.0 * morning_peak + 54.0 * evening_peak + 14.0 * daytime_curve + rng.uniform(-2.5, 2.5))),
            1,
        )
        avg_speed = round(max(18.0, 68.0 - traffic_idx * 0.52 + rng.uniform(-1.5, 1.5)), 1)

        # Energy: MW load across Istanbul (4,400 - 7,200 MW range)
        energy_mw = round(
            4550.0 + 1850.0 * daytime_curve + 580.0 * evening_peak + rng.uniform(-65.0, 65.0),
            1,
        )

        # Health: ER occupancy % (elevated late afternoon / evening)
        er_occ = round(
            min(92.0, max(54.0, 64.0 + 12.0 * daytime_curve + 7.5 * evening_peak + rng.uniform(-1.8, 1.8))),
            1,
        )

        # Education: active campus / smart system readiness %
        edu_active = round(min(99.5, max(92.0, 96.4 + 1.4 * daytime_curve + rng.uniform(-0.3, 0.3))), 2)

        entries = [
            ("water", "istanbul", "dam_fill_pct", dam_fill),
            ("water", "istanbul", "supply_flow_m3s", water_flow_m3s),
            ("traffic", "istanbul", "congestion_index", traffic_idx),
            ("traffic", "istanbul", "avg_speed_kmh", avg_speed),
            ("energy", "istanbul", "grid_load_mw", energy_mw),
            ("health", "istanbul", "er_occupancy_pct", er_occ),
            ("education", "istanbul", "school_active_pct", edu_active),
        ]
        for domain, entity_id, metric, value in entries:
            rows.append(
                TelemetryTS(
                    time=ts,
                    domain=domain,
                    entity_id=entity_id,
                    metric=metric,
                    value=value,
                )
            )

    session.add_all(rows)


async def _seed_initial_alerts(session: AsyncSession) -> None:
    """Seed 4 realistic initial Istanbul municipal operations alerts."""
    now = datetime.now(timezone.utc)
    alerts = [
        Alert(
            severity="warning",
            domain="water",
            title="Ömerli Barajı Seviye İzleme",
            message="Ömerli Barajı doluluk oranı %64.2 seviyesinde. Anadolu Yakası ana isale basıncı optimize ediliyor.",
            district="Çekmeköy / Anadolu Yakası",
            affected_summary={"reservoir": "Ömerli Barajı", "fill_pct": 64.2, "daily_draw_m3": 980000},
            acknowledged=False,
            created_at=now - timedelta(minutes=42),
        ),
        Alert(
            severity="warning",
            domain="traffic",
            title="D-100 Kadıköy Uzunçayır Yoğunluk Artışı",
            message="Uzunçayır – 15 Temmuz Şehitler Köprüsü yönünde ortalama hız 21 km/s seviyesine geriledi.",
            district="Kadıköy",
            affected_summary={"corridor": "D-100", "avg_speed_kmh": 21, "delay_min": 18},
            acknowledged=False,
            created_at=now - timedelta(minutes=19),
        ),
        Alert(
            severity="critical",
            domain="energy",
            title="Beşiktaş 154kV Trafo Pik Yük Uyarısı",
            message="Beşiktaş – Levent hattı trafo yükü %89.2 seviyesine ulaştı. Yedek fider dengelemesi öneriliyor.",
            district="Beşiktaş",
            affected_summary={"substation": "Beşiktaş 154kV TM", "load_pct": 89.2, "load_mw": 214},
            acknowledged=False,
            created_at=now - timedelta(minutes=11),
        ),
        Alert(
            severity="info",
            domain="health",
            title="Fatih Acil Servis Yoğunluğu",
            message="Çapa ve Haseki acil servis doluluk oranı %82 üzerine çıktı. 112 yönlendirme dengeleniyor.",
            district="Fatih",
            affected_summary={"hospitals": ["Çapa Tıp", "Haseki EAH"], "er_occupancy_pct": 82.4},
            acknowledged=False,
            created_at=now - timedelta(minutes=6),
        ),
    ]
    session.add_all(alerts)


async def seed_istanbul_if_empty(session: AsyncSession) -> bool:
    """Populate districts, pilot neighborhoods, infra, telemetry, and alerts if empty.

    Returns True if seeding was performed, False if data already existed.
    """
    existing = await session.scalar(select(func.count(District.id)))
    if existing and existing > 0:
        logger.info("Istanbul seed skipped: %d districts already present.", existing)
        return False

    logger.info("Seeding Istanbul Digital Twin database (39 districts + pilot neighborhoods)...")
    rng = random.Random(20250529)

    europe_poly = Polygon(EUROPE_COASTLINE).buffer(0)
    asia_poly = Polygon(ASIA_COASTLINE).buffer(0)
    adalar_poly = Polygon(ADALAR_POLYGON_COORDS).buffer(0)

    europe_items = [d for d in ISTANBUL_DISTRICTS if d["side"] == "europe"]
    asia_mainland_items = [
        d for d in ISTANBUL_DISTRICTS if d["side"] == "asia" and d["slug"] != "adalar"
    ]
    adalar_item = next(d for d in ISTANBUL_DISTRICTS if d["slug"] == "adalar")

    europe_polys = _voronoi_partition(europe_items, europe_poly)
    asia_polys = _voronoi_partition(asia_mainland_items, asia_poly)

    district_geoms: dict[str, Polygon] = {}
    for item, poly in zip(europe_items, europe_polys):
        district_geoms[item["slug"]] = poly
    for item, poly in zip(asia_mainland_items, asia_polys):
        district_geoms[item["slug"]] = poly
    district_geoms["adalar"] = adalar_poly

    districts_by_slug: dict[str, District] = {}
    for item in ISTANBUL_DISTRICTS:
        poly = district_geoms[item["slug"]]
        district = District(
            slug=item["slug"],
            name=item["name"],
            side=item["side"],
            population=item["population"],
            area_km2=item["area_km2"],
            is_pilot=item["is_pilot"],
            center_lng=item["center_lng"],
            center_lat=item["center_lat"],
            metrics=_build_district_metrics(item, rng),
            geom=from_shape(poly, srid=4326),
        )
        session.add(district)
        districts_by_slug[item["slug"]] = district

    await session.flush()

    # Seed pilot neighborhoods cleanly partitioned inside each pilot district polygon
    neighborhood_count = 0
    for pilot_slug, n_items in PILOT_NEIGHBORHOODS.items():
        parent = districts_by_slug[pilot_slug]
        parent_poly = district_geoms[pilot_slug]
        n_polys = _voronoi_partition(n_items, parent_poly)

        for n_item, n_poly in zip(n_items, n_polys):
            rep = n_poly.representative_point()
            session.add(
                Neighborhood(
                    district_id=parent.id,
                    name=n_item["name"],
                    population=n_item["population"],
                    is_pilot=True,
                    center_lng=round(rep.x, 5),
                    center_lat=round(rep.y, 5),
                    metrics=_build_neighborhood_metrics(
                        pilot_slug, n_item["name"], n_item["population"], rng
                    ),
                    geom=from_shape(n_poly, srid=4326),
                )
            )
            neighborhood_count += 1

    await _seed_infrastructure(session, districts_by_slug)
    await _seed_telemetry_history(session, rng)
    await _seed_initial_alerts(session)

    await session.commit()
    logger.info(
        "Istanbul seed completed: %d districts, %d pilot neighborhoods, 24h telemetry, 4 alerts.",
        len(districts_by_slug),
        neighborhood_count,
    )
    return True

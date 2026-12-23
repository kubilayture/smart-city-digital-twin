"""Idempotent PostGIS seeder for Istanbul Health & Emergency Response facilities.

Ensures at least 22 real named Istanbul health facilities exist across the 3 pilot
districts (Kadıköy, Beşiktaş, Fatih) and citywide referral hubs, preserving any
existing Phase 0/1/3 `water_node_id` and `energy_node_id` cross-domain links.
"""

from __future__ import annotations

import logging
import math
from typing import Any

from geoalchemy2.shape import from_shape
from shapely.geometry import Point
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models import District, Facility, InfraNode

logger = logging.getLogger(__name__)

PILOT_DISTRICT_SLUGS = {"kadikoy", "besiktas", "fatih"}

# 22 Real Named Istanbul Health Facilities
# Existing Phase 0/1/3 names are preserved verbatim so water/energy seeders stay idempotent.
ISTANBUL_HEALTH_FACILITIES: list[dict[str, Any]] = [
    # =========================================================================
    # KADIKÖY (6 facilities — Asian Side, Pilot District)
    # =========================================================================
    {
        "name": "Göztepe Prof. Dr. Süleyman Yalçın Şehir Hastanesi",
        "aliases": ["Göztepe Şehir Hastanesi"],
        "short_name": "Göztepe Şehir Hast.",
        "facility_type": "city_hospital",
        "district_slug": "kadikoy",
        "neighborhood": "Göztepe",
        "side": "asia",
        "is_pilot_district": True,
        "lng": 29.0580,
        "lat": 40.9860,
        "bed_capacity": 780,
        "er_beds": 92,
        "icu_beds": 96,
        "base_er_occupancy_pct": 76.0,
        "base_icu_occupancy_pct": 79.0,
        "ambulances_available": 6,
        "trauma_level": 1,
    },
    {
        "name": "Haydarpaşa Numune Eğitim ve Araştırma Hastanesi",
        "aliases": ["Haydarpaşa Numune EAH"],
        "short_name": "Haydarpaşa Numune EAH",
        "facility_type": "training_hospital",
        "district_slug": "kadikoy",
        "neighborhood": "Rasimpaşa",
        "side": "asia",
        "is_pilot_district": True,
        "lng": 29.0238,
        "lat": 40.9968,
        "bed_capacity": 640,
        "er_beds": 76,
        "icu_beds": 78,
        "base_er_occupancy_pct": 78.0,
        "base_icu_occupancy_pct": 81.0,
        "ambulances_available": 5,
        "trauma_level": 1,
    },
    {
        "name": "Acıbadem Kadıköy Hastanesi",
        "aliases": ["Acıbadem Kadıköy"],
        "short_name": "Acıbadem Kadıköy",
        "facility_type": "hospital",
        "district_slug": "kadikoy",
        "neighborhood": "Acıbadem",
        "side": "asia",
        "is_pilot_district": True,
        "lng": 29.0422,
        "lat": 41.0012,
        "bed_capacity": 190,
        "er_beds": 28,
        "icu_beds": 26,
        "base_er_occupancy_pct": 68.0,
        "base_icu_occupancy_pct": 72.0,
        "ambulances_available": 3,
        "trauma_level": 2,
    },
    {
        "name": "Özel Kadıköy Florence Nightingale Hastanesi",
        "aliases": ["Kadıköy Florence Nightingale"],
        "short_name": "Florence Nightingale Kadıköy",
        "facility_type": "hospital",
        "district_slug": "kadikoy",
        "neighborhood": "Fenerbahçe",
        "side": "asia",
        "is_pilot_district": True,
        "lng": 29.0468,
        "lat": 40.9742,
        "bed_capacity": 165,
        "er_beds": 24,
        "icu_beds": 22,
        "base_er_occupancy_pct": 64.0,
        "base_icu_occupancy_pct": 69.0,
        "ambulances_available": 3,
        "trauma_level": 2,
    },
    {
        "name": "Acıbadem Kozyatağı Hastanesi",
        "aliases": ["Acıbadem Kozyatağı"],
        "short_name": "Acıbadem Kozyatağı",
        "facility_type": "hospital",
        "district_slug": "kadikoy",
        "neighborhood": "Kozyatağı",
        "side": "asia",
        "is_pilot_district": True,
        "lng": 29.0932,
        "lat": 40.9735,
        "bed_capacity": 210,
        "er_beds": 30,
        "icu_beds": 30,
        "base_er_occupancy_pct": 70.0,
        "base_icu_occupancy_pct": 74.0,
        "ambulances_available": 3,
        "trauma_level": 2,
    },
    {
        "name": "Caferağa-Moda ASM",
        "aliases": ["Caferağa ASM", "Moda ASM"],
        "short_name": "Caferağa-Moda ASM",
        "facility_type": "asm",
        "district_slug": "kadikoy",
        "neighborhood": "Caferağa",
        "side": "asia",
        "is_pilot_district": True,
        "lng": 29.0268,
        "lat": 40.9858,
        "bed_capacity": 12,
        "er_beds": 8,
        "icu_beds": 0,
        "base_er_occupancy_pct": 63.0,
        "base_icu_occupancy_pct": 65.0,
        "ambulances_available": 1,
        "trauma_level": 3,
    },
    # =========================================================================
    # BEŞİKTAŞ (5 facilities — European Side, Pilot District)
    # =========================================================================
    {
        "name": "Beşiktaş Sait Çiftçi Devlet Hastanesi",
        "aliases": ["Sait Çiftçi Devlet Hastanesi"],
        "short_name": "Sait Çiftçi Devlet Hast.",
        "facility_type": "hospital",
        "district_slug": "besiktas",
        "neighborhood": "Abbasağa",
        "side": "europe",
        "is_pilot_district": True,
        "lng": 29.0050,
        "lat": 41.0530,
        "bed_capacity": 240,
        "er_beds": 36,
        "icu_beds": 28,
        "base_er_occupancy_pct": 74.0,
        "base_icu_occupancy_pct": 75.0,
        "ambulances_available": 4,
        "trauma_level": 2,
    },
    {
        "name": "Acıbadem Fulya Hastanesi",
        "aliases": ["Acıbadem Fulya"],
        "short_name": "Acıbadem Fulya",
        "facility_type": "hospital",
        "district_slug": "besiktas",
        "neighborhood": "Dikilitaş",
        "side": "europe",
        "is_pilot_district": True,
        "lng": 29.0028,
        "lat": 41.0608,
        "bed_capacity": 180,
        "er_beds": 26,
        "icu_beds": 24,
        "base_er_occupancy_pct": 67.0,
        "base_icu_occupancy_pct": 71.0,
        "ambulances_available": 3,
        "trauma_level": 2,
    },
    {
        "name": "Liv Hospital Ulus",
        "aliases": ["Liv Hospital"],
        "short_name": "Liv Hospital Ulus",
        "facility_type": "hospital",
        "district_slug": "besiktas",
        "neighborhood": "Ortaköy",
        "side": "europe",
        "is_pilot_district": True,
        "lng": 29.0295,
        "lat": 41.0662,
        "bed_capacity": 160,
        "er_beds": 24,
        "icu_beds": 22,
        "base_er_occupancy_pct": 65.0,
        "base_icu_occupancy_pct": 70.0,
        "ambulances_available": 3,
        "trauma_level": 2,
    },
    {
        "name": "Ortaköy ASM",
        "aliases": ["Beşiktaş Ortaköy ASM"],
        "short_name": "Ortaköy ASM",
        "facility_type": "asm",
        "district_slug": "besiktas",
        "neighborhood": "Ortaköy",
        "side": "europe",
        "is_pilot_district": True,
        "lng": 29.0262,
        "lat": 41.0512,
        "bed_capacity": 10,
        "er_beds": 6,
        "icu_beds": 0,
        "base_er_occupancy_pct": 62.0,
        "base_icu_occupancy_pct": 65.0,
        "ambulances_available": 1,
        "trauma_level": 3,
    },
    {
        "name": "Levent Acil & Poliklinik Merkezi",
        "aliases": ["Levent Acil Merkezi"],
        "short_name": "Levent Acil & Poliklinik",
        "facility_type": "emergency_clinic",
        "district_slug": "besiktas",
        "neighborhood": "Levent",
        "side": "europe",
        "is_pilot_district": True,
        "lng": 29.0145,
        "lat": 41.0782,
        "bed_capacity": 32,
        "er_beds": 18,
        "icu_beds": 4,
        "base_er_occupancy_pct": 69.0,
        "base_icu_occupancy_pct": 68.0,
        "ambulances_available": 2,
        "trauma_level": 3,
    },
    # =========================================================================
    # FATİH (5 facilities — European Side, Pilot District)
    # =========================================================================
    {
        "name": "İstanbul Tıp Fakültesi (Çapa)",
        "aliases": [
            "İÜ İstanbul (Çapa) Tıp Fakültesi Hastanesi",
            "İÜ İstanbul (Çapa) Tıp Fakültesi",
            "Çapa Tıp Fakültesi Hastanesi",
        ],
        "short_name": "İÜ Çapa Tıp Fak.",
        "facility_type": "university_hospital",
        "district_slug": "fatih",
        "neighborhood": "Şehremini (Çapa)",
        "side": "europe",
        "is_pilot_district": True,
        "lng": 28.9340,
        "lat": 41.0180,
        "bed_capacity": 1120,
        "er_beds": 110,
        "icu_beds": 124,
        "base_er_occupancy_pct": 81.0,
        "base_icu_occupancy_pct": 84.0,
        "ambulances_available": 7,
        "trauma_level": 1,
    },
    {
        "name": "Haseki Eğitim ve Araştırma Hastanesi",
        "aliases": ["Haseki EAH"],
        "short_name": "Haseki EAH",
        "facility_type": "training_hospital",
        "district_slug": "fatih",
        "neighborhood": "Haseki Sultan",
        "side": "europe",
        "is_pilot_district": True,
        "lng": 28.9430,
        "lat": 41.0080,
        "bed_capacity": 540,
        "er_beds": 68,
        "icu_beds": 62,
        "base_er_occupancy_pct": 76.0,
        "base_icu_occupancy_pct": 79.0,
        "ambulances_available": 5,
        "trauma_level": 1,
    },
    {
        "name": "Samatya İstanbul Eğitim ve Araştırma Hastanesi",
        "aliases": ["İstanbul EAH (Samatya)", "Samatya EAH"],
        "short_name": "İstanbul EAH (Samatya)",
        "facility_type": "training_hospital",
        "district_slug": "fatih",
        "neighborhood": "Kocamustafapaşa",
        "side": "europe",
        "is_pilot_district": True,
        "lng": 28.9318,
        "lat": 41.0022,
        "bed_capacity": 610,
        "er_beds": 74,
        "icu_beds": 68,
        "base_er_occupancy_pct": 74.0,
        "base_icu_occupancy_pct": 77.0,
        "ambulances_available": 5,
        "trauma_level": 1,
    },
    {
        "name": "Bezmiâlem Vakıf Üniversitesi Hastanesi",
        "aliases": ["Bezmiâlem Hastanesi", "Bezmialem Vakıf Üniversitesi Hastanesi"],
        "short_name": "Bezmiâlem Üni. Hast.",
        "facility_type": "university_hospital",
        "district_slug": "fatih",
        "neighborhood": "Şehremini (Çapa)",
        "side": "europe",
        "is_pilot_district": True,
        "lng": 28.9355,
        "lat": 41.0195,
        "bed_capacity": 550,
        "er_beds": 64,
        "icu_beds": 66,
        "base_er_occupancy_pct": 73.0,
        "base_icu_occupancy_pct": 78.0,
        "ambulances_available": 4,
        "trauma_level": 1,
    },
    {
        "name": "Fatih Karagümrük ASM",
        "aliases": ["Karagümrük ASM"],
        "short_name": "Karagümrük ASM",
        "facility_type": "asm",
        "district_slug": "fatih",
        "neighborhood": "Karagümrük",
        "side": "europe",
        "is_pilot_district": True,
        "lng": 28.9388,
        "lat": 41.0252,
        "bed_capacity": 12,
        "er_beds": 8,
        "icu_beds": 0,
        "base_er_occupancy_pct": 64.0,
        "base_icu_occupancy_pct": 66.0,
        "ambulances_available": 1,
        "trauma_level": 3,
    },
    # =========================================================================
    # CITYWIDE REFERRAL HUBS (6 major tertiary & city hospitals)
    # =========================================================================
    {
        "name": "Başakşehir Çam ve Sakura Şehir Hastanesi",
        "aliases": ["Çam ve Sakura Şehir Hastanesi"],
        "short_name": "Çam ve Sakura Şehir Hast.",
        "facility_type": "city_hospital",
        "district_slug": "basaksehir",
        "neighborhood": "Başakşehir",
        "side": "europe",
        "is_pilot_district": False,
        "lng": 28.7748,
        "lat": 41.1062,
        "bed_capacity": 2682,
        "er_beds": 220,
        "icu_beds": 456,
        "base_er_occupancy_pct": 72.0,
        "base_icu_occupancy_pct": 76.0,
        "ambulances_available": 12,
        "trauma_level": 1,
    },
    {
        "name": "Kartal Dr. Lütfi Kırdar Şehir Hastanesi",
        "aliases": ["Kartal Lütfi Kırdar Şehir Hastanesi"],
        "short_name": "Kartal Lütfi Kırdar Şehir",
        "facility_type": "city_hospital",
        "district_slug": "kartal",
        "neighborhood": "Cevizli",
        "side": "asia",
        "is_pilot_district": False,
        "lng": 29.1755,
        "lat": 40.9142,
        "bed_capacity": 1150,
        "er_beds": 130,
        "icu_beds": 175,
        "base_er_occupancy_pct": 75.0,
        "base_icu_occupancy_pct": 78.0,
        "ambulances_available": 8,
        "trauma_level": 1,
    },
    {
        "name": "Şişli Hamidiye Etfal EAH",
        "aliases": ["Şişli Hamidiye Etfal Eğitim ve Araştırma Hastanesi"],
        "short_name": "Şişli Hamidiye Etfal",
        "facility_type": "training_hospital",
        "district_slug": "sisli",
        "neighborhood": "Şişli Merkez",
        "side": "europe",
        "is_pilot_district": False,
        "lng": 28.9885,
        "lat": 41.0592,
        "bed_capacity": 620,
        "er_beds": 78,
        "icu_beds": 72,
        "base_er_occupancy_pct": 77.0,
        "base_icu_occupancy_pct": 80.0,
        "ambulances_available": 5,
        "trauma_level": 1,
    },
    {
        "name": "Taksim EAH",
        "aliases": ["Taksim Eğitim ve Araştırma Hastanesi"],
        "short_name": "Taksim EAH",
        "facility_type": "training_hospital",
        "district_slug": "beyoglu",
        "neighborhood": "Sıraselviler",
        "side": "europe",
        "is_pilot_district": False,
        "lng": 28.9842,
        "lat": 41.0342,
        "bed_capacity": 340,
        "er_beds": 46,
        "icu_beds": 38,
        "base_er_occupancy_pct": 71.0,
        "base_icu_occupancy_pct": 74.0,
        "ambulances_available": 4,
        "trauma_level": 2,
    },
    {
        "name": "Marmara Üni. Pendik EAH",
        "aliases": ["Marmara Üniversitesi Pendik Eğitim ve Araştırma Hastanesi"],
        "short_name": "Marmara Üni. Pendik EAH",
        "facility_type": "training_hospital",
        "district_slug": "pendik",
        "neighborhood": "Fevzi Çakmak",
        "side": "asia",
        "is_pilot_district": False,
        "lng": 29.2615,
        "lat": 40.8892,
        "bed_capacity": 680,
        "er_beds": 84,
        "icu_beds": 82,
        "base_er_occupancy_pct": 74.0,
        "base_icu_occupancy_pct": 77.0,
        "ambulances_available": 5,
        "trauma_level": 1,
    },
    {
        "name": "Ümraniye EAH",
        "aliases": ["Ümraniye Eğitim ve Araştırma Hastanesi"],
        "short_name": "Ümraniye EAH",
        "facility_type": "training_hospital",
        "district_slug": "umraniye",
        "neighborhood": "Elmalıkent",
        "side": "asia",
        "is_pilot_district": False,
        "lng": 29.1042,
        "lat": 41.0298,
        "bed_capacity": 836,
        "er_beds": 96,
        "icu_beds": 108,
        "base_er_occupancy_pct": 76.0,
        "base_icu_occupancy_pct": 80.0,
        "ambulances_available": 6,
        "trauma_level": 1,
    },
]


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


def _find_nearest_node(
    nodes: list[tuple[InfraNode, float, float, str]],
    district_slug: str,
    lng: float,
    lat: float,
) -> InfraNode | None:
    same_district = [n for n in nodes if n[3] == district_slug]
    pool = same_district or nodes
    if not pool:
        return None
    best = min(pool, key=lambda item: _haversine_km((lng, lat), (item[1], item[2])))
    return best[0]


async def seed_health_network(session: AsyncSession) -> bool:
    """Idempotently seed/enrich all 22 Istanbul health facilities in PostGIS `facilities`.

    Preserves existing `water_node_id` and `energy_node_id` links created by Phases 0/1/3,
    and attaches nearest pilot water/energy nodes to newly added pilot-district facilities.

    Returns True if any facilities were newly created, False if all already existed.
    """
    districts = (await session.scalars(select(District))).all()
    districts_by_slug = {d.slug: d for d in districts}
    districts_by_id = {int(d.id): d.slug for d in districts}

    existing_rows = (
        await session.scalars(select(Facility).where(Facility.domain == "health"))
    ).all()
    existing_by_name = {f.name: f for f in existing_rows}

    # Preload pilot water junctions & energy transformers for linking newly added pilot facilities
    water_rows = (
        await session.execute(
            select(
                InfraNode,
                func.ST_X(InfraNode.geom).label("lng"),
                func.ST_Y(InfraNode.geom).label("lat"),
            ).where(
                InfraNode.domain == "water",
                InfraNode.node_type.in_(["junction", "zone_valve", "pump_station"]),
            )
        )
    ).all()
    water_nodes: list[tuple[InfraNode, float, float, str]] = [
        (
            n,
            float(lng),
            float(lat),
            str((n.properties or {}).get("district_slug") or districts_by_id.get(n.district_id or -1, "")),
        )
        for n, lng, lat in water_rows
    ]

    energy_rows = (
        await session.execute(
            select(
                InfraNode,
                func.ST_X(InfraNode.geom).label("lng"),
                func.ST_Y(InfraNode.geom).label("lat"),
            ).where(
                InfraNode.domain == "energy",
                InfraNode.node_type == "transformer",
            )
        )
    ).all()
    energy_nodes: list[tuple[InfraNode, float, float, str]] = [
        (
            n,
            float(lng),
            float(lat),
            str((n.properties or {}).get("district_slug") or districts_by_id.get(n.district_id or -1, "")),
        )
        for n, lng, lat in energy_rows
    ]

    created_count = 0
    enriched_count = 0

    for spec in ISTANBUL_HEALTH_FACILITIES:
        d_slug = spec["district_slug"]
        district = districts_by_slug.get(d_slug)

        # Match existing row by canonical name or known aliases
        existing_fac: Facility | None = existing_by_name.get(spec["name"])
        if existing_fac is None:
            for alias in spec.get("aliases", []):
                if alias in existing_by_name:
                    existing_fac = existing_by_name[alias]
                    break

        health_props: dict[str, Any] = {
            "short_name": spec["short_name"],
            "bed_capacity": int(spec["bed_capacity"]),
            "er_beds": int(spec["er_beds"]),
            "icu_beds": int(spec["icu_beds"]),
            "base_er_occupancy_pct": float(spec["base_er_occupancy_pct"]),
            "base_icu_occupancy_pct": float(spec["base_icu_occupancy_pct"]),
            "ambulances_available": int(spec["ambulances_available"]),
            "trauma_level": int(spec["trauma_level"]),
            "neighborhood": spec["neighborhood"],
            "district_slug": d_slug,
            "side": spec["side"],
            "is_pilot_district": bool(spec["is_pilot_district"]),
        }

        if existing_fac is not None:
            merged_props = dict(existing_fac.properties or {})
            merged_props.update(health_props)
            existing_fac.properties = merged_props

            if existing_fac.district_id is None and district is not None:
                existing_fac.district_id = district.id
            if existing_fac.capacity <= 0:
                existing_fac.capacity = int(spec["bed_capacity"])
            if existing_fac.current_occupancy <= 0:
                existing_fac.current_occupancy = int(
                    round(spec["bed_capacity"] * spec["base_er_occupancy_pct"] / 100.0)
                )

            # Preserve existing water_node_id / energy_node_id; only fill if missing in pilot districts
            if spec["is_pilot_district"]:
                if existing_fac.water_node_id is None:
                    w_node = _find_nearest_node(water_nodes, d_slug, spec["lng"], spec["lat"])
                    if w_node is not None:
                        existing_fac.water_node_id = w_node.id
                if existing_fac.energy_node_id is None:
                    e_node = _find_nearest_node(energy_nodes, d_slug, spec["lng"], spec["lat"])
                    if e_node is not None:
                        existing_fac.energy_node_id = e_node.id

            enriched_count += 1
        else:
            w_node = (
                _find_nearest_node(water_nodes, d_slug, spec["lng"], spec["lat"])
                if spec["is_pilot_district"]
                else None
            )
            e_node = (
                _find_nearest_node(energy_nodes, d_slug, spec["lng"], spec["lat"])
                if spec["is_pilot_district"]
                else None
            )

            base_occ = int(round(spec["bed_capacity"] * spec["base_er_occupancy_pct"] / 100.0))
            fac = Facility(
                domain="health",
                facility_type=spec["facility_type"],
                name=spec["name"],
                district_id=district.id if district else None,
                capacity=int(spec["bed_capacity"]),
                current_occupancy=base_occ,
                water_node_id=w_node.id if w_node else None,
                energy_node_id=e_node.id if e_node else None,
                properties=health_props,
                geom=from_shape(Point(float(spec["lng"]), float(spec["lat"])), srid=4326),
            )
            session.add(fac)
            created_count += 1

    await session.commit()
    logger.info(
        "Istanbul health network synced: %d facilities total (%d created, %d enriched).",
        created_count + enriched_count,
        created_count,
        enriched_count,
    )
    return created_count > 0

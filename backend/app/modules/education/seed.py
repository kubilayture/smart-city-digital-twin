"""Idempotent PostGIS seeder for Istanbul Education & Cultural Facilities.

Ensures 31 real named Istanbul education facilities exist across the 3 pilot districts
(Kadıköy, Beşiktaş, Fatih) and citywide landmarks, preserving any existing Phase 0/1/3
`water_node_id` and `energy_node_id` cross-domain links while enriching `properties`.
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

# 31 Real Named Istanbul Education Facilities
# Existing Phase 0/1/3 names are preserved verbatim so water/energy seeders stay idempotent.
ISTANBUL_EDUCATION_FACILITIES: list[dict[str, Any]] = [
    # =========================================================================
    # KADIKÖY (9 facilities — Asian Side, Pilot District)
    # =========================================================================
    {
        "name": "Kadıköy Anadolu Lisesi",
        "aliases": ["Kadıköy Anadolu"],
        "short_name": "Kadıköy Anadolu Lisesi",
        "facility_type": "high_school",
        "district_slug": "kadikoy",
        "neighborhood": "Caferağa",
        "side": "asia",
        "is_pilot_district": True,
        "lng": 29.0250,
        "lat": 40.9820,
        "student_capacity": 1320,
        "enrolled_students": 1452,  # 110.0% occupancy, 38.2 students/classroom
        "classrooms": 38,
        "shuttle_buses": 24,
    },
    {
        "name": "İstanbul Atatürk Fen Lisesi",
        "aliases": ["Atatürk Fen Lisesi"],
        "short_name": "İstanbul Atatürk Fen L.",
        "facility_type": "high_school",
        "district_slug": "kadikoy",
        "neighborhood": "Göztepe",
        "side": "asia",
        "is_pilot_district": True,
        "lng": 29.0545,
        "lat": 40.9818,
        "student_capacity": 720,
        "enrolled_students": 684,  # 95.0% occupancy, 28.5 students/classroom
        "classrooms": 24,
        "shuttle_buses": 16,
    },
    {
        "name": "Haydarpaşa Lisesi",
        "aliases": ["Haydarpaşa Anadolu Lisesi"],
        "short_name": "Haydarpaşa Lisesi",
        "facility_type": "high_school",
        "district_slug": "kadikoy",
        "neighborhood": "Acıbadem",
        "side": "asia",
        "is_pilot_district": True,
        "lng": 29.0408,
        "lat": 41.0024,
        "student_capacity": 960,
        "enrolled_students": 1085,  # 113.0% occupancy, 38.8 students/classroom
        "classrooms": 28,
        "shuttle_buses": 22,
    },
    {
        "name": "Marmara Üni. Göztepe Kampüsü",
        "aliases": ["Marmara Üniversitesi Göztepe Kampüsü"],
        "short_name": "Marmara Üni. Göztepe",
        "facility_type": "university",
        "district_slug": "kadikoy",
        "neighborhood": "Göztepe",
        "side": "asia",
        "is_pilot_district": True,
        "lng": 29.0540,
        "lat": 40.9866,
        "student_capacity": 24000,
        "enrolled_students": 22850,
        "classrooms": 340,
        "shuttle_buses": 18,
    },
    {
        "name": "İBB Müze Gazhane Kütüphanesi",
        "aliases": ["Müze Gazhane Kütüphanesi", "Afife Batur Kütüphanesi"],
        "short_name": "Müze Gazhane Kütüphanesi",
        "facility_type": "library",
        "district_slug": "kadikoy",
        "neighborhood": "Rasimpaşa",
        "side": "asia",
        "is_pilot_district": True,
        "lng": 29.0418,
        "lat": 40.9965,
        "student_capacity": 420,
        "enrolled_students": 318,
        "classrooms": 0,
        "shuttle_buses": 0,
    },
    {
        "name": "Muzaffer İzgü Halk Kütüphanesi",
        "aliases": ["Kadıköy Muzaffer İzgü Kütüphanesi"],
        "short_name": "Muzaffer İzgü Kütüphanesi",
        "facility_type": "library",
        "district_slug": "kadikoy",
        "neighborhood": "Kozyatağı",
        "side": "asia",
        "is_pilot_district": True,
        "lng": 29.0924,
        "lat": 40.9718,
        "student_capacity": 360,
        "enrolled_students": 276,
        "classrooms": 0,
        "shuttle_buses": 0,
    },
    {
        "name": "Caferağa İlkokulu",
        "aliases": ["Kadıköy Caferağa İlkokulu"],
        "short_name": "Caferağa İlkokulu",
        "facility_type": "primary_school",
        "district_slug": "kadikoy",
        "neighborhood": "Caferağa",
        "side": "asia",
        "is_pilot_district": True,
        "lng": 29.0282,
        "lat": 40.9874,
        "student_capacity": 780,
        "enrolled_students": 952,  # 122.1% occupancy, 41.4 students/classroom
        "classrooms": 23,
        "shuttle_buses": 19,
    },
    {
        "name": "Göztepe İhsan Kurşunoğlu Anadolu Lisesi",
        "aliases": ["İhsan Kurşunoğlu Anadolu Lisesi"],
        "short_name": "İhsan Kurşunoğlu AL",
        "facility_type": "high_school",
        "district_slug": "kadikoy",
        "neighborhood": "Göztepe",
        "side": "asia",
        "is_pilot_district": True,
        "lng": 29.0628,
        "lat": 40.9762,
        "student_capacity": 900,
        "enrolled_students": 1053,  # 117.0% occupancy, 39.0 students/classroom
        "classrooms": 27,
        "shuttle_buses": 21,
    },
    {
        "name": "Suadiye Hacı Mustafa Tarman Anadolu Lisesi",
        "aliases": ["Hacı Mustafa Tarman Anadolu Lisesi"],
        "short_name": "Suadiye H.M. Tarman AL",
        "facility_type": "high_school",
        "district_slug": "kadikoy",
        "neighborhood": "Suadiye",
        "side": "asia",
        "is_pilot_district": True,
        "lng": 29.0802,
        "lat": 40.9628,
        "student_capacity": 880,
        "enrolled_students": 968,  # 110.0% occupancy, 37.2 students/classroom
        "classrooms": 26,
        "shuttle_buses": 18,
    },
    # =========================================================================
    # BEŞİKTAŞ (8 facilities — European Side, Pilot District)
    # =========================================================================
    {
        "name": "Kabataş Erkek Lisesi",
        "aliases": ["Kabataş Lisesi"],
        "short_name": "Kabataş Erkek Lisesi",
        "facility_type": "high_school",
        "district_slug": "besiktas",
        "neighborhood": "Ortaköy",
        "side": "europe",
        "is_pilot_district": True,
        "lng": 29.0230,
        "lat": 41.0460,
        "student_capacity": 920,
        "enrolled_students": 895,  # 97.3% occupancy, 32.0 students/classroom
        "classrooms": 28,
        "shuttle_buses": 18,
    },
    {
        "name": "Beşiktaş Atatürk Anadolu Lisesi",
        "aliases": ["Atatürk Anadolu Lisesi Beşiktaş"],
        "short_name": "Beşiktaş Atatürk AL",
        "facility_type": "high_school",
        "district_slug": "besiktas",
        "neighborhood": "Yıldız",
        "side": "europe",
        "is_pilot_district": True,
        "lng": 29.0150,
        "lat": 41.0510,
        "student_capacity": 1020,
        "enrolled_students": 1142,  # 112.0% occupancy, 38.1 students/classroom
        "classrooms": 30,
        "shuttle_buses": 22,
    },
    {
        "name": "Boğaziçi Üniversitesi Güney Kampüs",
        "aliases": ["Boğaziçi Üni. Güney Kampüsü", "Boğaziçi Üniversitesi Güney Kampüsü"],
        "short_name": "Boğaziçi Üni. Güney Kampüsü",
        "facility_type": "university",
        "district_slug": "besiktas",
        "neighborhood": "Bebek",
        "side": "europe",
        "is_pilot_district": True,
        "lng": 29.0510,
        "lat": 41.0840,
        "student_capacity": 16200,
        "enrolled_students": 15100,
        "classrooms": 220,
        "shuttle_buses": 14,
    },
    {
        "name": "Yıldız Teknik Üni. Beşiktaş Kampüsü",
        "aliases": ["YTÜ Yıldız Kampüsü", "Yıldız Teknik Üniversitesi Beşiktaş Kampüsü"],
        "short_name": "YTÜ Beşiktaş Kampüsü",
        "facility_type": "university",
        "district_slug": "besiktas",
        "neighborhood": "Yıldız",
        "side": "europe",
        "is_pilot_district": True,
        "lng": 29.0124,
        "lat": 41.0516,
        "student_capacity": 14800,
        "enrolled_students": 13920,
        "classrooms": 210,
        "shuttle_buses": 12,
    },
    {
        "name": "İTÜ Maçka Kampüsü",
        "aliases": ["İstanbul Teknik Üniversitesi Maçka Kampüsü"],
        "short_name": "İTÜ Maçka Kampüsü",
        "facility_type": "university",
        "district_slug": "besiktas",
        "neighborhood": "Sinanpaşa",
        "side": "europe",
        "is_pilot_district": True,
        "lng": 28.9942,
        "lat": 41.0442,
        "student_capacity": 6400,
        "enrolled_students": 5880,
        "classrooms": 110,
        "shuttle_buses": 8,
    },
    {
        "name": "Bahçeşehir Üni. Beşiktaş",
        "aliases": ["Bahçeşehir Üniversitesi Beşiktaş Kampüsü"],
        "short_name": "Bahçeşehir Üni. Beşiktaş",
        "facility_type": "university",
        "district_slug": "besiktas",
        "neighborhood": "Sinanpaşa",
        "side": "europe",
        "is_pilot_district": True,
        "lng": 29.0092,
        "lat": 41.0422,
        "student_capacity": 11500,
        "enrolled_students": 10840,
        "classrooms": 175,
        "shuttle_buses": 10,
    },
    {
        "name": "İBB Ortaköy Kütüphanesi",
        "aliases": ["Ortaköy Kütüphanesi"],
        "short_name": "İBB Ortaköy Kütüphanesi",
        "facility_type": "library",
        "district_slug": "besiktas",
        "neighborhood": "Ortaköy",
        "side": "europe",
        "is_pilot_district": True,
        "lng": 29.0268,
        "lat": 41.0488,
        "student_capacity": 320,
        "enrolled_students": 234,
        "classrooms": 0,
        "shuttle_buses": 0,
    },
    {
        "name": "Dikilitaş İlkokulu",
        "aliases": ["Beşiktaş Dikilitaş İlkokulu"],
        "short_name": "Dikilitaş İlkokulu",
        "facility_type": "primary_school",
        "district_slug": "besiktas",
        "neighborhood": "Dikilitaş",
        "side": "europe",
        "is_pilot_district": True,
        "lng": 29.0056,
        "lat": 41.0588,
        "student_capacity": 720,
        "enrolled_students": 857,  # 119.0% occupancy, 39.0 students/classroom
        "classrooms": 22,
        "shuttle_buses": 17,
    },
    # =========================================================================
    # FATİH (9 facilities — European Side, Pilot District)
    # =========================================================================
    {
        "name": "İstanbul Erkek Lisesi",
        "aliases": ["İstanbul Lisesi"],
        "short_name": "İstanbul Erkek Lisesi",
        "facility_type": "high_school",
        "district_slug": "fatih",
        "neighborhood": "Rüstempaşa (Eminönü)",
        "side": "europe",
        "is_pilot_district": True,
        "lng": 28.9725,
        "lat": 41.0124,
        "student_capacity": 860,
        "enrolled_students": 845,  # 98.3% occupancy, 30.2 students/classroom
        "classrooms": 28,
        "shuttle_buses": 16,
    },
    {
        "name": "Pertevniyal Lisesi",
        "aliases": ["Pertevniyal Anadolu Lisesi"],
        "short_name": "Pertevniyal Lisesi",
        "facility_type": "high_school",
        "district_slug": "fatih",
        "neighborhood": "Aksaray",
        "side": "europe",
        "is_pilot_district": True,
        "lng": 28.9522,
        "lat": 41.0102,
        "student_capacity": 940,
        "enrolled_students": 1072,  # 114.0% occupancy, 38.3 students/classroom
        "classrooms": 28,
        "shuttle_buses": 21,
    },
    {
        "name": "Cağaloğlu Anadolu Lisesi",
        "aliases": ["Cağaloğlu AL"],
        "short_name": "Cağaloğlu Anadolu L.",
        "facility_type": "high_school",
        "district_slug": "fatih",
        "neighborhood": "Cankurtaran (Sultanahmet)",
        "side": "europe",
        "is_pilot_district": True,
        "lng": 28.9742,
        "lat": 41.0098,
        "student_capacity": 840,
        "enrolled_students": 890,  # 106.0% occupancy, 37.1 students/classroom
        "classrooms": 24,
        "shuttle_buses": 17,
    },
    {
        "name": "Vefa Lisesi",
        "aliases": ["Vefa Anadolu Lisesi"],
        "short_name": "Vefa Lisesi",
        "facility_type": "high_school",
        "district_slug": "fatih",
        "neighborhood": "Mesihpaşa (Laleli)",
        "side": "europe",
        "is_pilot_district": True,
        "lng": 28.9602,
        "lat": 41.0168,
        "student_capacity": 820,
        "enrolled_students": 918,  # 112.0% occupancy, 38.3 students/classroom
        "classrooms": 24,
        "shuttle_buses": 18,
    },
    {
        "name": "İstanbul Üniversitesi Beyazıt Kampüsü",
        "aliases": ["İÜ Beyazıt Kampüsü"],
        "short_name": "İÜ Beyazıt Kampüsü",
        "facility_type": "university",
        "district_slug": "fatih",
        "neighborhood": "Mesihpaşa (Laleli)",
        "side": "europe",
        "is_pilot_district": True,
        "lng": 28.9640,
        "lat": 41.0120,
        "student_capacity": 28500,
        "enrolled_students": 26900,
        "classrooms": 410,
        "shuttle_buses": 20,
    },
    {
        "name": "Beyazıt Devlet Kütüphanesi",
        "aliases": ["Beyazıt Kütüphanesi"],
        "short_name": "Beyazıt Devlet Kütüph.",
        "facility_type": "library",
        "district_slug": "fatih",
        "neighborhood": "Mesihpaşa (Laleli)",
        "side": "europe",
        "is_pilot_district": True,
        "lng": 28.9652,
        "lat": 41.0104,
        "student_capacity": 520,
        "enrolled_students": 412,
        "classrooms": 0,
        "shuttle_buses": 0,
    },
    {
        "name": "İBB Millet / Fatih Kütüphanesi",
        "aliases": ["Millet Yazma Eser Kütüphanesi", "Fatih Kütüphanesi"],
        "short_name": "İBB Millet / Fatih Kütüph.",
        "facility_type": "library",
        "district_slug": "fatih",
        "neighborhood": "Karagümrük",
        "side": "europe",
        "is_pilot_district": True,
        "lng": 28.9498,
        "lat": 41.0186,
        "student_capacity": 480,
        "enrolled_students": 384,
        "classrooms": 0,
        "shuttle_buses": 0,
    },
    {
        "name": "Karagümrük İlkokulu",
        "aliases": ["Fatih Karagümrük İlkokulu"],
        "short_name": "Karagümrük İlkokulu",
        "facility_type": "primary_school",
        "district_slug": "fatih",
        "neighborhood": "Karagümrük",
        "side": "europe",
        "is_pilot_district": True,
        "lng": 28.9388,
        "lat": 41.0248,
        "student_capacity": 760,
        "enrolled_students": 958,  # 126.1% occupancy, 41.7 students/classroom
        "classrooms": 23,
        "shuttle_buses": 20,
    },
    {
        "name": "Çapa Fen Lisesi",
        "aliases": ["İstanbul Çapa Fen Lisesi"],
        "short_name": "Çapa Fen Lisesi",
        "facility_type": "high_school",
        "district_slug": "fatih",
        "neighborhood": "Şehremini (Çapa)",
        "side": "europe",
        "is_pilot_district": True,
        "lng": 28.9324,
        "lat": 41.0148,
        "student_capacity": 780,
        "enrolled_students": 827,  # 106.0% occupancy, 37.6 students/classroom
        "classrooms": 22,
        "shuttle_buses": 16,
    },
    # =========================================================================
    # CITYWIDE LANDMARKS (5 major Istanbul campuses, libraries & schools)
    # =========================================================================
    {
        "name": "İTÜ Ayazağa Kampüsü",
        "aliases": ["İstanbul Teknik Üniversitesi Ayazağa Kampüsü"],
        "short_name": "İTÜ Ayazağa Kampüsü",
        "facility_type": "university",
        "district_slug": "sariyer",
        "neighborhood": "Maslak / Ayazağa",
        "side": "europe",
        "is_pilot_district": False,
        "lng": 29.0235,
        "lat": 41.1055,
        "student_capacity": 34000,
        "enrolled_students": 31800,
        "classrooms": 480,
        "shuttle_buses": 28,
    },
    {
        "name": "YTÜ Davutpaşa Kampüsü",
        "aliases": ["Yıldız Teknik Üniversitesi Davutpaşa Kampüsü"],
        "short_name": "YTÜ Davutpaşa Kampüsü",
        "facility_type": "university",
        "district_slug": "esenler",
        "neighborhood": "Davutpaşa",
        "side": "europe",
        "is_pilot_district": False,
        "lng": 28.8895,
        "lat": 41.0248,
        "student_capacity": 27500,
        "enrolled_students": 25600,
        "classrooms": 390,
        "shuttle_buses": 22,
    },
    {
        "name": "Rami Kütüphanesi (Eyüpsultan)",
        "aliases": ["Rami Kütüphanesi"],
        "short_name": "Rami Kütüphanesi",
        "facility_type": "library",
        "district_slug": "eyupsultan",
        "neighborhood": "Rami",
        "side": "europe",
        "is_pilot_district": False,
        "lng": 28.9218,
        "lat": 41.0458,
        "student_capacity": 4200,
        "enrolled_students": 3190,
        "classrooms": 0,
        "shuttle_buses": 0,
    },
    {
        "name": "İBB Atatürk Kitaplığı (Taksim)",
        "aliases": ["Atatürk Kitaplığı", "İBB Atatürk Kitaplığı"],
        "short_name": "İBB Atatürk Kitaplığı",
        "facility_type": "library",
        "district_slug": "beyoglu",
        "neighborhood": "Gümüşsuyu (Taksim)",
        "side": "europe",
        "is_pilot_district": False,
        "lng": 28.9896,
        "lat": 41.0384,
        "student_capacity": 680,
        "enrolled_students": 544,
        "classrooms": 0,
        "shuttle_buses": 0,
    },
    {
        "name": "Üsküdar Nevşehirli İbrahim Paşa İlkokulu",
        "aliases": ["Nevşehirli İbrahim Paşa İlkokulu"],
        "short_name": "Üsküdar N.İ. Paşa İlkokulu",
        "facility_type": "primary_school",
        "district_slug": "uskudar",
        "neighborhood": "Mimar Sinan",
        "side": "asia",
        "is_pilot_district": False,
        "lng": 29.0195,
        "lat": 41.0242,
        "student_capacity": 740,
        "enrolled_students": 844,  # 114.1% occupancy, 38.4 students/classroom
        "classrooms": 22,
        "shuttle_buses": 16,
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


async def seed_education_network(session: AsyncSession) -> bool:
    """Idempotently seed/enrich all 31 Istanbul education facilities in PostGIS `facilities`.

    Preserves existing `water_node_id` and `energy_node_id` links created by Phases 0/1/3,
    and attaches nearest pilot water/energy nodes to newly added pilot-district facilities.

    Returns True if any facilities were newly created, False if all already existed.
    """
    districts = (await session.scalars(select(District))).all()
    districts_by_slug = {d.slug: d for d in districts}
    districts_by_id = {int(d.id): d.slug for d in districts}

    existing_rows = (
        await session.scalars(select(Facility).where(Facility.domain == "education"))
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
            str(
                (n.properties or {}).get("district_slug")
                or districts_by_id.get(n.district_id or -1, "")
            ),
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
            str(
                (n.properties or {}).get("district_slug")
                or districts_by_id.get(n.district_id or -1, "")
            ),
        )
        for n, lng, lat in energy_rows
    ]

    created_count = 0
    enriched_count = 0

    for spec in ISTANBUL_EDUCATION_FACILITIES:
        d_slug = spec["district_slug"]
        district = districts_by_slug.get(d_slug)

        # Match existing row by canonical name or known aliases
        existing_fac: Facility | None = existing_by_name.get(spec["name"])
        if existing_fac is None:
            for alias in spec.get("aliases", []):
                if alias in existing_by_name:
                    existing_fac = existing_by_name[alias]
                    break

        student_cap = int(spec["student_capacity"])
        enrolled = int(spec["enrolled_students"])
        classrooms = int(spec["classrooms"])
        shuttle_buses = int(spec["shuttle_buses"])

        edu_props: dict[str, Any] = {
            "short_name": spec["short_name"],
            "facility_type": spec["facility_type"],
            "district_slug": d_slug,
            "neighborhood": spec["neighborhood"],
            "side": spec["side"],
            "student_capacity": student_cap,
            "enrolled_students": enrolled,
            "classrooms": classrooms,
            "shuttle_buses": shuttle_buses,
            "is_pilot_district": bool(spec["is_pilot_district"]),
        }

        if existing_fac is not None:
            merged_props = dict(existing_fac.properties or {})
            merged_props.update(edu_props)
            existing_fac.properties = merged_props

            if existing_fac.district_id is None and district is not None:
                existing_fac.district_id = district.id
            # Sync capacity & occupancy to reflect realistic crowding metrics
            existing_fac.capacity = student_cap
            existing_fac.current_occupancy = enrolled
            existing_fac.facility_type = spec["facility_type"]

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

            fac = Facility(
                domain="education",
                facility_type=spec["facility_type"],
                name=spec["name"],
                district_id=district.id if district else None,
                capacity=student_cap,
                current_occupancy=enrolled,
                water_node_id=w_node.id if w_node else None,
                energy_node_id=e_node.id if e_node else None,
                properties=edu_props,
                geom=from_shape(Point(float(spec["lng"]), float(spec["lat"])), srid=4326),
            )
            session.add(fac)
            created_count += 1

    await session.commit()
    logger.info(
        "Istanbul education network synced: %d facilities total (%d created, %d enriched).",
        created_count + enriched_count,
        created_count,
        enriched_count,
    )
    return created_count > 0

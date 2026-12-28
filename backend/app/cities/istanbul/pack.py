"""Istanbul (34) City Pack — self-contained province plugin symmetric with all other CityPacks."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.cities.base import (
    CameraConfig,
    CityPack,
    OpenDataConfig,
    PilotDistrictConfig,
)
from app.cities.istanbul.data.cascade_presets import (
    ISTANBUL_CASCADE_PRESETS,
    ISTANBUL_DEMO_PRESETS,
    ISTANBUL_LANDMARKS,
)
from app.cities.istanbul.data.districts_catalog import (
    CITY_SLUG,
    ISTANBUL_KPI_PROFILE,
)
from app.cities.istanbul.data.energy_pilots import ISTANBUL_GENERATION_MIX
from app.cities.istanbul.data.hazards import ISTANBUL_HAZARD_PROFILE
from app.cities.istanbul.data.traffic_pilots import ISTANBUL_TRANSIT_LINES
from app.cities.istanbul.data.water_pilots import ISTANBUL_DAMS
from app.cities.istanbul.geography import ISTANBUL_GEOGRAPHY_POLICY


async def _seed_istanbul(session: AsyncSession) -> None:
    from app.cities.istanbul.seeders import seed_istanbul_all

    await seed_istanbul_all(session)


CITY_PACK = CityPack(
    slug=CITY_SLUG,
    name="İstanbul",
    plate_code="34",
    region="Marmara",
    population=15_655_924,
    camera=CameraConfig(
        lng=29.01,
        lat=41.03,
        zoom=10.6,
        pitch=48.0,
        bearing=-12.0,
        duration=1600,
    ),
    bbox=[27.95, 40.80, 29.95, 41.35],
    branding={
        "title": "İSTANBUL DİJİTAL İKİZ",
        "subtitle": "Akıllı Şehir Kontrol Merkezi",
        "water_agency": "İSKİ",
        "transit_agency": "İBB Mobilite / İETT",
        "energy_agency": "BEDAŞ / AYEDAŞ",
        "health_agency": "112 Acil / İl Sağlık",
        "education_agency": "İl MEM / İBB Kütüphane",
    },
    pilots=[
        PilotDistrictConfig(
            slug="kadikoy",
            name="Kadıköy",
            camera=CameraConfig(
                lng=29.035,
                lat=40.988,
                zoom=14.5,
                pitch=58.0,
                bearing=25.0,
                duration=1700,
            ),
            default_water_demo_label="Kadıköy Ana İsale",
            default_traffic_demo_label="Bağdat Cad.",
            default_energy_demo_label="Acıbadem 154kV",
        ),
        PilotDistrictConfig(
            slug="besiktas",
            name="Beşiktaş",
            camera=CameraConfig(
                lng=29.007,
                lat=41.043,
                zoom=14.6,
                pitch=58.0,
                bearing=-20.0,
                duration=1700,
            ),
            default_water_demo_label="Beşiktaş İsale",
            default_traffic_demo_label="Barbaros Blv.",
            default_energy_demo_label="Beşiktaş 154kV",
        ),
        PilotDistrictConfig(
            slug="fatih",
            name="Fatih",
            camera=CameraConfig(
                lng=28.949,
                lat=41.015,
                zoom=14.5,
                pitch=56.0,
                bearing=10.0,
                duration=1700,
            ),
            default_water_demo_label="Fatih İsale",
            default_traffic_demo_label="Vatan Cad.",
            default_energy_demo_label="Vatan-Topkapı 154kV",
        ),
    ],
    open_data=OpenDataConfig(
        portal_name="İBB Açık Veri Portalı",
        portal_type="ckan",
        base_url="https://data.ibb.gov.tr/api/3",
        domain_queries={
            "water": "iski",
            "traffic": "ulasim",
            "energy": "enerji",
            "health": "saglik",
            "education": "egitim",
        },
    ),
    kpi_profile=ISTANBUL_KPI_PROFILE,
    geography_policy=ISTANBUL_GEOGRAPHY_POLICY,
    dams=ISTANBUL_DAMS,
    transit_lines=ISTANBUL_TRANSIT_LINES,
    generation_mix=ISTANBUL_GENERATION_MIX,
    cascade_presets=ISTANBUL_CASCADE_PRESETS,
    landmarks=ISTANBUL_LANDMARKS,
    demo_presets=ISTANBUL_DEMO_PRESETS,
    hazard_profile=ISTANBUL_HAZARD_PROFILE,
    weather_coords=(41.015, 28.979),
    seismic_bbox={"minlat": 40.2, "maxlat": 41.6, "minlon": 27.4, "maxlon": 30.6},
    seed_fn=_seed_istanbul,
)

"""Istanbul (34) City Pack — self-contained province plugin."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.cities.base import CameraConfig, CityPack, OpenDataConfig, PilotDistrictConfig


async def _seed_istanbul(session: AsyncSession) -> None:
    from app.cities.istanbul.coverage import seed_istanbul_full_coverage
    from app.ingestion.istanbul_seed import seed_istanbul_if_empty
    from app.modules.education.seed import seed_education_network
    from app.modules.energy.seed import seed_energy_network
    from app.modules.health.seed import seed_health_network
    from app.modules.traffic.seed import seed_traffic_network
    from app.modules.water.seed import seed_water_network

    await seed_istanbul_if_empty(session)
    await seed_water_network(session)
    await seed_traffic_network(session)
    await seed_energy_network(session)
    await seed_health_network(session)
    await seed_education_network(session)
    await seed_istanbul_full_coverage(session)


CITY_PACK = CityPack(
    slug="istanbul",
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
            camera=CameraConfig(lng=29.035, lat=40.988, zoom=14.5, pitch=58.0, bearing=25.0, duration=1700),
            default_water_demo_label="Kadıköy Ana İsale",
            default_traffic_demo_label="Bağdat Cad.",
            default_energy_demo_label="Acıbadem 154kV",
        ),
        PilotDistrictConfig(
            slug="besiktas",
            name="Beşiktaş",
            camera=CameraConfig(lng=29.007, lat=41.043, zoom=14.6, pitch=58.0, bearing=-20.0, duration=1700),
            default_water_demo_label="Beşiktaş İsale",
            default_traffic_demo_label="Barbaros Blv.",
            default_energy_demo_label="Beşiktaş 154kV",
        ),
        PilotDistrictConfig(
            slug="fatih",
            name="Fatih",
            camera=CameraConfig(lng=28.949, lat=41.015, zoom=14.5, pitch=56.0, bearing=10.0, duration=1700),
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
    weather_coords=(41.015, 28.979),
    seismic_bbox={"minlat": 40.2, "maxlat": 41.6, "minlon": 27.4, "maxlon": 30.6},
    seed_fn=_seed_istanbul,
)

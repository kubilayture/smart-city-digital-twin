"""Ankara (06) City Pack — self-contained 2nd province plugin proving modular extensibility.

Adding this folder alone registers Ankara across DB, API, all 5 simulation engines,
cross-module cascade drills, and the 3D Command Center HUD with ZERO edits to Istanbul.
"""

from __future__ import annotations

from app.cities.ankara.data import (
    ANKARA_CASCADE_PRESETS,
    ANKARA_DAMS,
    ANKARA_DEMO_PRESETS,
    ANKARA_GENERATION_MIX,
    ANKARA_HAZARD_PROFILE,
    ANKARA_KPI_PROFILE,
    ANKARA_LANDMARKS,
    ANKARA_TRANSIT_LINES,
    CITY_SLUG,
)
from app.cities.ankara.seeder import seed_ankara_city
from app.cities.base import (
    CameraConfig,
    CityGeographyPolicy,
    CityPack,
    OpenDataConfig,
    PilotDistrictConfig,
)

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
            camera=CameraConfig(
                lng=32.852,
                lat=39.910,
                zoom=13.5,
                pitch=56.0,
                bearing=10.0,
                duration=1700,
            ),
            default_water_demo_label="Atatürk Blv. Ana İsale",
            default_traffic_demo_label="Atatürk Bulvarı",
            default_energy_demo_label="Çankaya 154kV TM",
        ),
        PilotDistrictConfig(
            slug="yenimahalle",
            name="Yenimahalle",
            camera=CameraConfig(
                lng=32.780,
                lat=39.965,
                zoom=13.4,
                pitch=56.0,
                bearing=-12.0,
                duration=1700,
            ),
            default_water_demo_label="İvedik–Batıkent İsale",
            default_traffic_demo_label="İstanbul Yolu",
            default_energy_demo_label="OSTİM 154kV TM",
        ),
    ],
    open_data=OpenDataConfig(
        portal_name="ABB Açık Veri Portalı",
        portal_type="static",
        base_url="https://acikveri.ankara.bel.tr",
        domain_queries={
            "water": "aski",
            "traffic": "ego",
            "energy": "enerji",
            "health": "saglik",
            "education": "egitim",
        },
    ),
    kpi_profile=ANKARA_KPI_PROFILE,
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
    landmarks=ANKARA_LANDMARKS,
    demo_presets=ANKARA_DEMO_PRESETS,
    hazard_profile=ANKARA_HAZARD_PROFILE,
    weather_coords=(39.9334, 32.8597),
    seismic_bbox={"minlat": 38.8, "maxlat": 41.0, "minlon": 31.3, "maxlon": 34.2},
    seed_fn=seed_ankara_city,
)

"""Declarative Ankara (06) cascade presets, 3D skyline landmarks, and interactive demo presets."""

from __future__ import annotations

from typing import Any

ANKARA_CASCADE_PRESETS: list[dict[str, Any]] = [
    {
        "id": "ankara_cankaya_grid_cascade",
        "name": "Çankaya 154 kV Ana Trafo Arızası — Başkent Zincirleme Krizi",
        "short_title": "Çankaya 154 kV Krizi",
        "description": (
            "Çankaya 154 kV TM arızası → ASKİ Dikmen pompa kaybı → "
            "Atatürk Bulvarı sinyalizasyon darboğazı → Bilkent/Hacettepe acil yoğunluğu."
        ),
        "severity": "critical",
        "district_focus": "cankaya",
        "camera": {"lng": 32.854, "lat": 39.912, "zoom": 13.4, "pitch": 55.0, "bearing": -10.0},
        "domains_involved": ["energy", "water", "traffic", "health", "education"],
        "timeline_order": ["energy", "water", "traffic", "health", "education"],
        "steps": [
            {"action": "energy_peak_load", "value": 1.22, "auto_load_transfer": False},
            {
                "action": "energy_fault",
                "district": "cankaya",
                "entity_type": "main_substation",
                "name_hints": ["Çankaya 154kV TM", "Çankaya"],
            },
            {
                "action": "water_valve",
                "district": "cankaya",
                "name_hints": ["Atatürk Blv. Ana İsale Vanası", "Atatürk"],
                "ratio": 0.15,
                "prefer_main": True,
            },
            {"action": "traffic_demand", "value": 1.20},
            {
                "action": "traffic_incident",
                "district": "cankaya",
                "name_hints": ["Atatürk Bulvarı (Kızılay–Kuğulu)", "Atatürk Bulvarı"],
                "incident_type": "closure",
                "capacity_factor": 0.0,
            },
            {
                "action": "health_surge",
                "district": "cankaya",
                "name_hints": ["Hacettepe Üniversitesi", "Bilkent Şehir"],
                "value": 60,
            },
            {
                "action": "health_isochrone",
                "district": "cankaya",
                "lng": 32.854,
                "lat": 39.912,
                "origin_name": "Çankaya 154 kV Krizi 112 Noktası",
            },
            {"action": "education_rush_hour", "mode": "morning_dropoff"},
        ],
    },
    {
        "id": "ankara_yenimahalle_water_artery",
        "name": "Yenimahalle İsale Patlağı & İstanbul Yolu Kapanışı",
        "short_title": "Yenimahalle İsale & Yol",
        "description": (
            "İvedik-Batıkent ana isale hattı kesintisi → İstanbul Yolu kapanışı → "
            "OSTİM/Demetevler trafik kilitlenmesi → Etlik Şehir Hastanesi sevk."
        ),
        "severity": "critical",
        "district_focus": "yenimahalle",
        "camera": {"lng": 32.775, "lat": 39.964, "zoom": 13.2, "pitch": 54.0, "bearing": 12.0},
        "domains_involved": ["water", "traffic", "health", "education"],
        "timeline_order": ["water", "traffic", "health", "education", "energy"],
        "steps": [
            {
                "action": "water_valve",
                "district": "yenimahalle",
                "name_hints": ["İvedik–Batıkent Ana İsale Vanası", "Batıkent"],
                "ratio": 0.20,
                "prefer_main": True,
            },
            {
                "action": "water_burst",
                "district": "yenimahalle",
                "name_hints": ["İvedik – Batıkent Ana İsale", "Batıkent – Demetevler"],
                "prefer_edge_types": ["transmission", "distribution"],
            },
            {"action": "traffic_demand", "value": 1.20},
            {
                "action": "traffic_incident",
                "district": "yenimahalle",
                "name_hints": ["İstanbul Yolu", "Fatih Sultan Mehmet"],
                "incident_type": "closure",
                "capacity_factor": 0.0,
            },
            {
                "action": "health_surge",
                "district": "yenimahalle",
                "name_hints": ["Etlik Şehir Hastanesi", "Gazi Üniversitesi"],
                "value": 65,
            },
            {
                "action": "health_isochrone",
                "district": "yenimahalle",
                "lng": 32.775,
                "lat": 39.964,
                "origin_name": "Yenimahalle İsale & Yol 112 Noktası",
            },
            {"action": "education_rush_hour", "mode": "afternoon_pickup"},
        ],
    },
]

ANKARA_LANDMARKS: tuple[dict[str, Any], ...] = (
    {
        "name": "Anıtkabir",
        "lng": 32.8369,
        "lat": 39.9251,
        "height": 68,
        "radius": 62,
        "bearing": -38,
        "landmark": True,
        "iconic": True,
        "archetype": "anitkabir",
    },
    {
        "name": "Atakule",
        "lng": 32.8559,
        "lat": 39.8861,
        "height": 132,
        "radius": 34,
        "landmark": True,
        "iconic": True,
        "archetype": "atakule",
    },
    {
        "name": "Kocatepe Camii",
        "lng": 32.8606,
        "lat": 39.9167,
        "height": 88,
        "radius": 44,
        "bearing": 16,
        "landmark": True,
        "iconic": True,
        "archetype": "mosque",
    },
    {
        "name": "Cumhuriyet Kulesi (Keçiören)",
        "lng": 32.8632,
        "lat": 39.9985,
        "height": 197,
        "radius": 34,
        "landmark": True,
        "iconic": True,
        "archetype": "camlica",
    },
    {"name": "TOBB İkiz Kuleler", "lng": 32.7875, "lat": 39.9082, "height": 140, "radius": 44, "landmark": True, "iconic": True, "archetype": "skyscraper"},
    {"name": "Next Level / Söğütözü", "lng": 32.8112, "lat": 39.9114, "height": 148, "radius": 46, "landmark": True, "archetype": "skyscraper"},
    {"name": "One Tower Oran", "lng": 32.8384, "lat": 39.8458, "height": 185, "radius": 44, "landmark": True, "archetype": "skyscraper"},
    {"name": "Kızılay Meydanı / Güvenpark", "lng": 32.8541, "lat": 39.9208, "height": 125, "radius": 48, "landmark": False},
    {"name": "Armada / Eskişehir Yolu", "lng": 32.8104, "lat": 39.9135, "height": 132, "radius": 50, "landmark": False},
    {"name": "Çukurambar Yüksek Kuleler", "lng": 32.8058, "lat": 39.9032, "height": 152, "radius": 54, "landmark": False},
    {"name": "Bilkent Şehir Hastanesi Kampüsü", "lng": 32.7530, "lat": 39.9030, "height": 118, "radius": 60, "landmark": False},
    {"name": "Etlik Şehir Hastanesi Kampüsü", "lng": 32.8320, "lat": 39.9630, "height": 115, "radius": 58, "landmark": False},
    {"name": "Mamak Nata Vega Kuleleri", "lng": 32.9425, "lat": 39.8882, "height": 151, "radius": 50, "landmark": False},
)

ANKARA_DEMO_PRESETS: dict[str, Any] = {
    "health_incidents": [
        {
            "id": "ankara-kizilay",
            "label": "Çankaya Kızılay",
            "district_slug": "cankaya",
            "origin_name": "Kızılay Meydanı 112 Olay Noktası",
            "lng": 32.8541,
            "lat": 39.9208,
        },
        {
            "id": "ankara-batikent",
            "label": "Yenimahalle Batıkent",
            "district_slug": "yenimahalle",
            "origin_name": "Batıkent Meydan 112 Olay Noktası",
            "lng": 32.7280,
            "lat": 39.9720,
        },
        {
            "id": "ankara-mamak",
            "label": "Mamak Merkez",
            "district_slug": "mamak",
            "origin_name": "Mamak Merkez 112 Olay Noktası",
            "lng": 32.9280,
            "lat": 39.9320,
        },
    ],
    "education_deficits": [
        {
            "id": "ankara-dikmen",
            "label": "Çankaya Dikmen",
            "district_slug": "cankaya",
            "neighborhood": "Dikmen",
            "default_name_prefix": "Dikmen",
            "lng": 32.8480,
            "lat": 39.8780,
        },
        {
            "id": "ankara-demetevler",
            "label": "Yenimahalle Demetevler",
            "district_slug": "yenimahalle",
            "neighborhood": "Demetevler",
            "default_name_prefix": "Demetevler",
            "lng": 32.7850,
            "lat": 39.9620,
        },
        {
            "id": "ankara-mamak",
            "label": "Mamak Abidinpaşa",
            "district_slug": "mamak",
            "neighborhood": "Abidinpaşa",
            "default_name_prefix": "Abidinpaşa",
            "lng": 32.9120,
            "lat": 39.9280,
        },
    ],
    "energy_base_mw": 2420.0,
    "energy_load_presets": [
        {"value": 0.85, "label": "Gece (0.85x)"},
        {"value": 1.0, "label": "Normal (1.0x)"},
        {"value": 1.25, "label": "Kış/Yaz Pik (1.25x)"},
        {"value": 1.45, "label": "Ekstrem (1.45x)"},
    ],
}

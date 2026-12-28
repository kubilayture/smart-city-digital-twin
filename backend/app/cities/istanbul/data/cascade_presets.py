"""Declarative Istanbul cascade presets, 3D skyline landmarks, and interactive demo presets."""

from __future__ import annotations

from typing import Any

ISTANBUL_CASCADE_PRESETS: list[dict[str, Any]] = [
    {
        "id": "besiktas_substation_cascade",
        "name": "Beşiktaş 154 kV Ana Trafo Arızası — Zincirleme Altyapı Krizi",
        "short_title": "Beşiktaş 154 kV Trafo Krizi",
        "description": (
            "Beşiktaş-Yıldız 154 kV TM arızası ve yedek fider devreden çıkması sonucu "
            "İSKİ terfi pompası basınç kaybı, Barbaros Bulvarı sinyalizasyon kilitlenmesi, "
            "Sait Çiftçi Devlet Hastanesi acil yoğunluğu ve sabah okul servis sıkışması."
        ),
        "severity": "critical",
        "district_focus": "besiktas",
        "camera": {
            "lng": 29.0115,
            "lat": 41.0525,
            "zoom": 13.5,
            "pitch": 50.0,
            "bearing": -14.0,
        },
        "domains_involved": ["energy", "water", "traffic", "health", "education"],
        "timeline_order": ["energy", "water", "traffic", "health", "education"],
        "steps": [
            {"action": "energy_peak_load", "value": 1.20, "auto_load_transfer": False},
            {
                "action": "energy_fault",
                "district": "besiktas",
                "entity_type": "main_substation",
                "name_hints": ["Beşiktaş-Yıldız 154kV TM", "Beşiktaş-Yıldız", "Yıldız"],
            },
            {
                "action": "water_valve",
                "district": "besiktas",
                "name_hints": ["Barbaros Bulvarı Ana Vana", "Barbaros", "Büyükdere"],
                "ratio": 0.15,
                "prefer_main": True,
            },
            {"action": "traffic_demand", "value": 1.18},
            {
                "action": "traffic_incident",
                "district": "besiktas",
                "name_hints": ["Barbaros Bulvarı (Alt)", "Barbaros Bulvarı"],
                "incident_type": "closure",
                "capacity_factor": 0.0,
            },
            {
                "action": "health_surge",
                "district": "besiktas",
                "name_hints": ["Beşiktaş Sait Çiftçi", "Sait Çiftçi"],
                "value": 45,
            },
            {
                "action": "health_isochrone",
                "district": "besiktas",
                "lng": 29.007,
                "lat": 41.043,
                "origin_name": "Beşiktaş Meydanı 112 Olay Noktası",
            },
            {"action": "education_rush_hour", "mode": "morning_dropoff"},
        ],
    },
    {
        "id": "kadikoy_water_artery_crisis",
        "name": "Kadıköy Ana İsale Boru Patlağı & Bağdat Cad. Çökmesi",
        "short_title": "Kadıköy İsale & Bağdat Cad. Krizi",
        "description": (
            "Söğütlüçeşme Ø1000 ana isale vanası kapanması ve Bağdat Caddesi hattındaki "
            "boru patlağı nedeniyle yol çökmesi, Göztepe Şehir Hastanesi acil taşması, "
            "Kadıköy Rıhtım 112 erişim daralması ve okul çıkış servis yoğunluğu."
        ),
        "severity": "critical",
        "district_focus": "kadikoy",
        "camera": {
            "lng": 29.0465,
            "lat": 40.9825,
            "zoom": 13.3,
            "pitch": 48.0,
            "bearing": 12.0,
        },
        "domains_involved": ["water", "traffic", "health", "education"],
        "timeline_order": ["water", "traffic", "health", "education", "energy"],
        "steps": [
            {
                "action": "water_valve",
                "district": "kadikoy",
                "name_hints": ["Söğütlüçeşme Ana İsale Vanası", "Söğütlüçeşme"],
                "ratio": 0.0,
                "prefer_main": True,
            },
            {
                "action": "water_burst",
                "district": "kadikoy",
                "name_hints": [
                    "Göztepe–Suadiye Doğu İsale",
                    "Suadiye İstasyon Dağıtım",
                    "Caddebostan Bağdat",
                    "Bağdat Caddesi",
                ],
                "prefer_edge_types": ["transmission", "distribution"],
            },
            {
                "action": "traffic_incident",
                "district": "kadikoy",
                "name_hints": ["Bağdat Caddesi (Kızıltoprak-Göztepe)", "Bağdat Caddesi"],
                "incident_type": "closure",
                "capacity_factor": 0.0,
            },
            {
                "action": "health_surge",
                "district": "kadikoy",
                "name_hints": ["Göztepe Prof. Dr. Süleyman Yalçın", "Göztepe Şehir"],
                "value": 55,
            },
            {
                "action": "health_isochrone",
                "district": "kadikoy",
                "lng": 29.023,
                "lat": 40.991,
                "origin_name": "Kadıköy Rıhtım 112 Olay Noktası",
            },
            {"action": "education_rush_hour", "mode": "afternoon_pickup"},
        ],
    },
    {
        "id": "fatih_heatwave_grid_surge",
        "name": "Fatih Ekstrem Sıcak Dalgası — Pik Enerji & Acil Servis Taşması",
        "short_title": "Fatih Sıcak Dalgası & Pik Yük",
        "description": (
            "1.45x aşırı soğutma pik yükü altında Vatan-Topkapı 154 kV TM arızası, "
            "Çapa Tıp Fakültesi'nde +80 acil hasta taşması ve 6 hastaneye sevk, "
            "Vatan Caddesi kazası ve Fatih ana isale basınç düşüşü."
        ),
        "severity": "critical",
        "district_focus": "fatih",
        "camera": {
            "lng": 28.9435,
            "lat": 41.0135,
            "zoom": 13.6,
            "pitch": 48.0,
            "bearing": 8.0,
        },
        "domains_involved": ["energy", "health", "traffic", "water"],
        "timeline_order": ["energy", "health", "traffic", "water", "education"],
        "steps": [
            {"action": "energy_peak_load", "value": 1.45, "auto_load_transfer": True},
            {
                "action": "energy_fault",
                "district": "fatih",
                "entity_type": "main_substation",
                "name_hints": ["Vatan-Topkapı 154kV TM", "Vatan-Topkapı", "Vatan"],
            },
            {
                "action": "health_surge",
                "district": "fatih",
                "name_hints": ["İstanbul Tıp Fakültesi (Çapa)", "Çapa", "İstanbul Tıp"],
                "value": 80,
            },
            {
                "action": "health_isochrone",
                "district": "fatih",
                "lng": 28.951,
                "lat": 41.006,
                "origin_name": "Fatih Aksaray 112 Olay Noktası",
            },
            {"action": "traffic_demand", "value": 1.25},
            {
                "action": "traffic_incident",
                "district": "fatih",
                "name_hints": ["Vatan Caddesi (Adnan Menderes Blv.)", "Vatan Caddesi"],
                "incident_type": "accident",
                "capacity_factor": 0.35,
            },
            {
                "action": "water_valve",
                "district": "fatih",
                "name_hints": ["Vatan Caddesi Ana Vana", "Millet Caddesi Ana Vana", "Vatan"],
                "ratio": 0.30,
                "prefer_main": True,
            },
        ],
    },
    {
        "id": "istanbul_earthquake_drill",
        "name": "Marmara 6.2 Deprem Tatbikatı — 3 Pilot İlçe Eşzamanlı Kriz",
        "short_title": "Marmara 6.2 Deprem Tatbikatı",
        "description": (
            "Kadıköy, Beşiktaş ve Fatih'te eşzamanlı 3 ana isale vanası kapanması, "
            "3 ana arter kapanması (1.35x tahliye trafiği), 2 adet 154 kV trafo merkezi "
            "arızası, Çapa & Göztepe acil servis taşması ve acil okul tahliye servisleri."
        ),
        "severity": "critical",
        "district_focus": "istanbul",
        "camera": {
            "lng": 29.0020,
            "lat": 41.0160,
            "zoom": 11.7,
            "pitch": 46.0,
            "bearing": 0.0,
        },
        "domains_involved": ["energy", "water", "traffic", "health", "education"],
        "timeline_order": ["energy", "water", "traffic", "health", "education"],
        "steps": [
            {"action": "water_valve", "district": "kadikoy", "name_hints": ["Söğütlüçeşme Ana İsale Vanası", "Söğütlüçeşme"], "ratio": 0.0},
            {"action": "water_valve", "district": "fatih", "name_hints": ["Vatan Caddesi Ana Vana", "Vatan"], "ratio": 0.0},
            {"action": "water_valve", "district": "besiktas", "name_hints": ["Barbaros Bulvarı Ana Vana", "Barbaros"], "ratio": 0.0},
            {"action": "traffic_demand", "value": 1.35},
            {"action": "traffic_incident", "district": "kadikoy", "name_hints": ["Bağdat Caddesi (Kızıltoprak-Göztepe)", "Bağdat Caddesi"], "incident_type": "closure", "capacity_factor": 0.0},
            {"action": "traffic_incident", "district": "besiktas", "name_hints": ["Barbaros Bulvarı (Alt)", "Barbaros Bulvarı"], "incident_type": "closure", "capacity_factor": 0.0},
            {"action": "traffic_incident", "district": "fatih", "name_hints": ["Vatan Caddesi (Adnan Menderes Blv.)", "Vatan Caddesi"], "incident_type": "closure", "capacity_factor": 0.0},
            {"action": "energy_peak_load", "value": 1.0, "auto_load_transfer": False},
            {"action": "energy_fault", "district": "besiktas", "entity_type": "main_substation", "name_hints": ["Beşiktaş-Yıldız 154kV TM", "Beşiktaş-Yıldız"]},
            {"action": "energy_fault", "district": "fatih", "entity_type": "main_substation", "name_hints": ["Vatan-Topkapı 154kV TM", "Vatan-Topkapı"]},
            {"action": "health_surge", "district": "fatih", "name_hints": ["İstanbul Tıp Fakültesi (Çapa)", "Çapa"], "value": 75},
            {"action": "health_surge", "district": "kadikoy", "name_hints": ["Göztepe Prof. Dr. Süleyman Yalçın", "Göztepe Şehir"], "value": 65},
            {"action": "health_isochrone", "district": "fatih", "lng": 28.951, "lat": 41.006, "origin_name": "Fatih Aksaray 112 Deprem Koordinasyon"},
            {"action": "education_rush_hour", "mode": "morning_dropoff"},
        ],
    },
    {
        "id": "marmara_72_full_istanbul_drill",
        "name": "Marmara 7.2 Tüm İstanbul Afet Tatbikatı",
        "short_title": "Marmara 7.2 Tüm İstanbul Tatbikatı",
        "description": (
            "Bakırköy, Avcılar, Fatih, Kadıköy, Kartal, Ümraniye ve Beşiktaş'ta eşzamanlı "
            "ana isale vana kapanmaları & boru patlakları, D-100 / TEM / ana arterlerde 1.45x "
            "tahliye trafiği kapanması, çoklu 154 kV trafo merkezi arızası, 7 büyük hastane "
            "acil servis taşması ve tüm İstanbul acil okul tahliye servisleri."
        ),
        "severity": "critical",
        "district_focus": "istanbul",
        "camera": {
            "lng": 28.9850,
            "lat": 41.0150,
            "zoom": 10.6,
            "pitch": 44.0,
            "bearing": -8.0,
        },
        "domains_involved": ["energy", "water", "traffic", "health", "education"],
        "timeline_order": ["energy", "water", "traffic", "health", "education"],
        "steps": [
            {"action": "water_valve", "district": "bakirkoy", "name_hints": ["Bakırköy", "İncirli", "Ana"], "ratio": 0.0},
            {"action": "water_valve", "district": "avcilar", "name_hints": ["Avcılar", "Firuzköy", "Ana"], "ratio": 0.0},
            {"action": "water_valve", "district": "fatih", "name_hints": ["Vatan Caddesi Ana Vana", "Vatan"], "ratio": 0.0},
            {"action": "water_valve", "district": "kadikoy", "name_hints": ["Söğütlüçeşme Ana İsale Vanası", "Söğütlüçeşme"], "ratio": 0.0},
            {"action": "water_valve", "district": "kartal", "name_hints": ["Kartal", "Cevizli", "Ana"], "ratio": 0.15},
            {"action": "water_valve", "district": "umraniye", "name_hints": ["Ümraniye", "Alemdağ", "Ana"], "ratio": 0.20},
            {"action": "water_valve", "district": "besiktas", "name_hints": ["Barbaros Bulvarı Ana Vana", "Barbaros"], "ratio": 0.15},
            {"action": "water_burst", "district": "bakirkoy", "name_hints": ["Bakırköy", "Sahil", "İncirli"]},
            {"action": "water_burst", "district": "avcilar", "name_hints": ["Avcılar", "D-100", "Ambarlı"]},
            {"action": "traffic_demand", "value": 1.45},
            {"action": "traffic_incident", "district": "bakirkoy", "name_hints": ["D-100", "Rauf Orbay", "İncirli"], "incident_type": "closure", "capacity_factor": 0.0},
            {"action": "traffic_incident", "district": "avcilar", "name_hints": ["D-100", "Firuzköy", "Avcılar"], "incident_type": "closure", "capacity_factor": 0.0},
            {"action": "traffic_incident", "district": "fatih", "name_hints": ["Vatan Caddesi", "Kennedy"], "incident_type": "closure", "capacity_factor": 0.0},
            {"action": "traffic_incident", "district": "kadikoy", "name_hints": ["Bağdat Caddesi", "D-100"], "incident_type": "closure", "capacity_factor": 0.0},
            {"action": "traffic_incident", "district": "kartal", "name_hints": ["D-100", "Turgut Özal", "Kartal"], "incident_type": "roadwork", "capacity_factor": 0.15},
            {"action": "traffic_incident", "district": "umraniye", "name_hints": ["TEM", "Şile Otoyolu", "Alemdağ"], "incident_type": "accident", "capacity_factor": 0.35},
            {"action": "traffic_incident", "district": "besiktas", "name_hints": ["Barbaros Bulvarı", "15 Temmuz"], "incident_type": "closure", "capacity_factor": 0.0},
            {"action": "energy_peak_load", "value": 1.15, "auto_load_transfer": False},
            {"action": "energy_fault", "district": "bakirkoy", "entity_type": "main_substation", "name_hints": ["Bakırköy", "Ataköy", "154kV"]},
            {"action": "energy_fault", "district": "avcilar", "entity_type": "main_substation", "name_hints": ["Avcılar", "Ambarlı", "154kV"]},
            {"action": "energy_fault", "district": "fatih", "entity_type": "main_substation", "name_hints": ["Vatan-Topkapı 154kV TM", "Vatan"]},
            {"action": "energy_fault", "district": "kartal", "entity_type": "main_substation", "name_hints": ["Kartal", "Soğanlık", "154kV"]},
            {"action": "energy_fault", "district": "umraniye", "entity_type": "main_substation", "name_hints": ["Ümraniye", "Dudullu", "154kV"]},
            {"action": "health_surge", "district": "bakirkoy", "name_hints": ["Dr. Sadi Konuk", "Bakırköy"], "value": 85},
            {"action": "health_surge", "district": "avcilar", "name_hints": ["Murat Kölük", "Avcılar"], "value": 50},
            {"action": "health_surge", "district": "fatih", "name_hints": ["İstanbul Tıp Fakültesi (Çapa)", "Çapa"], "value": 90},
            {"action": "health_surge", "district": "kadikoy", "name_hints": ["Göztepe Prof. Dr. Süleyman Yalçın", "Göztepe"], "value": 75},
            {"action": "health_surge", "district": "kartal", "name_hints": ["Lütfi Kırdar", "Kartal"], "value": 80},
            {"action": "health_surge", "district": "umraniye", "name_hints": ["Ümraniye EAH", "Ümraniye"], "value": 65},
            {"action": "health_surge", "district": "besiktas", "name_hints": ["Sait Çiftçi", "Beşiktaş"], "value": 45},
            {"action": "health_isochrone", "district": "bakirkoy", "lng": 28.8735, "lat": 40.9805, "origin_name": "Bakırköy – Marmara 7.2 AFAD 112 Merkezi"},
            {"action": "education_rush_hour", "mode": "morning_dropoff"},
        ],
    },
    {
        "id": "ikitelli_europe_backbone_cascade",
        "name": "İkitelli 154 kV & Avrupa Omurga Krizi",
        "short_title": "İkitelli 154 kV & Avrupa Omurgası",
        "description": (
            "1.38x sanayi ve konut pik yükü altında İkitelli 154 kV TM arızası, "
            "Başakşehir, Bağcılar ve Esenyurt su isale basıncı düşüşü, Basın Ekspres Yolu "
            "ve TEM Avrupa omurgası kapanması, Çam ve Sakura Şehir Hastanesi acil taşması "
            "ve okul çıkış servis koridoru sıkışması."
        ),
        "severity": "critical",
        "district_focus": "basaksehir",
        "camera": {
            "lng": 28.7850,
            "lat": 41.0620,
            "zoom": 11.8,
            "pitch": 48.0,
            "bearing": -10.0,
        },
        "domains_involved": ["energy", "water", "traffic", "health", "education"],
        "timeline_order": ["energy", "water", "traffic", "health", "education"],
        "steps": [
            {"action": "energy_peak_load", "value": 1.38, "auto_load_transfer": False},
            {"action": "energy_fault", "district": "basaksehir", "entity_type": "main_substation", "name_hints": ["İkitelli", "Başakşehir", "OSB", "154kV"]},
            {"action": "energy_fault", "district": "bagcilar", "entity_type": "main_substation", "name_hints": ["Bağcılar", "Mahmutbey", "154kV"]},
            {"action": "water_valve", "district": "basaksehir", "name_hints": ["İkitelli", "Başakşehir", "Ana"], "ratio": 0.0},
            {"action": "water_valve", "district": "bagcilar", "name_hints": ["Bağcılar", "Mahmutbey", "Ana"], "ratio": 0.20},
            {"action": "water_valve", "district": "esenyurt", "name_hints": ["Esenyurt", "Kıraç", "Ana"], "ratio": 0.25},
            {"action": "water_burst", "district": "basaksehir", "name_hints": ["İkitelli", "Başakşehir"]},
            {"action": "traffic_demand", "value": 1.32},
            {"action": "traffic_incident", "district": "basaksehir", "name_hints": ["Basın Ekspres", "TEM", "Süleyman Demirel"], "incident_type": "closure", "capacity_factor": 0.0},
            {"action": "traffic_incident", "district": "bagcilar", "name_hints": ["Basın Ekspres", "TEM", "Mahmutbey"], "incident_type": "closure", "capacity_factor": 0.0},
            {"action": "traffic_incident", "district": "esenyurt", "name_hints": ["TEM", "Doğan Araslı", "Esenyurt"], "incident_type": "accident", "capacity_factor": 0.30},
            {"action": "health_surge", "district": "basaksehir", "name_hints": ["Çam ve Sakura", "Başakşehir"], "value": 115},
            {"action": "health_surge", "district": "bagcilar", "name_hints": ["Bağcılar EAH", "Bağcılar Eğitim"], "value": 55},
            {"action": "health_isochrone", "district": "basaksehir", "lng": 28.7860, "lat": 41.0840, "origin_name": "İkitelli OSB – Başakşehir 112 Koordinasyon"},
            {"action": "education_rush_hour", "mode": "afternoon_pickup"},
        ],
    },
]

ISTANBUL_LANDMARKS: tuple[dict[str, Any], ...] = (
    # Levent & Büyükdere CBD
    {"name": "İstanbul Sapphire", "lng": 29.0061, "lat": 41.0849, "height": 261, "radius": 55, "landmark": True},
    {"name": "İş Kuleleri", "lng": 29.0117, "lat": 41.0825, "height": 195, "radius": 52, "landmark": True},
    {"name": "Kanyon / Özdilek", "lng": 29.0108, "lat": 41.0782, "height": 170, "radius": 50, "landmark": False},
    {"name": "Zorlu Center", "lng": 29.0172, "lat": 41.0666, "height": 145, "radius": 58, "landmark": False},
    # Maslak / Sarıyer CBD
    {"name": "Skyland İstanbul", "lng": 28.9882, "lat": 41.1066, "height": 284, "radius": 56, "landmark": True},
    {"name": "Spine Tower Maslak", "lng": 29.0209, "lat": 41.1112, "height": 202, "radius": 52, "landmark": True},
    {"name": "42 Maslak", "lng": 29.0226, "lat": 41.1072, "height": 168, "radius": 50, "landmark": False},
    {"name": "Maslak 1453", "lng": 29.0075, "lat": 41.1178, "height": 155, "radius": 54, "landmark": False},
    # Şişli / Mecidiyeköy / Bomonti
    {"name": "Anthill Residence", "lng": 28.9781, "lat": 41.0558, "height": 210, "radius": 52, "landmark": True},
    {"name": "Torun Center", "lng": 28.9996, "lat": 41.0663, "height": 165, "radius": 52, "landmark": False},
    {"name": "Trump Towers", "lng": 28.9927, "lat": 41.0681, "height": 155, "radius": 48, "landmark": False},
    {"name": "Quasar / Fairmont", "lng": 29.0018, "lat": 41.0674, "height": 160, "radius": 48, "landmark": False},
    # Ataşehir & İstanbul Finans Merkezi
    {"name": "Metropol İstanbul", "lng": 29.1186, "lat": 40.9928, "height": 301, "radius": 58, "landmark": True},
    {"name": "İstanbul Finans Merkezi (TCMB)", "lng": 29.1088, "lat": 40.9977, "height": 352, "radius": 64, "landmark": True},
    {"name": "Varyap Meridian", "lng": 29.1021, "lat": 40.9945, "height": 199, "radius": 52, "landmark": True},
    {"name": "Palladium / Uphill", "lng": 29.1045, "lat": 40.9862, "height": 155, "radius": 48, "landmark": False},
    # Üsküdar / Çamlıca / Kadıköy / Fikirtepe
    {"name": "Çamlıca Kulesi", "lng": 29.0655, "lat": 41.0161, "height": 369, "radius": 44, "landmark": True},
    {"name": "Fikirtepe Kuleleri", "lng": 29.0518, "lat": 40.9942, "height": 155, "radius": 55, "landmark": False},
    {"name": "Emaar Square", "lng": 29.0706, "lat": 41.0038, "height": 165, "radius": 52, "landmark": False},
    {"name": "Rönesans Tower Kozyatağı", "lng": 29.0982, "lat": 40.9746, "height": 186, "radius": 50, "landmark": True},
    # Kartal / Maltepe / Pendik / Ümraniye
    {"name": "Kartal DAP / Ritim Kuleleri", "lng": 29.1885, "lat": 40.9032, "height": 160, "radius": 54, "landmark": False},
    {"name": "Maltepe Piazza / Fuaye", "lng": 29.1512, "lat": 40.9278, "height": 145, "radius": 52, "landmark": False},
    {"name": "Ümraniye Buyaka / Canpark", "lng": 29.1268, "lat": 41.0242, "height": 148, "radius": 52, "landmark": False},
    {"name": "Pendik Marina / Kurtköy", "lng": 29.2795, "lat": 40.9165, "height": 132, "radius": 50, "landmark": False},
    # Bakırköy / Zeytinburnu / Beyoğlu / Kağıthane
    {"name": "Galata Kulesi", "lng": 28.9741, "lat": 41.0256, "height": 115, "radius": 36, "landmark": True},
    {"name": "Büyükyalı / Yedi Mavi Zeytinburnu", "lng": 28.8992, "lat": 40.9835, "height": 142, "radius": 52, "landmark": False},
    {"name": "Ataköy Towers Bakırköy", "lng": 28.8365, "lat": 40.9892, "height": 145, "radius": 50, "landmark": False},
    {"name": "Vadi İstanbul / Kağıthane", "lng": 28.9862, "lat": 41.1062, "height": 152, "radius": 52, "landmark": False},
    # Western Metropolitan Clusters
    {"name": "Esenyurt Yüksek Konut Kümeleri", "lng": 28.6745, "lat": 41.0245, "height": 165, "radius": 60, "landmark": False},
    {"name": "Beylikdüzü / Tüyap", "lng": 28.6388, "lat": 41.0082, "height": 148, "radius": 56, "landmark": False},
    {"name": "Mall of İstanbul / Başakşehir", "lng": 28.8075, "lat": 41.0631, "height": 162, "radius": 56, "landmark": False},
    {"name": "Basın Ekspres / Bağcılar Kuleleri", "lng": 28.8142, "lat": 41.0315, "height": 158, "radius": 54, "landmark": False},
    {"name": "Tema İstanbul / Küçükçekmece", "lng": 28.7862, "lat": 41.0398, "height": 145, "radius": 54, "landmark": False},
    {"name": "Avcılar Pelican / E-5", "lng": 28.7165, "lat": 40.9965, "height": 132, "radius": 50, "landmark": False},
    # İGA & Bosphorus Bridge Pylons
    {"name": "İstanbul Havalimanı ATC Kulesi", "lng": 28.7519, "lat": 41.2608, "height": 145, "radius": 46, "landmark": True},
    {"name": "15 Temmuz Köprüsü Pilonu", "lng": 29.0341, "lat": 41.0457, "height": 165, "radius": 34, "landmark": True},
    {"name": "FSM Köprüsü Pilonu", "lng": 29.0616, "lat": 41.0913, "height": 155, "radius": 34, "landmark": True},
    {"name": "YSS Köprüsü Pilonu", "lng": 29.1116, "lat": 41.2028, "height": 322, "radius": 40, "landmark": True},
)

ISTANBUL_DEMO_PRESETS: dict[str, Any] = {
    "health_incidents": [
        {
            "id": "kadikoy-rihtim",
            "label": "Kadıköy Rıhtım",
            "district_slug": "kadikoy",
            "origin_name": "Kadıköy Rıhtım 112 Olay Noktası",
            "lng": 29.0235,
            "lat": 40.9906,
        },
        {
            "id": "besiktas-meydan",
            "label": "Beşiktaş Meydan",
            "district_slug": "besiktas",
            "origin_name": "Beşiktaş Meydan 112 Olay Noktası",
            "lng": 29.0068,
            "lat": 41.0422,
        },
        {
            "id": "fatih-aksaray",
            "label": "Fatih Aksaray",
            "district_slug": "fatih",
            "origin_name": "Fatih Aksaray 112 Olay Noktası",
            "lng": 28.9522,
            "lat": 41.0117,
        },
    ],
    "education_deficits": [
        {
            "id": "kadikoy-goztepe",
            "label": "Kadıköy Göztepe",
            "district_slug": "kadikoy",
            "neighborhood": "Göztepe",
            "default_name_prefix": "Göztepe",
            "lng": 29.0625,
            "lat": 40.9794,
        },
        {
            "id": "besiktas-dikilitas",
            "label": "Beşiktaş Dikilitaş",
            "district_slug": "besiktas",
            "neighborhood": "Dikilitaş",
            "default_name_prefix": "Dikilitaş",
            "lng": 29.0052,
            "lat": 41.0538,
        },
        {
            "id": "fatih-karagumruk",
            "label": "Fatih Karagümrük",
            "district_slug": "fatih",
            "neighborhood": "Karagümrük",
            "default_name_prefix": "Karagümrük",
            "lng": 28.9388,
            "lat": 41.0242,
        },
    ],
    "energy_base_mw": 6420.0,
    "energy_load_presets": [
        {"value": 0.85, "label": "Gece (0.85x)"},
        {"value": 1.0, "label": "Normal (1.0x)"},
        {"value": 1.25, "label": "Sıcak Pik (1.25x)"},
        {"value": 1.45, "label": "Ekstrem (1.45x)"},
    ],
}

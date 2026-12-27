"""Istanbul 39-district catalog, coastline fallback polygons, pilot neighborhoods, and base alerts."""

from __future__ import annotations

from typing import Any

from app.cities.base import CityKpiProfile

CITY_SLUG = "istanbul"

ISTANBUL_KPI_PROFILE = CityKpiProfile(
    peak_cap_mw=8400.0,
    default_mw=6420.0,
    default_flow_m3s=36.1,
    default_dam_pct=68.4,
    default_traffic_idx=64.0,
    default_er_pct=74.2,
    default_edu_pct=96.8,
    ambulance_eta_min=7.4,
    schools_secondary="3.142 Okul Aktif · 2.86M öğrenci",
)

# Detailed coastline polygons for Istanbul's European side, Asian side, and Adalar
EUROPE_COASTLINE: list[tuple[float, float]] = [
    (28.050, 41.060), (28.140, 41.055), (28.245, 41.068), (28.360, 41.045),
    (28.470, 41.015), (28.565, 41.018), (28.605, 40.985), (28.655, 40.962),
    (28.720, 40.968), (28.770, 40.978), (28.820, 40.960), (28.885, 40.972),
    (28.925, 40.990), (28.960, 41.000), (28.986, 41.006),
    (28.988, 41.016), (28.972, 41.018), (28.959, 41.024), (28.947, 41.034),
    (28.938, 41.045), (28.946, 41.053),
    (28.949, 41.042), (28.962, 41.031), (28.976, 41.022),
    (28.993, 41.034), (29.007, 41.042), (29.027, 41.047), (29.039, 41.062),
    (29.046, 41.077), (29.056, 41.086), (29.057, 41.106), (29.069, 41.122),
    (29.058, 41.140), (29.047, 41.160), (29.065, 41.175), (29.085, 41.195),
    (29.113, 41.235),
    (29.040, 41.252), (28.955, 41.268), (28.865, 41.298), (28.760, 41.325),
    (28.640, 41.345), (28.500, 41.405), (28.340, 41.460), (28.200, 41.430),
    (28.080, 41.320), (28.020, 41.190), (28.050, 41.060),
]

ASIA_COASTLINE: list[tuple[float, float]] = [
    (29.155, 41.219), (29.092, 41.175), (29.091, 41.134), (29.094, 41.116),
    (29.067, 41.098), (29.066, 41.081), (29.054, 41.064), (29.051, 41.049),
    (29.035, 41.038), (29.013, 41.026), (29.010, 41.007), (29.018, 40.995),
    (29.022, 40.979),
    (29.035, 40.967), (29.062, 40.961), (29.095, 40.952), (29.132, 40.922),
    (29.188, 40.888), (29.240, 40.872), (29.285, 40.835), (29.315, 40.812),
    (29.405, 40.840), (29.430, 40.935), (29.520, 40.985), (29.660, 41.015),
    (29.830, 41.055), (29.895, 41.135),
    (29.780, 41.150), (29.615, 41.180), (29.440, 41.195), (29.265, 41.228),
    (29.155, 41.219),
]

ADALAR_POLYGON_COORDS: list[tuple[float, float]] = [
    (29.104, 40.876), (29.118, 40.882), (29.138, 40.878), (29.144, 40.863),
    (29.135, 40.846), (29.116, 40.844), (29.102, 40.858), (29.104, 40.876),
]

# All 39 official Istanbul districts with 2024/2025 TÜİK populations & real centroids
ISTANBUL_DISTRICTS: list[dict[str, Any]] = [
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

BASE_INFRA_NODES: list[tuple[Any, ...]] = [
    ("water", "dam", "Ömerli Barajı", "cekmekoy", "warning", 29.355, 41.062, {"fill_pct": 64.2, "capacity_mcm": 235.4}),
    ("water", "dam", "Terkos (Durusu) Barajı", "arnavutkoy", "operational", 28.615, 41.325, {"fill_pct": 71.8, "capacity_mcm": 162.2}),
    ("water", "dam", "Büyükçekmece Barajı", "buyukcekmece", "operational", 28.560, 41.055, {"fill_pct": 62.5, "capacity_mcm": 148.9}),
    ("water", "dam", "Darlık Barajı", "sile", "operational", 29.560, 41.105, {"fill_pct": 74.1, "capacity_mcm": 107.5}),
    ("water", "dam", "Alibeyköy Barajı", "eyupsultan", "operational", 28.918, 41.102, {"fill_pct": 58.6, "capacity_mcm": 34.1}),
    ("water", "treatment_plant", "Kağıthane İSKİ Arıtma Tesisi", "kagithane", "operational", 28.965, 41.088, {"flow_m3_day": 720000}),
    ("water", "pump_station", "Kadıköy İSKİ Terfi Merkezi", "kadikoy", "operational", 29.051, 40.985, {"pressure_bar": 4.2}),
    ("water", "pump_station", "Fatih İSKİ Dağıtım İstasyonu", "fatih", "operational", 28.944, 41.016, {"pressure_bar": 3.9}),
    ("energy", "substation", "Ümraniye 380kV Trafo Merkezi", "umraniye", "operational", 29.132, 41.030, {"load_mw": 485, "capacity_mw": 620}),
    ("energy", "substation", "Beşiktaş 154kV Trafo Merkezi", "besiktas", "warning", 29.014, 41.068, {"load_mw": 214, "capacity_mw": 240}),
    ("energy", "substation", "Kadıköy Göztepe 154kV TM", "kadikoy", "operational", 29.066, 40.980, {"load_mw": 196, "capacity_mw": 250}),
    ("energy", "substation", "Fatih Davutpaşa 154kV TM", "fatih", "operational", 28.926, 41.014, {"load_mw": 182, "capacity_mw": 240}),
    ("traffic", "junction", "15 Temmuz Şehitler Köprüsü Batı", "besiktas", "warning", 29.032, 41.046, {"speed_kmh": 24, "flow_vph": 8420}),
    ("traffic", "junction", "D-100 Kadıköy Uzunçayır Kavşağı", "kadikoy", "warning", 29.055, 40.998, {"speed_kmh": 21, "flow_vph": 7910}),
    ("traffic", "junction", "Fatih Aksaray Meydanı", "fatih", "operational", 28.952, 41.006, {"speed_kmh": 29, "flow_vph": 5120}),
]

BASE_INFRA_EDGES: list[tuple[Any, ...]] = [
    ("water", "transmission_main", "Ömerli – Kadıköy İsale Hattı", "Ömerli Barajı", "Kadıköy İSKİ Terfi Merkezi", 420000.0, 345000.0, "operational", [(29.355, 41.062), (29.210, 41.022), (29.110, 40.996), (29.051, 40.985)]),
    ("water", "transmission_main", "Terkos – Kağıthane Ana İsale", "Terkos (Durusu) Barajı", "Kağıthane İSKİ Arıtma Tesisi", 680000.0, 560000.0, "operational", [(28.615, 41.325), (28.780, 41.210), (28.895, 41.135), (28.965, 41.088)]),
    ("water", "transmission_main", "Kağıthane – Fatih Haliç Geçişi", "Kağıthane İSKİ Arıtma Tesisi", "Fatih İSKİ Dağıtım İstasyonu", 310000.0, 268000.0, "operational", [(28.965, 41.088), (28.955, 41.045), (28.944, 41.016)]),
    ("energy", "hv_line", "Boğaziçi 380kV Enterkonnekte Hattı", "Ümraniye 380kV Trafo Merkezi", "Beşiktaş 154kV Trafo Merkezi", 500.0, 438.0, "warning", [(29.132, 41.030), (29.072, 41.052), (29.014, 41.068)]),
    ("energy", "hv_line", "Ümraniye – Kadıköy 154kV Ring", "Ümraniye 380kV Trafo Merkezi", "Kadıköy Göztepe 154kV TM", 280.0, 212.0, "operational", [(29.132, 41.030), (29.104, 41.002), (29.066, 40.980)]),
    ("traffic", "arterial", "D-100 Boğaziçi – Uzunçayır Koridoru", "15 Temmuz Şehitler Köprüsü Batı", "D-100 Kadıköy Uzunçayır Kavşağı", 100.0, 82.0, "warning", [(29.032, 41.046), (29.044, 41.028), (29.051, 41.010), (29.055, 40.998)]),
]

ISTANBUL_INITIAL_ALERTS: list[dict[str, Any]] = [
    {
        "severity": "warning",
        "domain": "water",
        "title": "Ömerli Barajı Seviye İzleme",
        "message": "Ömerli Barajı doluluk oranı %64.2 seviyesinde. Anadolu Yakası ana isale basıncı optimize ediliyor.",
        "district": "Çekmeköy / Anadolu Yakası",
        "affected_summary": {"reservoir": "Ömerli Barajı", "fill_pct": 64.2, "daily_draw_m3": 980000},
        "minutes_ago": 42,
    },
    {
        "severity": "warning",
        "domain": "traffic",
        "title": "D-100 Kadıköy Uzunçayır Yoğunluk Artışı",
        "message": "Uzunçayır – 15 Temmuz Şehitler Köprüsü yönünde ortalama hız 21 km/s seviyesine geriledi.",
        "district": "Kadıköy",
        "affected_summary": {"corridor": "D-100", "avg_speed_kmh": 21, "delay_min": 18},
        "minutes_ago": 19,
    },
    {
        "severity": "critical",
        "domain": "energy",
        "title": "Beşiktaş 154kV Trafo Pik Yük Uyarısı",
        "message": "Beşiktaş – Levent hattı trafo yükü %89.2 seviyesine ulaştı. Yedek fider dengelemesi öneriliyor.",
        "district": "Beşiktaş",
        "affected_summary": {"substation": "Beşiktaş 154kV TM", "load_pct": 89.2, "load_mw": 214},
        "minutes_ago": 11,
    },
    {
        "severity": "info",
        "domain": "health",
        "title": "Fatih Acil Servis Yoğunluğu",
        "message": "Çapa ve Haseki acil servis doluluk oranı %82 üzerine çıktı. 112 yönlendirme dengeleniyor.",
        "district": "Fatih",
        "affected_summary": {"hospitals": ["Çapa Tıp", "Haseki EAH"], "er_occupancy_pct": 82.4},
        "minutes_ago": 6,
    },
]

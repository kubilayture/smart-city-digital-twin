"""Idempotent seeder for Istanbul pilot district street meshes (Kadıköy, Beşiktaş, Fatih)
and major Istanbul rail/BRT transit corridors for the İBB Mobilite Traffic Digital Twin.
"""

from __future__ import annotations

import logging
import math
from typing import Any

from geoalchemy2.shape import from_shape
from shapely.geometry import LineString, Point
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models import District, InfraEdge, InfraNode

logger = logging.getLogger(__name__)

PILOT_TRAFFIC_NODE_TYPES = ("intersection", "interchange", "hub")
PILOT_TRAFFIC_EDGE_TYPES = ("highway", "arterial", "collector", "local")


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


def _polyline_length_km(coords: list[tuple[float, float]]) -> float:
    if len(coords) < 2:
        return 0.35
    total = 0.0
    for i in range(len(coords) - 1):
        total += _haversine_km(coords[i], coords[i + 1])
    return round(max(0.15, total), 3)


# ---------------------------------------------------------------------------
# Major Istanbul Transit Corridors (Metro, Marmaray, Metrobüs, Tramvay)
# ---------------------------------------------------------------------------
ISTANBUL_TRANSIT_LINES: list[dict[str, Any]] = [
    {
        "id": "ist_m2",
        "code": "M2",
        "name": "M2 Yenikapı – Hacıosman Metrosu",
        "mode": "metro",
        "line_type": "metro",
        "color": "#00a651",
        "daily_riders": 524000,
        "daily_ridership": 524000,
        "station_count": 16,
        "status": "operational",
        "districts_served": ["fatih", "beyoglu", "sisli", "besiktas", "sariyer"],
        "coordinates": [
            [28.9518, 41.0052],  # Yenikapı
            [28.9585, 41.0110],  # Vezneciler
            [28.9635, 41.0225],  # Haliç
            [28.9725, 41.0282],  # Şişhane
            [28.9852, 41.0369],  # Taksim
            [28.9878, 41.0525],  # Osmanbey
            [28.9922, 41.0635],  # Şişli-Mecidiyeköy
            [29.0118, 41.0695],  # Gayrettepe
            [29.0132, 41.0785],  # Levent
            [29.0072, 41.0862],  # 4. Levent
            [29.0038, 41.0955],  # Sanayi Mahallesi
            [29.0205, 41.1065],  # İTÜ-Ayazağa
            [29.0245, 41.1165],  # Atatürk Oto Sanayi
            [29.0268, 41.1268],  # Darüşşafaka
            [29.0338, 41.1408],  # Hacıosman
        ],
    },
    {
        "id": "ist_m4",
        "code": "M4",
        "name": "M4 Kadıköy – Sabiha Gökçen Havalimanı Metrosu",
        "mode": "metro",
        "line_type": "metro",
        "color": "#e4007f",
        "daily_riders": 398000,
        "daily_ridership": 398000,
        "station_count": 23,
        "status": "operational",
        "districts_served": ["kadikoy", "uskudar", "atasehir", "maltepe", "kartal", "pendik"],
        "coordinates": [
            [29.0235, 40.9908],  # Kadıköy
            [29.0308, 40.9965],  # Ayrılık Çeşmesi
            [29.0445, 41.0022],  # Acıbadem
            [29.0608, 40.9985],  # Ünalan
            [29.0725, 40.9942],  # Göztepe
            [29.0895, 40.9845],  # Yenisahra
            [29.0985, 40.9758],  # Kozyatağı
            [29.1065, 40.9648],  # Bostancı
            [29.1242, 40.9488],  # Küçükyalı
            [29.1405, 40.9355],  # Maltepe
            [29.1905, 40.9052],  # Kartal
            [29.2425, 40.8885],  # Pendik
            [29.3088, 40.8988],  # Sabiha Gökçen
        ],
    },
    {
        "id": "ist_marmaray",
        "code": "Marmaray",
        "name": "Marmaray Halkalı – Gebze Banliyö Hattı",
        "mode": "marmaray",
        "line_type": "commuter_rail",
        "color": "#0072bc",
        "daily_riders": 642000,
        "daily_ridership": 642000,
        "station_count": 43,
        "status": "operational",
        "districts_served": [
            "kucukcekmece",
            "bakirkoy",
            "zeytinburnu",
            "fatih",
            "uskudar",
            "kadikoy",
            "maltepe",
            "kartal",
            "pendik",
            "tuzla",
        ],
        "coordinates": [
            [28.7652, 41.0165],  # Halkalı
            [28.7745, 40.9912],  # Küçükçekmece
            [28.7985, 40.9718],  # Florya
            [28.8732, 40.9802],  # Bakırköy
            [28.9038, 40.9862],  # Zeytinburnu
            [28.9185, 40.9922],  # Kazlıçeşme
            [28.9522, 41.0042],  # Yenikapı
            [28.9765, 41.0145],  # Sirkeci
            [29.0155, 41.0262],  # Üsküdar
            [29.0305, 40.9962],  # Ayrılık Çeşmesi
            [29.0385, 40.9905],  # Söğütlüçeşme
            [29.0495, 40.9812],  # Feneryolu
            [29.0628, 40.9762],  # Göztepe
            [29.0755, 40.9715],  # Erenköy
            [29.0838, 40.9672],  # Suadiye
            [29.0955, 40.9542],  # Bostancı
            [29.1342, 40.9235],  # Maltepe
            [29.1885, 40.8895],  # Kartal
            [29.2338, 40.8788],  # Pendik
            [29.3620, 40.8180],  # Tuzla / Gebze yaklaşım
        ],
    },
    {
        "id": "ist_metrobus",
        "code": "Metrobüs",
        "name": "Metrobüs Avcılar – Söğütlüçeşme (BRT)",
        "mode": "metrobus",
        "line_type": "brt",
        "color": "#f59e0b",
        "daily_riders": 945000,
        "daily_ridership": 945000,
        "station_count": 44,
        "status": "operational",
        "districts_served": [
            "avcilar",
            "kucukcekmece",
            "bahcelievler",
            "bakirkoy",
            "zeytinburnu",
            "fatih",
            "eyupsultan",
            "sisli",
            "besiktas",
            "uskudar",
            "kadikoy",
        ],
        "coordinates": [
            [28.7225, 40.9812],  # Avcılar
            [28.7718, 40.9935],  # Küçükçekmece
            [28.8315, 40.9942],  # Yenibosna
            [28.8475, 40.9978],  # Şirinevler
            [28.8735, 40.9998],  # İncirli
            [28.9145, 41.0152],  # Cevizlibağ
            [28.9228, 41.0185],  # Topkapı
            [28.9348, 41.0315],  # Edirnekapı
            [28.9472, 41.0452],  # Halıcıoğlu
            [28.9628, 41.0558],  # Okmeydanı
            [28.9935, 41.0668],  # Mecidiyeköy
            [29.0132, 41.0672],  # Zincirlikuyu
            [29.0338, 41.0458],  # 15 Temmuz Şehitler Köprüsü
            [29.0485, 41.0218],  # Altunizade
            [29.0512, 41.0068],  # Acıbadem
            [29.0548, 40.9975],  # Uzunçayır
            [29.0485, 40.9935],  # Fikirtepe
            [29.0378, 40.9908],  # Söğütlüçeşme
        ],
    },
    {
        "id": "ist_t1",
        "code": "T1",
        "name": "T1 Kabataş – Bağcılar Tramvay Hattı",
        "mode": "tram",
        "line_type": "tram",
        "color": "#0ea5e9",
        "daily_riders": 388000,
        "daily_ridership": 388000,
        "station_count": 31,
        "status": "operational",
        "districts_served": ["beyoglu", "fatih", "zeytinburnu", "gungoren", "bagcilar"],
        "coordinates": [
            [28.9922, 41.0345],  # Kabataş
            [28.9882, 41.0308],  # Fındıklı
            [28.9812, 41.0258],  # Tophane
            [28.9752, 41.0225],  # Karaköy
            [28.9718, 41.0172],  # Eminönü
            [28.9765, 41.0138],  # Sirkeci
            [28.9782, 41.0108],  # Gülhane
            [28.9762, 41.0065],  # Sultanahmet
            [28.9715, 41.0085],  # Çemberlitaş
            [28.9648, 41.0102],  # Beyazıt
            [28.9585, 41.0098],  # Laleli
            [28.9522, 41.0088],  # Aksaray
            [28.9465, 41.0088],  # Yusufpaşa
            [28.9422, 41.0098],  # Haseki
            [28.9388, 41.0112],  # Fındıkzade
            [28.9338, 41.0132],  # Çapa-Şehremini
            [28.9278, 41.0155],  # Pazartekke
            [28.9232, 41.0185],  # Topkapı
            [28.9142, 41.0158],  # Cevizlibağ
            [28.8915, 41.0128],  # Zeytinburnu
            [28.8565, 41.0345],  # Bağcılar
        ],
    },
    {
        "id": "ist_m7",
        "code": "M7",
        "name": "M7 Yıldız – Mahmutbey Metrosu",
        "mode": "metro",
        "line_type": "metro",
        "color": "#ec4899",
        "daily_riders": 265000,
        "daily_ridership": 265000,
        "station_count": 17,
        "status": "operational",
        "districts_served": ["besiktas", "sisli", "kagithane", "eyupsultan", "gaziosmanpasa", "esenler", "bagcilar"],
        "coordinates": [
            [29.0095, 41.0518],  # Yıldız
            [29.0022, 41.0598],  # Fulya
            [28.9925, 41.0642],  # Mecidiyeköy
            [28.9818, 41.0702],  # Çağlayan
            [28.9722, 41.0772],  # Kağıthane
            [28.9615, 41.0792],  # Nurtepe
            [28.9465, 41.0785],  # Alibeyköy
            [28.9285, 41.0772],  # Yeşilpınar
            [28.8925, 41.0725],  # Karadeniz Mahallesi
            [28.8675, 41.0672],  # Tekstilkent
            [28.8312, 41.0548],  # Mahmutbey
        ],
    },
    {
        "id": "ist_m1",
        "code": "M1A/B",
        "name": "M1A/B Yenikapı – Kirazlı / Atatürk Havalimanı Metrosu",
        "mode": "metro",
        "line_type": "metro",
        "color": "#dc2626",
        "daily_riders": 438000,
        "daily_ridership": 438000,
        "station_count": 23,
        "status": "operational",
        "districts_served": [
            "fatih",
            "bayrampasa",
            "esenler",
            "gungoren",
            "bagcilar",
            "bahcelievler",
            "bakirkoy",
        ],
        "coordinates": [
            [28.9518, 41.0052],  # Yenikapı
            [28.9475, 41.0118],  # Aksaray
            [28.9388, 41.0165],  # Emniyet-Fatih
            [28.9285, 41.0235],  # Topkapı-Ulubatlı
            [28.9125, 41.0345],  # Bayrampaşa-Maltepe
            [28.8955, 41.0418],  # Otogar
            [28.8868, 41.0315],  # Davutpaşa-YTÜ
            [28.8845, 41.0095],  # Merter
            [28.8732, 40.9965],  # Bakırköy-İncirli
            [28.8615, 40.9942],  # Bahçelievler
            [28.8475, 40.9922],  # Ataköy-Şirinevler
            [28.8315, 40.9938],  # Yenibosna
            [28.8185, 40.9815],  # Atatürk Havalimanı
        ],
    },
    {
        "id": "ist_m3",
        "code": "M3",
        "name": "M3 Bakırköy Sahil – Kayaşehir Merkez Metrosu",
        "mode": "metro",
        "line_type": "metro",
        "color": "#0284c7",
        "daily_riders": 218000,
        "daily_ridership": 218000,
        "station_count": 19,
        "status": "operational",
        "districts_served": ["bakirkoy", "bahcelievler", "gungoren", "bagcilar", "basaksehir"],
        "coordinates": [
            [28.8732, 40.9765],  # Bakırköy Sahil
            [28.8735, 40.9965],  # İncirli
            [28.8685, 41.0085],  # Haznedar
            [28.8595, 41.0218],  # Yıldıztepe
            [28.8435, 41.0342],  # Kirazlı
            [28.8312, 41.0548],  # Mahmutbey
            [28.8165, 41.0645],  # İSTOÇ
            [28.8035, 41.0732],  # İkitelli Sanayi
            [28.8012, 41.0938],  # Başak Konutları
            [28.8018, 41.1065],  # Metrokent
            [28.7748, 41.1082],  # Şehir Hastanesi (Çam ve Sakura)
            [28.7428, 41.1195],  # Kayaşehir Merkez
        ],
    },
    {
        "id": "ist_m5",
        "code": "M5",
        "name": "M5 Üsküdar – Samandıra Merkez Metrosu",
        "mode": "metro",
        "line_type": "metro",
        "color": "#7c3aed",
        "daily_riders": 312000,
        "daily_ridership": 312000,
        "station_count": 20,
        "status": "operational",
        "districts_served": ["uskudar", "umraniye", "cekmekoy", "sancaktepe"],
        "coordinates": [
            [29.0155, 41.0262],  # Üsküdar
            [29.0295, 41.0245],  # Fıstıkağacı
            [29.0385, 41.0225],  # Bağlarbaşı
            [29.0485, 41.0218],  # Altunizade
            [29.0635, 41.0215],  # Kısıklı
            [29.0785, 41.0192],  # Bulgurlu
            [29.0945, 41.0248],  # Ümraniye
            [29.1042, 41.0258],  # Çarşı
            [29.1225, 41.0255],  # Yamanevler
            [29.1365, 41.0248],  # Ihlamurkuyu
            [29.1635, 41.0185],  # Dudullu
            [29.1885, 41.0162],  # Çekmeköy
            [29.2125, 41.0085],  # Sarıgazi
            [29.2285, 41.0025],  # Sancaktepe
            [29.2425, 40.9922],  # Samandıra Merkez
        ],
    },
    {
        "id": "ist_m8",
        "code": "M8",
        "name": "M8 Bostancı – Parseller Metrosu",
        "mode": "metro",
        "line_type": "metro",
        "color": "#2563eb",
        "daily_riders": 146000,
        "daily_ridership": 146000,
        "station_count": 13,
        "status": "operational",
        "districts_served": ["kadikoy", "atasehir", "umraniye"],
        "coordinates": [
            [29.0955, 40.9538],  # Bostancı
            [29.0965, 40.9628],  # Emin Ali Paşa
            [29.0978, 40.9748],  # Kozyatağı
            [29.1112, 40.9805],  # Küçükbakkalköy
            [29.1165, 40.9845],  # İçerenköy
            [29.1342, 40.9895],  # Kayışdağı
            [29.1465, 40.9975],  # Mevlana
            [29.1585, 41.0055],  # İMES
            [29.1628, 41.0185],  # Dudullu
            [29.1525, 41.0315],  # Parseller
        ],
    },
    {
        "id": "ist_m9",
        "code": "M9",
        "name": "M9 Ataköy – Olimpiyat Metrosu",
        "mode": "metro",
        "line_type": "metro",
        "color": "#eab308",
        "daily_riders": 134000,
        "daily_ridership": 134000,
        "station_count": 14,
        "status": "operational",
        "districts_served": ["bakirkoy", "bahcelievler", "kucukcekmece", "bagcilar", "basaksehir"],
        "coordinates": [
            [28.8548, 40.9798],  # Ataköy
            [28.8315, 40.9938],  # Yenibosna
            [28.8225, 41.0025],  # Çobançeşme
            [28.8185, 41.0165],  # Doğu Sanayi
            [28.8142, 41.0288],  # Mimar Sinan
            [28.8085, 41.0415],  # Halkalı Caddesi
            [28.8055, 41.0535],  # Atatürk Mahallesi
            [28.8035, 41.0642],  # Masko
            [28.8035, 41.0732],  # İkitelli Sanayi
            [28.7865, 41.0762],  # Ziya Gökalp
            [28.7685, 41.0785],  # Olimpiyat
        ],
    },
    {
        "id": "ist_m11",
        "code": "M11",
        "name": "M11 Gayrettepe – İstanbul Havalimanı Metrosu",
        "mode": "metro",
        "line_type": "metro",
        "color": "#9333ea",
        "daily_riders": 168000,
        "daily_ridership": 168000,
        "station_count": 10,
        "status": "operational",
        "districts_served": ["besiktas", "sisli", "kagithane", "eyupsultan", "arnavutkoy"],
        "coordinates": [
            [29.0118, 41.0695],  # Gayrettepe
            [28.9722, 41.0772],  # Kağıthane
            [28.9525, 41.1065],  # Hasdal
            [28.9185, 41.1585],  # Kemerburgaz
            [28.8845, 41.1825],  # Göktürk
            [28.8155, 41.2245],  # İhsaniye
            [28.7425, 41.2615],  # İstanbul Havalimanı
            [28.7285, 41.2385],  # Kargo Terminali
            [28.7385, 41.1862],  # Arnavutköy Hastane
        ],
    },
]


# ---------------------------------------------------------------------------
# Detailed Interconnected Real-Street Road Networks for 3 Pilot Districts
# ---------------------------------------------------------------------------
# Node tuple: (code, node_type, name, neighborhood, lng, lat)
# Edge tuple: (code, road_class, road_name, neighborhood, src_code, dst_code,
#              lanes, capacity_vph, base_flow_vph, free_flow_speed_kmh, waypoints)

PILOT_TRAFFIC_NETWORKS: dict[str, dict[str, Any]] = {
    # =======================================================================
    # 1. KADIKÖY (18 intersections, 30 multi-vertex road segments)
    # =======================================================================
    "kadikoy": {
        "nodes": [
            ("kdk_t_rihtim", "hub", "Kadıköy Rıhtım Meydanı Kavşağı", "Rasimpaşa", 29.0235, 40.9918),
            ("kdk_t_altiyol", "intersection", "Altıyol Boğa Kavşağı", "Osmanağa (Moda)", 29.0292, 40.9905),
            ("kdk_t_moda", "intersection", "Moda Caddesi – Şifa Kavşağı", "Caferağa", 29.0256, 40.9822),
            ("kdk_t_sogutlu", "hub", "Söğütlüçeşme Metrobüs Kavşağı", "Osmanağa (Moda)", 29.0378, 40.9912),
            ("kdk_t_acibadem", "intersection", "Acıbadem Caddesi Kavşağı", "Acıbadem", 29.0428, 41.0012),
            ("kdk_t_uzuncayir", "interchange", "D-100 Uzunçayır Kavşağı", "Acıbadem", 29.0518, 40.9988),
            ("kdk_t_hasanpasa", "intersection", "Hasanpaşa – Kurbağalıdere Kavşağı", "Osmanağa (Moda)", 29.0445, 40.9922),
            ("kdk_t_kiziltoprak", "intersection", "Kızıltoprak – Zühtüpaşa Kavşağı", "Fenerbahçe", 29.0425, 40.9840),
            ("kdk_t_kalamis", "intersection", "Kalamış – Fener Sahil Kavşağı", "Fenerbahçe", 29.0412, 40.9742),
            ("kdk_t_ziverbey", "intersection", "Ziverbey – F.K. Gökay Kavşağı", "Göztepe", 29.0505, 40.9862),
            ("kdk_t_goztepe_d100", "interchange", "D-100 Göztepe Köprülü Kavşağı", "Göztepe", 29.0642, 40.9905),
            ("kdk_t_goztepe_mny", "intersection", "Göztepe Minibüs Yolu – Tütüncü Kavşağı", "Göztepe", 29.0612, 40.9810),
            ("kdk_t_goztepe_bgd", "intersection", "Göztepe Parkı – Bağdat Cad. Kavşağı", "Caddebostan", 29.0585, 40.9722),
            ("kdk_t_caddebostan", "intersection", "Caddebostan Sahil – C. Topuzlu Kavşağı", "Caddebostan", 29.0618, 40.9652),
            ("kdk_t_suadiye_bgd", "intersection", "Suadiye – Bağdat Cad. Kavşağı", "Suadiye", 29.0785, 40.9642),
            ("kdk_t_suadiye_sahil", "intersection", "Suadiye Sahil – Plaj Yolu Kavşağı", "Suadiye", 29.0762, 40.9585),
            ("kdk_t_kozyatagi_d100", "interchange", "D-100 Kozyatağı Kavşağı", "Kozyatağı", 29.0942, 40.9765),
            ("kdk_t_bostanci", "hub", "Bostancı Köprüsü – Sahil Kavşağı", "Bostancı", 29.0925, 40.9615),
        ],
        "edges": [
            # Highway D-100 corridor (4 lanes)
            ("kdk_r_01", "highway", "D-100 Karayolu (Uzunçayır-Göztepe)", "Göztepe", "kdk_t_uzuncayir", "kdk_t_goztepe_d100", 4, 5200.0, 3850.0, 85.0, [(29.0562, 40.9962), (29.0604, 40.9932)]),
            ("kdk_r_02", "highway", "D-100 (Göztepe-Kozyatağı)", "Kozyatağı", "kdk_t_goztepe_d100", "kdk_t_kozyatagi_d100", 4, 5200.0, 3720.0, 85.0, [(29.0745, 40.9862), (29.0848, 40.9812)]),
            # Bağdat Caddesi primary arterial (3 lanes)
            ("kdk_r_03", "arterial", "Bağdat Caddesi (Kızıltoprak-Göztepe)", "Fenerbahçe", "kdk_t_kiziltoprak", "kdk_t_goztepe_bgd", 3, 3000.0, 2320.0, 55.0, [(29.0472, 40.9802), (29.0528, 40.9762)]),
            ("kdk_r_04", "arterial", "Bağdat Caddesi (Göztepe-Suadiye)", "Caddebostan", "kdk_t_goztepe_bgd", "kdk_t_suadiye_bgd", 3, 3000.0, 2240.0, 55.0, [(29.0652, 40.9694), (29.0720, 40.9668)]),
            ("kdk_r_05", "arterial", "Bağdat Caddesi (Suadiye-Bostancı)", "Suadiye", "kdk_t_suadiye_bgd", "kdk_t_bostanci", 3, 2900.0, 2080.0, 55.0, [(29.0856, 40.9628)]),
            # Parallel Minibüs Yolu / Fahrettin Kerim Gökay & Şemsettin Günaltay (3 lanes)
            ("kdk_r_06", "arterial", "Fahrettin Kerim Gökay Caddesi (Minibüs Yolu)", "Göztepe", "kdk_t_ziverbey", "kdk_t_goztepe_mny", 3, 2950.0, 2180.0, 55.0, [(29.0558, 40.9836)]),
            ("kdk_r_07", "arterial", "Şemsettin Günaltay Caddesi", "Suadiye", "kdk_t_goztepe_mny", "kdk_t_bostanci", 3, 2850.0, 2020.0, 55.0, [(29.0715, 40.9742), (29.0825, 40.9675)]),
            ("kdk_r_08", "arterial", "İnönü Caddesi (Kozyatağı)", "Kozyatağı", "kdk_t_goztepe_mny", "kdk_t_kozyatagi_d100", 3, 2800.0, 1940.0, 55.0, [(29.0732, 40.9798), (29.0842, 40.9782)]),
            # Coastal Parallel Corridor: Cemil Topuzlu & Kalamış Fener
            ("kdk_r_09", "collector", "Kalamış Fener Caddesi", "Fenerbahçe", "kdk_t_moda", "kdk_t_kalamis", 2, 1450.0, 880.0, 45.0, [(29.0315, 40.9775), (29.0368, 40.9748)]),
            ("kdk_r_10", "arterial", "Cemil Topuzlu (Sahil) Caddesi", "Caddebostan", "kdk_t_kalamis", "kdk_t_caddebostan", 2, 1850.0, 1260.0, 50.0, [(29.0482, 40.9708), (29.0552, 40.9678)]),
            ("kdk_r_11", "collector", "Cemil Topuzlu (Caddebostan-Suadiye Sahil)", "Suadiye", "kdk_t_caddebostan", "kdk_t_suadiye_sahil", 2, 1550.0, 990.0, 45.0, [(29.0692, 40.9618)]),
            ("kdk_r_12", "arterial", "Bostancı Sahil Yolu", "Bostancı", "kdk_t_suadiye_sahil", "kdk_t_bostanci", 2, 1900.0, 1220.0, 50.0, [(29.0848, 40.9592)]),
            # Kadıköy Center Hub: Rıhtım, Söğütlüçeşme, Moda, Bahariye, Acıbadem
            ("kdk_r_13", "arterial", "Rıhtım Caddesi", "Rasimpaşa", "kdk_t_rihtim", "kdk_t_altiyol", 3, 2700.0, 1880.0, 50.0, [(29.0262, 40.9912)]),
            ("kdk_r_14", "collector", "Moda Caddesi", "Caferağa", "kdk_t_rihtim", "kdk_t_moda", 2, 1350.0, 790.0, 40.0, [(29.0238, 40.9868)]),
            ("kdk_r_15", "collector", "Bahariye Caddesi", "Caferağa", "kdk_t_altiyol", "kdk_t_moda", 2, 1300.0, 760.0, 40.0, [(29.0276, 40.9864)]),
            ("kdk_r_16", "arterial", "Söğütlüçeşme Caddesi", "Osmanağa (Moda)", "kdk_t_altiyol", "kdk_t_sogutlu", 3, 2750.0, 1960.0, 50.0, [(29.0335, 40.9909)]),
            ("kdk_r_17", "arterial", "Acıbadem Caddesi", "Acıbadem", "kdk_t_rihtim", "kdk_t_acibadem", 2, 2000.0, 1360.0, 50.0, [(29.0308, 40.9968), (29.0368, 40.9995)]),
            ("kdk_r_18", "arterial", "Acıbadem – Uzunçayır Bağlantısı", "Acıbadem", "kdk_t_acibadem", "kdk_t_uzuncayir", 2, 2100.0, 1420.0, 55.0, [(29.0472, 41.0002)]),
            # Kurbağalıdere, Hasanpaşa, Taşköprü & Kızıltoprak links
            ("kdk_r_19", "arterial", "Hasanpaşa Kurbağalıdere Caddesi", "Osmanağa (Moda)", "kdk_t_sogutlu", "kdk_t_hasanpasa", 2, 1950.0, 1340.0, 50.0, [(29.0412, 40.9918)]),
            ("kdk_r_20", "arterial", "Hasanpaşa – Uzunçayır Bağlantısı", "Acıbadem", "kdk_t_hasanpasa", "kdk_t_uzuncayir", 2, 2100.0, 1480.0, 50.0, [(29.0482, 40.9955)]),
            ("kdk_r_21", "collector", "Taşköprü Caddesi", "Göztepe", "kdk_t_hasanpasa", "kdk_t_ziverbey", 2, 1500.0, 960.0, 45.0, [(29.0476, 40.9892)]),
            ("kdk_r_22", "arterial", "Recep Peker – Kızıltoprak Caddesi", "Fenerbahçe", "kdk_t_sogutlu", "kdk_t_kiziltoprak", 3, 2700.0, 1890.0, 50.0, [(29.0402, 40.9876)]),
            # Cross-connectors between D-100, Minibüs Yolu, Bağdat Cad. & Sahil
            ("kdk_r_23", "collector", "Kızıltoprak – Ziverbey Bağlantısı", "Fenerbahçe", "kdk_t_kiziltoprak", "kdk_t_ziverbey", 2, 1450.0, 890.0, 45.0, [(29.0465, 40.9852)]),
            ("kdk_r_24", "collector", "Fener Kalamış Bağlantısı", "Fenerbahçe", "kdk_t_kiziltoprak", "kdk_t_kalamis", 2, 1400.0, 860.0, 40.0, [(29.0418, 40.9792)]),
            ("kdk_r_25", "collector", "Tütüncü Mehmet Efendi Caddesi (Kuzey)", "Göztepe", "kdk_t_goztepe_d100", "kdk_t_goztepe_mny", 2, 1600.0, 1080.0, 45.0, [(29.0628, 40.9858)]),
            ("kdk_r_26", "collector", "Tütüncü Mehmet Efendi Caddesi", "Göztepe", "kdk_t_goztepe_mny", "kdk_t_goztepe_bgd", 2, 1500.0, 980.0, 45.0, [(29.0598, 40.9766)]),
            ("kdk_r_27", "collector", "Caddebostan İskele Caddesi", "Caddebostan", "kdk_t_goztepe_bgd", "kdk_t_caddebostan", 2, 1350.0, 820.0, 40.0, [(29.0602, 40.9686)]),
            ("kdk_r_28", "local", "Suadiye Plaj Yolu Caddesi", "Suadiye", "kdk_t_suadiye_bgd", "kdk_t_suadiye_sahil", 2, 1150.0, 680.0, 35.0, [(29.0774, 40.9614)]),
            ("kdk_r_29", "collector", "Ayşe Çavuş – Kozyatağı Bağlantısı", "Suadiye", "kdk_t_suadiye_bgd", "kdk_t_kozyatagi_d100", 2, 1550.0, 940.0, 45.0, [(29.0865, 40.9702)]),
            ("kdk_r_30", "arterial", "Prof. Dr. Ali Nihat Tarlan Caddesi", "Bostancı", "kdk_t_kozyatagi_d100", "kdk_t_bostanci", 2, 2000.0, 1350.0, 50.0, [(29.0934, 40.9690)]),
        ],
    },

    # =======================================================================
    # 2. BEŞİKTAŞ (16 intersections, 26 multi-vertex road segments)
    # =======================================================================
    "besiktas": {
        "nodes": [
            ("bsk_t_meydan", "hub", "Beşiktaş Meydanı – İskele Kavşağı", "Sinanpaşa", 29.0058, 41.0422),
            ("bsk_t_akaretler", "intersection", "Akaretler – Süleyman Seba Kavşağı", "Sinanpaşa", 29.0005, 41.0448),
            ("bsk_t_abbasaga", "intersection", "Abbasağa – Ihlamurdere Kavşağı", "Abbasağa", 29.0052, 41.0498),
            ("bsk_t_yildiz_alt", "intersection", "Yıldız – Barbaros Alt Kavşağı", "Yıldız", 29.0102, 41.0518),
            ("bsk_t_dikilitas", "intersection", "Dikilitaş – Fulya Kavşağı", "Dikilitaş", 29.0048, 41.0588),
            ("bsk_t_balmumcu", "interchange", "Balmumcu – Barbaros Üst Kavşağı", "Yıldız", 29.0138, 41.0608),
            ("bsk_t_gayrettepe", "interchange", "Gayrettepe – Zincirlikuyu Kavşağı", "Gayrettepe", 29.0128, 41.0685),
            ("bsk_t_levent", "hub", "Levent – Büyükdere Kavşağı", "Levent", 29.0138, 41.0785),
            ("bsk_t_akat", "intersection", "Akatlar – Zeytinoğlu Kavşağı", "Akat", 29.0282, 41.0858),
            ("bsk_t_etiler", "intersection", "Etiler – Nispetiye Merkez Kavşağı", "Etiler", 29.0315, 41.0802),
            ("bsk_t_ulus", "intersection", "Ulus – Adnan Saygun Kavşağı", "Ortaköy", 29.0245, 41.0682),
            ("bsk_t_ortakoy_dere", "intersection", "Ortaköy Dereboyu – Ambarlıdere Kavşağı", "Ortaköy", 29.0232, 41.0568),
            ("bsk_t_ortakoy_sahil", "hub", "Ortaköy Meydanı – Çırağan Kavşağı", "Ortaköy", 29.0268, 41.0485),
            ("bsk_t_kurucesme", "intersection", "Kuruçeşme – Muallim Naci Kavşağı", "Ortaköy", 29.0358, 41.0582),
            ("bsk_t_arnavutkoy", "intersection", "Arnavutköy – Bebek Sahil Kavşağı", "Bebek", 29.0432, 41.0682),
            ("bsk_t_bebek", "intersection", "Bebek Meydanı – Cevdetpaşa Kavşağı", "Bebek", 29.0438, 41.0772),
        ],
        "edges": [
            # Barbaros Bulvarı & Büyükdere Spine
            ("bsk_r_01", "arterial", "Barbaros Bulvarı (Alt)", "Sinanpaşa", "bsk_t_meydan", "bsk_t_yildiz_alt", 3, 3050.0, 2380.0, 55.0, [(29.0078, 41.0468)]),
            ("bsk_r_02", "arterial", "Barbaros Bulvarı (Yıldız-Balmumcu)", "Yıldız", "bsk_t_yildiz_alt", "bsk_t_balmumcu", 3, 3100.0, 2420.0, 55.0, [(29.0120, 41.0564)]),
            ("bsk_r_03", "arterial", "Barbaros Bulvarı (Üst - Balmumcu)", "Gayrettepe", "bsk_t_balmumcu", "bsk_t_gayrettepe", 3, 3200.0, 2510.0, 60.0, [(29.0135, 41.0648)]),
            ("bsk_r_04", "highway", "Büyükdere Caddesi (Levent-Gayrettepe)", "Levent", "bsk_t_gayrettepe", "bsk_t_levent", 4, 4800.0, 3550.0, 75.0, [(29.0132, 41.0736)]),
            # Western parallel streets: Ihlamurdere, Süleyman Seba, Yıldız Posta
            ("bsk_r_05", "collector", "Ihlamurdere Caddesi", "Abbasağa", "bsk_t_meydan", "bsk_t_abbasaga", 2, 1400.0, 910.0, 40.0, [(29.0055, 41.0460)]),
            ("bsk_r_06", "collector", "Ihlamurdere – Emirhan Caddesi", "Dikilitaş", "bsk_t_abbasaga", "bsk_t_dikilitas", 2, 1450.0, 940.0, 40.0, [(29.0049, 41.0542)]),
            ("bsk_r_07", "collector", "Süleyman Seba Caddesi", "Sinanpaşa", "bsk_t_meydan", "bsk_t_akaretler", 2, 1500.0, 960.0, 40.0, [(29.0032, 41.0434)]),
            ("bsk_r_08", "collector", "Süleyman Seba – Fulya Yokuşu", "Dikilitaş", "bsk_t_akaretler", "bsk_t_dikilitas", 2, 1380.0, 840.0, 40.0, [(29.0022, 41.0518)]),
            ("bsk_r_09", "local", "Nüzhetiye – Yıldız Bağlantısı", "Abbasağa", "bsk_t_abbasaga", "bsk_t_yildiz_alt", 2, 1150.0, 680.0, 35.0, [(29.0076, 41.0508)]),
            ("bsk_r_10", "collector", "Emirhan – Balmumcu Bağlantısı", "Dikilitaş", "bsk_t_dikilitas", "bsk_t_balmumcu", 2, 1450.0, 920.0, 45.0, [(29.0092, 41.0598)]),
            ("bsk_r_11", "arterial", "Yıldız Posta Caddesi", "Gayrettepe", "bsk_t_dikilitas", "bsk_t_gayrettepe", 2, 1950.0, 1360.0, 50.0, [(29.0086, 41.0638)]),
            # Eastern parallel & Bosphorus Coastal Streets
            ("bsk_r_12", "arterial", "Çırağan Caddesi", "Ortaköy", "bsk_t_meydan", "bsk_t_ortakoy_sahil", 2, 1900.0, 1380.0, 50.0, [(29.0135, 41.0442), (29.0205, 41.0462)]),
            ("bsk_r_13", "collector", "Palanga Caddesi (Yıldız-Ortaköy)", "Yıldız", "bsk_t_yildiz_alt", "bsk_t_ortakoy_dere", 2, 1400.0, 890.0, 40.0, [(29.0168, 41.0542)]),
            ("bsk_r_14", "collector", "Dereboyu Caddesi (Ortaköy)", "Ortaköy", "bsk_t_ortakoy_sahil", "bsk_t_ortakoy_dere", 2, 1450.0, 960.0, 40.0, [(29.0252, 41.0528)]),
            ("bsk_r_15", "collector", "Ambarlıdere / Ulus Yolu", "Ortaköy", "bsk_t_ortakoy_dere", "bsk_t_ulus", 2, 1500.0, 980.0, 45.0, [(29.0238, 41.0625)]),
            ("bsk_r_16", "arterial", "Levazım – Ulus Bağlantısı", "Yıldız", "bsk_t_balmumcu", "bsk_t_ulus", 2, 1900.0, 1280.0, 50.0, [(29.0192, 41.0645)]),
            ("bsk_r_17", "arterial", "Zincirlikuyu – Ulus Bağlantısı", "Gayrettepe", "bsk_t_gayrettepe", "bsk_t_ulus", 2, 2000.0, 1340.0, 50.0, [(29.0188, 41.0684)]),
            # Northern Etiler / Levent / Akat / Bebek Mesh
            ("bsk_r_18", "arterial", "Nispetiye Caddesi", "Etiler", "bsk_t_levent", "bsk_t_etiler", 3, 2750.0, 1920.0, 50.0, [(29.0226, 41.0796)]),
            ("bsk_r_19", "arterial", "Ebulula Mardin – Zeytinoğlu Caddesi", "Akat", "bsk_t_levent", "bsk_t_akat", 2, 1950.0, 1290.0, 50.0, [(29.0205, 41.0828)]),
            ("bsk_r_20", "collector", "Zeytinoğlu – Etiler Bağlantısı", "Akat", "bsk_t_akat", "bsk_t_etiler", 2, 1500.0, 910.0, 45.0, [(29.0298, 41.0830)]),
            ("bsk_r_21", "arterial", "Adnan Saygun Caddesi", "Etiler", "bsk_t_ulus", "bsk_t_etiler", 2, 1900.0, 1310.0, 50.0, [(29.0282, 41.0742)]),
            ("bsk_r_22", "arterial", "Ortaköy Sahil - Muallim Naci Caddesi", "Ortaköy", "bsk_t_ortakoy_sahil", "bsk_t_kurucesme", 2, 1850.0, 1320.0, 50.0, [(29.0315, 41.0532)]),
            ("bsk_r_23", "arterial", "Kuruçeşme – Arnavutköy Sahil Yolu", "Bebek", "bsk_t_kurucesme", "bsk_t_arnavutkoy", 2, 1800.0, 1260.0, 50.0, [(29.0396, 41.0632)]),
            ("bsk_r_24", "arterial", "Bebek Cevdetpaşa Caddesi", "Bebek", "bsk_t_arnavutkoy", "bsk_t_bebek", 2, 1750.0, 1220.0, 45.0, [(29.0436, 41.0728)]),
            ("bsk_r_25", "collector", "Etiler Tepecik Yolu", "Bebek", "bsk_t_etiler", "bsk_t_bebek", 2, 1400.0, 880.0, 40.0, [(29.0378, 41.0788)]),
            ("bsk_r_26", "local", "Ulus – Arnavutköy İniş Yolu", "Bebek", "bsk_t_ulus", "bsk_t_arnavutkoy", 2, 1150.0, 660.0, 35.0, [(29.0342, 41.0682)]),
        ],
    },

    # =======================================================================
    # 3. FATİH (16 intersections, 27 multi-vertex road segments)
    # =======================================================================
    "fatih": {
        "nodes": [
            ("fth_t_edirnekapi", "interchange", "Edirnekapı – Fevzipaşa Kavşağı", "Karagümrük", 28.9345, 41.0308),
            ("fth_t_ayvansaray", "intersection", "Ayvansaray – Haliç Sahil Kavşağı", "Balat", 28.9425, 41.0355),
            ("fth_t_balat", "intersection", "Balat – Fener Sahil Kavşağı", "Balat", 28.9512, 41.0302),
            ("fth_t_karagumruk", "intersection", "Karagümrük – Fevzipaşa Kavşağı", "Karagümrük", 28.9415, 41.0235),
            ("fth_t_unkapani", "hub", "Unkapanı – Atatürk Blv. Köprü Kavşağı", "Fener", 28.9612, 41.0222),
            ("fth_t_sarachane", "intersection", "Saraçhane – Macar Kardeşler Kavşağı", "Aksaray", 28.9548, 41.0155),
            ("fth_t_topkapi", "interchange", "Topkapı – Vatan / Millet Kavşağı", "Şehremini (Çapa)", 28.9238, 41.0185),
            ("fth_t_emniyet", "intersection", "Vatan Cad. – Emniyet / Akdeniz Kavşağı", "Şehremini (Çapa)", 28.9412, 41.0152),
            ("fth_t_capa", "intersection", "Çapa – Millet Caddesi Kavşağı", "Şehremini (Çapa)", 28.9338, 41.0122),
            ("fth_t_haseki", "intersection", "Haseki – Fındıkzade Kavşağı", "Haseki Sultan", 28.9435, 41.0088),
            ("fth_t_kmpasa", "intersection", "Kocamustafapaşa – Cerrahpaşa Meydanı", "Kocamustafapaşa", 28.9325, 41.0028),
            ("fth_t_aksaray", "hub", "Aksaray Meydanı Kavşağı", "Aksaray", 28.9522, 41.0085),
            ("fth_t_yenikapi", "hub", "Yenikapı – Kennedy Sahil Kavşağı", "Aksaray", 28.9535, 41.0012),
            ("fth_t_beyazit", "intersection", "Laleli – Beyazıt Meydanı Kavşağı", "Mesihpaşa (Laleli)", 28.9635, 41.0102),
            ("fth_t_eminonu", "hub", "Eminönü – Sirkeci Meydanı", "Rüstempaşa (Eminönü)", 28.9722, 41.0162),
            ("fth_t_sultanahmet", "intersection", "Sultanahmet – Divanyolu Kavşağı", "Cankurtaran (Sultanahmet)", 28.9768, 41.0068),
        ],
        "edges": [
            # Vatan Caddesi (Adnan Menderes Bulvarı) primary corridor
            ("fth_r_01", "arterial", "Vatan Caddesi (Adnan Menderes Blv.)", "Şehremini (Çapa)", "fth_t_topkapi", "fth_t_emniyet", 3, 3150.0, 2450.0, 60.0, [(28.9325, 41.0168)]),
            ("fth_r_02", "arterial", "Vatan Caddesi (Emniyet-Aksaray)", "Aksaray", "fth_t_emniyet", "fth_t_aksaray", 3, 3100.0, 2380.0, 55.0, [(28.9468, 41.0118)]),
            # Millet Caddesi (Turgut Özal Bulvarı) parallel arterial
            ("fth_r_03", "arterial", "Millet Caddesi (Turgut Özal Blv.)", "Şehremini (Çapa)", "fth_t_topkapi", "fth_t_capa", 3, 2750.0, 1980.0, 50.0, [(28.9288, 41.0152)]),
            ("fth_r_04", "arterial", "Millet Caddesi (Çapa-Haseki)", "Haseki Sultan", "fth_t_capa", "fth_t_haseki", 3, 2700.0, 1940.0, 50.0, [(28.9388, 41.0105)]),
            ("fth_r_05", "arterial", "Millet Caddesi (Haseki-Aksaray)", "Aksaray", "fth_t_haseki", "fth_t_aksaray", 3, 2700.0, 1960.0, 50.0, [(28.9478, 41.0086)]),
            # Fevzipaşa & Macar Kardeşler northern parallel corridor
            ("fth_r_06", "arterial", "Fevzipaşa Caddesi", "Karagümrük", "fth_t_edirnekapi", "fth_t_karagumruk", 2, 1950.0, 1380.0, 50.0, [(28.9380, 41.0272)]),
            ("fth_r_07", "arterial", "Macar Kardeşler Caddesi", "Karagümrük", "fth_t_karagumruk", "fth_t_sarachane", 2, 1900.0, 1320.0, 45.0, [(28.9482, 41.0195)]),
            ("fth_r_08", "arterial", "Topkapı – Edirnekapı Sur Yolu", "Karagümrük", "fth_t_edirnekapi", "fth_t_topkapi", 3, 2900.0, 2040.0, 60.0, [(28.9290, 41.0246)]),
            # Haliç Sahil / Ayvansaray - Balat - Ragıp Gümüşpala
            ("fth_r_09", "collector", "Ayvansaray – Edirnekapı Bağlantısı", "Balat", "fth_t_edirnekapi", "fth_t_ayvansaray", 2, 1500.0, 920.0, 45.0, [(28.9385, 41.0332)]),
            ("fth_r_10", "arterial", "Ayvansaray - Balat Caddesi", "Balat", "fth_t_ayvansaray", "fth_t_balat", 2, 1850.0, 1240.0, 50.0, [(28.9470, 41.0330)]),
            ("fth_r_11", "arterial", "Mürselpaşa – Cibali Sahil Caddesi", "Fener", "fth_t_balat", "fth_t_unkapani", 2, 1900.0, 1280.0, 50.0, [(28.9562, 41.0262)]),
            ("fth_r_12", "local", "Yavuz Selim – Balat İniş Caddesi", "Fener", "fth_t_karagumruk", "fth_t_balat", 2, 1100.0, 640.0, 35.0, [(28.9464, 41.0268)]),
            ("fth_r_13", "arterial", "Ragıp Gümüşpala / Haliç Sahil", "Rüstempaşa (Eminönü)", "fth_t_unkapani", "fth_t_eminonu", 3, 2800.0, 1960.0, 55.0, [(28.9668, 41.0192)]),
            # Atatürk Bulvarı North-South Spine
            ("fth_r_14", "arterial", "Atatürk Bulvarı (Unkapanı-Saraçhane)", "Fener", "fth_t_unkapani", "fth_t_sarachane", 3, 3000.0, 2180.0, 55.0, [(28.9580, 41.0188)]),
            ("fth_r_15", "arterial", "Atatürk Bulvarı (Unkapanı-Aksaray)", "Aksaray", "fth_t_sarachane", "fth_t_aksaray", 3, 3050.0, 2240.0, 55.0, [(28.9535, 41.0120)]),
            ("fth_r_16", "arterial", "Atatürk Bulvarı (Aksaray-Yenikapı)", "Aksaray", "fth_t_aksaray", "fth_t_yenikapi", 3, 2950.0, 2080.0, 55.0, [(28.9528, 41.0048)]),
            # Cross-connectors between Fevzipaşa, Vatan, Millet, Kocamustafapaşa
            ("fth_r_17", "collector", "Akdeniz Caddesi", "Karagümrük", "fth_t_karagumruk", "fth_t_emniyet", 2, 1450.0, 920.0, 40.0, [(28.9414, 41.0194)]),
            ("fth_r_18", "collector", "Oğuzhan – Haseki Bağlantısı", "Haseki Sultan", "fth_t_emniyet", "fth_t_haseki", 2, 1400.0, 880.0, 40.0, [(28.9424, 41.0120)]),
            ("fth_r_19", "collector", "Horhor – Saraçhane Bağlantısı", "Aksaray", "fth_t_emniyet", "fth_t_sarachane", 2, 1450.0, 910.0, 40.0, [(28.9480, 41.0154)]),
            ("fth_r_20", "collector", "Kocamustafapaşa Caddesi (Kuzey)", "Kocamustafapaşa", "fth_t_capa", "fth_t_kmpasa", 2, 1450.0, 910.0, 40.0, [(28.9332, 41.0075)]),
            ("fth_r_21", "collector", "Kocamustafapaşa Caddesi", "Kocamustafapaşa", "fth_t_haseki", "fth_t_kmpasa", 2, 1500.0, 960.0, 40.0, [(28.9380, 41.0058)]),
            # Marmara Coastal Kennedy Caddesi & Historic Peninsula (Ordu, Divanyolu)
            ("fth_r_22", "arterial", "Kennedy Caddesi (Samatya-Yenikapı)", "Kocamustafapaşa", "fth_t_kmpasa", "fth_t_yenikapi", 3, 2850.0, 1860.0, 60.0, [(28.9428, 40.9998)]),
            ("fth_r_23", "arterial", "Kennedy Caddesi (Sahil Yolu)", "Cankurtaran (Sultanahmet)", "fth_t_yenikapi", "fth_t_sultanahmet", 3, 2900.0, 1920.0, 60.0, [(28.9652, 41.0018), (28.9728, 41.0038)]),
            ("fth_r_24", "arterial", "Ordu Caddesi", "Mesihpaşa (Laleli)", "fth_t_aksaray", "fth_t_beyazit", 2, 1850.0, 1280.0, 45.0, [(28.9578, 41.0094)]),
            ("fth_r_25", "collector", "Divanyolu Caddesi", "Cankurtaran (Sultanahmet)", "fth_t_beyazit", "fth_t_sultanahmet", 2, 1400.0, 860.0, 40.0, [(28.9702, 41.0084)]),
            ("fth_r_26", "collector", "Uzunçarşı – Eminönü Bağlantısı", "Rüstempaşa (Eminönü)", "fth_t_beyazit", "fth_t_eminonu", 2, 1350.0, 820.0, 38.0, [(28.9678, 41.0132)]),
            ("fth_r_27", "collector", "Ankara – Sirkeci Sahil Caddesi", "Rüstempaşa (Eminönü)", "fth_t_eminonu", "fth_t_sultanahmet", 2, 1500.0, 940.0, 42.0, [(28.9752, 41.0115)]),
        ],
    },
}


async def seed_traffic_network(session: AsyncSession) -> bool:
    """Idempotently seed interconnected street networks for Kadıköy, Beşiktaş, and Fatih.

    Returns True if pilot traffic nodes/edges were newly created, False if already present.
    """
    existing_nodes = int(
        await session.scalar(
            select(func.count(InfraNode.id)).where(
                InfraNode.domain == "traffic",
                InfraNode.node_type.in_(PILOT_TRAFFIC_NODE_TYPES),
            )
        )
        or 0
    )

    if existing_nodes > 0:
        logger.info(
            "Traffic pilot road network seed skipped (%d pilot intersections already present).",
            existing_nodes,
        )
        return False

    logger.info("Seeding detailed İBB Mobilite street meshes for Kadıköy, Beşiktaş, and Fatih...")

    districts = (await session.scalars(select(District))).all()
    districts_by_slug = {d.slug: d for d in districts}

    nodes_by_code: dict[str, InfraNode] = {}
    coords_by_code: dict[str, tuple[float, float]] = {}
    total_nodes = 0
    total_edges = 0

    for district_slug, spec in PILOT_TRAFFIC_NETWORKS.items():
        district = districts_by_slug.get(district_slug)
        for code, node_type, name, neighborhood, lng, lat in spec["nodes"]:
            props: dict[str, Any] = {
                "code": code,
                "district_slug": district_slug,
                "neighborhood": neighborhood,
                "pilot_network": True,
            }
            node = InfraNode(
                domain="traffic",
                node_type=node_type,
                name=name,
                district_id=district.id if district else None,
                status="operational",
                properties=props,
                geom=from_shape(Point(lng, lat), srid=4326),
            )
            session.add(node)
            nodes_by_code[code] = node
            coords_by_code[code] = (lng, lat)
            total_nodes += 1

    await session.flush()

    for district_slug, spec in PILOT_TRAFFIC_NETWORKS.items():
        for (
            code,
            road_class,
            road_name,
            neighborhood,
            src_code,
            dst_code,
            lanes,
            capacity_vph,
            base_flow_vph,
            free_flow_speed_kmh,
            waypoints,
        ) in spec["edges"]:
            src = nodes_by_code[src_code]
            dst = nodes_by_code[dst_code]
            line_coords = [coords_by_code[src_code], *waypoints, coords_by_code[dst_code]]
            length_km = _polyline_length_km(line_coords)

            props = {
                "code": code,
                "district_slug": district_slug,
                "neighborhood": neighborhood,
                "road_name": road_name,
                "road_class": road_class,
                "lanes": lanes,
                "length_km": length_km,
                "capacity_vph": capacity_vph,
                "base_flow_vph": base_flow_vph,
                "free_flow_speed_kmh": free_flow_speed_kmh,
                "pilot_network": True,
            }

            session.add(
                InfraEdge(
                    domain="traffic",
                    edge_type=road_class,
                    name=road_name,
                    source_node_id=src.id,
                    target_node_id=dst.id,
                    capacity=float(capacity_vph),
                    current_load=float(base_flow_vph),
                    status="operational",
                    properties=props,
                    geom=from_shape(LineString(line_coords), srid=4326),
                )
            )
            total_edges += 1

    await session.commit()
    logger.info(
        "İBB Mobilite traffic network seeded: %d intersections, %d road segments across 3 pilot districts.",
        total_nodes,
        total_edges,
    )
    return True

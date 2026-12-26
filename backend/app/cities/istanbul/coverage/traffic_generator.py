"""Idempotent 39-District Metropolitan Road Network Generator for Istanbul.

Self-contained generator that reads all 39 Istanbul districts directly from PostGIS
`districts` (no dependency on `catalog.py`) and:
1. Preserves existing pilot street meshes (Kadıköy, Beşiktaş, Fatih) verbatim.
2. Generates a 2-edge-connected local intersection ring/grid (4-5 intersections,
   6-8 arterial/collector road segments) inside every remaining district so closing
   ANY single road always yields 2-3 valid alternative diversion routes.
3. Links all 38 mainland Istanbul districts into 1 connected metropolitan road graph
   via real highway backbones:
   - D-100 (E-5) spine (Silivri -> Tuzla via 15 Temmuz Şehitler Köprüsü)
   - TEM (O-2) motorway (Silivri -> Tuzla via Fatih Sultan Mehmet Köprüsü)
   - Kuzey Marmara Otoyolu (O-7) (Silivri -> Pendik via Yavuz Sultan Selim Köprüsü)
   - Cross-connectors: Basın Ekspres Yolu, Avrasya Tüneli, Şile Otoyolu, Marmara Sahil Yolu.
"""

from __future__ import annotations

import json
import logging
import math
import uuid
from typing import Any

from geoalchemy2.shape import from_shape
from shapely.geometry import LineString, MultiPolygon, Point, Polygon, shape
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models import District, InfraEdge, InfraNode

logger = logging.getLogger(__name__)

CITY_SLUG = "istanbul"
TRAFFIC_NODE_TYPES = ("intersection", "interchange", "hub")

# ---------------------------------------------------------------------------
# Curated Urban Cores, Hub/Intersection Names & Real Streets for 36 Districts
# (Kadıköy, Beşiktaş, Fatih are preserved verbatim from traffic/seed.py)
# ---------------------------------------------------------------------------
# Format per district:
#   core: (lng, lat) real urban center inside district
#   spread: (dlng, dlat) typical urban ring radius in degrees
#   neighborhood: primary central neighborhood label
#   hub: central interchange/hub name
#   satellites: list of 4 tuples (dir_code, node_type, intersection_name, neighborhood)
#               or 3 tuples for Adalar island (K4 topology)
#   roads: list of 8 real road names (4 spokes C->N/E/S/W + 4 ring N-E/E-S/S-W/W-N)
#          (6 roads for Adalar)
DISTRICT_TRAFFIC_SPECS: dict[str, dict[str, Any]] = {
    # ===================== EUROPEAN SIDE (23 non-pilot) =====================
    "arnavutkoy": {
        "core": (28.7405, 41.1845),
        "spread": (0.028, 0.020),
        "neighborhood": "Arnavutköy Merkez",
        "hub": "Arnavutköy Meydan Kavşağı",
        "satellites": [
            ("n", "interchange", "İstanbul Havalimanı Güney Kavşağı", "Tayakadın"),
            ("e", "intersection", "Bolluca – Göktürk Bağlantı Kavşağı", "Bolluca"),
            ("s", "interchange", "Hadımköy – Kuzey Marmara Kavşağı", "Hadımköy"),
            ("w", "intersection", "Taşoluk – Fatih Caddesi Kavşağı", "Taşoluk"),
        ],
        "roads": [
            "Eski Edirne Asfaltı (Kuzey)",
            "Bolluca – İmrahor Caddesi",
            "Hadımköy – Arnavutköy Yolu",
            "Fatih Caddesi (Taşoluk)",
            "Havalimanı – Bolluca Bağlantısı",
            "Haraççı – Boğazköy Yolu",
            "Hadımköy – Taşoluk Bulvarı",
            "Taşoluk – Havalimanı Bağlantı Yolu",
        ],
    },
    "avcilar": {
        "core": (28.7214, 40.9896),
        "spread": (0.015, 0.013),
        "neighborhood": "Merkez",
        "hub": "D-100 Avcılar Metrobüs Kavşağı",
        "satellites": [
            ("n", "interchange", "Firuzköy – Ispartakule Kavşağı", "Firuzköy"),
            ("e", "intersection", "Küçükçekmece Gölü – Cihangir Kavşağı", "Cihangir"),
            ("s", "hub", "Ambarlı – Denizköşkler Sahil Kavşağı", "Denizköşkler"),
            ("w", "intersection", "Parseller – Üniversite Kavşağı", "Üniversite"),
        ],
        "roads": [
            "Firuzköy Bulvarı",
            "Reşitpaşa – Cihangir Caddesi",
            "Marmara Caddesi (Sahil)",
            "D-100 Yan Yol (Üniversite)",
            "Firuzköy – Göl Kenarı Yolu",
            "Denizköşkler Sahil Caddesi",
            "Ambarlı Liman Yolu",
            "Mustafa Kemal Paşa Caddesi",
        ],
    },
    "bagcilar": {
        "core": (28.8520, 41.0390),
        "spread": (0.016, 0.012),
        "neighborhood": "Bağcılar Merkez",
        "hub": "Bağcılar Meydan – Kirazlı Kavşağı",
        "satellites": [
            ("n", "interchange", "Mahmutbey TEM Gişeler Kavşağı", "Mahmutbey"),
            ("e", "intersection", "Yüzyıl – Bağcılar Asfaltı Kavşağı", "Yüzyıl"),
            ("s", "intersection", "Güneşli – Yenibosna Kavşağı", "Güneşli"),
            ("w", "interchange", "Basın Ekspres – Halkalı Kavşağı", "Mahmutbey"),
        ],
        "roads": [
            "Mahmutbey Caddesi",
            "İstanbul Caddesi (Bağcılar)",
            "Güneşli Meydan Caddesi",
            "Kirazlı – Basın Ekspres Bağlantısı",
            "Matbaacılar – TEM Yan Yolu",
            "Bağcılar – Güngören Asfaltı",
            "Evren Mahallesi – Koçman Caddesi",
            "Basın Ekspres Yan Yolu (Kuzey)",
        ],
    },
    "bahcelievler": {
        "core": (28.8505, 41.0035),
        "spread": (0.016, 0.009),
        "neighborhood": "Bahçelievler Merkez",
        "hub": "Şirinevler – D-100 Köprülü Kavşağı",
        "satellites": [
            ("n", "intersection", "Soğanlı – Kocasinan Kavşağı", "Kocasinan"),
            ("e", "intersection", "Haznedar – Ömür Kavşağı", "Bahçelievler"),
            ("s", "interchange", "Yenibosna – Kuyumcukent Kavşağı", "Yenibosna"),
            ("w", "interchange", "Çobançeşme – Basın Ekspres Kavşağı", "Çobançeşme"),
        ],
        "roads": [
            "Kocasinan Merkez Caddesi",
            "Talatpaşa Bulvarı",
            "Ahmet Yesevi Caddesi (Yenibosna)",
            "Sanayi Caddesi (Çobançeşme)",
            "Eski Londra Asfaltı (Doğu)",
            "Adnan Kahveci Bulvarı",
            "Yıldırım Beyazıt Caddesi",
            "Basın Ekspres – Kocasinan Bağlantısı",
        ],
    },
    "bakirkoy": {
        "core": (28.8685, 40.9815),
        "spread": (0.022, 0.011),
        "neighborhood": "Zuhuratbaba",
        "hub": "Bakırköy İncirli – Özgürlük Meydanı Kavşağı",
        "satellites": [
            ("n", "interchange", "D-100 İncirli – Osmaniye Kavşağı", "Osmaniye"),
            ("e", "intersection", "Veliefendi – Kennedy Sahil Kavşağı", "Kartaltepe"),
            ("s", "hub", "Ataköy Marina – Rauf Orbay Kavşağı", "Ataköy"),
            ("w", "interchange", "Florya – Yeşilköy Havalimanı Kavşağı", "Florya"),
        ],
        "roads": [
            "İncirli Caddesi",
            "Ekrem Kurt Bulvarı (Veliefendi)",
            "Ataköy 9. Kısım – Sahil Yolu",
            "Yeşilköy – Atatürk Havalimanı Caddesi",
            "Osmaniye – Zeytinburnu Bağlantısı",
            "Rauf Orbay Sahil Caddesi (Doğu)",
            "Rauf Orbay Sahil Caddesi (Florya)",
            "Eski Havaalanı – E-5 Bağlantısı",
        ],
    },
    "basaksehir": {
        "core": (28.7950, 41.0938),
        "spread": (0.028, 0.020),
        "neighborhood": "Başakşehir Merkez",
        "hub": "Başakşehir Metrokent – Çam ve Sakura Kavşağı",
        "satellites": [
            ("n", "interchange", "Kayaşehir – Kuzey Marmara Kavşağı", "Kayaşehir"),
            ("e", "interchange", "İkitelli OSB – TEM Kavşağı", "İkitelli OSB"),
            ("s", "interchange", "Olimpiyat – Ziya Gökalp Kavşağı", "Ziya Gökalp"),
            ("w", "interchange", "Bahçeşehir – Ispartakule Kavşağı", "Bahçeşehir"),
        ],
        "roads": [
            "Kayaşehir Bulvarı",
            "Süleyman Demirel Bulvarı (İkitelli)",
            "Olimpiyat Bulvarı",
            "Turgut Özal – Bahçeşehir Yolu",
            "Şehir Hastanesi – İkitelli Bağlantısı",
            "İkitelli OSB – Atatürk Bulvarı",
            "Olimpiyat – Ispartakule Yolu",
            "Bahçeşehir – Kayaşehir Çevre Yolu",
        ],
    },
    "bayrampasa": {
        "core": (28.9020, 41.0468),
        "spread": (0.012, 0.011),
        "neighborhood": "Yenidoğan",
        "hub": "Bayrampaşa – Büyük İstanbul Otogarı Kavşağı",
        "satellites": [
            ("n", "intersection", "Yıldırım – Kocatepe Kavşağı", "Kocatepe"),
            ("e", "interchange", "Maltepe – Demirkapı Kavşağı", "Maltepe"),
            ("s", "interchange", "Topkapı – Cevizlibağ Bağlantı Kavşağı", "Altıntepsi"),
            ("w", "intersection", "Terazidere – Esenler Sınır Kavşağı", "Terazidere"),
        ],
        "roads": [
            "Abdi İpekçi Caddesi",
            "Rami Kışla – Maltepe Caddesi",
            "Otogar Bağlantı Yolu (O-3)",
            "Yahya Kemal – Terazidere Caddesi",
            "Numunebağ Caddesi",
            "D-100 Bayrampaşa Yan Yolu",
            "Altıntepsi – Davutpaşa Caddesi",
            "Kocatepe – Mega Center Yolu",
        ],
    },
    "beylikduzu": {
        "core": (28.6410, 40.9910),
        "spread": (0.018, 0.013),
        "neighborhood": "Adnan Kahveci",
        "hub": "Beylikdüzü Meydan – D-100 Kavşağı",
        "satellites": [
            ("n", "interchange", "TÜYAP – Cumhuriyet E-5 Kavşağı", "Cumhuriyet"),
            ("e", "intersection", "Yakuplu – Haramidere Kavşağı", "Yakuplu"),
            ("s", "hub", "Gürpınar – West Marina Sahil Kavşağı", "Gürpınar"),
            ("w", "intersection", "Kavaklı – Adnan Kahveci Batı Kavşağı", "Kavaklı"),
        ],
        "roads": [
            "Atatürk Bulvarı (Beylikdüzü)",
            "Hürriyet Bulvarı (Yakuplu)",
            "Anadolu Caddesi (Gürpınar)",
            "Yavuz Sultan Selim Bulvarı",
            "D-100 Beylikdüzü Yan Yolu",
            "Yakuplu Liman – Sahil Yolu",
            "Gürpınar Sahil Bulvarı",
            "Avrupa Caddesi (Adnan Kahveci)",
        ],
    },
    "beyoglu": {
        "core": (28.9765, 41.0365),
        "spread": (0.012, 0.010),
        "neighborhood": "Gümüşsuyu (Taksim)",
        "hub": "Taksim Meydanı – Tarlabaşı Kavşağı",
        "satellites": [
            ("n", "intersection", "Dolapdere – Kurtuluş Kavşağı", "Kaptanpaşa"),
            ("e", "hub", "Kabataş – Dolmabahçe Sahil Kavşağı", "Kabataş"),
            ("s", "hub", "Karaköy – Galata Köprüsü Kavşağı", "Karaköy"),
            ("w", "interchange", "Kasımpaşa – Haliç Tersane Kavşağı", "Kasımpaşa"),
        ],
        "roads": [
            "Tarlabaşı Bulvarı",
            "İnönü Caddesi (Gümüşsuyu)",
            "Meclis-i Mebusan – Sıraselviler Caddesi",
            "Refik Saydam Caddesi (Şişhane)",
            "Dolmabahçe – Bomonti Tüneli Bağlantısı",
            "Meclis-i Mebusan Sahil Caddesi",
            "Kemankeş – Tersane Caddesi",
            "Piyalepaşa Bulvarı",
        ],
    },
    "buyukcekmece": {
        "core": (28.5780, 41.0220),
        "spread": (0.032, 0.022),
        "neighborhood": "Fatih (Büyükçekmece)",
        "hub": "Büyükçekmece D-100 – Kordonboyu Kavşağı",
        "satellites": [
            ("n", "interchange", "Hadımköy – Alkent 2000 TEM Kavşağı", "Karaağaç"),
            ("e", "intersection", "Beykent – Mimaroba Doğu Kavşağı", "Pınartepe"),
            ("s", "hub", "Mimar Sinan – Kumburgaz Sahil Kavşağı", "Mimaroba"),
            ("w", "interchange", "Kumburgaz – D-100 Batı Kavşağı", "Kumburgaz"),
        ],
        "roads": [
            "Büyükçekmece – Çatalca Yolu",
            "Atatürk Bulvarı (Pınartepe)",
            "Mustafa Kemal Bulvarı (Mimaroba)",
            "D-100 Kumburgaz Karayolu",
            "Alkent – Bahçeşehir Bağlantısı",
            "Kordonboyu Sahil Yolu",
            "Mimaroba – Güzelce Sahil Caddesi",
            "Tepecik – TEM Bağlantı Yolu",
        ],
    },
    "catalca": {
        "core": (28.4590, 41.1450),
        "spread": (0.045, 0.035),
        "neighborhood": "Ferhatpaşa",
        "hub": "Çatalca Merkez – Ferhatpaşa Kavşağı",
        "satellites": [
            ("n", "interchange", "Kuzey Marmara O-7 Çatalca Kavşağı", "Subaşı"),
            ("e", "intersection", "Nakkaş – Ömerli Bağlantı Kavşağı", "Nakkaş"),
            ("s", "interchange", "Tepecik – TEM Çatalca Kavşağı", "Ovayenice"),
            ("w", "intersection", "İnceğiz – Binkılıç Yolu Kavşağı", "İnceğiz"),
        ],
        "roads": [
            "Çatalca – Subaşı Karayolu (D-020)",
            "Nakkaş – Hadımköy Yolu",
            "Çatalca – Büyükçekmece Bağlantı Yolu",
            "Atatürk Caddesi (İnceğiz)",
            "O-7 Nakkaş Bağlantı Yolu",
            "Ovayenice – Muratbey Yolu",
            "Elbasan – İzzettin Yolu",
            "Subaşı – Gökçeali Çevre Yolu",
        ],
    },
    "esenler": {
        "core": (28.8760, 41.0450),
        "spread": (0.013, 0.012),
        "neighborhood": "Menderes",
        "hub": "Esenler Dörtyol – Atışalanı Kavşağı",
        "satellites": [
            ("n", "interchange", "Tekstilkent – TEM O-2 Kavşağı", "Oruçreis"),
            ("e", "intersection", "Atışalanı – Bayrampaşa Sınır Kavşağı", "Havaalanı"),
            ("s", "hub", "Davutpaşa – YTÜ Kavşağı", "Davutpaşa"),
            ("w", "intersection", "Menderes – Bağcılar Bağlantı Kavşağı", "Menderes"),
        ],
        "roads": [
            "Atışalanı Caddesi (Kuzey)",
            "İnönü Caddesi (Esenler)",
            "Davutpaşa – Çinçindere Caddesi",
            "Fevzi Çakmak Caddesi",
            "Giyimkent – TEM Yan Yolu",
            "Otogar – Davutpaşa Bağlantısı",
            "YTÜ – Esenler Güney Bulvarı",
            "Oruçreis – Yüzyıl Caddesi",
        ],
    },
    "esenyurt": {
        "core": (28.6765, 41.0345),
        "spread": (0.018, 0.018),
        "neighborhood": "Esenyurt Meydan",
        "hub": "Esenyurt Meydan – Doğan Araslı Kavşağı",
        "satellites": [
            ("n", "interchange", "TEM Esenyurt – Akçaburgaz Kavşağı", "Akçaburgaz"),
            ("e", "interchange", "Avcılar – Ispartakule Bağlantı Kavşağı", "Koza"),
            ("s", "interchange", "Haramidere – Saadetdere D-100 Kavşağı", "Saadetdere"),
            ("w", "intersection", "Kıraç – Hadımköy Yolu Kavşağı", "Kıraç"),
        ],
        "roads": [
            "Doğan Araslı Bulvarı (Kuzey)",
            "Nazım Hikmet Bulvarı",
            "Doğan Araslı Bulvarı (Güney)",
            "Aşık Veysel – Kıraç Caddesi",
            "TEM Esenyurt Yan Yolu",
            "Haramidere Sanayi Bağlantısı",
            "E-5 Saadetdere – Kıraç Yolu",
            "Hadımköy – Akçaburgaz Yolu",
        ],
    },
    "eyupsultan": {
        "core": (28.9320, 41.0550),
        "spread": (0.024, 0.025),
        "neighborhood": "Eyüp Merkez",
        "hub": "Alibeyköy – Haliç Köprüsü Kavşağı",
        "satellites": [
            ("n", "interchange", "Göktürk – Kemerburgaz D-020 Kavşağı", "Göktürk"),
            ("e", "interchange", "Hasdal – Kağıthane TEM Kavşağı", "Güzeltepe"),
            ("s", "hub", "Eyüpsultan – Feshane Haliç Kavşağı", "Merkez"),
            ("w", "intersection", "Rami – Yeşilpınar Kavşağı", "Yeşilpınar"),
        ],
        "roads": [
            "Vardar Bulvarı – Kemerburgaz Yolu",
            "Atatürk Caddesi (Alibeyköy – Hasdal)",
            "Silahtarağa Caddesi",
            "Atatürk Bulvarı (Yeşilpınar)",
            "Hasdal – Kemerburgaz Otoyolu",
            "Haliç Kuzey Sahil Yolu",
            "Rami Cuma – Eyüp Bulvarı",
            "Göktürk – Yeşilpınar Bağlantısı",
        ],
    },
    "gaziosmanpasa": {
        "core": (28.9100, 41.0695),
        "spread": (0.014, 0.011),
        "neighborhood": "Gaziosmanpaşa Merkez",
        "hub": "Gaziosmanpaşa Meydan – Küçükköy Kavşağı",
        "satellites": [
            ("n", "interchange", "Karadeniz Mah. – TEM Kavşağı", "Karadeniz"),
            ("e", "intersection", "Yıldıztabya – Alibeyköy Kavşağı", "Yıldıztabya"),
            ("s", "intersection", "Bağlarbaşı – Rami Kavşağı", "Bağlarbaşı"),
            ("w", "intersection", "Küçükköy – Bereç Kavşağı", "Küçükköy"),
        ],
        "roads": [
            "Eski Edirne Asfaltı (GOP)",
            "Yıldıztabya Caddesi",
            "Ordu Caddesi (Gaziosmanpaşa)",
            "Cengiz Topel Caddesi (Küçükköy)",
            "TEM Gaziosmanpaşa Yan Yolu",
            "Karayolları – Eyüp Bağlantısı",
            "Validesuyu – Rami Caddesi",
            "Mevlana – Karadeniz Bulvarı",
        ],
    },
    "gungoren": {
        "core": (28.8790, 41.0205),
        "spread": (0.011, 0.009),
        "neighborhood": "Merkez (Güngören)",
        "hub": "Güngören – Kale Center Kavşağı",
        "satellites": [
            ("n", "intersection", "Güneştepe – Bağcılar Yolu Kavşağı", "Güneştepe"),
            ("e", "interchange", "Merter – D-100 Tekstil Kavşağı", "Mehmet Nesih Özmen"),
            ("s", "intersection", "Haznedar – İncirli Sınır Kavşağı", "Haznedar"),
            ("w", "intersection", "Soğanlı – Mareşal Çakmak Kavşağı", "Mareşal Çakmak"),
        ],
        "roads": [
            "İnönü Caddesi (Güngören)",
            "Nadide – Merter Sanayi Caddesi",
            "Adnan Kahveci Bulvarı (Haznedar)",
            "Genç Osman Caddesi",
            "Davutpaşa – Merter Bağlantısı",
            "D-100 Merter – Haznedar Yan Yolu",
            "Menderes Caddesi (Haznedar)",
            "Bağcılar – Soğanlı Caddesi",
        ],
    },
    "kagithane": {
        "core": (28.9740, 41.0805),
        "spread": (0.015, 0.013),
        "neighborhood": "Kağıthane Merkez",
        "hub": "Kağıthane – Cendere Vadisi Kavşağı",
        "satellites": [
            ("n", "interchange", "Seyrantepe – Hasdal TEM Kavşağı", "Seyrantepe"),
            ("e", "intersection", "4. Levent – Sanayi Mah. Kavşağı", "Emniyet Evleri"),
            ("s", "interchange", "Çağlayan – Dolmabahçe Tünel Kavşağı", "Çağlayan"),
            ("w", "intersection", "Nurtepe – Sadabad Kavşağı", "Nurtepe"),
        ],
        "roads": [
            "Cendere Caddesi",
            "Sultan Selim – Büyükdere Bağlantısı",
            "İmrahor – Piyalepaşa Tünel Yolu",
            "Sütlüce – Sadabad Caddesi",
            "TEM Seyrantepe – Levent Yan Yolu",
            "Talatpaşa – Gültepe Caddesi",
            "Çağlayan – Okmeydanı Bağlantısı",
            "Hasdal – Nurtepe Yolu",
        ],
    },
    "kucukcekmece": {
        "core": (28.7820, 41.0180),
        "spread": (0.020, 0.018),
        "neighborhood": "Halkalı Merkez",
        "hub": "Küçükçekmece – Sefaköy D-100 Kavşağı",
        "satellites": [
            ("n", "interchange", "Halkalı – Atakent Tema Kavşağı", "Atakent"),
            ("e", "interchange", "Basın Ekspres – Güneşli Kavşağı", "İkitelli"),
            ("s", "hub", "Cennet – Küçükçekmece Marmaray Kavşağı", "Cennet"),
            ("w", "intersection", "Kanarya – Göl Sahili Kavşağı", "Kanarya"),
        ],
        "roads": [
            "Halkalı Caddesi",
            "Atatürk Bulvarı (İkitelli)",
            "D-100 Sefaköy – Cennet Yan Yolu",
            "Kanarya – Göl Yolu Caddesi",
            "Turgut Özal Bulvarı (Atakent)",
            "Basın Ekspres – Sefaköy Bağlantısı",
            "Alparslan – Cennet Sahil Caddesi",
            "Halkalı İstasyon – Göl Yolu",
        ],
    },
    "sariyer": {
        "core": (29.0380, 41.1480),
        "spread": (0.026, 0.032),
        "neighborhood": "Sarıyer Merkez",
        "hub": "Maslak – Hacıosman Büyükdere Kavşağı",
        "satellites": [
            ("n", "interchange", "Zekeriyaköy – Yavuz Sultan Selim O-7 Kavşağı", "Zekeriyaköy"),
            ("e", "hub", "Tarabya – İstinye Boğaz Sahil Kavşağı", "İstinye"),
            ("s", "interchange", "Maslak – FSM Köprüsü TEM Kavşağı", "Maslak"),
            ("w", "intersection", "Ayazağa – Kemerburgaz Bağlantı Kavşağı", "Ayazağa"),
        ],
        "roads": [
            "Bahçeköy – Zekeriyaköy Yolu",
            "Tarabya Bayırı Caddesi",
            "Büyükdere Caddesi (Maslak)",
            "Cendere – Ayazağa Caddesi",
            "Kilyos – Sarıyer Sahil Yolu",
            "Katar Caddesi (İstinye – Maslak)",
            "Maslak – Ayazağa Bağlantısı",
            "Kemerburgaz – Bahçeköy Orman Yolu",
        ],
    },
    "silivri": {
        "core": (28.2465, 41.0780),
        "spread": (0.045, 0.028),
        "neighborhood": "Piri Mehmet Paşa",
        "hub": "Silivri D-100 – Otogar Kavşağı",
        "satellites": [
            ("n", "interchange", "TEM Silivri – Kınalı Gişeler Kavşağı", "Ortaköy"),
            ("e", "interchange", "Selimpaşa – D-100 Doğu Kavşağı", "Selimpaşa"),
            ("s", "hub", "Silivri Sahil – Liman Kavşağı", "Alibey"),
            ("w", "interchange", "Gümüşyaka – Çorlu D-100 Kavşağı", "Gümüşyaka"),
        ],
        "roads": [
            "Silivri – Çerkezköy TEM Bağlantısı",
            "D-100 Silivri – Selimpaşa Karayolu",
            "Atatürk Caddesi (Silivri Sahil)",
            "D-100 Silivri – Gümüşyaka Karayolu",
            "TEM Ortaköy – Selimpaşa Bağlantısı",
            "Selimpaşa Sahil Yolu",
            "Mimar Sinan Sahil Bulvarı",
            "Kınalı – Gümüşyaka Çevre Yolu",
        ],
    },
    "sultangazi": {
        "core": (28.8720, 41.1060),
        "spread": (0.018, 0.015),
        "neighborhood": "Uğur Mumcu",
        "hub": "Sultangazi – Cebeci Eski Edirne Kavşağı",
        "satellites": [
            ("n", "interchange", "Habibler – Kuzey Marmara Bağlantı Kavşağı", "Habibler"),
            ("e", "intersection", "Gazi Mahallesi – Alibeyköy Kavşağı", "Gazi"),
            ("s", "interchange", "Sultançiftliği – TEM Metris Kavşağı", "Sultançiftliği"),
            ("w", "intersection", "Cebeci – Başakşehir Sınır Kavşağı", "Cebeci"),
        ],
        "roads": [
            "Eski Edirne Asfaltı (Habibler)",
            "İsmetpaşa – Gazi Caddesi",
            "Eski Edirne Asfaltı (Metris)",
            "Atatürk Bulvarı (Cebeci)",
            "Habibler – Alibeyköy Çevre Yolu",
            "Gazi – Metris Bağlantı Yolu",
            "Mimar Sinan Bulvarı (Sultangazi)",
            "Cebeci – Başakşehir Bağlantı Yolu",
        ],
    },
    "sisli": {
        "core": (28.9890, 41.0619),
        "spread": (0.013, 0.010),
        "neighborhood": "Mecidiyeköy",
        "hub": "Mecidiyeköy – D-100 Metrobüs Kavşağı",
        "satellites": [
            ("n", "interchange", "Esentepe – Büyükdere Kavşağı", "Esentepe"),
            ("e", "intersection", "Fulya – Teşvikiye Kavşağı", "Fulya"),
            ("s", "hub", "Osmanbey – Halaskargazi Kavşağı", "Halaskargazi"),
            ("w", "interchange", "Okmeydanı – Perpa D-100 Kavşağı", "Halil Rıfat Paşa"),
        ],
        "roads": [
            "Büyükdere Caddesi (Mecidiyeköy)",
            "Ortaklar – Fulya Caddesi",
            "Halaskargazi Caddesi",
            "Abide-i Hürriyet Caddesi",
            "Esentepe – Gayrettepe Bağlantısı",
            "Vali Konağı – Nişantaşı Caddesi",
            "Bomonti – Dolmabahçe Tünel Yolu",
            "Darülaceze Caddesi (Okmeydanı)",
        ],
    },
    "zeytinburnu": {
        "core": (28.9045, 40.9965),
        "spread": (0.012, 0.011),
        "neighborhood": "Gökalp",
        "hub": "Zeytinburnu – Cevizlibağ D-100 Kavşağı",
        "satellites": [
            ("n", "interchange", "Topkapı – Cevizlibağ Metrobüs Kavşağı", "Maltepe"),
            ("e", "intersection", "Yedikule – Belgradkapı Sur Kavşağı", "Seyitnizam"),
            ("s", "hub", "Kazlıçeşme – Kennedy Sahil Kavşağı", "Kazlıçeşme"),
            ("w", "intersection", "Veliefendi – Çırpıcı Kavşağı", "Veliefendi"),
        ],
        "roads": [
            "Mevlanakapı – Cevizlibağ Caddesi",
            "10. Yıl Caddesi",
            "Prof. Dr. Muammer Aksoy Caddesi",
            "Modabağ – Çırpıcı Yolu",
            "D-100 Topkapı – Sur Bağlantısı",
            "Kennedy Sahil Caddesi (Kazlıçeşme)",
            "Zübeyde Hanım – Sahil Bağlantısı",
            "Çırpıcı – Merter Bağlantı Caddesi",
        ],
    },
    # ===================== ASIAN SIDE (13 non-pilot) =====================
    "adalar": {
        "core": (29.1245, 40.8650),
        "spread": (0.008, 0.007),
        "neighborhood": "Maden (Büyükada)",
        "hub": "Büyükada İskele – Saat Meydanı",
        "satellites": [
            ("e", "intersection", "Büyükada Maden – Yılmaz Türk Kavşağı", "Maden"),
            ("s", "intersection", "Büyükada Dilburnu – Aya Yorgi Yolu", "Nizam"),
            ("w", "intersection", "Büyükada Nizam – Çankaya Kavşağı", "Nizam"),
        ],
        "roads": [
            "Yılmaz Türk Caddesi (Maden)",
            "Büyük Tur Yolu (Güney)",
            "Çankaya Caddesi (Nizam)",
            "Büyük Tur Yolu (Doğu)",
            "Aya Yorgi – Lunapark Meydan Yolu",
            "Nizam – İskele Sahil Yolu",
        ],
    },
    "atasehir": {
        "core": (29.1255, 40.9850),
        "spread": (0.022, 0.011),
        "neighborhood": "Atatürk (Ataşehir)",
        "hub": "Ataşehir – İçerenköy TEM/D-100 Kavşağı",
        "satellites": [
            ("n", "interchange", "Batı Ataşehir – TEM O-2 Kavşağı", "Barbaros"),
            ("e", "intersection", "Ferhatpaşa – Samandıra Bağlantı Kavşağı", "Ferhatpaşa"),
            ("s", "interchange", "İçerenköy – Bostancı D-100 Kavşağı", "İçerenköy"),
            ("w", "intersection", "Yenisahra – Küçükbakkalköy Kavşağı", "Küçükbakkalköy"),
        ],
        "roads": [
            "Halk Caddesi (Batı Ataşehir)",
            "Kayışdağı Caddesi",
            "Atatürk Bulvarı (İçerenköy)",
            "Barbaros – Yenisahra Bağlantısı",
            "TEM Ataşehir Yan Yolu",
            "Ferhatpaşa – Yeditepe Yolu",
            "İçerenköy – Kozyatağı Bağlantısı",
            "Şerifali – Barbaros Caddesi",
        ],
    },
    "beykoz": {
        "core": (29.1050, 41.1250),
        "spread": (0.032, 0.032),
        "neighborhood": "Kavacık",
        "hub": "Kavacık – Fatih Sultan Mehmet Köprüsü Kavşağı",
        "satellites": [
            ("n", "interchange", "Riva – Yavuz Sultan Selim O-7 Kavşağı", "Riva"),
            ("e", "intersection", "Polonezköy – Acarkent Kavşağı", "Acarlar"),
            ("s", "hub", "Kanlıca – Anadolu Hisarı Sahil Kavşağı", "Anadolu Hisarı"),
            ("w", "hub", "Paşabahçe – Beykoz Meydan Sahil Kavşağı", "Merkez"),
        ],
        "roads": [
            "Riva Yolu (D-020 Bağlantı)",
            "Acarkent – Polonezköy Caddesi",
            "Fatih Sultan Mehmet Caddesi (Kavacık)",
            "Çubuklu – Paşabahçe Yolu",
            "Riva – Cumhuriyetköy Yolu",
            "Göksu – Elmalı Caddesi",
            "Körfez – Boğaz Sahil Yolu (Beykoz)",
            "Paşabahçe – Yalıköy Sahil Caddesi",
        ],
    },
    "cekmekoy": {
        "core": (29.2250, 41.0550),
        "spread": (0.026, 0.018),
        "neighborhood": "Mimar Sinan",
        "hub": "Çekmeköy – Şile Otoyolu Madenler Kavşağı",
        "satellites": [
            ("n", "interchange", "Reşadiye – Kuzey Marmara O-7 Kavşağı", "Alemdağ"),
            ("e", "intersection", "Ömerli – Özyeğin Kampüs Kavşağı", "Nişantepe"),
            ("s", "intersection", "Taşdelen – Sancaktepe Bağlantı Kavşağı", "Taşdelen"),
            ("w", "intersection", "Çamlık – Hamidiye Kavşağı", "Hamidiye"),
        ],
        "roads": [
            "Alemdağ – Reşadiye Caddesi",
            "Şile Otoyolu (Çekmeköy – Ömerli)",
            "Turgut Özal Bulvarı (Taşdelen)",
            "Mimar Sinan Caddesi",
            "O-7 Alemdağ – Nişantepe Bağlantısı",
            "Nişantepe – Taşdelen Yolu",
            "Taşdelen – Madenler Bulvarı",
            "Çavuşbaşı – Çekmeköy Yolu",
        ],
    },
    "kartal": {
        "core": (29.1930, 40.9080),
        "spread": (0.022, 0.014),
        "neighborhood": "Kordonboyu",
        "hub": "Kartal Köprüsü – D-100 Metro Kavşağı",
        "satellites": [
            ("n", "interchange", "Yakacık – Samandıra TEM Bağlantı Kavşağı", "Yakacık"),
            ("e", "intersection", "Soğanlık – Topselvi Kavşağı", "Soğanlık"),
            ("s", "hub", "Kartal Meydan – Turgut Özal Sahil Kavşağı", "Kordonboyu"),
            ("w", "intersection", "Cevizli – Lütfi Kırdar Kavşağı", "Cevizli"),
        ],
        "roads": [
            "Samandıra – Kartal Bağlantı Yolu",
            "Ankara Caddesi (Soğanlık)",
            "Neyzen Tevfik – Kartal Meydan Caddesi",
            "D-100 Cevizli – Kartal Yan Yolu",
            "Yakacık – Uğur Mumcu Bulvarı",
            "Turgut Özal Sahil Bulvarı (Doğu)",
            "Turgut Özal Sahil Bulvarı (Cevizli)",
            "Cevizli – Esentepe Bulvarı",
        ],
    },
    "maltepe": {
        "core": (29.1460, 40.9410),
        "spread": (0.022, 0.015),
        "neighborhood": "Bağlarbaşı",
        "hub": "Maltepe Köprüsü – D-100 Kavşağı",
        "satellites": [
            ("n", "intersection", "Başıbüyük – Zümrütevler Kavşağı", "Zümrütevler"),
            ("e", "intersection", "Gülsuyu – Cevizli E-5 Kavşağı", "Gülsuyu"),
            ("s", "hub", "Maltepe Sahil – İdealtepe Park Kavşağı", "Yalı"),
            ("w", "intersection", "Küçükyalı – Altıntepe Kavşağı", "Küçükyalı"),
        ],
        "roads": [
            "Başıbüyük – Zümrütevler Yolu",
            "D-100 Maltepe – Gülsuyu Yan Yolu",
            "Atatürk Caddesi (Maltepe)",
            "Bağdat Caddesi (Küçükyalı)",
            "Büyükbakkalköy – Süreyyapaşa Yolu",
            "Turgut Özal Sahil Bulvarı (Maltepe)",
            "Turgut Özal Sahil Bulvarı (Küçükyalı)",
            "Küçükyalı – Aydınevler Caddesi",
        ],
    },
    "pendik": {
        "core": (29.2650, 40.9050),
        "spread": (0.032, 0.024),
        "neighborhood": "Batı (Pendik)",
        "hub": "Pendik Köprüsü – D-100 YHT Kavşağı",
        "satellites": [
            ("n", "interchange", "Kurtköy – Sabiha Gökçen TEM/O-7 Kavşağı", "Kurtköy"),
            ("e", "intersection", "Kaynarca – Güzelyalı Kavşağı", "Kaynarca"),
            ("s", "hub", "Pendik Marina – Sahil Bulvarı Kavşağı", "Batı"),
            ("w", "intersection", "Dolayoba – Velibaba Kavşağı", "Velibaba"),
        ],
        "roads": [
            "Ankara Caddesi – Sabiha Gökçen Yolu",
            "D-100 Pendik – Kaynarca Karayolu",
            "Hatboyu – Pendik Sahil Caddesi",
            "Velibaba – Yayalar Caddesi",
            "Kurtköy – Yenişehir Bulvarı",
            "Kaynarca – Marina Sahil Bulvarı",
            "Turgut Özal Sahil Bulvarı (Pendik)",
            "Aydos – Kurtköy Bağlantı Yolu",
        ],
    },
    "sancaktepe": {
        "core": (29.2340, 41.0050),
        "spread": (0.024, 0.015),
        "neighborhood": "Sarıgazi",
        "hub": "Sancaktepe – Sarıgazi Meydan Kavşağı",
        "satellites": [
            ("n", "intersection", "Yenidoğan – Çekmeköy Bağlantı Kavşağı", "Yenidoğan"),
            ("e", "interchange", "Paşaköy – Kuzey Marmara O-7 Kavşağı", "Paşaköy"),
            ("s", "interchange", "Samandıra – TEM Gişeler Kavşağı", "Abdurrahmangazi"),
            ("w", "intersection", "Sarıgazi – Dudullu Sınır Kavşağı", "Meclis"),
        ],
        "roads": [
            "Atatürk Caddesi (Yenidoğan)",
            "Paşaköy – Şile Bağlantı Yolu",
            "Osmangazi – Samandıra Caddesi",
            "Ankara Caddesi (Sarıgazi – Meclis)",
            "Yenidoğan – Paşaköy Yolu",
            "Samandıra – Veysel Karani Bulvarı",
            "Abdurrahmangazi – Ferhatpaşa Yolu",
            "Meclis – Taşdelen Bağlantı Caddesi",
        ],
    },
    "sile": {
        "core": (29.6050, 41.1650),
        "spread": (0.048, 0.026),
        "neighborhood": "Balibey",
        "hub": "Şile Merkez – Üsküdar Caddesi Kavşağı",
        "satellites": [
            ("n", "hub", "Şile Liman – Fener Sahil Kavşağı", "Balibey"),
            ("e", "intersection", "Ağva – Kabakoz Karayolu Kavşağı", "Çavuş"),
            ("s", "interchange", "Kömürlük – Şile Otoyolu D-020 Kavşağı", "Kömürlük"),
            ("w", "intersection", "Sahilköy – Doğancılı Kavşağı", "Doğancılı"),
        ],
        "roads": [
            "Fener – Liman Caddesi",
            "Şile – Ağva Sahil Yolu",
            "Şile Otoyolu (D-020)",
            "Doğancılı – Sahilköy Caddesi",
            "Çavuş – Ağva Bağlantısı",
            "Karamandere – Kömürlük Yolu",
            "Ovacık – Şile Otoyolu Bağlantısı",
            "Sofular – Alacalı Sahil Yolu",
        ],
    },
    "sultanbeyli": {
        "core": (29.2680, 40.9685),
        "spread": (0.015, 0.013),
        "neighborhood": "Mehmet Akif",
        "hub": "Sultanbeyli – TEM Fatih Bulvarı Kavşağı",
        "satellites": [
            ("n", "interchange", "TEM Sultanbeyli Gişeler Kavşağı", "Abdurrahmangazi"),
            ("e", "intersection", "Ahmet Yesevi – Gölet Kavşağı", "Ahmet Yesevi"),
            ("s", "intersection", "Battalgazi – Kurtköy Bağlantı Kavşağı", "Battalgazi"),
            ("w", "intersection", "Yavuz Selim – Aydos Kavşağı", "Yavuz Selim"),
        ],
        "roads": [
            "Fatih Bulvarı (Kuzey)",
            "Bosna Bulvarı",
            "Fatih Bulvarı (Güney – Battalgazi)",
            "Atatürk Caddesi (Aydos)",
            "TEM Sultanbeyli Yan Yolu",
            "Ahmet Yesevi – Orhangazi Caddesi",
            "Battalgazi – Pendik Bağlantı Yolu",
            "Aydos – Samandıra Caddesi",
        ],
    },
    "tuzla": {
        "core": (29.3180, 40.8480),
        "spread": (0.028, 0.022),
        "neighborhood": "İçmeler",
        "hub": "Tuzla İçmeler – D-100 Köprülü Kavşağı",
        "satellites": [
            ("n", "interchange", "Orhanlı – Deri OSB TEM Kavşağı", "Orhanlı"),
            ("e", "interchange", "Şifa – Gebze D-100 Sınır Kavşağı", "Şifa"),
            ("s", "hub", "Tuzla Marina – Postane Sahil Kavşağı", "Postane"),
            ("w", "intersection", "Aydınlı – Tersaneler Kavşağı", "Aydınlı"),
        ],
        "roads": [
            "Aydınlı – Orhanlı OSB Yolu",
            "D-100 Tuzla – Şifa Karayolu",
            "Hatboyu – İstasyon Caddesi",
            "Rauf Orbay – Tersaneler Caddesi",
            "TEM Orhanlı – Şifa Bağlantısı",
            "Şifa – Tuzla Sahil Yolu",
            "Cami Mahallesi – Marina Sahil Bulvarı",
            "Aydınlı – Sabiha Gökçen Bağlantısı",
        ],
    },
    "umraniye": {
        "core": (29.1180, 41.0280),
        "spread": (0.024, 0.014),
        "neighborhood": "Atatürk (Ümraniye)",
        "hub": "Ümraniye Çarşı – Alemdağ Caddesi Kavşağı",
        "satellites": [
            ("n", "interchange", "Tepeüstü – Şile Otoyolu TEM Kavşağı", "Ihlamurkuyu"),
            ("e", "interchange", "Dudullu OSB – Baraj Yolu Kavşağı", "Dudullu"),
            ("s", "intersection", "Şerifali – Finanskent Kavşağı", "Şerifali"),
            ("w", "interchange", "Ümraniye – Çamlıca TEM Kavşağı", "Namık Kemal"),
        ],
        "roads": [
            "Alemdağ Caddesi (Tepeüstü)",
            "Alemdağ Caddesi (Dudullu)",
            "Turgut Özal Bulvarı (Şerifali)",
            "Sütçü İmam Caddesi",
            "Şile Otoyolu (Ümraniye – Dudullu)",
            "Natoyolu Caddesi (Dudullu)",
            "Şerifali – Çakmak Bulvarı",
            "Küçüksu – Tantavi Caddesi",
        ],
    },
    "uskudar": {
        "core": (29.0350, 41.0250),
        "spread": (0.022, 0.016),
        "neighborhood": "Mimar Sinan",
        "hub": "Altunizade – 15 Temmuz Köprüsü Kavşağı",
        "satellites": [
            ("n", "hub", "Çengelköy – Beylerbeyi Boğaz Sahil Kavşağı", "Beylerbeyi"),
            ("e", "interchange", "Bulgurlu – Çamlıca Gişeler Kavşağı", "Bulgurlu"),
            ("s", "interchange", "Harem – Acıbadem D-100 Kavşağı", "Valide-i Atik"),
            ("w", "hub", "Üsküdar Meydan – Marmaray İskele Kavşağı", "Mimar Sinan"),
        ],
        "roads": [
            "Abdullah Ağa – Beylerbeyi Caddesi",
            "Kısıklı – Çamlıca Caddesi",
            "Dr. Fahri Atabey – Harem Yolu",
            "Nuhkuyusu – Bağlarbaşı Caddesi",
            "Bosna Bulvarı (Çengelköy – Çamlıca)",
            "Libadiye Caddesi",
            "Harem – Üsküdar Sahil Yolu",
            "Paşalimanı – Kuzguncuk Sahil Caddesi",
        ],
    },
}

# ---------------------------------------------------------------------------
# Preferred existing anchor node codes for pilot districts on major corridors
# ---------------------------------------------------------------------------
PILOT_CORRIDOR_ANCHORS: dict[str, dict[str, list[str]]] = {
    "kadikoy": {
        "d100_west": ["kdk_t_uzuncayir", "kdk_t_acibadem"],
        "d100_east": ["kdk_t_kozyatagi_d100", "kdk_t_goztepe_d100"],
        "sahil_west": ["kdk_t_rihtim", "kdk_t_sogutlu"],
        "sahil_east": ["kdk_t_bostanci", "kdk_t_suadiye_sahil"],
        "avrasya": ["kdk_t_rihtim", "kdk_t_kiziltoprak"],
    },
    "besiktas": {
        "d100_west": ["bsk_t_gayrettepe", "bsk_t_dikilitas"],
        "d100_east": ["bsk_t_ortakoy_sahil", "bsk_t_balmumcu"],
        "sahil_west": ["bsk_t_meydan", "bsk_t_akaretler"],
        "tem_north": ["bsk_t_levent", "bsk_t_akat"],
    },
    "fatih": {
        "d100_west": ["fth_t_topkapi", "fth_t_edirnekapi"],
        "sahil_west": ["fth_t_kmpasa", "fth_t_yenikapi"],
        "avrasya": ["fth_t_yenikapi", "fth_t_sultanahmet"],
        "halic_north": ["fth_t_unkapani", "fth_t_eminonu"],
        "eyup": ["fth_t_ayvansaray", "fth_t_edirnekapi"],
    },
}


# ---------------------------------------------------------------------------
# Real Metropolitan Highway Backbones & Cross-Connectors
# Tuple: (code, corridor, road_class, road_name, src_district, dst_district,
#         lanes, capacity_vph, base_flow_vph, free_flow_speed_kmh,
#         src_hint, dst_hint, custom_waypoints)
# ---------------------------------------------------------------------------
METROPOLITAN_BACKBONE_EDGES: list[tuple[Any, ...]] = [
    # === 1. D-100 (E-5) Metropolitan Spine (Silivri -> Tuzla) ===
    ("bb_d100_01", "D-100", "highway", "D-100 (E-5) Silivri – Büyükçekmece", "silivri", "buyukcekmece", 4, 5200.0, 3100.0, 90.0, "e", "w", []),
    ("bb_d100_02", "D-100", "highway", "D-100 (E-5) Büyükçekmece – Beylikdüzü", "buyukcekmece", "beylikduzu", 4, 5400.0, 3650.0, 85.0, "e", "n", []),
    ("bb_d100_03", "D-100", "highway", "D-100 (E-5) Beylikdüzü – Avcılar (Haramidere)", "beylikduzu", "avcilar", 4, 5400.0, 4120.0, 85.0, "e", "w", []),
    ("bb_d100_04", "D-100", "highway", "D-100 (E-5) Avcılar – Küçükçekmece", "avcilar", "kucukcekmece", 4, 5400.0, 4250.0, 85.0, "e", "w", []),
    ("bb_d100_05", "D-100", "highway", "D-100 (E-5) Küçükçekmece – Bakırköy", "kucukcekmece", "bakirkoy", 4, 5400.0, 4300.0, 85.0, "s", "w", []),
    ("bb_d100_06", "D-100", "highway", "D-100 (E-5) Bakırköy – Zeytinburnu", "bakirkoy", "zeytinburnu", 4, 5400.0, 4280.0, 85.0, "n", "w", []),
    ("bb_d100_07", "D-100", "highway", "D-100 (E-5) Zeytinburnu – Bayrampaşa (Topkapı)", "zeytinburnu", "bayrampasa", 4, 5400.0, 4180.0, 85.0, "n", "s", []),
    ("bb_d100_08", "D-100", "highway", "D-100 (E-5) Haliç Köprüsü (Bayrampaşa – Şişli)", "bayrampasa", "sisli", 4, 5600.0, 4480.0, 85.0, "e", "w", [(28.9435, 41.0458)]),
    ("bb_d100_09", "D-100", "highway", "D-100 (E-5) Mecidiyeköy – Zincirlikuyu", "sisli", "besiktas", 4, 5600.0, 4520.0, 85.0, "n", "d100_west", []),
    ("bb_d100_10", "D-100", "highway", "15 Temmuz Şehitler Köprüsü (D-100 Boğaz Geçişi)", "besiktas", "uskudar", 4, 5800.0, 4680.0, 85.0, "d100_east", "c", [(29.0338, 41.0458)]),
    ("bb_d100_11", "D-100", "highway", "D-100 (E-5) Altunizade – Uzunçayır", "uskudar", "kadikoy", 4, 5600.0, 4380.0, 85.0, "s", "d100_west", []),
    ("bb_d100_12", "D-100", "highway", "D-100 (E-5) Kozyatağı – İçerenköy (Ataşehir)", "kadikoy", "atasehir", 4, 5400.0, 4120.0, 85.0, "d100_east", "s", []),
    ("bb_d100_13", "D-100", "highway", "D-100 (E-5) Ataşehir – Maltepe", "atasehir", "maltepe", 4, 5400.0, 3980.0, 85.0, "s", "w", []),
    ("bb_d100_14", "D-100", "highway", "D-100 (E-5) Maltepe – Kartal", "maltepe", "kartal", 4, 5400.0, 3920.0, 85.0, "e", "w", []),
    ("bb_d100_15", "D-100", "highway", "D-100 (E-5) Kartal – Pendik", "kartal", "pendik", 4, 5400.0, 3860.0, 85.0, "e", "w", []),
    ("bb_d100_16", "D-100", "highway", "D-100 (E-5) Pendik – Tuzla", "pendik", "tuzla", 4, 5200.0, 3540.0, 90.0, "e", "w", []),

    # === 2. TEM (O-2) Motorway Spine (Silivri -> Tuzla via FSM Bridge) ===
    ("bb_tem_01", "TEM", "highway", "TEM (O-3) Silivri – Esenyurt", "silivri", "esenyurt", 4, 5800.0, 3450.0, 100.0, "n", "w", [(28.4850, 41.0740)]),
    ("bb_tem_02", "TEM", "highway", "TEM (O-3) Esenyurt – Başakşehir (Bahçeşehir)", "esenyurt", "basaksehir", 4, 5800.0, 4150.0, 95.0, "n", "w", []),
    ("bb_tem_03", "TEM", "highway", "TEM (O-2) Başakşehir – Bağcılar (Mahmutbey)", "basaksehir", "bagcilar", 4, 6000.0, 4680.0, 95.0, "e", "n", []),
    ("bb_tem_04", "TEM", "highway", "TEM (O-2) Mahmutbey – Esenler (Tekstilkent)", "bagcilar", "esenler", 4, 6000.0, 4620.0, 95.0, "n", "n", []),
    ("bb_tem_05", "TEM", "highway", "TEM (O-2) Esenler – Gaziosmanpaşa (Metris)", "esenler", "gaziosmanpasa", 4, 5800.0, 4480.0, 95.0, "n", "n", []),
    ("bb_tem_06", "TEM", "highway", "TEM (O-2) Gaziosmanpaşa – Eyüpsultan (Alibeyköy)", "gaziosmanpasa", "eyupsultan", 4, 5800.0, 4420.0, 95.0, "n", "e", []),
    ("bb_tem_07", "TEM", "highway", "TEM (O-2) Hasdal – Kağıthane (Seyrantepe)", "eyupsultan", "kagithane", 4, 5800.0, 4520.0, 95.0, "e", "n", []),
    ("bb_tem_08", "TEM", "highway", "TEM (O-2) Seyrantepe – Sarıyer (Maslak)", "kagithane", "sariyer", 4, 5800.0, 4480.0, 95.0, "n", "s", []),
    ("bb_tem_09", "TEM", "highway", "Fatih Sultan Mehmet Köprüsü (TEM O-2 Boğaz Geçişi)", "sariyer", "beykoz", 4, 6000.0, 4780.0, 90.0, "s", "c", [(29.0615, 41.0912)]),
    ("bb_tem_10", "TEM", "highway", "TEM (O-2) Kavacık – Ümraniye", "beykoz", "umraniye", 4, 5800.0, 4320.0, 95.0, "c", "n", []),
    ("bb_tem_11", "TEM", "highway", "TEM (O-4) Ümraniye – Sancaktepe (Samandıra)", "umraniye", "sancaktepe", 4, 5800.0, 4120.0, 95.0, "e", "s", []),
    ("bb_tem_12", "TEM", "highway", "TEM (O-4) Sancaktepe – Sultanbeyli", "sancaktepe", "sultanbeyli", 4, 5800.0, 3890.0, 95.0, "s", "n", []),
    ("bb_tem_13", "TEM", "highway", "TEM (O-4) Sultanbeyli – Pendik (Kurtköy)", "sultanbeyli", "pendik", 4, 5600.0, 3680.0, 95.0, "s", "n", []),
    ("bb_tem_14", "TEM", "highway", "TEM (O-4) Kurtköy – Tuzla (Orhanlı OSB)", "pendik", "tuzla", 4, 5600.0, 3520.0, 100.0, "n", "n", []),

    # === 3. Kuzey Marmara Otoyolu (O-7) (Silivri -> Pendik via YSS Bridge) ===
    ("bb_o7_01", "O-7", "highway", "Kuzey Marmara Otoyolu (O-7) Silivri – Çatalca", "silivri", "catalca", 4, 6000.0, 2450.0, 110.0, "n", "w", [(28.3200, 41.1350)]),
    ("bb_o7_02", "O-7", "highway", "Kuzey Marmara Otoyolu (O-7) Çatalca – Arnavutköy", "catalca", "arnavutkoy", 4, 6000.0, 2680.0, 110.0, "n", "w", [(28.5800, 41.2050)]),
    ("bb_o7_03", "O-7", "highway", "Kuzey Marmara Otoyolu (O-7) Havalimanı – Eyüpsultan (Odayeri)", "arnavutkoy", "eyupsultan", 4, 6000.0, 2920.0, 110.0, "n", "n", [(28.8250, 41.2120)]),
    ("bb_o7_04", "O-7", "highway", "Kuzey Marmara Otoyolu (O-7) Odayeri – Sarıyer (Uskumruköy)", "eyupsultan", "sariyer", 4, 6000.0, 3050.0, 110.0, "n", "n", [(28.9750, 41.2150)]),
    ("bb_o7_05", "O-7", "highway", "Yavuz Sultan Selim Köprüsü (O-7 Kuzey Boğaz Geçişi)", "sariyer", "beykoz", 4, 6200.0, 3280.0, 105.0, "n", "n", [(29.1112, 41.2028)]),
    ("bb_o7_06", "O-7", "highway", "Kuzey Marmara Otoyolu (O-7) Riva – Çekmeköy (Reşadiye)", "beykoz", "cekmekoy", 4, 6000.0, 2940.0, 110.0, "n", "n", [(29.2150, 41.1150)]),
    ("bb_o7_07", "O-7", "highway", "Kuzey Marmara Otoyolu (O-7) Çekmeköy – Şile Bağlantısı", "cekmekoy", "sile", 4, 5600.0, 2240.0, 105.0, "e", "s", [(29.4150, 41.0950)]),
    ("bb_o7_08", "O-7", "highway", "Kuzey Marmara Otoyolu (O-7) Paşaköy – Pendik (Kurnaköy)", "sile", "pendik", 4, 5800.0, 2480.0, 105.0, "s", "n", [(29.3650, 41.0150)]),

    # === 4. Cross-Connectors: Basın Ekspres, Avrasya Tüneli, Şile Otoyolu, Sahil Yolu & District Links ===
    # Basın Ekspres Yolu (North-South Western Spine)
    ("bb_be_01", "Basın Ekspres", "highway", "Basın Ekspres Yolu (Başakşehir – Bağcılar)", "basaksehir", "bagcilar", 4, 4800.0, 3680.0, 80.0, "s", "w", []),
    ("bb_be_02", "Basın Ekspres", "highway", "Basın Ekspres Yolu (Bağcılar – Küçükçekmece)", "bagcilar", "kucukcekmece", 4, 4800.0, 3780.0, 80.0, "w", "e", []),
    ("bb_be_03", "Basın Ekspres", "highway", "Basın Ekspres Yolu (Küçükçekmece – Bahçelievler)", "kucukcekmece", "bahcelievler", 4, 4800.0, 3840.0, 80.0, "e", "w", []),
    ("bb_be_04", "Basın Ekspres", "highway", "Basın Ekspres – Atatürk Havalimanı (Bahçelievler – Bakırköy)", "bahcelievler", "bakirkoy", 4, 4600.0, 3450.0, 75.0, "s", "w", []),

    # Avrasya Tüneli (Subsea Bosphorus Road Tunnel)
    ("bb_avr_01", "Avrasya Tüneli", "highway", "Avrasya Tüneli (Yenikapı – Haydarpaşa Boğaz Geçişi)", "fatih", "kadikoy", 4, 4400.0, 3420.0, 75.0, "avrasya", "avrasya", [(28.9855, 41.0010), (29.0085, 40.9965)]),

    # Şile Otoyolu (D-020 Anatolian Spine)
    ("bb_sile_01", "Şile Otoyolu", "highway", "Şile Otoyolu (Üsküdar – Ümraniye)", "uskudar", "umraniye", 4, 4800.0, 3580.0, 85.0, "e", "w", []),
    ("bb_sile_02", "Şile Otoyolu", "highway", "Şile Otoyolu (Ümraniye – Çekmeköy)", "umraniye", "cekmekoy", 4, 4800.0, 3420.0, 90.0, "n", "w", []),
    ("bb_sile_03", "Şile Otoyolu", "highway", "Şile Otoyolu (Çekmeköy – Şile)", "cekmekoy", "sile", 3, 3800.0, 2150.0, 90.0, "e", "w", [(29.4350, 41.1250)]),

    # Marmara Sahil Yolu (European + Asian Coasts)
    ("bb_shl_e1", "Marmara Sahil", "arterial", "Marmara Sahil Yolu (Büyükçekmece – Beylikdüzü)", "buyukcekmece", "beylikduzu", 3, 2800.0, 1780.0, 60.0, "s", "s", []),
    ("bb_shl_e2", "Marmara Sahil", "arterial", "Marmara Sahil Yolu (Beylikdüzü – Avcılar)", "beylikduzu", "avcilar", 3, 2800.0, 1920.0, 60.0, "s", "s", []),
    ("bb_shl_e3", "Marmara Sahil", "arterial", "Marmara Sahil Yolu (Avcılar – Küçükçekmece)", "avcilar", "kucukcekmece", 3, 2900.0, 2040.0, 60.0, "s", "s", []),
    ("bb_shl_e4", "Marmara Sahil", "arterial", "Rauf Orbay Sahil Yolu (Küçükçekmece – Bakırköy)", "kucukcekmece", "bakirkoy", 3, 3200.0, 2380.0, 65.0, "s", "s", []),
    ("bb_shl_e5", "Marmara Sahil", "arterial", "Kennedy Sahil Yolu (Bakırköy – Zeytinburnu)", "bakirkoy", "zeytinburnu", 3, 3300.0, 2480.0, 65.0, "e", "s", []),
    ("bb_shl_e6", "Marmara Sahil", "arterial", "Kennedy Sahil Yolu (Zeytinburnu – Fatih)", "zeytinburnu", "fatih", 3, 3300.0, 2520.0, 65.0, "s", "sahil_west", []),
    ("bb_shl_a1", "Marmara Sahil", "arterial", "Harem – Kadıköy Sahil Yolu", "uskudar", "kadikoy", 3, 3100.0, 2260.0, 60.0, "w", "sahil_west", []),
    ("bb_shl_a2", "Marmara Sahil", "arterial", "Turgut Özal Sahil Bulvarı (Bostancı – Maltepe)", "kadikoy", "maltepe", 3, 3200.0, 2340.0, 65.0, "sahil_east", "s", []),
    ("bb_shl_a3", "Marmara Sahil", "arterial", "Turgut Özal Sahil Bulvarı (Maltepe – Kartal)", "maltepe", "kartal", 3, 3200.0, 2280.0, 65.0, "s", "s", []),
    ("bb_shl_a4", "Marmara Sahil", "arterial", "Turgut Özal Sahil Bulvarı (Kartal – Pendik)", "kartal", "pendik", 3, 3100.0, 2180.0, 65.0, "s", "s", []),
    ("bb_shl_a5", "Marmara Sahil", "arterial", "Marmara Sahil Yolu (Pendik – Tuzla Marina)", "pendik", "tuzla", 3, 2900.0, 1950.0, 65.0, "s", "s", []),

    # Additional Urban Arterial Inter-District Connectors (ensuring full 2-edge connectivity across all 38 mainland districts)
    ("bb_lnk_01", "Arterial Link", "arterial", "Eski Londra Asfaltı (Bahçelievler – Güngören)", "bahcelievler", "gungoren", 3, 2800.0, 2050.0, 55.0, "e", "s", []),
    ("bb_lnk_02", "Arterial Link", "arterial", "Merter – Cevizlibağ Bağlantısı (Güngören – Zeytinburnu)", "gungoren", "zeytinburnu", 3, 2900.0, 2120.0, 55.0, "e", "n", []),
    ("bb_lnk_03", "Arterial Link", "arterial", "Güngören – Esenler Davutpaşa Bağlantısı", "gungoren", "esenler", 3, 2700.0, 1880.0, 55.0, "n", "s", []),
    ("bb_lnk_04", "Arterial Link", "arterial", "Bağcılar – Bahçelievler (Güneşli – Kocasinan)", "bagcilar", "bahcelievler", 3, 2800.0, 1980.0, 55.0, "s", "n", []),
    ("bb_lnk_05", "Arterial Link", "arterial", "Topkapı – Vatan Geçişi (Zeytinburnu – Fatih)", "zeytinburnu", "fatih", 3, 3100.0, 2320.0, 60.0, "e", "d100_west", []),
    ("bb_lnk_06", "Arterial Link", "arterial", "Atatürk & Galata Köprüsü (Fatih – Beyoğlu)", "fatih", "beyoglu", 3, 3200.0, 2420.0, 55.0, "halic_north", "s", []),
    ("bb_lnk_07", "Arterial Link", "arterial", "Dolmabahçe Sahil Yolu (Beyoğlu – Beşiktaş)", "beyoglu", "besiktas", 3, 3100.0, 2360.0, 55.0, "e", "sahil_west", []),
    ("bb_lnk_08", "Arterial Link", "arterial", "Halaskargazi – Taksim Bağlantısı (Beyoğlu – Şişli)", "beyoglu", "sisli", 3, 2900.0, 2180.0, 50.0, "n", "s", []),
    ("bb_lnk_09", "Arterial Link", "arterial", "Piyalepaşa – Çağlayan Bağlantısı (Beyoğlu – Kağıthane)", "beyoglu", "kagithane", 3, 2900.0, 2080.0, 55.0, "w", "s", []),
    ("bb_lnk_10", "Arterial Link", "arterial", "Büyükdere – 4. Levent Bağlantısı (Beşiktaş – Kağıthane)", "besiktas", "kagithane", 3, 3200.0, 2380.0, 60.0, "tem_north", "e", []),
    ("bb_lnk_11", "Arterial Link", "arterial", "Büyükdere – Maslak Bağlantısı (Beşiktaş – Sarıyer)", "besiktas", "sariyer", 4, 4600.0, 3480.0, 70.0, "tem_north", "s", []),
    ("bb_lnk_12", "Arterial Link", "arterial", "Ayvansaray – Eyüpsultan Haliç Bağlantısı", "fatih", "eyupsultan", 3, 2900.0, 2060.0, 55.0, "eyup", "s", []),
    ("bb_lnk_13", "Arterial Link", "arterial", "Otogar – Bayrampaşa – Esenler Bağlantısı", "bayrampasa", "esenler", 3, 3000.0, 2180.0, 60.0, "w", "e", []),
    ("bb_lnk_14", "Arterial Link", "arterial", "Rami – Gaziosmanpaşa Bağlantısı", "bayrampasa", "gaziosmanpasa", 3, 2700.0, 1890.0, 55.0, "n", "s", []),
    ("bb_lnk_15", "Arterial Link", "arterial", "Eski Edirne Asfaltı (Gaziosmanpaşa – Sultangazi)", "gaziosmanpasa", "sultangazi", 3, 3100.0, 2320.0, 60.0, "w", "s", []),
    ("bb_lnk_16", "Arterial Link", "arterial", "Başakşehir – Sultangazi (Cebeci) Bağlantısı", "basaksehir", "sultangazi", 3, 3000.0, 2150.0, 65.0, "n", "w", []),
    ("bb_lnk_17", "Arterial Link", "arterial", "Habibler – Arnavutköy Eski Edirne Asfaltı", "sultangazi", "arnavutkoy", 3, 3000.0, 2180.0, 70.0, "n", "s", []),
    ("bb_lnk_18", "Arterial Link", "arterial", "Alibeyköy – Sultangazi (Gazi) Bağlantısı", "eyupsultan", "sultangazi", 3, 2800.0, 1960.0, 60.0, "w", "e", []),
    ("bb_lnk_19", "Arterial Link", "arterial", "Haramidere Bağlantı Yolu (Esenyurt – Beylikdüzü)", "esenyurt", "beylikduzu", 3, 3200.0, 2420.0, 65.0, "s", "n", []),
    ("bb_lnk_20", "Arterial Link", "arterial", "Ispartakule – Avcılar Bağlantısı (Esenyurt – Avcılar)", "esenyurt", "avcilar", 3, 3100.0, 2280.0, 65.0, "e", "n", []),
    ("bb_lnk_21", "Arterial Link", "arterial", "Hadımköy – Büyükçekmece Bağlantısı (Esenyurt – Büyükçekmece)", "esenyurt", "buyukcekmece", 3, 2900.0, 1920.0, 70.0, "w", "n", []),
    ("bb_lnk_22", "Arterial Link", "arterial", "Çatalca – Büyükçekmece Karayolu (D-569)", "catalca", "buyukcekmece", 3, 2800.0, 1740.0, 75.0, "s", "n", []),
    ("bb_lnk_23", "Arterial Link", "arterial", "Ümraniye – Ataşehir (Finanskent) Bağlantısı", "umraniye", "atasehir", 3, 3400.0, 2580.0, 65.0, "s", "n", []),
    ("bb_lnk_24", "Arterial Link", "arterial", "Sancaktepe – Çekmeköy (Taşdelen) Bağlantısı", "sancaktepe", "cekmekoy", 3, 3100.0, 2240.0, 65.0, "n", "s", []),
    ("bb_lnk_25", "Arterial Link", "arterial", "Sancaktepe – Ataşehir (Ferhatpaşa) Bağlantısı", "sancaktepe", "atasehir", 3, 3100.0, 2260.0, 65.0, "w", "e", []),
    ("bb_lnk_26", "Arterial Link", "arterial", "Samandıra – Kartal Bağlantı Yolu", "sancaktepe", "kartal", 3, 3300.0, 2480.0, 70.0, "s", "n", []),
    ("bb_lnk_27", "Arterial Link", "arterial", "Üsküdar – Beykoz Boğaz Sahil Yolu", "uskudar", "beykoz", 2, 2100.0, 1480.0, 55.0, "n", "s", []),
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


def _polyline_length_km(coords: list[tuple[float, float]]) -> float:
    if len(coords) < 2:
        return 0.35
    total = 0.0
    for i in range(len(coords) - 1):
        total += _haversine_km(coords[i], coords[i + 1])
    return round(max(0.18, total), 3)


def _curved_waypoints(
    p1: tuple[float, float],
    p2: tuple[float, float],
    bend_sign: float = 1.0,
    bend_ratio: float = 0.08,
) -> list[tuple[float, float]]:
    """Generate a subtle organic midpoint bend so road polylines look realistic."""
    dx = p2[0] - p1[0]
    dy = p2[1] - p1[1]
    if abs(dx) < 1e-6 and abs(dy) < 1e-6:
        return []
    mx = (p1[0] + p2[0]) * 0.5 - dy * bend_ratio * bend_sign
    my = (p1[1] + p2[1]) * 0.5 + dx * bend_ratio * bend_sign
    return [(round(mx, 6), round(my, 6))]


def _primary_polygon(geom: Any) -> Polygon | None:
    if geom is None or geom.is_empty:
        return None
    if isinstance(geom, Polygon):
        return geom
    if isinstance(geom, MultiPolygon):
        polys = [p for p in geom.geoms if isinstance(p, Polygon) and not p.is_empty]
        if polys:
            return max(polys, key=lambda p: p.area)
    return None


def _ensure_anchor_inside(
    core_lng: float,
    core_lat: float,
    fallback_lng: float,
    fallback_lat: float,
    geom: Any,
) -> tuple[float, float]:
    if geom is None or geom.is_empty:
        return round(core_lng, 6), round(core_lat, 6)
    if geom.covers(Point(core_lng, core_lat)):
        return round(core_lng, 6), round(core_lat, 6)
    if geom.covers(Point(fallback_lng, fallback_lat)):
        return round(fallback_lng, 6), round(fallback_lat, 6)
    main_poly = _primary_polygon(geom)
    rep = main_poly.representative_point() if main_poly is not None else geom.representative_point()
    return round(float(rep.x), 6), round(float(rep.y), 6)


def _clamp_point_inside(
    cand_lng: float,
    cand_lat: float,
    anchor_lng: float,
    anchor_lat: float,
    geom: Any,
) -> tuple[float, float]:
    """Ensure candidate coordinate lies strictly inside the district polygon."""
    if geom is None or geom.is_empty:
        return round(cand_lng, 6), round(cand_lat, 6)
    if geom.covers(Point(cand_lng, cand_lat)):
        return round(cand_lng, 6), round(cand_lat, 6)

    lo, hi = 0.0, 1.0
    best_x, best_y = anchor_lng, anchor_lat
    for _ in range(12):
        mid = (lo + hi) * 0.5
        mx = anchor_lng + (cand_lng - anchor_lng) * mid
        my = anchor_lat + (cand_lat - anchor_lat) * mid
        if geom.covers(Point(mx, my)):
            best_x, best_y = mx, my
            lo = mid
        else:
            hi = mid

    # Nudge slightly inward from exact polygon boundary so point sits cleanly inside
    in_x = anchor_lng + (best_x - anchor_lng) * 0.88
    in_y = anchor_lat + (best_y - anchor_lat) * 0.88
    if geom.covers(Point(in_x, in_y)):
        return round(in_x, 6), round(in_y, 6)
    return round(best_x, 6), round(best_y, 6)


def _direction_vector(dir_code: str) -> tuple[float, float]:
    vectors = {
        "n": (0.12, 1.0),
        "e": (1.0, 0.08),
        "s": (-0.10, -1.0),
        "w": (-1.0, -0.06),
    }
    return vectors.get(dir_code, (0.5, 0.5))


async def seed_istanbul_traffic_coverage(session: AsyncSession) -> dict[str, Any]:
    """Idempotently generate 39-district local road rings and metropolitan highway backbones.

    Preserves Kadıköy, Beşiktaş, and Fatih pilot street meshes verbatim and links all
    38 mainland districts into a single connected Istanbul metropolitan road graph.
    """
    # 1. Load all Istanbul districts directly from PostGIS `districts`
    d_rows = (
        await session.execute(
            select(
                District.id,
                District.slug,
                District.name,
                District.side,
                District.population,
                District.center_lng,
                District.center_lat,
                func.ST_AsGeoJSON(func.coalesce(District.geom_lod1, District.geom)).label("geojson"),
            ).where(District.city_slug == CITY_SLUG)
        )
    ).all()

    if not d_rows:
        logger.warning("No Istanbul districts found in PostGIS; skipping traffic coverage generation.")
        return {
            "districts_generated": 0,
            "nodes_created": 0,
            "edges_created": 0,
            "backbone_edges_created": 0,
            "skipped_districts": 0,
        }

    districts_by_slug: dict[str, dict[str, Any]] = {}
    districts_by_id: dict[int, str] = {}
    for r in d_rows:
        geom = shape(json.loads(r.geojson)) if r.geojson else None
        if geom is not None and not geom.is_valid:
            geom = geom.buffer(0)
        districts_by_slug[str(r.slug)] = {
            "id": int(r.id),
            "slug": str(r.slug),
            "name": str(r.name),
            "side": str(r.side),
            "population": int(r.population or 150_000),
            "center_lng": float(r.center_lng),
            "center_lat": float(r.center_lat),
            "geom": geom,
        }
        districts_by_id[int(r.id)] = str(r.slug)

    # 2. Load existing Istanbul traffic nodes & edges to guarantee strict idempotency
    existing_node_rows = (
        await session.execute(
            select(
                InfraNode.id,
                InfraNode.district_id,
                InfraNode.node_type,
                InfraNode.properties,
                func.ST_X(InfraNode.geom).label("lng"),
                func.ST_Y(InfraNode.geom).label("lat"),
            ).where(
                InfraNode.city_slug == CITY_SLUG,
                InfraNode.domain == "traffic",
                InfraNode.node_type.in_(TRAFFIC_NODE_TYPES),
            )
        )
    ).all()

    existing_districts: set[str] = set()
    # Map (district_slug, role_or_code) -> (node_id, lng, lat)
    nodes_by_code: dict[str, tuple[uuid.UUID, float, float]] = {}
    nodes_by_district: dict[str, list[tuple[uuid.UUID, str, float, float]]] = {}

    for row in existing_node_rows:
        props = dict(row.properties or {})
        d_slug = str(props.get("district_slug") or districts_by_id.get(row.district_id or -1, ""))
        if not d_slug:
            continue
        existing_districts.add(d_slug)
        code = str(props.get("code") or "")
        entry = (row.id, code, float(row.lng), float(row.lat))
        nodes_by_district.setdefault(d_slug, []).append(entry)
        if code:
            nodes_by_code[code] = (row.id, float(row.lng), float(row.lat))

    existing_edge_rows = (
        await session.execute(
            select(
                InfraEdge.source_node_id,
                InfraEdge.target_node_id,
                InfraEdge.properties,
            ).where(
                InfraEdge.city_slug == CITY_SLUG,
                InfraEdge.domain == "traffic",
            )
        )
    ).all()

    existing_edge_codes: set[str] = set()
    used_node_pairs: set[frozenset[uuid.UUID]] = set()
    for er in existing_edge_rows:
        props = dict(er.properties or {})
        code = str(props.get("code") or "")
        if code:
            existing_edge_codes.add(code)
        if er.source_node_id and er.target_node_id:
            used_node_pairs.add(frozenset((er.source_node_id, er.target_node_id)))

    # 3. Generate 2-edge-connected ring/grid intersections & roads for all missing districts
    districts_generated = 0
    nodes_created = 0
    edges_created = 0
    skipped_districts = 0

    for d_slug, d_info in sorted(districts_by_slug.items()):
        if d_slug in existing_districts:
            skipped_districts += 1
            continue

        spec = DISTRICT_TRAFFIC_SPECS.get(d_slug)
        geom = d_info["geom"]
        pop = d_info["population"]
        pop_factor = max(0.55, min(1.35, pop / 420_000.0))

        if spec is not None:
            core_lng, core_lat = spec["core"]
            spread_lng, spread_lat = spec["spread"]
            nh_default = spec["neighborhood"]
            hub_name = spec["hub"]
            sat_specs = spec["satellites"]
            road_names = spec["roads"]
        else:
            core_lng, core_lat = d_info["center_lng"], d_info["center_lat"]
            if geom is not None and not geom.is_empty:
                minx, miny, maxx, maxy = geom.bounds
                spread_lng = max(0.008, min(0.028, (maxx - minx) * 0.28))
                spread_lat = max(0.007, min(0.022, (maxy - miny) * 0.28))
            else:
                spread_lng, spread_lat = 0.015, 0.012
            nh_default = f"{d_info['name']} Merkez"
            hub_name = f"{d_info['name']} Meydan Kavşağı"
            sat_specs = [
                ("n", "interchange", f"{d_info['name']} Kuzey Kavşağı", f"{d_info['name']} Kuzey"),
                ("e", "intersection", f"{d_info['name']} Doğu Kavşağı", f"{d_info['name']} Doğu"),
                ("s", "intersection", f"{d_info['name']} Güney Kavşağı", f"{d_info['name']} Güney"),
                ("w", "intersection", f"{d_info['name']} Batı Kavşağı", f"{d_info['name']} Batı"),
            ]
            road_names = [
                f"{d_info['name']} Kuzey Bulvarı",
                f"{d_info['name']} Doğu Caddesi",
                f"{d_info['name']} Güney Caddesi",
                f"{d_info['name']} Batı Bulvarı",
                f"{d_info['name']} Kuzeydoğu Çevre Yolu",
                f"{d_info['name']} Güneydoğu Caddesi",
                f"{d_info['name']} Güneybatı Caddesi",
                f"{d_info['name']} Kuzeybatı Bağlantı Yolu",
            ]

        # Anchor central hub strictly inside district polygon
        hub_lng, hub_lat = _ensure_anchor_inside(
            core_lng, core_lat, d_info["center_lng"], d_info["center_lat"], geom
        )
        hub_code = f"{d_slug}_t_c"
        hub_node = InfraNode(
            city_slug=CITY_SLUG,
            domain="traffic",
            node_type="hub",
            name=hub_name,
            district_id=d_info["id"],
            status="operational",
            properties={
                "code": hub_code,
                "district_slug": d_slug,
                "neighborhood": nh_default,
                "pilot_network": True,
            },
            geom=from_shape(Point(hub_lng, hub_lat), srid=4326),
        )
        session.add(hub_node)
        local_nodes: dict[str, tuple[InfraNode, str, float, float]] = {
            "c": (hub_node, nh_default, hub_lng, hub_lat)
        }
        nodes_created += 1

        sat_order: list[str] = []
        for dir_code, n_type, n_name, nh_name in sat_specs:
            vx, vy = _direction_vector(dir_code)
            raw_lng = hub_lng + vx * spread_lng
            raw_lat = hub_lat + vy * spread_lat
            pt_lng, pt_lat = _clamp_point_inside(raw_lng, raw_lat, hub_lng, hub_lat, geom)

            # Guarantee non-degenerate spacing from central hub
            if _haversine_km((hub_lng, hub_lat), (pt_lng, pt_lat)) < 0.18:
                pt_lng = round(hub_lng + vx * 0.0032, 6)
                pt_lat = round(hub_lat + vy * 0.0024, 6)

            code = f"{d_slug}_t_{dir_code}"
            node = InfraNode(
                city_slug=CITY_SLUG,
                domain="traffic",
                node_type=n_type,
                name=n_name,
                district_id=d_info["id"],
                status="operational",
                properties={
                    "code": code,
                    "district_slug": d_slug,
                    "neighborhood": nh_name,
                    "pilot_network": True,
                },
                geom=from_shape(Point(pt_lng, pt_lat), srid=4326),
            )
            session.add(node)
            local_nodes[dir_code] = (node, nh_name, pt_lng, pt_lat)
            sat_order.append(dir_code)
            nodes_created += 1

        await session.flush()

        # Register newly flushed nodes for backbone linking
        for dir_code, (node_obj, _, n_lng, n_lat) in local_nodes.items():
            code = f"{d_slug}_t_{dir_code}"
            nodes_by_code[code] = (node_obj.id, n_lng, n_lat)
            nodes_by_district.setdefault(d_slug, []).append((node_obj.id, code, n_lng, n_lat))

        # Build wheel/K4 topology (4 spokes + 4 ring edges = 8 edges for 5-node districts;
        # 3 spokes + 3 ring edges = 6 edges for Adalar 4-node island -> always 2-edge-connected!)
        local_edge_specs: list[tuple[str, str, str, int, float, float, float]] = []
        # Radial arterial spokes from center hub
        for idx, scode in enumerate(sat_order):
            is_arterial = d_slug != "adalar"
            r_class = "arterial" if is_arterial else "collector"
            lanes = 3 if (is_arterial and pop_factor >= 0.85) else 2
            cap_vph = round((2950.0 if lanes == 3 else 2050.0) * (0.72 if d_slug == "adalar" else 1.0), 0)
            base_flow = round(cap_vph * (0.58 + 0.16 * min(1.0, pop_factor)), 0)
            free_spd = 55.0 if is_arterial else 35.0
            r_name = road_names[idx] if idx < len(road_names) else f"{d_info['name']} Ana Caddesi {idx + 1}"
            local_edge_specs.append(("c", scode, r_class, lanes, cap_vph, base_flow, free_spd))

        # Outer collector/arterial ring connecting satellites cyclically
        n_sats = len(sat_order)
        for idx in range(n_sats):
            a_key = sat_order[idx]
            b_key = sat_order[(idx + 1) % n_sats]
            r_class = "arterial" if (idx % 2 == 0 and pop_factor >= 0.95 and d_slug != "adalar") else "collector"
            lanes = 2
            cap_vph = 1950.0 if r_class == "arterial" else (1150.0 if d_slug == "adalar" else 1550.0)
            base_flow = round(cap_vph * (0.52 + 0.14 * min(1.0, pop_factor)), 0)
            free_spd = 50.0 if r_class == "arterial" else (32.0 if d_slug == "adalar" else 45.0)
            local_edge_specs.append((a_key, b_key, r_class, lanes, cap_vph, base_flow, free_spd))

        for idx, (src_k, dst_k, r_class, lanes, cap_vph, base_flow, free_spd) in enumerate(local_edge_specs):
            src_node, src_nh, s_lng, s_lat = local_nodes[src_k]
            dst_node, dst_nh, t_lng, t_lat = local_nodes[dst_k]
            pair = frozenset((src_node.id, dst_node.id))
            if src_node.id == dst_node.id or pair in used_node_pairs:
                continue

            r_name = road_names[idx] if idx < len(road_names) else f"{d_info['name']} Caddesi {idx + 1}"
            edge_code = f"{d_slug}_r_{idx + 1:02d}"
            bend_sign = 1.0 if idx % 2 == 0 else -1.0
            waypoints = _curved_waypoints((s_lng, s_lat), (t_lng, t_lat), bend_sign=bend_sign, bend_ratio=0.07)
            line_coords = [(s_lng, s_lat), *waypoints, (t_lng, t_lat)]
            length_km = _polyline_length_km(line_coords)

            edge = InfraEdge(
                city_slug=CITY_SLUG,
                domain="traffic",
                edge_type=r_class,
                name=r_name,
                source_node_id=src_node.id,
                target_node_id=dst_node.id,
                capacity=float(cap_vph),
                current_load=float(base_flow),
                status="operational",
                properties={
                    "code": edge_code,
                    "district_slug": d_slug,
                    "neighborhood": src_nh if src_k != "c" else dst_nh,
                    "road_name": r_name,
                    "road_class": r_class,
                    "lanes": int(lanes),
                    "length_km": length_km,
                    "capacity_vph": float(cap_vph),
                    "base_flow_vph": float(base_flow),
                    "free_flow_speed_kmh": float(free_spd),
                    "pilot_network": True,
                },
                geom=from_shape(LineString(line_coords), srid=4326),
            )
            session.add(edge)
            used_node_pairs.add(pair)
            existing_edge_codes.add(edge_code)
            edges_created += 1

        districts_generated += 1

    # 4. Link all 38 mainland districts via Real Metropolitan Highway Backbones & Cross-Connectors
    def _resolve_endpoint(
        d_slug: str,
        hint: str,
        target_coords: tuple[float, float] | None = None,
    ) -> tuple[uuid.UUID, float, float] | None:
        # Check pilot preferred anchors first
        pilot_anchors = PILOT_CORRIDOR_ANCHORS.get(d_slug, {}).get(hint)
        if pilot_anchors:
            for code in pilot_anchors:
                if code in nodes_by_code:
                    return nodes_by_code[code]

        # Check generated directional node code `{slug}_t_{hint}`
        direct_code = f"{d_slug}_t_{hint}"
        if direct_code in nodes_by_code:
            return nodes_by_code[direct_code]

        # Fallback to central hub `{slug}_t_c`
        center_code = f"{d_slug}_t_c"
        if center_code in nodes_by_code:
            return nodes_by_code[center_code]

        # Nearest node in district toward target coordinates
        pool = nodes_by_district.get(d_slug) or []
        if not pool:
            return None
        if target_coords is not None:
            best = min(pool, key=lambda n: _haversine_km((n[2], n[3]), target_coords))
            return (best[0], best[2], best[3])
        return (pool[0][0], pool[0][2], pool[0][3])

    backbone_edges_created = 0
    for (
        code,
        corridor,
        road_class,
        road_name,
        src_d,
        dst_d,
        lanes,
        cap_vph,
        base_flow,
        free_spd,
        src_hint,
        dst_hint,
        custom_wps,
    ) in METROPOLITAN_BACKBONE_EDGES:
        if code in existing_edge_codes:
            continue
        if src_d not in nodes_by_district or dst_d not in nodes_by_district:
            continue

        dst_center = (
            districts_by_slug[dst_d]["center_lng"],
            districts_by_slug[dst_d]["center_lat"],
        ) if dst_d in districts_by_slug else None
        src_center = (
            districts_by_slug[src_d]["center_lng"],
            districts_by_slug[src_d]["center_lat"],
        ) if src_d in districts_by_slug else None

        src_ep = _resolve_endpoint(src_d, src_hint, dst_center)
        dst_ep = _resolve_endpoint(dst_d, dst_hint, src_center)
        if src_ep is None or dst_ep is None:
            continue

        # Avoid duplicate (u, v) edge pair in simple undirected nx.Graph
        pair = frozenset((src_ep[0], dst_ep[0]))
        if src_ep[0] == dst_ep[0] or pair in used_node_pairs:
            # Find closest unused pair across the two districts
            alt_found = None
            src_pool = nodes_by_district[src_d]
            dst_pool = nodes_by_district[dst_d]
            best_dist = float("inf")
            for sn in src_pool:
                for dn in dst_pool:
                    p = frozenset((sn[0], dn[0]))
                    if sn[0] == dn[0] or p in used_node_pairs:
                        continue
                    dist = _haversine_km((sn[2], sn[3]), (dn[2], dn[3]))
                    if dist < best_dist:
                        best_dist = dist
                        alt_found = ((sn[0], sn[2], sn[3]), (dn[0], dn[2], dn[3]))
            if alt_found is None:
                continue
            src_ep, dst_ep = alt_found
            pair = frozenset((src_ep[0], dst_ep[0]))

        s_pt = (src_ep[1], src_ep[2])
        t_pt = (dst_ep[1], dst_ep[2])
        waypoints = list(custom_wps) if custom_wps else _curved_waypoints(s_pt, t_pt, bend_sign=1.0, bend_ratio=0.05)
        line_coords = [s_pt, *waypoints, t_pt]
        length_km = _polyline_length_km(line_coords)

        src_name = districts_by_slug.get(src_d, {}).get("name", src_d.title())
        dst_name = districts_by_slug.get(dst_d, {}).get("name", dst_d.title())

        edge = InfraEdge(
            city_slug=CITY_SLUG,
            domain="traffic",
            edge_type=road_class,
            name=road_name,
            source_node_id=src_ep[0],
            target_node_id=dst_ep[0],
            capacity=float(cap_vph),
            current_load=float(base_flow),
            status="operational",
            properties={
                "code": code,
                "corridor": corridor,
                "is_backbone": True,
                "district_slug": src_d,
                "to_district_slug": dst_d,
                "neighborhood": f"{src_name} – {dst_name}",
                "road_name": road_name,
                "road_class": road_class,
                "lanes": int(lanes),
                "length_km": length_km,
                "capacity_vph": float(cap_vph),
                "base_flow_vph": float(base_flow),
                "free_flow_speed_kmh": float(free_spd),
                "pilot_network": True,
            },
            geom=from_shape(LineString(line_coords), srid=4326),
        )
        session.add(edge)
        used_node_pairs.add(pair)
        existing_edge_codes.add(code)
        backbone_edges_created += 1

    await session.commit()
    logger.info(
        "Istanbul 39-district traffic coverage synced: %d new districts (%d skipped), "
        "%d nodes, %d local roads, %d metropolitan backbone links.",
        districts_generated,
        skipped_districts,
        nodes_created,
        edges_created,
        backbone_edges_created,
    )
    return {
        "districts_generated": districts_generated,
        "skipped_districts": skipped_districts,
        "nodes_created": nodes_created,
        "edges_created": edges_created,
        "backbone_edges_created": backbone_edges_created,
    }


# Convenience aliases for modular coverage orchestrators
seed_istanbul_traffic_full = seed_istanbul_traffic_coverage
seed_traffic_coverage = seed_istanbul_traffic_coverage
generate_istanbul_traffic_network = seed_istanbul_traffic_coverage

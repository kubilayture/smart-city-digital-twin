"""Idempotent seeder for Istanbul's 7 major İSKİ dams, detailed pilot water DAGs, and critical facility links."""

from __future__ import annotations

import logging
from typing import Any

from geoalchemy2.shape import from_shape
from shapely.geometry import LineString, Point
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models import District, Facility, InfraEdge, InfraNode

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# 7 Real Istanbul İSKİ Dams
# ---------------------------------------------------------------------------
ISTANBUL_DAMS: list[dict[str, Any]] = [
    {
        "key": "omerli",
        "name": "Ömerli Barajı",
        "district_slug": "cekmekoy",
        "side": "asia",
        "capacity_mcm": 235.37,
        "fill_pct": 64.2,
        "daily_supply_m3": 985000,
        "lng": 29.3550,
        "lat": 41.0620,
    },
    {
        "key": "terkos",
        "name": "Terkos (Durusu) Barajı",
        "district_slug": "arnavutkoy",
        "side": "europe",
        "capacity_mcm": 162.24,
        "fill_pct": 71.8,
        "daily_supply_m3": 640000,
        "lng": 28.6150,
        "lat": 41.3250,
    },
    {
        "key": "buyukcekmece",
        "name": "Büyükçekmece Barajı",
        "district_slug": "buyukcekmece",
        "side": "europe",
        "capacity_mcm": 148.94,
        "fill_pct": 62.5,
        "daily_supply_m3": 380000,
        "lng": 28.5600,
        "lat": 41.0550,
    },
    {
        "key": "darlik",
        "name": "Darlık Barajı",
        "district_slug": "sile",
        "side": "asia",
        "capacity_mcm": 107.50,
        "fill_pct": 74.1,
        "daily_supply_m3": 320000,
        "lng": 29.5600,
        "lat": 41.1050,
    },
    {
        "key": "sazlidere",
        "name": "Sazlıdere Barajı",
        "district_slug": "arnavutkoy",
        "side": "europe",
        "capacity_mcm": 88.73,
        "fill_pct": 54.6,
        "daily_supply_m3": 215000,
        "lng": 28.7120,
        "lat": 41.1230,
    },
    {
        "key": "alibeykoy",
        "name": "Alibeyköy Barajı",
        "district_slug": "eyupsultan",
        "side": "europe",
        "capacity_mcm": 34.14,
        "fill_pct": 58.6,
        "daily_supply_m3": 145000,
        "lng": 28.9180,
        "lat": 41.1020,
    },
    {
        "key": "elmali",
        "name": "Elmalı Barajı",
        "district_slug": "beykoz",
        "side": "asia",
        "capacity_mcm": 9.60,
        "fill_pct": 78.4,
        "daily_supply_m3": 62000,
        "lng": 29.1070,
        "lat": 41.0760,
    },
]


def _dam_status(fill_pct: float) -> str:
    if fill_pct < 40.0:
        return "critical"
    if fill_pct < 60.0:
        return "warning"
    return "normal"


# ---------------------------------------------------------------------------
# Detailed Street/Neighborhood Hydraulic DAGs for 3 Pilot Districts
# ---------------------------------------------------------------------------
# Node tuple: (code, node_type, name, neighborhood, lng, lat, extra_props)
# Edge tuple: (code, edge_type, name, street_name, neighborhood, src_code, dst_code,
#              diameter_mm, base_flow_ls, waypoints, extra_props)
#   waypoints are intermediate (lng, lat) vertices between src and dst to follow
#   real Istanbul street alignments cleanly.

PILOT_WATER_NETWORKS: dict[str, dict[str, Any]] = {
    # =======================================================================
    # 1. KADIKÖY (23 nodes, 25 pipes)
    # =======================================================================
    "kadikoy": {
        "nodes": [
            # Sources (2)
            ("kdk_res_acibadem", "reservoir", "Acıbadem Ana Su Deposu (İSKİ)", "Acıbadem", 29.0485, 41.0035, {"base_pressure_bar": 5.9, "elevation_m": 64}),
            ("kdk_pump_kozyatagi", "pump", "Kozyatağı Terfi Merkezi (İSKİ)", "Kozyatağı", 29.0960, 40.9795, {"base_pressure_bar": 5.6, "elevation_m": 48}),
            # Main Transmission Valves (4)
            ("kdk_mv_sogutlu", "main_valve", "Söğütlüçeşme Ana İsale Vanası (Ø1000)", "Osmanağa (Moda)", 29.0365, 40.9922, {"diameter_mm": 1000}),
            ("kdk_mv_goztepe", "main_valve", "Göztepe E-5 Ana İsale Vanası (Ø1200)", "Göztepe", 29.0565, 40.9885, {"diameter_mm": 1200}),
            ("kdk_mv_bagdat", "main_valve", "Bağdat Caddesi Doğu Ana Vana (Ø900)", "Suadiye", 29.0765, 40.9700, {"diameter_mm": 900}),
            ("kdk_mv_inonu", "main_valve", "Kozyatağı İnönü Ana Vana (Ø1000)", "Kozyatağı", 29.0895, 40.9755, {"diameter_mm": 1000}),
            # Zone / Street Valves (7)
            ("kdk_zv_rasimpasa", "zone_valve", "Rasimpaşa Rıhtım Bölge Vanası (Ø400)", "Rasimpaşa", 29.0298, 40.9942, {"diameter_mm": 400}),
            ("kdk_zv_bahariye", "zone_valve", "Bahariye–Moda Bölge Vanası (Ø450)", "Caferağa", 29.0295, 40.9878, {"diameter_mm": 450}),
            ("kdk_zv_kalamis", "zone_valve", "Kalamış Fener Bölge Vanası (Ø400)", "Fenerbahçe", 29.0418, 40.9785, {"diameter_mm": 400}),
            ("kdk_zv_fkgokay", "zone_valve", "Fahrettin Kerim Gökay Bölge Vanası (Ø500)", "Göztepe", 29.0588, 40.9825, {"diameter_mm": 500}),
            ("kdk_zv_caddebostan", "zone_valve", "Caddebostan İskele Bölge Vanası (Ø400)", "Caddebostan", 29.0642, 40.9718, {"diameter_mm": 400}),
            ("kdk_zv_suadiye", "zone_valve", "Suadiye İstasyon Bölge Vanası (Ø400)", "Suadiye", 29.0802, 40.9658, {"diameter_mm": 400}),
            ("kdk_zv_bostanci", "zone_valve", "Bostancı Sahil Bölge Vanası (Ø450)", "Bostancı", 29.0912, 40.9632, {"diameter_mm": 450}),
            # Distribution Junctions (10)
            ("kdk_j_acibadem", "junction", "Acıbadem Caddesi Kavşağı", "Acıbadem", 29.0432, 40.9998, {"street_name": "Acıbadem Caddesi"}),
            ("kdk_j_rasimpasa", "junction", "Haydarpaşa–Yeldeğirmeni Kavşağı", "Rasimpaşa", 29.0252, 40.9960, {"street_name": "Karakolhane Caddesi"}),
            ("kdk_j_osmanaga", "junction", "Söğütlüçeşme–Altıyol Kavşağı", "Osmanağa (Moda)", 29.0315, 40.9902, {"street_name": "Söğütlüçeşme Caddesi"}),
            ("kdk_j_moda", "junction", "Moda–Bahariye Caddesi Kavşağı", "Caferağa", 29.0258, 40.9838, {"street_name": "Moda Caddesi"}),
            ("kdk_j_fenerbahce", "junction", "Kalamış Fener–Bağdat Kavşağı", "Fenerbahçe", 29.0445, 40.9722, {"street_name": "Kalamış Fener Caddesi"}),
            ("kdk_j_goztepe", "junction", "Göztepe Hastane–E5 Kavşağı", "Göztepe", 29.0592, 40.9792, {"street_name": "Fahrettin Kerim Gökay Caddesi"}),
            ("kdk_j_caddebostan", "junction", "Caddebostan Bağdat–İskele Kavşağı", "Caddebostan", 29.0648, 40.9665, {"street_name": "Bağdat Caddesi"}),
            ("kdk_j_suadiye", "junction", "Suadiye Bağdat–Şemsettin Günaltay Kavşağı", "Suadiye", 29.0822, 40.9628, {"street_name": "Bağdat Caddesi"}),
            ("kdk_j_bostanci", "junction", "Bostancı Sahil–İskele Meydanı", "Bostancı", 29.0938, 40.9582, {"street_name": "Bostancı Sahil Yolu"}),
            ("kdk_j_kozyatagi", "junction", "Kozyatağı İnönü–Bayar Kavşağı", "Kozyatağı", 29.0918, 40.9732, {"street_name": "Kozyatağı İnönü Caddesi"}),
        ],
        "edges": [
            # Transmission mains
            ("kdk_e_01", "transmission", "Acıbadem Caddesi Ana İsale", "Acıbadem Caddesi", "Acıbadem", "kdk_res_acibadem", "kdk_j_acibadem", 900, 380.0, [(29.0462, 41.0020)], {}),
            ("kdk_e_02", "transmission", "Acıbadem–Söğütlüçeşme Ana İsale", "Söğütlüçeşme Caddesi", "Osmanağa (Moda)", "kdk_res_acibadem", "kdk_mv_sogutlu", 1000, 620.0, [(29.0445, 40.9980), (29.0408, 40.9946)], {}),
            ("kdk_e_03", "transmission", "Göztepe E-5 Ana İsale Hattı", "Fahrettin Kerim Gökay Caddesi", "Göztepe", "kdk_res_acibadem", "kdk_mv_goztepe", 1200, 840.0, [(29.0518, 40.9978), (29.0545, 40.9932)], {}),
            ("kdk_e_04", "transmission", "Göztepe–Suadiye Doğu İsale", "Fahrettin Kerim Gökay Caddesi", "Suadiye", "kdk_mv_goztepe", "kdk_mv_bagdat", 900, 510.0, [(29.0635, 40.9822), (29.0705, 40.9760)], {}),
            ("kdk_e_05", "transmission", "Kozyatağı İnönü Ana İsale", "Kozyatağı İnönü Caddesi", "Kozyatağı", "kdk_pump_kozyatagi", "kdk_mv_inonu", 1000, 560.0, [(29.0932, 40.9776)], {}),
            # Distribution lines
            ("kdk_e_06", "distribution", "Söğütlüçeşme Caddesi Dağıtım", "Söğütlüçeşme Caddesi", "Osmanağa (Moda)", "kdk_mv_sogutlu", "kdk_j_osmanaga", 600, 290.0, [(29.0342, 40.9912)], {}),
            ("kdk_e_07", "distribution", "Rasimpaşa Rıhtım Dağıtım", "Rıhtım Caddesi", "Rasimpaşa", "kdk_mv_sogutlu", "kdk_zv_rasimpasa", 400, 165.0, [(29.0332, 40.9935)], {}),
            ("kdk_e_08", "distribution", "Bahariye Caddesi Dağıtım", "Bahariye Caddesi", "Caferağa", "kdk_j_osmanaga", "kdk_zv_bahariye", 450, 210.0, [(29.0306, 40.9890)], {}),
            ("kdk_e_09", "distribution", "Kızıltoprak–Kalamış Dağıtım", "Bağdat Caddesi", "Fenerbahçe", "kdk_mv_sogutlu", "kdk_zv_kalamis", 400, 185.0, [(29.0388, 40.9862), (29.0405, 40.9820)], {}),
            ("kdk_e_10", "distribution", "Fahrettin Kerim Gökay Dağıtım", "Fahrettin Kerim Gökay Caddesi", "Göztepe", "kdk_mv_goztepe", "kdk_zv_fkgokay", 500, 310.0, [(29.0578, 40.9854)], {}),
            ("kdk_e_11", "distribution", "Göztepe–Caddebostan İniş Hattı", "Operatör Cemil Topuzlu Caddesi", "Caddebostan", "kdk_zv_fkgokay", "kdk_zv_caddebostan", 400, 195.0, [(29.0615, 40.9772)], {}),
            ("kdk_e_12", "distribution", "Suadiye İstasyon Dağıtım", "Bağdat Caddesi", "Suadiye", "kdk_mv_bagdat", "kdk_zv_suadiye", 450, 225.0, [(29.0785, 40.9678)], {}),
            ("kdk_e_13", "distribution", "Kozyatağı İnönü Caddesi Dağıtım", "Kozyatağı İnönü Caddesi", "Kozyatağı", "kdk_mv_inonu", "kdk_j_kozyatagi", 500, 270.0, [(29.0908, 40.9744)], {}),
            ("kdk_e_14", "distribution", "Kozyatağı–Bostancı Dağıtım", "Prof. Dr. Ali Nihat Tarlan Caddesi", "Bostancı", "kdk_mv_inonu", "kdk_zv_bostanci", 450, 240.0, [(29.0902, 40.9695), (29.0908, 40.9662)], {}),
            # Street feeders
            ("kdk_e_15", "street_feeder", "Karakolhane Caddesi Besleme", "Karakolhane Caddesi", "Rasimpaşa", "kdk_zv_rasimpasa", "kdk_j_rasimpasa", 300, 120.0, [(29.0276, 40.9952)], {}),
            ("kdk_e_16", "street_feeder", "Moda Caddesi Besleme", "Moda Caddesi", "Caferağa", "kdk_zv_bahariye", "kdk_j_moda", 350, 175.0, [(29.0278, 40.9860), (29.0266, 40.9848)], {}),
            ("kdk_e_17", "street_feeder", "Kalamış Fener Caddesi Besleme", "Kalamış Fener Caddesi", "Fenerbahçe", "kdk_zv_kalamis", "kdk_j_fenerbahce", 350, 160.0, [(29.0432, 40.9754)], {}),
            ("kdk_e_18", "street_feeder", "Tütüncü Mehmet Efendi Besleme", "Fahrettin Kerim Gökay Caddesi", "Göztepe", "kdk_zv_fkgokay", "kdk_j_goztepe", 350, 215.0, [(29.0590, 40.9808)], {}),
            ("kdk_e_19", "street_feeder", "Caddebostan Bağdat Besleme", "Bağdat Caddesi", "Caddebostan", "kdk_zv_caddebostan", "kdk_j_caddebostan", 350, 170.0, [(29.0645, 40.9692)], {}),
            ("kdk_e_20", "street_feeder", "Suadiye Bağdat Caddesi Besleme", "Bağdat Caddesi", "Suadiye", "kdk_zv_suadiye", "kdk_j_suadiye", 350, 190.0, [(29.0812, 40.9642)], {}),
            ("kdk_e_21", "street_feeder", "Bostancı Sahil Yolu Besleme", "Bostancı Sahil Yolu", "Bostancı", "kdk_zv_bostanci", "kdk_j_bostanci", 350, 205.0, [(29.0926, 40.9606)], {}),
            # Secondary loop / redundant backup cross-connections (low_pressure when primary closed)
            ("kdk_e_22", "street_feeder", "Acıbadem–Haydarpaşa Yedek Ringi", "Acıbadem Caddesi", "Rasimpaşa", "kdk_j_acibadem", "kdk_j_rasimpasa", 200, 65.0, [(29.0355, 40.9985), (29.0298, 40.9972)], {"is_backup": True}),
            ("kdk_e_23", "street_feeder", "Göztepe–Fenerbahçe Bağdat Ringi", "Bağdat Caddesi", "Fenerbahçe", "kdk_j_goztepe", "kdk_j_fenerbahce", 200, 75.0, [(29.0522, 40.9756)], {"is_backup": True}),
            ("kdk_e_24", "street_feeder", "Caddebostan–Suadiye Bağdat Ringi", "Bağdat Caddesi", "Suadiye", "kdk_j_caddebostan", "kdk_j_suadiye", 200, 70.0, [(29.0734, 40.9646)], {"is_backup": True}),
            ("kdk_e_25", "street_feeder", "Suadiye–Bostancı Sahil Ringi", "Bostancı Sahil Yolu", "Bostancı", "kdk_j_suadiye", "kdk_j_bostanci", 200, 68.0, [(29.0882, 40.9602)], {"is_backup": True}),
        ],
    },

    # =======================================================================
    # 2. BEŞİKTAŞ (22 nodes, 23 pipes)
    # =======================================================================
    "besiktas": {
        "nodes": [
            # Sources (2)
            ("bsk_res_levent", "reservoir", "Levent Ana Su Deposu (İSKİ)", "Levent", 29.0138, 41.0822, {"base_pressure_bar": 5.8, "elevation_m": 118}),
            ("bsk_pump_yildiz", "pump", "Yıldız–Barbaros Terfi Merkezi (İSKİ)", "Yıldız", 29.0112, 41.0568, {"base_pressure_bar": 5.5, "elevation_m": 74}),
            # Main Transmission Valves (3)
            ("bsk_mv_buyukdere", "main_valve", "Büyükdere Caddesi Ana Vana (Ø1000)", "Levent", 29.0145, 41.0748, {"diameter_mm": 1000}),
            ("bsk_mv_nispetiye", "main_valve", "Nispetiye–Etiler Ana Vana (Ø900)", "Etiler", 29.0268, 41.0805, {"diameter_mm": 900}),
            ("bsk_mv_barbaros", "main_valve", "Barbaros Bulvarı Ana Vana (Ø1000)", "Yıldız", 29.0095, 41.0522, {"diameter_mm": 1000}),
            # Zone / Street Valves (7)
            ("bsk_zv_gayrettepe", "zone_valve", "Yıldız Posta–Gayrettepe Vanası (Ø400)", "Gayrettepe", 29.0108, 41.0672, {"diameter_mm": 400}),
            ("bsk_zv_dikilitas", "zone_valve", "Dikilitaş–Fulya Bölge Vanası (Ø400)", "Dikilitaş", 29.0062, 41.0608, {"diameter_mm": 400}),
            ("bsk_zv_akat", "zone_valve", "Akat–Zeytinoğlu Bölge Vanası (Ø350)", "Akat", 29.0292, 41.0848, {"diameter_mm": 350}),
            ("bsk_zv_bebek", "zone_valve", "Bebek Cevdetpaşa Bölge Vanası (Ø400)", "Bebek", 29.0385, 41.0785, {"diameter_mm": 400}),
            ("bsk_zv_ciragan", "zone_valve", "Çırağan–Sinanpaşa Bölge Vanası (Ø450)", "Sinanpaşa", 29.0072, 41.0468, {"diameter_mm": 450}),
            ("bsk_zv_abbasaga", "zone_valve", "Abbasağa–Ihlamurdere Vanası (Ø350)", "Abbasağa", 29.0068, 41.0508, {"diameter_mm": 350}),
            ("bsk_zv_ortakoy", "zone_valve", "Ortaköy Dereboyu Bölge Vanası (Ø450)", "Ortaköy", 29.0218, 41.0532, {"diameter_mm": 450}),
            # Distribution Junctions (10)
            ("bsk_j_levent", "junction", "Büyükdere–Levent Çarşı Kavşağı", "Levent", 29.0168, 41.0780, {"street_name": "Büyükdere Caddesi"}),
            ("bsk_j_gayrettepe", "junction", "Yıldız Posta Caddesi Kavşağı", "Gayrettepe", 29.0112, 41.0655, {"street_name": "Yıldız Posta Caddesi"}),
            ("bsk_j_dikilitas", "junction", "Dikilitaş–Fulya Hastane Kavşağı", "Dikilitaş", 29.0042, 41.0592, {"street_name": "Emirhan Caddesi"}),
            ("bsk_j_etiler", "junction", "Nispetiye Caddesi Merkez Kavşağı", "Etiler", 29.0325, 41.0808, {"street_name": "Nispetiye Caddesi"}),
            ("bsk_j_akat", "junction", "Akatlar–Zeytinoğlu Kavşağı", "Akat", 29.0308, 41.0865, {"street_name": "Zeytinoğlu Caddesi"}),
            ("bsk_j_bebek", "junction", "Bebek Cevdetpaşa–Sahil Kavşağı", "Bebek", 29.0432, 41.0772, {"street_name": "Bebek Cevdetpaşa Caddesi"}),
            ("bsk_j_yildiz", "junction", "Barbaros–Yıldız Sarayı Kavşağı", "Yıldız", 29.0142, 41.0520, {"street_name": "Barbaros Bulvarı"}),
            ("bsk_j_abbasaga", "junction", "Ihlamurdere–Abbasağa Kavşağı", "Abbasağa", 29.0055, 41.0522, {"street_name": "Ihlamurdere Caddesi"}),
            ("bsk_j_sinanpasa", "junction", "Beşiktaş Meydanı–Çırağan Kavşağı", "Sinanpaşa", 29.0058, 41.0432, {"street_name": "Çırağan Caddesi"}),
            ("bsk_j_ortakoy", "junction", "Ortaköy Dereboyu–Çırağan Kavşağı", "Ortaköy", 29.0265, 41.0512, {"street_name": "Ortaköy Dereboyu Caddesi"}),
        ],
        "edges": [
            # Transmission mains
            ("bsk_e_01", "transmission", "Büyükdere Caddesi Ana İsale", "Büyükdere Caddesi", "Levent", "bsk_res_levent", "bsk_mv_buyukdere", 1000, 610.0, [(29.0142, 41.0785)], {}),
            ("bsk_e_02", "transmission", "Levent–Nispetiye Ana İsale", "Nispetiye Caddesi", "Etiler", "bsk_res_levent", "bsk_mv_nispetiye", 900, 480.0, [(29.0202, 41.0814)], {}),
            ("bsk_e_03", "transmission", "Barbaros Bulvarı Ana İsale", "Barbaros Bulvarı", "Yıldız", "bsk_pump_yildiz", "bsk_mv_barbaros", 1000, 540.0, [(29.0104, 41.0545)], {}),
            # Distribution lines
            ("bsk_e_04", "distribution", "Büyükdere Caddesi Levent Dağıtım", "Büyükdere Caddesi", "Levent", "bsk_mv_buyukdere", "bsk_j_levent", 500, 240.0, [(29.0156, 41.0764)], {}),
            ("bsk_e_05", "distribution", "Büyükdere–Yıldız Posta Dağıtım", "Yıldız Posta Caddesi", "Gayrettepe", "bsk_mv_buyukdere", "bsk_zv_gayrettepe", 450, 220.0, [(29.0126, 41.0710)], {}),
            ("bsk_e_06", "distribution", "Gayrettepe–Dikilitaş Dağıtım", "Emirhan Caddesi", "Dikilitaş", "bsk_zv_gayrettepe", "bsk_zv_dikilitas", 400, 175.0, [(29.0085, 41.0640)], {}),
            ("bsk_e_07", "distribution", "Nispetiye Caddesi Dağıtım", "Nispetiye Caddesi", "Etiler", "bsk_mv_nispetiye", "bsk_j_etiler", 500, 235.0, [(29.0296, 41.0806)], {}),
            ("bsk_e_08", "distribution", "Akatlar Zeytinoğlu Dağıtım", "Zeytinoğlu Caddesi", "Akat", "bsk_mv_nispetiye", "bsk_zv_akat", 400, 165.0, [(29.0280, 41.0826)], {}),
            ("bsk_e_09", "distribution", "Etiler–Bebek İniş Hattı", "Bebek Cevdetpaşa Caddesi", "Bebek", "bsk_j_etiler", "bsk_zv_bebek", 400, 155.0, [(29.0358, 41.0796)], {}),
            ("bsk_e_10", "distribution", "Barbaros Bulvarı Yıldız Dağıtım", "Barbaros Bulvarı", "Yıldız", "bsk_mv_barbaros", "bsk_j_yildiz", 500, 215.0, [(29.0118, 41.0521)], {}),
            ("bsk_e_11", "distribution", "Ihlamurdere Caddesi Dağıtım", "Ihlamurdere Caddesi", "Abbasağa", "bsk_mv_barbaros", "bsk_zv_abbasaga", 400, 165.0, [(29.0082, 41.0515)], {}),
            ("bsk_e_12", "distribution", "Barbaros–Çırağan Dağıtım", "Barbaros Bulvarı", "Sinanpaşa", "bsk_mv_barbaros", "bsk_zv_ciragan", 450, 195.0, [(29.0084, 41.0494)], {}),
            ("bsk_e_13", "distribution", "Çırağan Caddesi Ortaköy Dağıtım", "Çırağan Caddesi", "Ortaköy", "bsk_j_yildiz", "bsk_zv_ortakoy", 450, 210.0, [(29.0180, 41.0526)], {}),
            # Street feeders
            ("bsk_e_14", "street_feeder", "Yıldız Posta Caddesi Besleme", "Yıldız Posta Caddesi", "Gayrettepe", "bsk_zv_gayrettepe", "bsk_j_gayrettepe", 350, 165.0, [(29.0110, 41.0663)], {}),
            ("bsk_e_15", "street_feeder", "Dikilitaş–Fulya Caddesi Besleme", "Emirhan Caddesi", "Dikilitaş", "bsk_zv_dikilitas", "bsk_j_dikilitas", 350, 155.0, [(29.0052, 41.0600)], {}),
            ("bsk_e_16", "street_feeder", "Akat Ebulula Mardin Besleme", "Zeytinoğlu Caddesi", "Akat", "bsk_zv_akat", "bsk_j_akat", 300, 135.0, [(29.0300, 41.0856)], {}),
            ("bsk_e_17", "street_feeder", "Bebek Cevdetpaşa Caddesi Besleme", "Bebek Cevdetpaşa Caddesi", "Bebek", "bsk_zv_bebek", "bsk_j_bebek", 350, 145.0, [(29.0410, 41.0778)], {}),
            ("bsk_e_18", "street_feeder", "Abbasağa–Nüzhetiye Besleme", "Ihlamurdere Caddesi", "Abbasağa", "bsk_zv_abbasaga", "bsk_j_abbasaga", 300, 130.0, [(29.0061, 41.0515)], {}),
            ("bsk_e_19", "street_feeder", "Çırağan Caddesi Meydan Besleme", "Çırağan Caddesi", "Sinanpaşa", "bsk_zv_ciragan", "bsk_j_sinanpasa", 350, 155.0, [(29.0065, 41.0450)], {}),
            ("bsk_e_20", "street_feeder", "Ortaköy Dereboyu Caddesi Besleme", "Ortaköy Dereboyu Caddesi", "Ortaköy", "bsk_zv_ortakoy", "bsk_j_ortakoy", 350, 175.0, [(29.0242, 41.0522)], {}),
            # Secondary loop / redundant backup cross-connections
            ("bsk_e_21", "street_feeder", "Gayrettepe–Yıldız Barbaros Ringi", "Barbaros Bulvarı", "Yıldız", "bsk_j_gayrettepe", "bsk_j_yildiz", 200, 70.0, [(29.0128, 41.0588)], {"is_backup": True}),
            ("bsk_e_22", "street_feeder", "Beşiktaş Çarşı–Abbasağa Yedek Hattı", "Ihlamurdere Caddesi", "Abbasağa", "bsk_j_sinanpasa", "bsk_j_abbasaga", 200, 60.0, [(29.0056, 41.0478)], {"is_backup": True}),
            ("bsk_e_23", "street_feeder", "Ortaköy–Bebek Sahil Yedek Ringi", "Bebek Cevdetpaşa Caddesi", "Bebek", "bsk_j_ortakoy", "bsk_j_bebek", 200, 65.0, [(29.0352, 41.0635), (29.0412, 41.0715)], {"is_backup": True}),
        ],
    },

    # =======================================================================
    # 3. FATİH (22 nodes, 23 pipes)
    # =======================================================================
    "fatih": {
        "nodes": [
            # Sources (2)
            ("fth_res_edirnekapi", "reservoir", "Edirnekapı Ana Su Deposu (İSKİ)", "Karagümrük", 28.9325, 41.0315, {"base_pressure_bar": 5.8, "elevation_m": 72}),
            ("fth_pump_capa", "pump", "Topkapı–Çapa Terfi Merkezi (İSKİ)", "Şehremini (Çapa)", 28.9265, 41.0155, {"base_pressure_bar": 5.6, "elevation_m": 58}),
            # Main Transmission Valves (3)
            ("fth_mv_fevzipasa", "main_valve", "Fevzipaşa Caddesi Ana Vana (Ø1000)", "Karagümrük", 28.9435, 41.0235, {"diameter_mm": 1000}),
            ("fth_mv_vatan", "main_valve", "Vatan Caddesi Ana Vana (Ø1100)", "Aksaray", 28.9475, 41.0135, {"diameter_mm": 1100}),
            ("fth_mv_millet", "main_valve", "Millet Caddesi Ana Vana (Ø1000)", "Şehremini (Çapa)", 28.9355, 41.0118, {"diameter_mm": 1000}),
            # Zone / Street Valves (7)
            ("fth_zv_balat", "zone_valve", "Ayvansaray–Balat Bölge Vanası (Ø400)", "Balat", 28.9462, 41.0312, {"diameter_mm": 400}),
            ("fth_zv_fener", "zone_valve", "Fener Haliç Bölge Vanası (Ø350)", "Fener", 28.9518, 41.0278, {"diameter_mm": 350}),
            ("fth_zv_eminonu", "zone_valve", "Eminönü–Unkapanı Bölge Vanası (Ø450)", "Rüstempaşa (Eminönü)", 28.9635, 41.0178, {"diameter_mm": 450}),
            ("fth_zv_ordu", "zone_valve", "Ordu Caddesi–Laleli Bölge Vanası (Ø450)", "Mesihpaşa (Laleli)", 28.9565, 41.0102, {"diameter_mm": 450}),
            ("fth_zv_divanyolu", "zone_valve", "Divanyolu–Sultanahmet Vanası (Ø400)", "Cankurtaran (Sultanahmet)", 28.9722, 41.0082, {"diameter_mm": 400}),
            ("fth_zv_haseki", "zone_valve", "Haseki–Cerrahpaşa Bölge Vanası (Ø450)", "Haseki Sultan", 28.9425, 41.0092, {"diameter_mm": 450}),
            ("fth_zv_kmpasa", "zone_valve", "Kocamustafapaşa Bölge Vanası (Ø450)", "Kocamustafapaşa", 28.9348, 41.0052, {"diameter_mm": 450}),
            # Distribution Junctions (10)
            ("fth_j_karagumruk", "junction", "Fevzipaşa–Karagümrük Meydanı", "Karagümrük", 28.9405, 41.0242, {"street_name": "Fevzipaşa Caddesi"}),
            ("fth_j_balat", "junction", "Ayvansaray–Balat Sahil Kavşağı", "Balat", 28.9495, 41.0308, {"street_name": "Ayvansaray-Balat Caddesi"}),
            ("fth_j_fener", "junction", "Fener–Mürselpaşa Caddesi Kavşağı", "Fener", 28.9538, 41.0265, {"street_name": "Ayvansaray-Balat Caddesi"}),
            ("fth_j_eminonu", "junction", "Rüstempaşa–Eminönü Meydanı Kavşağı", "Rüstempaşa (Eminönü)", 28.9702, 41.0155, {"street_name": "Ragıp Gümüşpala Caddesi"}),
            ("fth_j_aksaray", "junction", "Vatan–Aksaray Meydanı Kavşağı", "Aksaray", 28.9518, 41.0085, {"street_name": "Vatan Caddesi"}),
            ("fth_j_laleli", "junction", "Ordu Caddesi–Beyazıt Kavşağı", "Mesihpaşa (Laleli)", 28.9612, 41.0108, {"street_name": "Ordu Caddesi"}),
            ("fth_j_sultanahmet", "junction", "Divanyolu–Sultanahmet Meydanı", "Cankurtaran (Sultanahmet)", 28.9772, 41.0072, {"street_name": "Divanyolu Caddesi"}),
            ("fth_j_capa", "junction", "Millet Caddesi–Çapa Tıp Kavşağı", "Şehremini (Çapa)", 28.9338, 41.0148, {"street_name": "Millet Caddesi"}),
            ("fth_j_haseki", "junction", "Haseki Sultan–Millet Kavşağı", "Haseki Sultan", 28.9438, 41.0085, {"street_name": "Millet Caddesi"}),
            ("fth_j_kmpasa", "junction", "Kocamustafapaşa–Samatya Meydanı", "Kocamustafapaşa", 28.9322, 41.0028, {"street_name": "Kocamustafapaşa Caddesi"}),
        ],
        "edges": [
            # Transmission mains
            ("fth_e_01", "transmission", "Fevzipaşa Caddesi Ana İsale", "Fevzipaşa Caddesi", "Karagümrük", "fth_res_edirnekapi", "fth_mv_fevzipasa", 1000, 590.0, [(28.9368, 41.0282), (28.9405, 41.0258)], {}),
            ("fth_e_02", "transmission", "Vatan Caddesi Ana İsale", "Vatan Caddesi", "Aksaray", "fth_pump_capa", "fth_mv_vatan", 1100, 680.0, [(28.9352, 41.0150), (28.9418, 41.0142)], {}),
            ("fth_e_03", "transmission", "Millet Caddesi Ana İsale", "Millet Caddesi", "Şehremini (Çapa)", "fth_pump_capa", "fth_mv_millet", 1000, 610.0, [(28.9310, 41.0135)], {}),
            # Distribution lines
            ("fth_e_04", "distribution", "Fevzipaşa Caddesi Dağıtım", "Fevzipaşa Caddesi", "Karagümrük", "fth_mv_fevzipasa", "fth_j_karagumruk", 500, 230.0, [(28.9420, 41.0238)], {}),
            ("fth_e_05", "distribution", "Karagümrük–Balat İniş Hattı", "Ayvansaray-Balat Caddesi", "Balat", "fth_mv_fevzipasa", "fth_zv_balat", 400, 175.0, [(28.9448, 41.0274)], {}),
            ("fth_e_06", "distribution", "Yavuz Selim–Fener Dağıtım", "Ayvansaray-Balat Caddesi", "Fener", "fth_mv_fevzipasa", "fth_zv_fener", 400, 165.0, [(28.9478, 41.0258)], {}),
            ("fth_e_07", "distribution", "Vatan Caddesi Aksaray Dağıtım", "Vatan Caddesi", "Aksaray", "fth_mv_vatan", "fth_j_aksaray", 500, 265.0, [(28.9498, 41.0110)], {}),
            ("fth_e_08", "distribution", "Atatürk Bulvarı–Eminönü Dağıtım", "Ragıp Gümüşpala Caddesi", "Rüstempaşa (Eminönü)", "fth_mv_vatan", "fth_zv_eminonu", 450, 210.0, [(28.9558, 41.0160)], {}),
            ("fth_e_09", "distribution", "Ordu Caddesi Dağıtım", "Ordu Caddesi", "Mesihpaşa (Laleli)", "fth_j_aksaray", "fth_zv_ordu", 450, 225.0, [(28.9542, 41.0094)], {}),
            ("fth_e_10", "distribution", "Ordu–Divanyolu Dağıtım", "Divanyolu Caddesi", "Cankurtaran (Sultanahmet)", "fth_zv_ordu", "fth_zv_divanyolu", 400, 170.0, [(28.9648, 41.0092)], {}),
            ("fth_e_11", "distribution", "Millet Caddesi Çapa Dağıtım", "Millet Caddesi", "Şehremini (Çapa)", "fth_mv_millet", "fth_j_capa", 500, 255.0, [(28.9346, 41.0133)], {}),
            ("fth_e_12", "distribution", "Millet–Haseki Dağıtım", "Millet Caddesi", "Haseki Sultan", "fth_mv_millet", "fth_zv_haseki", 450, 215.0, [(28.9390, 41.0105)], {}),
            ("fth_e_13", "distribution", "Kocamustafapaşa Kuzey Dağıtım", "Kocamustafapaşa Caddesi", "Kocamustafapaşa", "fth_mv_millet", "fth_zv_kmpasa", 450, 230.0, [(28.9352, 41.0085)], {}),
            # Street feeders
            ("fth_e_14", "street_feeder", "Ayvansaray–Balat Caddesi Besleme", "Ayvansaray-Balat Caddesi", "Balat", "fth_zv_balat", "fth_j_balat", 350, 155.0, [(28.9478, 41.0310)], {}),
            ("fth_e_15", "street_feeder", "Fener Sahil Besleme", "Ayvansaray-Balat Caddesi", "Fener", "fth_zv_fener", "fth_j_fener", 350, 145.0, [(28.9528, 41.0272)], {}),
            ("fth_e_16", "street_feeder", "Eminönü Ragıp Gümüşpala Besleme", "Ragıp Gümüşpala Caddesi", "Rüstempaşa (Eminönü)", "fth_zv_eminonu", "fth_j_eminonu", 350, 180.0, [(28.9668, 41.0168)], {}),
            ("fth_e_17", "street_feeder", "Ordu Caddesi Laleli–Beyazıt Besleme", "Ordu Caddesi", "Mesihpaşa (Laleli)", "fth_zv_ordu", "fth_j_laleli", 350, 195.0, [(28.9588, 41.0105)], {}),
            ("fth_e_18", "street_feeder", "Divanyolu Caddesi Besleme", "Divanyolu Caddesi", "Cankurtaran (Sultanahmet)", "fth_zv_divanyolu", "fth_j_sultanahmet", 350, 160.0, [(28.9748, 41.0077)], {}),
            ("fth_e_19", "street_feeder", "Haseki Caddesi Besleme", "Millet Caddesi", "Haseki Sultan", "fth_zv_haseki", "fth_j_haseki", 350, 185.0, [(28.9432, 41.0088)], {}),
            ("fth_e_20", "street_feeder", "Kocamustafapaşa Caddesi Besleme", "Kocamustafapaşa Caddesi", "Kocamustafapaşa", "fth_zv_kmpasa", "fth_j_kmpasa", 350, 200.0, [(28.9335, 41.0040)], {}),
            # Secondary loop / redundant backup cross-connections
            ("fth_e_21", "street_feeder", "Fener–Eminönü Haliç Sahil Ringi", "Ayvansaray-Balat Caddesi", "Rüstempaşa (Eminönü)", "fth_j_fener", "fth_j_eminonu", 200, 65.0, [(28.9605, 41.0218), (28.9662, 41.0185)], {"is_backup": True}),
            ("fth_e_22", "street_feeder", "Aksaray–Haseki Hastane Yedek Ringi", "Millet Caddesi", "Haseki Sultan", "fth_j_aksaray", "fth_j_haseki", 200, 72.0, [(28.9478, 41.0085)], {"is_backup": True}),
            ("fth_e_23", "street_feeder", "Eminönü–Sultanahmet Sirkeci Ringi", "Divanyolu Caddesi", "Cankurtaran (Sultanahmet)", "fth_j_eminonu", "fth_j_sultanahmet", 200, 60.0, [(28.9748, 41.0118)], {"is_backup": True}),
        ],
    },
}

# ---------------------------------------------------------------------------
# Critical Facilities (Hospitals & Schools) linked to Pilot Water Junctions
# ---------------------------------------------------------------------------
# Existing Phase 0 facility names are updated with their pilot `water_node_id` & `neighborhood`;
# additional real facilities are inserted idempotently.
PILOT_FACILITY_LINKS: list[dict[str, Any]] = [
    # Kadıköy
    {
        "name": "Göztepe Prof. Dr. Süleyman Yalçın Şehir Hastanesi",
        "domain": "health",
        "facility_type": "city_hospital",
        "district_slug": "kadikoy",
        "neighborhood": "Göztepe",
        "water_node_code": "kdk_j_goztepe",
        "capacity": 780,
        "current_occupancy": 612,
        "lng": 29.0580,
        "lat": 40.9860,
        "properties": {"er_wait_min": 14, "icu_beds": 96},
    },
    {
        "name": "Haydarpaşa Numune Eğitim ve Araştırma Hastanesi",
        "domain": "health",
        "facility_type": "training_hospital",
        "district_slug": "kadikoy",
        "neighborhood": "Rasimpaşa",
        "water_node_code": "kdk_j_rasimpasa",
        "capacity": 640,
        "current_occupancy": 524,
        "lng": 29.0238,
        "lat": 40.9968,
        "properties": {"er_wait_min": 16, "icu_beds": 78},
    },
    {
        "name": "Acıbadem Kadıköy Hastanesi",
        "domain": "health",
        "facility_type": "hospital",
        "district_slug": "kadikoy",
        "neighborhood": "Acıbadem",
        "water_node_code": "kdk_j_acibadem",
        "capacity": 190,
        "current_occupancy": 148,
        "lng": 29.0422,
        "lat": 41.0012,
        "properties": {"er_wait_min": 9, "icu_beds": 26},
    },
    {
        "name": "Özel Kadıköy Florence Nightingale Hastanesi",
        "domain": "health",
        "facility_type": "hospital",
        "district_slug": "kadikoy",
        "neighborhood": "Fenerbahçe",
        "water_node_code": "kdk_j_fenerbahce",
        "capacity": 165,
        "current_occupancy": 124,
        "lng": 29.0468,
        "lat": 40.9742,
        "properties": {"er_wait_min": 8, "icu_beds": 22},
    },
    {
        "name": "Acıbadem Kozyatağı Hastanesi",
        "domain": "health",
        "facility_type": "hospital",
        "district_slug": "kadikoy",
        "neighborhood": "Kozyatağı",
        "water_node_code": "kdk_j_kozyatagi",
        "capacity": 210,
        "current_occupancy": 166,
        "lng": 29.0932,
        "lat": 40.9735,
        "properties": {"er_wait_min": 10, "icu_beds": 30},
    },
    {
        "name": "Kadıköy Anadolu Lisesi",
        "domain": "education",
        "facility_type": "high_school",
        "district_slug": "kadikoy",
        "neighborhood": "Caferağa",
        "water_node_code": "kdk_j_moda",
        "capacity": 1450,
        "current_occupancy": 1390,
        "lng": 29.0250,
        "lat": 40.9820,
        "properties": {"shift": "normal", "smart_classrooms": 42},
    },
    # Beşiktaş
    {
        "name": "Beşiktaş Sait Çiftçi Devlet Hastanesi",
        "domain": "health",
        "facility_type": "hospital",
        "district_slug": "besiktas",
        "neighborhood": "Abbasağa",
        "water_node_code": "bsk_j_abbasaga",
        "capacity": 240,
        "current_occupancy": 178,
        "lng": 29.0050,
        "lat": 41.0530,
        "properties": {"er_wait_min": 11, "icu_beds": 28},
    },
    {
        "name": "Acıbadem Fulya Hastanesi",
        "domain": "health",
        "facility_type": "hospital",
        "district_slug": "besiktas",
        "neighborhood": "Dikilitaş",
        "water_node_code": "bsk_j_dikilitas",
        "capacity": 180,
        "current_occupancy": 142,
        "lng": 29.0028,
        "lat": 41.0608,
        "properties": {"er_wait_min": 9, "icu_beds": 24},
    },
    {
        "name": "Kabataş Erkek Lisesi",
        "domain": "education",
        "facility_type": "high_school",
        "district_slug": "besiktas",
        "neighborhood": "Ortaköy",
        "water_node_code": "bsk_j_ortakoy",
        "capacity": 920,
        "current_occupancy": 895,
        "lng": 29.0230,
        "lat": 41.0460,
        "properties": {"boarding": True, "smart_classrooms": 28},
    },
    {
        "name": "Boğaziçi Üniversitesi Güney Kampüs",
        "domain": "education",
        "facility_type": "university",
        "district_slug": "besiktas",
        "neighborhood": "Bebek",
        "water_node_code": "bsk_j_bebek",
        "capacity": 16200,
        "current_occupancy": 15100,
        "lng": 29.0510,
        "lat": 41.0840,
        "properties": {"faculties": 6, "energy_solar_kw": 480},
    },
    {
        "name": "Beşiktaş Atatürk Anadolu Lisesi",
        "domain": "education",
        "facility_type": "high_school",
        "district_slug": "besiktas",
        "neighborhood": "Yıldız",
        "water_node_code": "bsk_j_yildiz",
        "capacity": 1120,
        "current_occupancy": 1065,
        "lng": 29.0150,
        "lat": 41.0510,
        "properties": {"shift": "normal", "smart_classrooms": 34},
    },
    # Fatih
    {
        "name": "İstanbul Tıp Fakültesi (Çapa)",
        "domain": "health",
        "facility_type": "university_hospital",
        "district_slug": "fatih",
        "neighborhood": "Şehremini (Çapa)",
        "water_node_code": "fth_j_capa",
        "capacity": 1120,
        "current_occupancy": 918,
        "lng": 28.9340,
        "lat": 41.0180,
        "properties": {"er_wait_min": 19, "icu_beds": 124},
    },
    {
        "name": "Haseki Eğitim ve Araştırma Hastanesi",
        "domain": "health",
        "facility_type": "training_hospital",
        "district_slug": "fatih",
        "neighborhood": "Haseki Sultan",
        "water_node_code": "fth_j_haseki",
        "capacity": 540,
        "current_occupancy": 446,
        "lng": 28.9430,
        "lat": 41.0080,
        "properties": {"er_wait_min": 17, "icu_beds": 62},
    },
    {
        "name": "Samatya İstanbul Eğitim ve Araştırma Hastanesi",
        "domain": "health",
        "facility_type": "training_hospital",
        "district_slug": "fatih",
        "neighborhood": "Kocamustafapaşa",
        "water_node_code": "fth_j_kmpasa",
        "capacity": 610,
        "current_occupancy": 508,
        "lng": 28.9318,
        "lat": 41.0022,
        "properties": {"er_wait_min": 16, "icu_beds": 68},
    },
    {
        "name": "Pertevniyal Lisesi",
        "domain": "education",
        "facility_type": "high_school",
        "district_slug": "fatih",
        "neighborhood": "Aksaray",
        "water_node_code": "fth_j_aksaray",
        "capacity": 980,
        "current_occupancy": 940,
        "lng": 28.9522,
        "lat": 41.0102,
        "properties": {"historic": True, "smart_classrooms": 32},
    },
    {
        "name": "İstanbul Erkek Lisesi",
        "domain": "education",
        "facility_type": "high_school",
        "district_slug": "fatih",
        "neighborhood": "Rüstempaşa (Eminönü)",
        "water_node_code": "fth_j_eminonu",
        "capacity": 860,
        "current_occupancy": 845,
        "lng": 28.9725,
        "lat": 41.0124,
        "properties": {"historic": True, "boarding": True},
    },
    {
        "name": "İstanbul Üniversitesi Beyazıt Kampüsü",
        "domain": "education",
        "facility_type": "university",
        "district_slug": "fatih",
        "neighborhood": "Mesihpaşa (Laleli)",
        "water_node_code": "fth_j_laleli",
        "capacity": 28500,
        "current_occupancy": 26900,
        "lng": 28.9640,
        "lat": 41.0120,
        "properties": {"faculties": 12, "historic": True},
    },
]


async def _ensure_dams(session: AsyncSession, districts_by_slug: dict[str, District]) -> int:
    """Ensure all 7 major Istanbul İSKİ dams exist with complete hydrological metadata."""
    existing_rows = (
        await session.scalars(
            select(InfraNode).where(
                InfraNode.domain == "water",
                InfraNode.node_type == "dam",
            )
        )
    ).all()
    existing_by_name = {n.name: n for n in existing_rows}

    added = 0
    for spec in ISTANBUL_DAMS:
        current_mcm = round(spec["capacity_mcm"] * (spec["fill_pct"] / 100.0), 2)
        status = _dam_status(spec["fill_pct"])
        props = {
            "dam_key": spec["key"],
            "side": spec["side"],
            "fill_pct": spec["fill_pct"],
            "capacity_mcm": spec["capacity_mcm"],
            "current_mcm": current_mcm,
            "daily_supply_m3": spec["daily_supply_m3"],
        }
        district = districts_by_slug.get(spec["district_slug"])

        if spec["name"] in existing_by_name:
            node = existing_by_name[spec["name"]]
            merged = dict(node.properties or {})
            merged.update(props)
            node.properties = merged
            node.status = status
            if district and node.district_id is None:
                node.district_id = district.id
        else:
            session.add(
                InfraNode(
                    domain="water",
                    node_type="dam",
                    name=spec["name"],
                    district_id=district.id if district else None,
                    status=status,
                    properties=props,
                    geom=from_shape(Point(spec["lng"], spec["lat"]), srid=4326),
                )
            )
            added += 1

    return added


async def _sync_facilities(
    session: AsyncSession,
    districts_by_slug: dict[str, District],
    nodes_by_code: dict[str, InfraNode],
) -> tuple[int, int]:
    """Create missing critical facilities and link all pilot facilities to their water junction."""
    existing_rows = (await session.scalars(select(Facility))).all()
    existing_by_name = {f.name: f for f in existing_rows}

    created = 0
    linked = 0

    for spec in PILOT_FACILITY_LINKS:
        water_node = nodes_by_code.get(spec["water_node_code"])
        district = districts_by_slug.get(spec["district_slug"])

        if spec["name"] in existing_by_name:
            fac = existing_by_name[spec["name"]]
            if water_node is not None:
                fac.water_node_id = water_node.id
                linked += 1
            props = dict(fac.properties or {})
            props["neighborhood"] = spec["neighborhood"]
            props["district_slug"] = spec["district_slug"]
            fac.properties = props
        else:
            props = dict(spec.get("properties") or {})
            props["neighborhood"] = spec["neighborhood"]
            props["district_slug"] = spec["district_slug"]
            session.add(
                Facility(
                    domain=spec["domain"],
                    facility_type=spec["facility_type"],
                    name=spec["name"],
                    district_id=district.id if district else None,
                    capacity=spec["capacity"],
                    current_occupancy=spec["current_occupancy"],
                    water_node_id=water_node.id if water_node else None,
                    properties=props,
                    geom=from_shape(Point(spec["lng"], spec["lat"]), srid=4326),
                )
            )
            created += 1
            if water_node is not None:
                linked += 1

    return created, linked


async def seed_water_network(session: AsyncSession) -> bool:
    """Idempotently seed all 7 Istanbul dams, pilot hydraulic networks, and facility water links.

    Returns True if pilot hydraulic nodes/edges were newly created, False if already seeded.
    """
    districts = (await session.scalars(select(District))).all()
    districts_by_slug = {d.slug: d for d in districts}

    dams_added = await _ensure_dams(session, districts_by_slug)

    existing_valves = int(
        await session.scalar(
            select(func.count(InfraNode.id)).where(
                InfraNode.domain == "water",
                InfraNode.node_type == "main_valve",
            )
        )
        or 0
    )

    if existing_valves > 0:
        # Ensure facilities are linked even if seed ran previously
        pilot_nodes = (
            await session.scalars(
                select(InfraNode).where(
                    InfraNode.domain == "water",
                    InfraNode.node_type.in_(["reservoir", "pump", "main_valve", "zone_valve", "junction"]),
                )
            )
        ).all()
        nodes_by_code = {
            str((n.properties or {}).get("code")): n
            for n in pilot_nodes
            if (n.properties or {}).get("code")
        }
        if nodes_by_code:
            await _sync_facilities(session, districts_by_slug, nodes_by_code)
        if dams_added > 0 or nodes_by_code:
            await session.commit()
        logger.info(
            "Water pilot network seed skipped (%d main valves already present; dams_added=%d).",
            existing_valves,
            dams_added,
        )
        return False

    logger.info("Seeding detailed İSKİ hydraulic DAG networks for Kadıköy, Beşiktaş, and Fatih...")

    nodes_by_code: dict[str, InfraNode] = {}
    coords_by_code: dict[str, tuple[float, float]] = {}
    total_nodes = 0
    total_edges = 0

    for district_slug, spec in PILOT_WATER_NETWORKS.items():
        district = districts_by_slug.get(district_slug)
        for code, node_type, name, neighborhood, lng, lat, extra in spec["nodes"]:
            props: dict[str, Any] = {
                "code": code,
                "district_slug": district_slug,
                "neighborhood": neighborhood,
                "open_ratio": 1.0,
                "pilot_network": True,
            }
            props.update(extra)
            node = InfraNode(
                domain="water",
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

    for district_slug, spec in PILOT_WATER_NETWORKS.items():
        for (
            code,
            edge_type,
            name,
            street_name,
            neighborhood,
            src_code,
            dst_code,
            diameter_mm,
            base_flow_ls,
            waypoints,
            extra,
        ) in spec["edges"]:
            src = nodes_by_code[src_code]
            dst = nodes_by_code[dst_code]
            line_coords = [coords_by_code[src_code], *waypoints, coords_by_code[dst_code]]

            props = {
                "code": code,
                "district_slug": district_slug,
                "neighborhood": neighborhood,
                "street_name": street_name,
                "diameter_mm": diameter_mm,
                "base_flow_ls": base_flow_ls,
                "is_backup": bool(extra.get("is_backup", False)),
                "pilot_network": True,
            }
            props.update(extra)

            session.add(
                InfraEdge(
                    domain="water",
                    edge_type=edge_type,
                    name=name,
                    source_node_id=src.id,
                    target_node_id=dst.id,
                    capacity=float(base_flow_ls * 1.35),
                    current_load=float(base_flow_ls),
                    status="operational",
                    properties=props,
                    geom=from_shape(LineString(line_coords), srid=4326),
                )
            )
            total_edges += 1

    created_fac, linked_fac = await _sync_facilities(session, districts_by_slug, nodes_by_code)

    await session.commit()
    logger.info(
        "İSKİ water network seeded: 7 dams (+%d new), %d nodes, %d pipes, %d facilities linked (+%d created).",
        dams_added,
        total_nodes,
        total_edges,
        linked_fac,
        created_fac,
    )
    return True

"""Idempotent seeder for Istanbul 154 kV / 34.5 kV pilot power grids (Kadıköy, Beşiktaş, Fatih),
generation mix, and critical facility energy node links.
"""

from __future__ import annotations

import logging
import math
from typing import Any

from geoalchemy2.shape import from_shape
from shapely.geometry import LineString, Point
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models import District, Facility, InfraEdge, InfraNode

logger = logging.getLogger(__name__)

PILOT_ENERGY_NODE_TYPES = ("main_substation", "transformer")
PILOT_ENERGY_EDGE_TYPES = ("hv_line", "mv_feeder", "backup_tie")

# ---------------------------------------------------------------------------
# Realistic Istanbul Power Generation Mix (TEİAŞ / İBB Enerji)
# ---------------------------------------------------------------------------
ISTANBUL_GENERATION_MIX: list[dict[str, Any]] = [
    {
        "key": "natural_gas",
        "name": "Doğalgaz Çevrim",
        "share_pct": 48.0,
        "renewable": False,
        "color": "#f59e0b",
        "description": "Ambarlı ve Marmara Bölgesi kombine çevrim santralleri",
    },
    {
        "key": "national_hydro",
        "name": "Ulusal Şebeke / Hidro",
        "share_pct": 27.0,
        "renewable": True,
        "color": "#38bdf8",
        "description": "380 kV TEİAŞ enterkonnekte hattı ve HES katkısı",
    },
    {
        "key": "wind_res",
        "name": "Rüzgar RES — Çatalca/Silivri",
        "share_pct": 14.0,
        "renewable": True,
        "color": "#22c55e",
        "description": "Çatalca, Silivri ve Arnavutköy rüzgar enerji santralleri",
    },
    {
        "key": "solar_ges",
        "name": "Güneş GES",
        "share_pct": 7.0,
        "renewable": True,
        "color": "#eab308",
        "description": "Belediye çatı GES, metro istasyonları ve dağıtık üretim",
    },
    {
        "key": "biomass_lfg",
        "name": "Biyokütle / Odayeri-Seymen Çöp Gazı",
        "share_pct": 4.0,
        "renewable": True,
        "color": "#a855f7",
        "description": "İSTAÇ Odayeri, Kömürcüoda ve Seymen LFG enerji tesisleri",
    },
]

# ---------------------------------------------------------------------------
# Pilot 154 kV & 34.5 kV Distribution Networks (3 Districts, 30 Neighborhoods)
# ---------------------------------------------------------------------------
# Node tuple: (code, node_type, name, neighborhood, lng, lat, extra_props)
# Edge tuple: (code, edge_type, name, src_code, dst_code, voltage_kv, capacity_mva,
#              waypoints, extra_props)

PILOT_ENERGY_NETWORKS: dict[str, dict[str, Any]] = {
    # =======================================================================
    # 1. KADIKÖY — AYEDAŞ / TEİAŞ (2 main substations, 8 transformers)
    # =======================================================================
    "kadikoy": {
        "nodes": [
            # Main 154 kV Substations (2)
            (
                "kdk_sub_acibadem",
                "main_substation",
                "Acıbadem 154kV TM",
                "Acıbadem",
                29.0468,
                41.0018,
                {
                    "voltage_kv": 154,
                    "capacity_mva": 155.0,
                    "operator": "TEİAŞ / AYEDAŞ",
                    "served_neighborhoods": ["Acıbadem", "Rasimpaşa", "Caferağa", "Osmanağa (Moda)", "Fenerbahçe", "Göztepe"],
                    "nearby_water_nodes": ["Acıbadem Ana Su Deposu (İSKİ)"],
                },
            ),
            (
                "kdk_sub_kozyatagi",
                "main_substation",
                "Kozyatağı 154kV TM",
                "Kozyatağı",
                29.0942,
                40.9768,
                {
                    "voltage_kv": 154,
                    "capacity_mva": 160.0,
                    "operator": "TEİAŞ / AYEDAŞ",
                    "served_neighborhoods": ["Caddebostan", "Suadiye", "Bostancı", "Kozyatağı"],
                    "nearby_water_nodes": ["Kozyatağı Terfi Merkezi (İSKİ)"],
                },
            ),
            # Distribution Transformers 34.5 kV -> 0.4 kV (8)
            (
                "kdk_tr_acibadem",
                "transformer",
                "Acıbadem-Rasimpaşa DM-01",
                "Acıbadem",
                29.0365,
                40.9972,
                {
                    "voltage_kv": 34.5,
                    "capacity_mva": 42.0,
                    "base_load_mw": 28.0,
                    "served_customers": 24500,
                    "served_neighborhoods": ["Acıbadem", "Rasimpaşa"],
                    "nearby_water_nodes": ["Acıbadem Ana Su Deposu (İSKİ)"],
                    "operator": "AYEDAŞ",
                },
            ),
            (
                "kdk_tr_moda",
                "transformer",
                "Moda-Caferağa DM-02",
                "Caferağa",
                29.0282,
                40.9882,
                {
                    "voltage_kv": 34.5,
                    "capacity_mva": 40.0,
                    "base_load_mw": 26.0,
                    "served_customers": 23800,
                    "served_neighborhoods": ["Caferağa", "Osmanağa (Moda)"],
                    "nearby_water_nodes": [],
                    "operator": "AYEDAŞ",
                },
            ),
            (
                "kdk_tr_fenerbahce",
                "transformer",
                "Fenerbahçe-Kalamış DM-03",
                "Fenerbahçe",
                29.0432,
                40.9735,
                {
                    "voltage_kv": 34.5,
                    "capacity_mva": 34.0,
                    "base_load_mw": 21.0,
                    "served_customers": 14200,
                    "served_neighborhoods": ["Fenerbahçe"],
                    "nearby_water_nodes": [],
                    "operator": "AYEDAŞ",
                },
            ),
            (
                "kdk_tr_goztepe",
                "transformer",
                "Göztepe Şehir Hast. DM-04",
                "Göztepe",
                29.0585,
                40.9818,
                {
                    "voltage_kv": 34.5,
                    "capacity_mva": 45.0,
                    "base_load_mw": 30.0,
                    "served_customers": 26400,
                    "served_neighborhoods": ["Göztepe"],
                    "nearby_water_nodes": ["Kadıköy İSKİ Terfi Merkezi"],
                    "operator": "AYEDAŞ",
                },
            ),
            (
                "kdk_tr_caddebostan",
                "transformer",
                "Caddebostan Sahil DM-05",
                "Caddebostan",
                29.0648,
                40.9682,
                {
                    "voltage_kv": 34.5,
                    "capacity_mva": 35.0,
                    "base_load_mw": 22.0,
                    "served_customers": 15600,
                    "served_neighborhoods": ["Caddebostan"],
                    "nearby_water_nodes": [],
                    "operator": "AYEDAŞ",
                },
            ),
            (
                "kdk_tr_suadiye",
                "transformer",
                "Suadiye Bağdat DM-06",
                "Suadiye",
                29.0805,
                40.9648,
                {
                    "voltage_kv": 34.5,
                    "capacity_mva": 38.0,
                    "base_load_mw": 25.0,
                    "served_customers": 19400,
                    "served_neighborhoods": ["Suadiye"],
                    "nearby_water_nodes": [],
                    "operator": "AYEDAŞ",
                },
            ),
            (
                "kdk_tr_bostanci",
                "transformer",
                "Bostancı İskele DM-07",
                "Bostancı",
                29.0922,
                40.9605,
                {
                    "voltage_kv": 34.5,
                    "capacity_mva": 42.0,
                    "base_load_mw": 28.0,
                    "served_customers": 23900,
                    "served_neighborhoods": ["Bostancı"],
                    "nearby_water_nodes": [],
                    "operator": "AYEDAŞ",
                },
            ),
            (
                "kdk_tr_kozyatagi",
                "transformer",
                "Kozyatağı Merkez DM-08",
                "Kozyatağı",
                29.0908,
                40.9735,
                {
                    "voltage_kv": 34.5,
                    "capacity_mva": 44.0,
                    "base_load_mw": 31.0,
                    "served_customers": 26800,
                    "served_neighborhoods": ["Kozyatağı"],
                    "nearby_water_nodes": ["Kozyatağı Terfi Merkezi (İSKİ)"],
                    "operator": "AYEDAŞ",
                },
            ),
        ],
        "edges": [
            # 154 kV HV Tie
            (
                "kdk_hv_01",
                "hv_line",
                "Acıbadem – Kozyatağı 154kV Ring Hattı",
                "kdk_sub_acibadem",
                "kdk_sub_kozyatagi",
                154,
                180.0,
                [(29.0620, 40.9965), (29.0785, 40.9885)],
                {"corridor": "E-5 / D-100 İletim Koridoru"},
            ),
            # 34.5 kV Primary MV Feeders — Acıbadem TM
            (
                "kdk_mv_01",
                "mv_feeder",
                "Acıbadem – Rasimpaşa 34.5kV Fideri",
                "kdk_sub_acibadem",
                "kdk_tr_acibadem",
                34.5,
                48.0,
                [(29.0418, 40.9998)],
                {"corridor": "Acıbadem Caddesi"},
            ),
            (
                "kdk_mv_02",
                "mv_feeder",
                "Acıbadem – Moda 34.5kV Fideri",
                "kdk_sub_acibadem",
                "kdk_tr_moda",
                34.5,
                46.0,
                [(29.0402, 40.9942), (29.0338, 40.9908)],
                {"corridor": "Söğütlüçeşme – Bahariye"},
            ),
            (
                "kdk_mv_03",
                "mv_feeder",
                "Acıbadem – Fenerbahçe 34.5kV Fideri",
                "kdk_sub_acibadem",
                "kdk_tr_fenerbahce",
                34.5,
                40.0,
                [(29.0445, 40.9895), (29.0436, 40.9810)],
                {"corridor": "Kızıltoprak – Kalamış"},
            ),
            (
                "kdk_mv_04",
                "mv_feeder",
                "Acıbadem – Göztepe 34.5kV Fideri",
                "kdk_sub_acibadem",
                "kdk_tr_goztepe",
                34.5,
                52.0,
                [(29.0525, 40.9935), (29.0562, 40.9875)],
                {"corridor": "Fahrettin Kerim Gökay Caddesi"},
            ),
            # 34.5 kV Primary MV Feeders — Kozyatağı TM
            (
                "kdk_mv_05",
                "mv_feeder",
                "Kozyatağı – Caddebostan 34.5kV Fideri",
                "kdk_sub_kozyatagi",
                "kdk_tr_caddebostan",
                34.5,
                42.0,
                [(29.0822, 40.9742), (29.0728, 40.9712)],
                {"corridor": "Erenköy – Bağdat Caddesi"},
            ),
            (
                "kdk_mv_06",
                "mv_feeder",
                "Kozyatağı – Suadiye 34.5kV Fideri",
                "kdk_sub_kozyatagi",
                "kdk_tr_suadiye",
                34.5,
                44.0,
                [(29.0875, 40.9710), (29.0838, 40.9676)],
                {"corridor": "Şemsettin Günaltay – Suadiye"},
            ),
            (
                "kdk_mv_07",
                "mv_feeder",
                "Kozyatağı – Bostancı 34.5kV Fideri",
                "kdk_sub_kozyatagi",
                "kdk_tr_bostanci",
                34.5,
                48.0,
                [(29.0935, 40.9690), (29.0928, 40.9642)],
                {"corridor": "Prof. Dr. Ali Nihat Tarlan Caddesi"},
            ),
            (
                "kdk_mv_08",
                "mv_feeder",
                "Kozyatağı – Merkez 34.5kV Fideri",
                "kdk_sub_kozyatagi",
                "kdk_tr_kozyatagi",
                34.5,
                50.0,
                [(29.0925, 40.9752)],
                {"corridor": "Kozyatağı İnönü Caddesi"},
            ),
            # 34.5 kV Standby Backup Ties (Yedek Fider) across the 2 Main Substations
            (
                "kdk_bt_01",
                "backup_tie",
                "Göztepe – Caddebostan Yedek Fideri (34.5kV)",
                "kdk_tr_goztepe",
                "kdk_tr_caddebostan",
                34.5,
                45.0,
                [(29.0615, 40.9752)],
                {"corridor": "Operatör Cemil Topuzlu Ringi"},
            ),
            (
                "kdk_bt_02",
                "backup_tie",
                "Fenerbahçe – Suadiye Yedek Fideri (34.5kV)",
                "kdk_tr_fenerbahce",
                "kdk_tr_suadiye",
                34.5,
                40.0,
                [(29.0555, 40.9668), (29.0695, 40.9642)],
                {"corridor": "Bağdat Caddesi Sahil Ringi"},
            ),
        ],
    },

    # =======================================================================
    # 2. BEŞİKTAŞ — BEDAŞ / TEİAŞ (2 main substations, 8 transformers)
    # =======================================================================
    "besiktas": {
        "nodes": [
            # Main 154 kV Substations (2)
            (
                "bsk_sub_yildiz",
                "main_substation",
                "Beşiktaş-Yıldız 154kV TM",
                "Yıldız",
                29.0124,
                41.0548,
                {
                    "voltage_kv": 154,
                    "capacity_mva": 145.0,
                    "operator": "TEİAŞ / BEDAŞ",
                    "served_neighborhoods": ["Sinanpaşa", "Abbasağa", "Yıldız", "Dikilitaş", "Ortaköy"],
                    "nearby_water_nodes": ["Yıldız–Barbaros Terfi Merkezi (İSKİ)"],
                },
            ),
            (
                "bsk_sub_levent",
                "main_substation",
                "Levent-Gayrettepe 154kV TM",
                "Levent",
                29.0148,
                41.0762,
                {
                    "voltage_kv": 154,
                    "capacity_mva": 155.0,
                    "operator": "TEİAŞ / BEDAŞ",
                    "served_neighborhoods": ["Gayrettepe", "Levent", "Etiler", "Akat", "Bebek"],
                    "nearby_water_nodes": ["Levent Ana Su Deposu (İSKİ)"],
                },
            ),
            # Distribution Transformers 34.5 kV -> 0.4 kV (8)
            (
                "bsk_tr_sinanpasa",
                "transformer",
                "Sinanpaşa-Beşiktaş Meydan DM-01",
                "Sinanpaşa",
                29.0058,
                41.0445,
                {
                    "voltage_kv": 34.5,
                    "capacity_mva": 32.0,
                    "base_load_mw": 19.0,
                    "served_customers": 11800,
                    "served_neighborhoods": ["Sinanpaşa"],
                    "nearby_water_nodes": [],
                    "operator": "BEDAŞ",
                },
            ),
            (
                "bsk_tr_abbasaga",
                "transformer",
                "Abbasağa-Yıldız DM-02",
                "Abbasağa",
                29.0078,
                41.0518,
                {
                    "voltage_kv": 34.5,
                    "capacity_mva": 38.0,
                    "base_load_mw": 24.0,
                    "served_customers": 16200,
                    "served_neighborhoods": ["Abbasağa", "Yıldız"],
                    "nearby_water_nodes": ["Yıldız–Barbaros Terfi Merkezi (İSKİ)"],
                    "operator": "BEDAŞ",
                },
            ),
            (
                "bsk_tr_dikilitas",
                "transformer",
                "Dikilitaş-Fulya DM-03",
                "Dikilitaş",
                29.0052,
                41.0598,
                {
                    "voltage_kv": 34.5,
                    "capacity_mva": 40.0,
                    "base_load_mw": 26.0,
                    "served_customers": 18900,
                    "served_neighborhoods": ["Dikilitaş"],
                    "nearby_water_nodes": [],
                    "operator": "BEDAŞ",
                },
            ),
            (
                "bsk_tr_ortakoy",
                "transformer",
                "Ortaköy Sahil DM-04",
                "Ortaköy",
                29.0258,
                41.0515,
                {
                    "voltage_kv": 34.5,
                    "capacity_mva": 36.0,
                    "base_load_mw": 22.0,
                    "served_customers": 14600,
                    "served_neighborhoods": ["Ortaköy"],
                    "nearby_water_nodes": [],
                    "operator": "BEDAŞ",
                },
            ),
            (
                "bsk_tr_gayrettepe",
                "transformer",
                "Gayrettepe-Büyükdere DM-05",
                "Gayrettepe",
                29.0108,
                41.0668,
                {
                    "voltage_kv": 34.5,
                    "capacity_mva": 42.0,
                    "base_load_mw": 28.0,
                    "served_customers": 21500,
                    "served_neighborhoods": ["Gayrettepe"],
                    "nearby_water_nodes": [],
                    "operator": "BEDAŞ",
                },
            ),
            (
                "bsk_tr_levent",
                "transformer",
                "Levent Plazalar DM-06",
                "Levent",
                29.0172,
                41.0802,
                {
                    "voltage_kv": 34.5,
                    "capacity_mva": 45.0,
                    "base_load_mw": 31.0,
                    "served_customers": 24800,
                    "served_neighborhoods": ["Levent"],
                    "nearby_water_nodes": ["Levent Ana Su Deposu (İSKİ)"],
                    "operator": "BEDAŞ",
                },
            ),
            (
                "bsk_tr_etiler",
                "transformer",
                "Etiler-Akat DM-07",
                "Etiler",
                29.0308,
                41.0825,
                {
                    "voltage_kv": 34.5,
                    "capacity_mva": 42.0,
                    "base_load_mw": 27.0,
                    "served_customers": 22400,
                    "served_neighborhoods": ["Etiler", "Akat"],
                    "nearby_water_nodes": [],
                    "operator": "BEDAŞ",
                },
            ),
            (
                "bsk_tr_bebek",
                "transformer",
                "Bebek-Boğaziçi DM-08",
                "Bebek",
                29.0422,
                41.0775,
                {
                    "voltage_kv": 34.5,
                    "capacity_mva": 30.0,
                    "base_load_mw": 18.0,
                    "served_customers": 10900,
                    "served_neighborhoods": ["Bebek"],
                    "nearby_water_nodes": [],
                    "operator": "BEDAŞ",
                },
            ),
        ],
        "edges": [
            # 154 kV HV Tie
            (
                "bsk_hv_01",
                "hv_line",
                "Yıldız – Levent 154kV Ring Hattı",
                "bsk_sub_yildiz",
                "bsk_sub_levent",
                154,
                175.0,
                [(29.0132, 41.0618), (29.0140, 41.0692)],
                {"corridor": "Barbaros Bulvarı – Büyükdere"},
            ),
            # 34.5 kV Primary MV Feeders — Beşiktaş-Yıldız TM
            (
                "bsk_mv_01",
                "mv_feeder",
                "Yıldız – Sinanpaşa 34.5kV Fideri",
                "bsk_sub_yildiz",
                "bsk_tr_sinanpasa",
                34.5,
                38.0,
                [(29.0098, 41.0502), (29.0076, 41.0470)],
                {"corridor": "Barbaros Bulvarı – Çırağan"},
            ),
            (
                "bsk_mv_02",
                "mv_feeder",
                "Yıldız – Abbasağa 34.5kV Fideri",
                "bsk_sub_yildiz",
                "bsk_tr_abbasaga",
                34.5,
                44.0,
                [(29.0102, 41.0532)],
                {"corridor": "Ihlamurdere Caddesi"},
            ),
            (
                "bsk_mv_03",
                "mv_feeder",
                "Yıldız – Dikilitaş 34.5kV Fideri",
                "bsk_sub_yildiz",
                "bsk_tr_dikilitas",
                34.5,
                46.0,
                [(29.0088, 41.0574)],
                {"corridor": "Emirhan Caddesi"},
            ),
            (
                "bsk_mv_04",
                "mv_feeder",
                "Yıldız – Ortaköy 34.5kV Fideri",
                "bsk_sub_yildiz",
                "bsk_tr_ortakoy",
                34.5,
                42.0,
                [(29.0188, 41.0532)],
                {"corridor": "Çırağan – Ortaköy Dereboyu"},
            ),
            # 34.5 kV Primary MV Feeders — Levent-Gayrettepe TM
            (
                "bsk_mv_05",
                "mv_feeder",
                "Levent – Gayrettepe 34.5kV Fideri",
                "bsk_sub_levent",
                "bsk_tr_gayrettepe",
                34.5,
                48.0,
                [(29.0128, 41.0715)],
                {"corridor": "Büyükdere – Yıldız Posta"},
            ),
            (
                "bsk_mv_06",
                "mv_feeder",
                "Levent – Plazalar 34.5kV Fideri",
                "bsk_sub_levent",
                "bsk_tr_levent",
                34.5,
                52.0,
                [(29.0160, 41.0782)],
                {"corridor": "Büyükdere Caddesi"},
            ),
            (
                "bsk_mv_07",
                "mv_feeder",
                "Levent – Etiler 34.5kV Fideri",
                "bsk_sub_levent",
                "bsk_tr_etiler",
                34.5,
                48.0,
                [(29.0228, 41.0796)],
                {"corridor": "Nispetiye Caddesi"},
            ),
            (
                "bsk_mv_08",
                "mv_feeder",
                "Levent – Bebek 34.5kV Fideri",
                "bsk_sub_levent",
                "bsk_tr_bebek",
                34.5,
                36.0,
                [(29.0265, 41.0778), (29.0352, 41.0776)],
                {"corridor": "Nispetiye – Bebek Cevdetpaşa"},
            ),
            # 34.5 kV Standby Backup Ties (Yedek Fider) across the 2 Main Substations
            (
                "bsk_bt_01",
                "backup_tie",
                "Dikilitaş – Gayrettepe Yedek Fideri (34.5kV)",
                "bsk_tr_dikilitas",
                "bsk_tr_gayrettepe",
                34.5,
                42.0,
                [(29.0078, 41.0634)],
                {"corridor": "Fulya – Yıldız Posta Ringi"},
            ),
            (
                "bsk_bt_02",
                "backup_tie",
                "Ortaköy – Bebek Yedek Fideri (34.5kV)",
                "bsk_tr_ortakoy",
                "bsk_tr_bebek",
                34.5,
                38.0,
                [(29.0338, 41.0622), (29.0398, 41.0706)],
                {"corridor": "Boğaziçi Sahil Ringi"},
            ),
        ],
    },

    # =======================================================================
    # 3. FATİH — BEDAŞ / TEİAŞ (2 main substations, 8 transformers)
    # =======================================================================
    "fatih": {
        "nodes": [
            # Main 154 kV Substations (2)
            (
                "fth_sub_vatan",
                "main_substation",
                "Vatan-Topkapı 154kV TM",
                "Şehremini (Çapa)",
                28.9295,
                41.0165,
                {
                    "voltage_kv": 154,
                    "capacity_mva": 155.0,
                    "operator": "TEİAŞ / BEDAŞ",
                    "served_neighborhoods": ["Şehremini (Çapa)", "Haseki Sultan", "Kocamustafapaşa", "Karagümrük"],
                    "nearby_water_nodes": ["Topkapı–Çapa Terfi Merkezi (İSKİ)"],
                },
            ),
            (
                "fth_sub_unkapani",
                "main_substation",
                "Unkapanı-Eminönü 154kV TM",
                "Rüstempaşa (Eminönü)",
                28.9625,
                41.0195,
                {
                    "voltage_kv": 154,
                    "capacity_mva": 150.0,
                    "operator": "TEİAŞ / BEDAŞ",
                    "served_neighborhoods": ["Balat", "Fener", "Aksaray", "Mesihpaşa (Laleli)", "Rüstempaşa (Eminönü)", "Cankurtaran (Sultanahmet)"],
                    "nearby_water_nodes": [],
                },
            ),
            # Distribution Transformers 34.5 kV -> 0.4 kV (8)
            (
                "fth_tr_capa",
                "transformer",
                "Çapa Tıp-Şehremini DM-01",
                "Şehremini (Çapa)",
                28.9342,
                41.0138,
                {
                    "voltage_kv": 34.5,
                    "capacity_mva": 44.0,
                    "base_load_mw": 29.0,
                    "served_customers": 24200,
                    "served_neighborhoods": ["Şehremini (Çapa)"],
                    "nearby_water_nodes": ["Topkapı–Çapa Terfi Merkezi (İSKİ)"],
                    "operator": "BEDAŞ",
                },
            ),
            (
                "fth_tr_haseki",
                "transformer",
                "Haseki-Cerrahpaşa DM-02",
                "Haseki Sultan",
                28.9432,
                41.0088,
                {
                    "voltage_kv": 34.5,
                    "capacity_mva": 36.0,
                    "base_load_mw": 22.0,
                    "served_customers": 15800,
                    "served_neighborhoods": ["Haseki Sultan"],
                    "nearby_water_nodes": ["Fatih İSKİ Dağıtım İstasyonu"],
                    "operator": "BEDAŞ",
                },
            ),
            (
                "fth_tr_kmpasa",
                "transformer",
                "Kocamustafapaşa-Samatya DM-03",
                "Kocamustafapaşa",
                28.9325,
                41.0032,
                {
                    "voltage_kv": 34.5,
                    "capacity_mva": 42.0,
                    "base_load_mw": 27.0,
                    "served_customers": 25400,
                    "served_neighborhoods": ["Kocamustafapaşa"],
                    "nearby_water_nodes": [],
                    "operator": "BEDAŞ",
                },
            ),
            (
                "fth_tr_karagumruk",
                "transformer",
                "Karagümrük-Edirnekapı DM-04",
                "Karagümrük",
                28.9395,
                41.0245,
                {
                    "voltage_kv": 34.5,
                    "capacity_mva": 38.0,
                    "base_load_mw": 24.0,
                    "served_customers": 19600,
                    "served_neighborhoods": ["Karagümrük"],
                    "nearby_water_nodes": ["Edirnekapı Ana Su Deposu (İSKİ)"],
                    "operator": "BEDAŞ",
                },
            ),
            (
                "fth_tr_balat",
                "transformer",
                "Balat-Fener Haliç DM-05",
                "Balat",
                28.9508,
                41.0286,
                {
                    "voltage_kv": 34.5,
                    "capacity_mva": 38.0,
                    "base_load_mw": 24.0,
                    "served_customers": 21400,
                    "served_neighborhoods": ["Balat", "Fener"],
                    "nearby_water_nodes": [],
                    "operator": "BEDAŞ",
                },
            ),
            (
                "fth_tr_aksaray",
                "transformer",
                "Aksaray-Vatan DM-06",
                "Aksaray",
                28.9518,
                41.0085,
                {
                    "voltage_kv": 34.5,
                    "capacity_mva": 36.0,
                    "base_load_mw": 23.0,
                    "served_customers": 15200,
                    "served_neighborhoods": ["Aksaray"],
                    "nearby_water_nodes": [],
                    "operator": "BEDAŞ",
                },
            ),
            (
                "fth_tr_laleli",
                "transformer",
                "Laleli-Beyazıt DM-07",
                "Mesihpaşa (Laleli)",
                28.9602,
                41.0112,
                {
                    "voltage_kv": 34.5,
                    "capacity_mva": 40.0,
                    "base_load_mw": 26.0,
                    "served_customers": 18400,
                    "served_neighborhoods": ["Mesihpaşa (Laleli)"],
                    "nearby_water_nodes": [],
                    "operator": "BEDAŞ",
                },
            ),
            (
                "fth_tr_eminonu",
                "transformer",
                "Eminönü-Sultanahmet DM-08",
                "Rüstempaşa (Eminönü)",
                28.9722,
                41.0118,
                {
                    "voltage_kv": 34.5,
                    "capacity_mva": 38.0,
                    "base_load_mw": 25.0,
                    "served_customers": 14900,
                    "served_neighborhoods": ["Rüstempaşa (Eminönü)", "Cankurtaran (Sultanahmet)"],
                    "nearby_water_nodes": [],
                    "operator": "BEDAŞ",
                },
            ),
        ],
        "edges": [
            # 154 kV HV Tie
            (
                "fth_hv_01",
                "hv_line",
                "Vatan – Unkapanı 154kV Ring Hattı",
                "fth_sub_vatan",
                "fth_sub_unkapani",
                154,
                175.0,
                [(28.9405, 41.0178), (28.9518, 41.0188)],
                {"corridor": "Vatan Caddesi – Atatürk Bulvarı"},
            ),
            # 34.5 kV Primary MV Feeders — Vatan-Topkapı TM
            (
                "fth_mv_01",
                "mv_feeder",
                "Vatan – Çapa 34.5kV Fideri",
                "fth_sub_vatan",
                "fth_tr_capa",
                34.5,
                50.0,
                [(28.9318, 41.0152)],
                {"corridor": "Millet Caddesi"},
            ),
            (
                "fth_mv_02",
                "mv_feeder",
                "Vatan – Haseki 34.5kV Fideri",
                "fth_sub_vatan",
                "fth_tr_haseki",
                34.5,
                42.0,
                [(28.9362, 41.0124)],
                {"corridor": "Millet – Haseki Caddesi"},
            ),
            (
                "fth_mv_03",
                "mv_feeder",
                "Vatan – Kocamustafapaşa 34.5kV Fideri",
                "fth_sub_vatan",
                "fth_tr_kmpasa",
                34.5,
                48.0,
                [(28.9308, 41.0098)],
                {"corridor": "Kocamustafapaşa Caddesi"},
            ),
            (
                "fth_mv_04",
                "mv_feeder",
                "Vatan – Karagümrük 34.5kV Fideri",
                "fth_sub_vatan",
                "fth_tr_karagumruk",
                34.5,
                44.0,
                [(28.9345, 41.0205)],
                {"corridor": "Fevzipaşa Caddesi"},
            ),
            # 34.5 kV Primary MV Feeders — Unkapanı-Eminönü TM
            (
                "fth_mv_05",
                "mv_feeder",
                "Unkapanı – Balat 34.5kV Fideri",
                "fth_sub_unkapani",
                "fth_tr_balat",
                34.5,
                44.0,
                [(28.9568, 41.0242)],
                {"corridor": "Ayvansaray – Balat Sahil"},
            ),
            (
                "fth_mv_06",
                "mv_feeder",
                "Unkapanı – Aksaray 34.5kV Fideri",
                "fth_sub_unkapani",
                "fth_tr_aksaray",
                34.5,
                42.0,
                [(28.9572, 41.0142)],
                {"corridor": "Atatürk Bulvarı"},
            ),
            (
                "fth_mv_07",
                "mv_feeder",
                "Unkapanı – Laleli 34.5kV Fideri",
                "fth_sub_unkapani",
                "fth_tr_laleli",
                34.5,
                46.0,
                [(28.9614, 41.0154)],
                {"corridor": "Şehzadebaşı – Ordu Caddesi"},
            ),
            (
                "fth_mv_08",
                "mv_feeder",
                "Unkapanı – Eminönü 34.5kV Fideri",
                "fth_sub_unkapani",
                "fth_tr_eminonu",
                34.5,
                44.0,
                [(28.9678, 41.0158)],
                {"corridor": "Ragıp Gümüşpala – Divanyolu"},
            ),
            # 34.5 kV Standby Backup Ties (Yedek Fider) across the 2 Main Substations
            (
                "fth_bt_01",
                "backup_tie",
                "Haseki – Aksaray Yedek Fideri (34.5kV)",
                "fth_tr_haseki",
                "fth_tr_aksaray",
                34.5,
                40.0,
                [(28.9475, 41.0086)],
                {"corridor": "Millet – Vatan Ringi"},
            ),
            (
                "fth_bt_02",
                "backup_tie",
                "Karagümrük – Balat Yedek Fideri (34.5kV)",
                "fth_tr_karagumruk",
                "fth_tr_balat",
                34.5,
                42.0,
                [(28.9452, 41.0266)],
                {"corridor": "Fevzipaşa – Haliç Ringi"},
            ),
        ],
    },
}

# Explicit mapping for all 17 critical pilot facilities (hospitals & schools)
FACILITY_TRANSFORMER_MAP: dict[str, str] = {
    # Kadıköy (6)
    "Göztepe Prof. Dr. Süleyman Yalçın Şehir Hastanesi": "kdk_tr_goztepe",
    "Haydarpaşa Numune Eğitim ve Araştırma Hastanesi": "kdk_tr_acibadem",
    "Acıbadem Kadıköy Hastanesi": "kdk_tr_acibadem",
    "Özel Kadıköy Florence Nightingale Hastanesi": "kdk_tr_fenerbahce",
    "Acıbadem Kozyatağı Hastanesi": "kdk_tr_kozyatagi",
    "Kadıköy Anadolu Lisesi": "kdk_tr_moda",
    # Beşiktaş (5)
    "Beşiktaş Sait Çiftçi Devlet Hastanesi": "bsk_tr_abbasaga",
    "Acıbadem Fulya Hastanesi": "bsk_tr_dikilitas",
    "Kabataş Erkek Lisesi": "bsk_tr_ortakoy",
    "Boğaziçi Üniversitesi Güney Kampüs": "bsk_tr_bebek",
    "Beşiktaş Atatürk Anadolu Lisesi": "bsk_tr_abbasaga",
    # Fatih (6)
    "İstanbul Tıp Fakültesi (Çapa)": "fth_tr_capa",
    "Haseki Eğitim ve Araştırma Hastanesi": "fth_tr_haseki",
    "Samatya İstanbul Eğitim ve Araştırma Hastanesi": "fth_tr_kmpasa",
    "Pertevniyal Lisesi": "fth_tr_aksaray",
    "İstanbul Erkek Lisesi": "fth_tr_eminonu",
    "İstanbul Üniversitesi Beyazıt Kampüsü": "fth_tr_laleli",
}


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


async def _link_facilities_to_transformers(
    session: AsyncSession,
    districts_by_id: dict[int, str],
    transformers_by_code: dict[str, tuple[InfraNode, float, float]],
) -> int:
    """Link all critical facilities in pilot districts to their nearest neighborhood transformer."""
    if not transformers_by_code:
        return 0

    pilot_slugs = set(PILOT_ENERGY_NETWORKS.keys())
    stmt = select(
        Facility,
        func.ST_X(Facility.geom).label("lng"),
        func.ST_Y(Facility.geom).label("lat"),
    )
    rows = (await session.execute(stmt)).all()

    linked = 0
    for fac, lng, lat in rows:
        props = dict(fac.properties or {})
        d_slug = str(
            props.get("district_slug") or districts_by_id.get(fac.district_id or -1, "")
        )
        if d_slug not in pilot_slugs:
            continue

        target_node: InfraNode | None = None
        mapped_code = FACILITY_TRANSFORMER_MAP.get(fac.name)
        if mapped_code and mapped_code in transformers_by_code:
            target_node = transformers_by_code[mapped_code][0]
        else:
            # Fallback: prefer transformer serving the facility's neighborhood, else nearest in district
            fac_nh = str(props.get("neighborhood") or "")
            candidates: list[tuple[int, float, InfraNode]] = []
            for _code, (t_node, t_lng, t_lat) in transformers_by_code.items():
                t_props = t_node.properties or {}
                if t_props.get("district_slug") != d_slug:
                    continue
                served = t_props.get("served_neighborhoods") or [t_props.get("neighborhood")]
                nh_priority = 0 if fac_nh and fac_nh in served else 1
                dist = _haversine_km((float(lng), float(lat)), (t_lng, t_lat))
                candidates.append((nh_priority, dist, t_node))
            if candidates:
                candidates.sort(key=lambda item: (item[0], item[1]))
                target_node = candidates[0][2]

        if target_node is not None:
            fac.energy_node_id = target_node.id
            linked += 1

    return linked


async def seed_energy_network(session: AsyncSession) -> bool:
    """Idempotently seed 154 kV & 34.5 kV pilot power grids and link facilities to transformers.

    Returns True if pilot energy nodes/edges were newly created, False if already seeded.
    """
    districts = (await session.scalars(select(District))).all()
    districts_by_slug = {d.slug: d for d in districts}
    districts_by_id = {int(d.id): d.slug for d in districts}

    existing_substations = int(
        await session.scalar(
            select(func.count(InfraNode.id)).where(
                InfraNode.domain == "energy",
                InfraNode.node_type == "main_substation",
            )
        )
        or 0
    )

    if existing_substations > 0:
        # Ensure all pilot facilities remain linked to their transformer nodes
        tr_stmt = select(
            InfraNode,
            func.ST_X(InfraNode.geom).label("lng"),
            func.ST_Y(InfraNode.geom).label("lat"),
        ).where(
            InfraNode.domain == "energy",
            InfraNode.node_type == "transformer",
        )
        tr_rows = (await session.execute(tr_stmt)).all()
        transformers_by_code = {
            str((node.properties or {}).get("code")): (node, float(lng), float(lat))
            for node, lng, lat in tr_rows
            if (node.properties or {}).get("code")
        }
        linked = await _link_facilities_to_transformers(
            session, districts_by_id, transformers_by_code
        )
        if linked > 0:
            await session.commit()
        logger.info(
            "Energy pilot network seed skipped (%d main substations already present; %d facilities linked).",
            existing_substations,
            linked,
        )
        return False

    logger.info(
        "Seeding 154 kV & 34.5 kV energy grids for Kadıköy, Beşiktaş, and Fatih..."
    )

    nodes_by_code: dict[str, InfraNode] = {}
    coords_by_code: dict[str, tuple[float, float]] = {}
    transformers_by_code: dict[str, tuple[InfraNode, float, float]] = {}
    total_nodes = 0
    total_edges = 0

    for district_slug, spec in PILOT_ENERGY_NETWORKS.items():
        district = districts_by_slug.get(district_slug)
        for code, node_type, name, neighborhood, lng, lat, extra in spec["nodes"]:
            props: dict[str, Any] = {
                "code": code,
                "district_slug": district_slug,
                "neighborhood": neighborhood,
                "pilot_network": True,
            }
            props.update(extra)
            node = InfraNode(
                domain="energy",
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
            if node_type == "transformer":
                transformers_by_code[code] = (node, lng, lat)
            total_nodes += 1

    await session.flush()

    for district_slug, spec in PILOT_ENERGY_NETWORKS.items():
        for (
            code,
            edge_type,
            name,
            src_code,
            dst_code,
            voltage_kv,
            capacity_mva,
            waypoints,
            extra,
        ) in spec["edges"]:
            src = nodes_by_code[src_code]
            dst = nodes_by_code[dst_code]
            line_coords = [coords_by_code[src_code], *waypoints, coords_by_code[dst_code]]

            if edge_type == "mv_feeder":
                base_load = float((dst.properties or {}).get("base_load_mw", 22.0))
            elif edge_type == "hv_line":
                base_load = 24.0
            else:
                base_load = 0.0

            props: dict[str, Any] = {
                "code": code,
                "district_slug": district_slug,
                "voltage_kv": voltage_kv,
                "capacity_mva": capacity_mva,
                "pilot_network": True,
            }
            props.update(extra)

            session.add(
                InfraEdge(
                    domain="energy",
                    edge_type=edge_type,
                    name=name,
                    source_node_id=src.id,
                    target_node_id=dst.id,
                    capacity=float(capacity_mva),
                    current_load=base_load,
                    status="operational",
                    properties=props,
                    geom=from_shape(LineString(line_coords), srid=4326),
                )
            )
            total_edges += 1

    linked_facilities = await _link_facilities_to_transformers(
        session, districts_by_id, transformers_by_code
    )

    await session.commit()
    logger.info(
        "Istanbul energy grid seeded: %d nodes (6 main substations, 24 transformers), %d edges, %d facilities linked.",
        total_nodes,
        total_edges,
        linked_facilities,
    )
    return True

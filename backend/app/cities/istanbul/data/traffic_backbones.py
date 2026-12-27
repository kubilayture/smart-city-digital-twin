"""Istanbul metropolitan highway backbones (D-100, TEM, O-7, Basın Ekspres, Avrasya, Sahil) and pilot anchors."""

from __future__ import annotations

from typing import Any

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

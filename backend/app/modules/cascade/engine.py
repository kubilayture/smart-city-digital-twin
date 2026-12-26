"""Cross-Module Cascade Simulation Engine for Istanbul Digital Twin.

Orchestrates all 5 live domain simulation engines (Water, Traffic, Energy, Health,
Education) simultaneously, executes pre-built multi-domain Istanbul crisis presets,
computes unified cross-domain risk scores, 3D cascade links, chronological crisis
timelines, affected hotspots, and side-by-side scenario KPI comparisons.
"""

from __future__ import annotations

import json
import logging
import math
import unicodedata
from datetime import datetime, timezone
from typing import Any

from app.cities.registry import DEFAULT_CITY_SLUG, city_registry
from app.core.city_pool import CityEnginePool
from app.core.redis_ws import get_redis
from app.core.state_cache import StateCacheMixin
from app.modules.education.engine import education_engine, education_engines
from app.modules.energy.engine import energy_engine, energy_engines
from app.modules.health.engine import health_engine, health_engines
from app.modules.traffic.engine import traffic_engine, traffic_engines
from app.modules.water.engine import VALVE_NODE_TYPES, water_engine, water_engines

logger = logging.getLogger(__name__)

KEY_CASCADE_SIM_STATE = "istanbul:sim:cascade:state"

DOMAIN_LABELS: dict[str, str] = {
    "energy": "Enerji & Şebeke",
    "water": "Su & İSKİ",
    "traffic": "Ulaşım & Trafik",
    "health": "Sağlık & 112 Acil",
    "education": "Eğitim & Kampüs",
}

DISTRICT_DISPLAY_NAMES: dict[str, str] = {
    "istanbul": "İstanbul Geneli (39 İlçe)",
    "all": "İstanbul Geneli",
    "adalar": "Adalar",
    "arnavutkoy": "Arnavutköy",
    "atasehir": "Ataşehir",
    "avcilar": "Avcılar",
    "bagcilar": "Bağcılar",
    "bahcelievler": "Bahçelievler",
    "bakirkoy": "Bakırköy",
    "basaksehir": "Başakşehir",
    "bayrampasa": "Bayrampaşa",
    "besiktas": "Beşiktaş",
    "beykoz": "Beykoz",
    "beylikduzu": "Beylikdüzü",
    "beyoglu": "Beyoğlu",
    "buyukcekmece": "Büyükçekmece",
    "catalca": "Çatalca",
    "cekmekoy": "Çekmeköy",
    "esenler": "Esenler",
    "esenyurt": "Esenyurt",
    "eyupsultan": "Eyüpsultan",
    "fatih": "Fatih",
    "gaziosmanpasa": "Gaziosmanpaşa",
    "gungoren": "Güngören",
    "kadikoy": "Kadıköy",
    "kagithane": "Kağıthane",
    "kartal": "Kartal",
    "kucukcekmece": "Küçükçekmece",
    "maltepe": "Maltepe",
    "pendik": "Pendik",
    "sancaktepe": "Sancaktepe",
    "sariyer": "Sarıyer",
    "sile": "Şile",
    "silivri": "Silivri",
    "sisli": "Şişli",
    "sultanbeyli": "Sultanbeyli",
    "sultangazi": "Sultangazi",
    "tuzla": "Tuzla",
    "umraniye": "Ümraniye",
    "uskudar": "Üsküdar",
    "zeytinburnu": "Zeytinburnu",
}

DISTRICT_FALLBACK_COORDS: dict[str, tuple[float, float]] = {
    "kadikoy": (29.0450, 40.9860),
    "besiktas": (29.0105, 41.0525),
    "fatih": (28.9445, 41.0140),
    "bakirkoy": (28.8721, 40.9805),
    "avcilar": (28.7214, 40.9896),
    "basaksehir": (28.8020, 41.0938),
    "bagcilar": (28.8567, 41.0390),
    "esenyurt": (28.6765, 41.0345),
    "kartal": (29.1930, 40.9080),
    "umraniye": (29.1180, 41.0280),
    "uskudar": (29.0460, 41.0290),
    "sisli": (28.9865, 41.0600),
    "kucukcekmece": (28.7820, 41.0180),
    "pendik": (29.2650, 40.9150),
    "maltepe": (29.1460, 40.9410),
    "atasehir": (29.1255, 40.9850),
    "istanbul": (28.9950, 41.0150),
    "all": (28.9950, 41.0150),
}

# ---------------------------------------------------------------------------
# 6 Pre-Built Multi-Domain Istanbul Crisis Presets (4 Pilot + 2 Full-Istanbul)
# ---------------------------------------------------------------------------
CASCADE_PRESETS: list[dict[str, Any]] = [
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
    },
]

PRESETS_BY_ID: dict[str, dict[str, Any]] = {p["id"]: p for p in CASCADE_PRESETS}


# ---------------------------------------------------------------------------
# Geometry & Normalization Helpers
# ---------------------------------------------------------------------------
_TR_MAP = str.maketrans(
    {
        "İ": "i",
        "I": "i",
        "ı": "i",
        "Ş": "s",
        "ş": "s",
        "Ğ": "g",
        "ğ": "g",
        "Ü": "u",
        "ü": "u",
        "Ö": "o",
        "ö": "o",
        "Ç": "c",
        "ç": "c",
        "Â": "a",
        "â": "a",
        "–": "-",
        "—": "-",
    }
)


def _norm_tr(text: str | None) -> str:
    if not text:
        return ""
    s = str(text).translate(_TR_MAP).lower()
    s = unicodedata.normalize("NFKD", s)
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    return " ".join(s.split())


def _finite_float(val: Any, fallback: float) -> float:
    try:
        num = float(val)
        if math.isfinite(num):
            return round(num, 6)
    except (TypeError, ValueError):
        pass
    return round(float(fallback), 6)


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


def _midpoint(coords: list[list[float]] | None, fallback: tuple[float, float]) -> tuple[float, float]:
    if not coords:
        return fallback
    mid = coords[len(coords) // 2]
    if not isinstance(mid, (list, tuple)) or len(mid) < 2:
        return fallback
    return _finite_float(mid[0], fallback[0]), _finite_float(mid[1], fallback[1])


def _classify_risk_level(score: float) -> str:
    if score >= 75.0:
        return "critical"
    if score >= 50.0:
        return "high"
    if score >= 25.0:
        return "elevated"
    return "normal"


def _format_tr_int(val: int | float) -> str:
    return f"{int(round(val)):,}".replace(",", ".")


# ---------------------------------------------------------------------------
# Dynamic Entity Lookup Helpers across the 5 Live Engines (city-isolated)
# ---------------------------------------------------------------------------
def _find_energy_node(
    name_hints: list[str],
    district_slug: str | None = None,
    node_type: str = "main_substation",
    engine: Any | None = None,
) -> str | None:
    eng = engine if engine is not None else energy_engine
    if not eng.is_initialized or eng.graph.number_of_nodes() == 0:
        return None
    norm_hints = [_norm_tr(h) for h in name_hints]
    candidates: list[tuple[str, dict[str, Any]]] = []
    for nid, data in eng.graph.nodes(data=True):
        if district_slug and data.get("district_slug") != district_slug:
            continue
        if node_type and data.get("node_type") != node_type:
            continue
        candidates.append((nid, data))

    # Fallback to transformers in the same district if no main_substation exists there
    if not candidates and district_slug and node_type == "main_substation":
        for nid, data in eng.graph.nodes(data=True):
            if data.get("district_slug") == district_slug and data.get("node_type") == "transformer":
                candidates.append((nid, data))

    for hint in norm_hints:
        for nid, data in candidates:
            if hint and hint in _norm_tr(data.get("name")):
                return nid

    if candidates:
        candidates.sort(key=lambda item: str(item[1].get("name", "")))
        return candidates[0][0]
    return None


def _find_water_valve(
    name_hints: list[str],
    district_slug: str | None = None,
    prefer_main: bool = True,
    engine: Any | None = None,
) -> str | None:
    eng = engine if engine is not None else water_engine
    if not eng.is_initialized or eng.graph.number_of_nodes() == 0:
        return None
    norm_hints = [_norm_tr(h) for h in name_hints]
    candidates: list[tuple[str, dict[str, Any]]] = []
    for nid in eng.valve_open_ratios:
        if nid not in eng.graph:
            continue
        data = eng.graph.nodes[nid]
        if district_slug and data.get("district_slug") != district_slug:
            continue
        candidates.append((nid, data))

    if prefer_main:
        main_only = [(nid, d) for nid, d in candidates if d.get("node_type") == "main_valve"]
        if main_only:
            for hint in norm_hints:
                for nid, data in main_only:
                    if hint and hint in _norm_tr(data.get("name")):
                        return nid
            main_only.sort(key=lambda item: str(item[1].get("name", "")))
            return main_only[0][0]

    for hint in norm_hints:
        for nid, data in candidates:
            if hint and hint in _norm_tr(data.get("name")):
                return nid

    if candidates:
        candidates.sort(key=lambda item: str(item[1].get("name", "")))
        return candidates[0][0]
    return None


def _find_water_edge(
    name_hints: list[str],
    district_slug: str | None = None,
    prefer_edge_types: tuple[str, ...] = ("transmission", "distribution"),
    engine: Any | None = None,
) -> str | None:
    eng = engine if engine is not None else water_engine
    if not eng.is_initialized or eng.graph.number_of_edges() == 0:
        return None
    norm_hints = [_norm_tr(h) for h in name_hints]
    candidates: list[tuple[str, dict[str, Any]]] = []
    for _, _, e_data in eng.graph.edges(data=True):
        if district_slug and e_data.get("district_slug") != district_slug:
            continue
        if e_data.get("is_backup"):
            continue
        candidates.append((str(e_data["id"]), e_data))

    for hint in norm_hints:
        for eid, e_data in candidates:
            hay = f"{_norm_tr(e_data.get('name'))} {_norm_tr(e_data.get('street_name'))}"
            if hint and hint in hay:
                return eid

    for et in prefer_edge_types:
        typed = [(eid, d) for eid, d in candidates if d.get("edge_type") == et]
        if typed:
            typed.sort(key=lambda item: -float(item[1].get("base_flow_ls") or 0.0))
            return typed[0][0]

    return candidates[0][0] if candidates else None


def _find_traffic_edge(
    name_hints: list[str],
    district_slug: str | None = None,
    engine: Any | None = None,
) -> str | None:
    eng = engine if engine is not None else traffic_engine
    if not eng.is_initialized or eng.graph.number_of_edges() == 0:
        return None
    norm_hints = [_norm_tr(h) for h in name_hints]
    candidates: list[tuple[str, dict[str, Any]]] = []
    for _, _, e_data in eng.graph.edges(data=True):
        if district_slug and e_data.get("district_slug") != district_slug:
            continue
        candidates.append((str(e_data["id"]), e_data))

    for hint in norm_hints:
        for eid, e_data in candidates:
            if hint and hint in _norm_tr(e_data.get("road_name") or e_data.get("name")):
                return eid

    if candidates:
        candidates.sort(key=lambda item: -float(item[1].get("base_flow_vph") or 0.0))
        return candidates[0][0]
    return None


def _find_health_facility(
    name_hints: list[str],
    district_slug: str | None = None,
    engine: Any | None = None,
) -> str | None:
    eng = engine if engine is not None else health_engine
    if not eng.is_initialized or not eng.facilities:
        return None
    norm_hints = [_norm_tr(h) for h in name_hints]
    candidates: list[tuple[str, dict[str, Any]]] = []
    for fid, fac in eng.facilities.items():
        if district_slug and fac.get("district_slug") != district_slug:
            continue
        if fac.get("facility_type") == "asm":
            continue
        candidates.append((fid, fac))

    for hint in norm_hints:
        for fid, fac in candidates:
            hay = f"{_norm_tr(fac.get('name'))} {_norm_tr(fac.get('short_name'))}"
            if hint and hint in hay:
                return fid

    if candidates:
        candidates.sort(key=lambda item: -int(item[1].get("er_beds") or 0))
        return candidates[0][0]
    return None


# ---------------------------------------------------------------------------
# Cascade Simulation Engine
# ---------------------------------------------------------------------------
class CascadeSimulationEngine(StateCacheMixin):
    """Unified Cross-Module Crisis Cascade Orchestrator & Aggregator (per-city isolated)."""

    def __init__(self, city_slug: str = DEFAULT_CITY_SLUG) -> None:
        self.city_slug: str = city_slug
        self.redis_state_key: str = f"twin:sim:{city_slug}:cascade:state"
        self.active_preset_id: str | None = None
        self.last_domain_summaries: dict[str, dict[str, Any]] = {}
        self._state_version: int = 0
        self._cached_dep_key: tuple[int, ...] | None = None
        self._cached_full_state: dict[str, Any] | None = None

    @property
    def _water(self):
        return water_engines.get(self.city_slug)

    @property
    def _traffic(self):
        return traffic_engines.get(self.city_slug)

    @property
    def _energy(self):
        return energy_engines.get(self.city_slug)

    @property
    def _health(self):
        return health_engines.get(self.city_slug)

    @property
    def _education(self):
        return education_engines.get(self.city_slug)

    def _find_energy_node(
        self,
        name_hints: list[str],
        district_slug: str | None = None,
        node_type: str = "main_substation",
    ) -> str | None:
        return _find_energy_node(
            name_hints,
            district_slug=district_slug,
            node_type=node_type,
            engine=self._energy,
        )

    def _find_water_valve(
        self,
        name_hints: list[str],
        district_slug: str | None = None,
        prefer_main: bool = True,
    ) -> str | None:
        return _find_water_valve(
            name_hints,
            district_slug=district_slug,
            prefer_main=prefer_main,
            engine=self._water,
        )

    def _find_water_edge(
        self,
        name_hints: list[str],
        district_slug: str | None = None,
        prefer_edge_types: tuple[str, ...] = ("transmission", "distribution"),
    ) -> str | None:
        return _find_water_edge(
            name_hints,
            district_slug=district_slug,
            prefer_edge_types=prefer_edge_types,
            engine=self._water,
        )

    def _find_traffic_edge(
        self,
        name_hints: list[str],
        district_slug: str | None = None,
    ) -> str | None:
        return _find_traffic_edge(
            name_hints,
            district_slug=district_slug,
            engine=self._traffic,
        )

    def _find_health_facility(
        self,
        name_hints: list[str],
        district_slug: str | None = None,
    ) -> str | None:
        return _find_health_facility(
            name_hints,
            district_slug=district_slug,
            engine=self._health,
        )

    def _city_presets(self) -> list[dict[str, Any]]:
        pack = city_registry.get(self.city_slug)
        if pack.cascade_presets:
            return [dict(p) for p in pack.cascade_presets]
        if self.city_slug == DEFAULT_CITY_SLUG:
            return [dict(p) for p in CASCADE_PRESETS]
        return []

    def presets_by_id(self) -> dict[str, dict[str, Any]]:
        return {p["id"]: p for p in self._city_presets()}

    async def load_redis_state(self) -> None:
        """Restore active preset ID from Redis if present."""
        try:
            raw = await get_redis().get(self.redis_state_key)
            if raw:
                saved = json.loads(raw)
                pid = saved.get("active_preset_id")
                self.active_preset_id = pid if pid in self.presets_by_id() else None
                self.bump_state_version()
        except Exception as exc:
            logger.debug("Could not read cascade state from Redis: %s", exc)

    async def sync_state_to_redis(self) -> None:
        """Persist active preset ID to Redis."""
        try:
            await get_redis().set(
                self.redis_state_key,
                json.dumps({"active_preset_id": self.active_preset_id}),
            )
        except Exception as exc:
            logger.warning("Failed to sync cascade state to Redis: %s", exc)

    def get_presets(self) -> list[dict[str, Any]]:
        return self._city_presets()

    def reset_all_engines(self) -> dict[str, Any]:
        """Reset all 5 simulation engines for THIS city only and clear active preset."""
        cleared_water_valves: list[str] = []
        cleared_water_bursts: list[str] = []
        cleared_traffic_edges: list[str] = []
        cleared_energy_nodes: list[str] = []

        if self._water.is_initialized:
            cleared_water_valves, cleared_water_bursts = self._water.reset_state("all")
        if self._traffic.is_initialized:
            cleared_traffic_edges = self._traffic.reset_state("all")
        if self._energy.is_initialized:
            cleared_energy_nodes = self._energy.reset_state("all")
        if self._health.is_initialized:
            self._health.reset_state("all")
        if self._education.is_initialized:
            self._education.reset_state("all")

        self.active_preset_id = None
        self.bump_state_version()
        return {
            "cleared_water_valves": cleared_water_valves,
            "cleared_water_bursts": cleared_water_bursts,
            "cleared_traffic_edges": cleared_traffic_edges,
            "cleared_energy_nodes": cleared_energy_nodes,
        }

    def _apply_generic_city_preset(self, preset: dict[str, Any], applied: dict[str, Any]) -> None:
        """City-agnostic multi-domain cascade executor for Ankara and any future city pack."""
        focus = str(preset.get("district_focus") or "")
        domains = set(preset.get("domains_involved") or [])
        cam = preset.get("camera") or {}

        if "energy" in domains and self._energy.is_initialized:
            self._energy.set_peak_load(1.22, auto_load_transfer=False)
            candidates = [
                nid
                for nid, data in self._energy.graph.nodes(data=True)
                if data.get("node_type") == "main_substation"
                and (not focus or data.get("district_slug") == focus)
            ]
            if not candidates:
                candidates = [
                    nid
                    for nid, data in self._energy.graph.nodes(data=True)
                    if data.get("node_type") == "main_substation"
                ]
            if candidates:
                self._energy.set_node_fault(candidates[0], True)
                applied["energy_faulted_nodes"].append(candidates[0])

        if "water" in domains and self._water.is_initialized:
            valves = [
                nid
                for nid in self._water.valve_open_ratios
                if nid in self._water.graph
                and (not focus or self._water.graph.nodes[nid].get("district_slug") == focus)
            ]
            main_valves = [
                v for v in valves if self._water.graph.nodes[v].get("node_type") == "main_valve"
            ]
            is_water_primary = (preset.get("domains_involved") or [""])[0] == "water"
            target_v = (main_valves or valves)[:1]
            for vid in target_v:
                ratio = self._water.set_valve_open_ratio(vid, 0.25 if is_water_primary else 0.15)
                applied["water_valves"].append((vid, ratio))
            if is_water_primary:
                tx_edges = [
                    e_data["id"]
                    for _, _, e_data in self._water.graph.edges(data=True)
                    if e_data.get("edge_type") in ("transmission", "distribution")
                    and (not focus or e_data.get("district_slug") == focus)
                ]
                if tx_edges:
                    self._water.set_burst_edge(tx_edges[0], True)
                    applied["water_burst_edges"].append(tx_edges[0])

        if "traffic" in domains and self._traffic.is_initialized:
            self._traffic.set_demand_multiplier(1.20)
            roads = [
                e_data["id"]
                for _, _, e_data in self._traffic.graph.edges(data=True)
                if not focus or e_data.get("district_slug") == focus
            ]
            if roads:
                inc = self._traffic.set_incident(roads[0], "closure", 0.0)
                if inc:
                    applied["traffic_incidents"].append((roads[0], inc["incident_type"], inc["capacity_factor"]))

        if "health" in domains and self._health.is_initialized:
            hosps = [
                fid
                for fid, f in self._health.facilities.items()
                if "hospital" in str(f.get("facility_type", ""))
                and (not focus or f.get("district_slug") == focus)
            ] or list(self._health.facilities.keys())
            if hosps:
                added = self._health.set_surge(hosps[0], 55)
                applied["health_surges"].append((hosps[0], added))
            if cam.get("lng") and cam.get("lat"):
                iso = self._health.set_isochrone_origin(
                    lng=float(cam["lng"]),
                    lat=float(cam["lat"]),
                    origin_name=f"{preset.get('short_title', 'Kriz')} 112 Noktası",
                    district_slug=focus or None,
                )
                applied["health_isochrone"] = iso

        if "education" in domains and self._education.is_initialized:
            applied["education_rush_mode"] = self._education.set_rush_hour("morning_dropoff")

    def apply_preset(self, preset_id: str) -> dict[str, Any]:
        """Reset all 5 engines for this city, then execute the selected multi-domain preset."""
        p_map = self.presets_by_id()
        preset = p_map.get(preset_id)
        if preset is None:
            raise ValueError(
                f"Unknown cascade preset '{preset_id}' for city '{self.city_slug}'. Valid presets: {', '.join(p_map.keys())}."
            )

        reset_meta = self.reset_all_engines()
        applied: dict[str, Any] = {
            "preset_id": preset_id,
            "city": self.city_slug,
            "reset": reset_meta,
            "energy_faulted_nodes": [],
            "water_valves": [],
            "water_burst_edges": [],
            "traffic_incidents": [],
            "health_surges": [],
            "health_isochrone": None,
            "education_rush_mode": "normal",
        }

        if self.city_slug != DEFAULT_CITY_SLUG or preset_id not in PRESETS_BY_ID:
            self._apply_generic_city_preset(preset, applied)
            self.active_preset_id = preset_id
            self.bump_state_version()
            return applied

        if preset_id == "besiktas_substation_cascade":
            # 1. Energy: 1.20x peak load, auto transfer OFF, fault Beşiktaş-Yıldız 154kV TM
            if self._energy.is_initialized:
                self._energy.set_peak_load(1.20, auto_load_transfer=False)
                sub_id = self._find_energy_node(
                    ["Beşiktaş-Yıldız 154kV TM", "Beşiktaş-Yıldız", "Yıldız"],
                    district_slug="besiktas",
                    node_type="main_substation",
                )
                if sub_id:
                    self._energy.set_node_fault(sub_id, True)
                    applied["energy_faulted_nodes"].append(sub_id)

            # 2. Water: Throttle Beşiktaş primary main valve (0.15) simulating pump power loss
            if self._water.is_initialized:
                valve_id = self._find_water_valve(
                    ["Barbaros Bulvarı Ana Vana", "Barbaros", "Büyükdere"],
                    district_slug="besiktas",
                    prefer_main=True,
                )
                if valve_id:
                    ratio = self._water.set_valve_open_ratio(valve_id, 0.15)
                    applied["water_valves"].append((valve_id, ratio))

            # 3. Traffic: Signal outage gridlock closure on Barbaros Bulvarı (Alt) + 1.18x demand
            if self._traffic.is_initialized:
                self._traffic.set_demand_multiplier(1.18)
                road_id = self._find_traffic_edge(
                    ["Barbaros Bulvarı (Alt)", "Barbaros Bulvarı"],
                    district_slug="besiktas",
                )
                if road_id:
                    inc = self._traffic.set_incident(road_id, "closure", 0.0)
                    if inc:
                        applied["traffic_incidents"].append(
                            (road_id, inc["incident_type"], inc["capacity_factor"])
                        )

            # 4. Health: +45 surge at Beşiktaş Sait Çiftçi Devlet Hastanesi + Beşiktaş Meydan 112 isochrone
            if self._health.is_initialized:
                hosp_id = self._find_health_facility(
                    ["Beşiktaş Sait Çiftçi", "Sait Çiftçi"],
                    district_slug="besiktas",
                )
                if hosp_id:
                    added = self._health.set_surge(hosp_id, 45)
                    applied["health_surges"].append((hosp_id, added))
                iso = self._health.set_isochrone_origin(
                    lng=29.007,
                    lat=41.043,
                    origin_name="Beşiktaş Meydanı 112 Olay Noktası",
                    district_slug="besiktas",
                )
                applied["health_isochrone"] = iso

            # 5. Education: Morning dropoff school shuttle surge
            if self._education.is_initialized:
                applied["education_rush_mode"] = self._education.set_rush_hour("morning_dropoff")

        elif preset_id == "kadikoy_water_artery_crisis":
            # 1. Water: Close Söğütlüçeşme Ana İsale Vanası (Ø1000) + burst Kadıköy transmission/Bağdat pipe
            if self._water.is_initialized:
                valve_id = self._find_water_valve(
                    ["Söğütlüçeşme Ana İsale Vanası", "Söğütlüçeşme"],
                    district_slug="kadikoy",
                    prefer_main=True,
                )
                if valve_id:
                    ratio = self._water.set_valve_open_ratio(valve_id, 0.0)
                    applied["water_valves"].append((valve_id, ratio))

                burst_id = self._find_water_edge(
                    [
                        "Göztepe–Suadiye Doğu İsale",
                        "Suadiye İstasyon Dağıtım",
                        "Caddebostan Bağdat",
                        "Bağdat Caddesi",
                    ],
                    district_slug="kadikoy",
                    prefer_edge_types=("transmission", "distribution"),
                )
                if burst_id:
                    self._water.set_burst_edge(burst_id, True)
                    applied["water_burst_edges"].append(burst_id)

            # 2. Traffic: Closure on Bağdat Caddesi (Kızıltoprak-Göztepe) (flooding/collapse)
            if self._traffic.is_initialized:
                road_id = self._find_traffic_edge(
                    ["Bağdat Caddesi (Kızıltoprak-Göztepe)", "Bağdat Caddesi"],
                    district_slug="kadikoy",
                )
                if road_id:
                    inc = self._traffic.set_incident(road_id, "closure", 0.0)
                    if inc:
                        applied["traffic_incidents"].append(
                            (road_id, inc["incident_type"], inc["capacity_factor"])
                        )

            # 3. Health: +55 surge at Göztepe Şehir Hastanesi + Kadıköy Rıhtım 112 isochrone
            if self._health.is_initialized:
                hosp_id = self._find_health_facility(
                    ["Göztepe Prof. Dr. Süleyman Yalçın", "Göztepe Şehir"],
                    district_slug="kadikoy",
                )
                if hosp_id:
                    added = self._health.set_surge(hosp_id, 55)
                    applied["health_surges"].append((hosp_id, added))
                iso = self._health.set_isochrone_origin(
                    lng=29.023,
                    lat=40.991,
                    origin_name="Kadıköy Rıhtım 112 Olay Noktası",
                    district_slug="kadikoy",
                )
                applied["health_isochrone"] = iso

            # 4. Education: Afternoon pickup shuttle load
            if self._education.is_initialized:
                applied["education_rush_mode"] = self._education.set_rush_hour("afternoon_pickup")

        elif preset_id == "fatih_heatwave_grid_surge":
            # 1. Energy: 1.45x heatwave load, auto_load_transfer=True, fault Vatan-Topkapı 154kV TM
            if self._energy.is_initialized:
                self._energy.set_peak_load(1.45, auto_load_transfer=True)
                sub_id = self._find_energy_node(
                    ["Vatan-Topkapı 154kV TM", "Vatan-Topkapı", "Vatan"],
                    district_slug="fatih",
                    node_type="main_substation",
                )
                if sub_id:
                    self._energy.set_node_fault(sub_id, True)
                    applied["energy_faulted_nodes"].append(sub_id)

            # 2. Health: +80 surge at İstanbul Tıp Fakültesi (Çapa) + Fatih Aksaray 112 isochrone
            if self._health.is_initialized:
                hosp_id = self._find_health_facility(
                    ["İstanbul Tıp Fakültesi (Çapa)", "Çapa", "İstanbul Tıp"],
                    district_slug="fatih",
                )
                if hosp_id:
                    added = self._health.set_surge(hosp_id, 80)
                    applied["health_surges"].append((hosp_id, added))
                iso = self._health.set_isochrone_origin(
                    lng=28.951,
                    lat=41.006,
                    origin_name="Fatih Aksaray 112 Olay Noktası",
                    district_slug="fatih",
                )
                applied["health_isochrone"] = iso

            # 3. Traffic: Accident on Vatan Caddesi (Adnan Menderes Blv.) + 1.25x demand
            if self._traffic.is_initialized:
                self._traffic.set_demand_multiplier(1.25)
                road_id = self._find_traffic_edge(
                    ["Vatan Caddesi (Adnan Menderes Blv.)", "Vatan Caddesi"],
                    district_slug="fatih",
                )
                if road_id:
                    inc = self._traffic.set_incident(road_id, "accident", 0.35)
                    if inc:
                        applied["traffic_incidents"].append(
                            (road_id, inc["incident_type"], inc["capacity_factor"])
                        )

            # 4. Water: Throttle Fatih primary main valve (0.30)
            if self._water.is_initialized:
                valve_id = self._find_water_valve(
                    ["Vatan Caddesi Ana Vana", "Millet Caddesi Ana Vana", "Vatan"],
                    district_slug="fatih",
                    prefer_main=True,
                )
                if valve_id:
                    ratio = self._water.set_valve_open_ratio(valve_id, 0.30)
                    applied["water_valves"].append((valve_id, ratio))

        elif preset_id == "istanbul_earthquake_drill":
            # 1. Water: Close 1 main valve in Kadıköy + 1 in Fatih + 1 in Beşiktaş
            if self._water.is_initialized:
                for hints, d_slug in (
                    (["Söğütlüçeşme Ana İsale Vanası", "Söğütlüçeşme"], "kadikoy"),
                    (["Vatan Caddesi Ana Vana", "Vatan"], "fatih"),
                    (["Barbaros Bulvarı Ana Vana", "Barbaros"], "besiktas"),
                ):
                    vid = self._find_water_valve(hints, district_slug=d_slug, prefer_main=True)
                    if vid:
                        ratio = self._water.set_valve_open_ratio(vid, 0.0)
                        applied["water_valves"].append((vid, ratio))

            # 2. Traffic: Closure on Bağdat Cad., Barbaros Blv. (Alt), Vatan Cad. + 1.35x demand
            if self._traffic.is_initialized:
                self._traffic.set_demand_multiplier(1.35)
                for hints, d_slug in (
                    (["Bağdat Caddesi (Kızıltoprak-Göztepe)", "Bağdat Caddesi"], "kadikoy"),
                    (["Barbaros Bulvarı (Alt)", "Barbaros Bulvarı"], "besiktas"),
                    (["Vatan Caddesi (Adnan Menderes Blv.)", "Vatan Caddesi"], "fatih"),
                ):
                    rid = self._find_traffic_edge(hints, district_slug=d_slug)
                    if rid:
                        inc = self._traffic.set_incident(rid, "closure", 0.0)
                        if inc:
                            applied["traffic_incidents"].append(
                                (rid, inc["incident_type"], inc["capacity_factor"])
                            )

            # 3. Energy: auto_load_transfer=False, fault Beşiktaş-Yıldız 154kV TM & Vatan-Topkapı 154kV TM
            if self._energy.is_initialized:
                self._energy.set_peak_load(1.0, auto_load_transfer=False)
                for hints, d_slug in (
                    (["Beşiktaş-Yıldız 154kV TM", "Beşiktaş-Yıldız"], "besiktas"),
                    (["Vatan-Topkapı 154kV TM", "Vatan-Topkapı"], "fatih"),
                ):
                    sid = self._find_energy_node(hints, district_slug=d_slug, node_type="main_substation")
                    if sid:
                        self._energy.set_node_fault(sid, True)
                        applied["energy_faulted_nodes"].append(sid)

            # 4. Health: +75 surge at Çapa Tıp & +65 at Göztepe Şehir + Fatih Aksaray 112 isochrone
            if self._health.is_initialized:
                for hints, d_slug, surge_n in (
                    (["İstanbul Tıp Fakültesi (Çapa)", "Çapa"], "fatih", 75),
                    (["Göztepe Prof. Dr. Süleyman Yalçın", "Göztepe Şehir"], "kadikoy", 65),
                ):
                    hid = self._find_health_facility(hints, district_slug=d_slug)
                    if hid:
                        added = self._health.set_surge(hid, surge_n)
                        applied["health_surges"].append((hid, added))
                iso = self._health.set_isochrone_origin(
                    lng=28.951,
                    lat=41.006,
                    origin_name="Fatih Aksaray 112 Deprem Koordinasyon",
                    district_slug="fatih",
                )
                applied["health_isochrone"] = iso

            # 5. Education: Morning dropoff emergency evacuation shuttle load
            if self._education.is_initialized:
                applied["education_rush_mode"] = self._education.set_rush_hour("morning_dropoff")

        elif preset_id == "marmara_72_full_istanbul_drill":
            # Full-Istanbul 7-District Simultaneous Disaster Drill:
            # Bakırköy, Avcılar, Fatih, Kadıköy, Kartal, Ümraniye, Beşiktaş
            if self._water.is_initialized:
                for hints, d_slug, open_ratio in (
                    (["Bakırköy", "İncirli", "Ana"], "bakirkoy", 0.0),
                    (["Avcılar", "Firuzköy", "Ana"], "avcilar", 0.0),
                    (["Vatan Caddesi Ana Vana", "Vatan"], "fatih", 0.0),
                    (["Söğütlüçeşme Ana İsale Vanası", "Söğütlüçeşme"], "kadikoy", 0.0),
                    (["Kartal", "Cevizli", "Ana"], "kartal", 0.15),
                    (["Ümraniye", "Alemdağ", "Ana"], "umraniye", 0.20),
                    (["Barbaros Bulvarı Ana Vana", "Barbaros"], "besiktas", 0.15),
                ):
                    vid = self._find_water_valve(hints, district_slug=d_slug, prefer_main=True)
                    if vid:
                        ratio = self._water.set_valve_open_ratio(vid, open_ratio)
                        applied["water_valves"].append((vid, ratio))

                for hints, d_slug in (
                    (["Bakırköy", "Sahil", "İncirli"], "bakirkoy"),
                    (["Avcılar", "D-100", "Ambarlı"], "avcilar"),
                ):
                    bid = self._find_water_edge(hints, district_slug=d_slug)
                    if bid:
                        self._water.set_burst_edge(bid, True)
                        applied["water_burst_edges"].append(bid)

            if self._traffic.is_initialized:
                self._traffic.set_demand_multiplier(1.45)
                for hints, d_slug, inc_type, cf in (
                    (["D-100", "Rauf Orbay", "İncirli"], "bakirkoy", "closure", 0.0),
                    (["D-100", "Firuzköy", "Avcılar"], "avcilar", "closure", 0.0),
                    (["Vatan Caddesi", "Kennedy"], "fatih", "closure", 0.0),
                    (["Bağdat Caddesi", "D-100"], "kadikoy", "closure", 0.0),
                    (["D-100", "Turgut Özal", "Kartal"], "kartal", "roadwork", 0.15),
                    (["TEM", "Şile Otoyolu", "Alemdağ"], "umraniye", "accident", 0.35),
                    (["Barbaros Bulvarı", "15 Temmuz"], "besiktas", "closure", 0.0),
                ):
                    rid = self._find_traffic_edge(hints, district_slug=d_slug)
                    if rid:
                        inc = self._traffic.set_incident(rid, inc_type, cf)
                        if inc:
                            applied["traffic_incidents"].append(
                                (rid, inc["incident_type"], inc["capacity_factor"])
                            )

            if self._energy.is_initialized:
                self._energy.set_peak_load(1.15, auto_load_transfer=False)
                for hints, d_slug in (
                    (["Bakırköy", "Ataköy", "154kV"], "bakirkoy"),
                    (["Avcılar", "Ambarlı", "154kV"], "avcilar"),
                    (["Vatan-Topkapı 154kV TM", "Vatan"], "fatih"),
                    (["Kartal", "Soğanlık", "154kV"], "kartal"),
                    (["Ümraniye", "Dudullu", "154kV"], "umraniye"),
                ):
                    sid = self._find_energy_node(hints, district_slug=d_slug, node_type="main_substation")
                    if sid:
                        self._energy.set_node_fault(sid, True)
                        applied["energy_faulted_nodes"].append(sid)

            if self._health.is_initialized:
                for hints, d_slug, surge_n in (
                    (["Dr. Sadi Konuk", "Bakırköy"], "bakirkoy", 85),
                    (["Murat Kölük", "Avcılar"], "avcilar", 50),
                    (["İstanbul Tıp Fakültesi (Çapa)", "Çapa"], "fatih", 90),
                    (["Göztepe Prof. Dr. Süleyman Yalçın", "Göztepe"], "kadikoy", 75),
                    (["Lütfi Kırdar", "Kartal"], "kartal", 80),
                    (["Ümraniye EAH", "Ümraniye"], "umraniye", 65),
                    (["Sait Çiftçi", "Beşiktaş"], "besiktas", 45),
                ):
                    hid = self._find_health_facility(hints, district_slug=d_slug)
                    if hid:
                        added = self._health.set_surge(hid, surge_n)
                        applied["health_surges"].append((hid, added))
                iso = self._health.set_isochrone_origin(
                    lng=28.8735,
                    lat=40.9805,
                    origin_name="Bakırköy – Marmara 7.2 AFAD 112 Merkezi",
                    district_slug="bakirkoy",
                )
                applied["health_isochrone"] = iso

            if self._education.is_initialized:
                applied["education_rush_mode"] = self._education.set_rush_hour("morning_dropoff")

        elif preset_id == "ikitelli_europe_backbone_cascade":
            # İkitelli 154 kV & European Backbone Crisis (Başakşehir / Bağcılar / Esenyurt)
            if self._energy.is_initialized:
                self._energy.set_peak_load(1.38, auto_load_transfer=False)
                for hints, d_slug in (
                    (["İkitelli", "Başakşehir", "OSB", "154kV"], "basaksehir"),
                    (["Bağcılar", "Mahmutbey", "154kV"], "bagcilar"),
                ):
                    sid = self._find_energy_node(hints, district_slug=d_slug, node_type="main_substation")
                    if sid:
                        self._energy.set_node_fault(sid, True)
                        applied["energy_faulted_nodes"].append(sid)

            if self._water.is_initialized:
                for hints, d_slug, open_ratio in (
                    (["İkitelli", "Başakşehir", "Ana"], "basaksehir", 0.0),
                    (["Bağcılar", "Mahmutbey", "Ana"], "bagcilar", 0.20),
                    (["Esenyurt", "Kıraç", "Ana"], "esenyurt", 0.25),
                ):
                    vid = self._find_water_valve(hints, district_slug=d_slug, prefer_main=True)
                    if vid:
                        ratio = self._water.set_valve_open_ratio(vid, open_ratio)
                        applied["water_valves"].append((vid, ratio))
                bid = self._find_water_edge(["İkitelli", "Başakşehir"], district_slug="basaksehir")
                if bid:
                    self._water.set_burst_edge(bid, True)
                    applied["water_burst_edges"].append(bid)

            if self._traffic.is_initialized:
                self._traffic.set_demand_multiplier(1.32)
                for hints, d_slug, inc_type, cf in (
                    (["Basın Ekspres", "TEM", "Süleyman Demirel"], "basaksehir", "closure", 0.0),
                    (["Basın Ekspres", "TEM", "Mahmutbey"], "bagcilar", "closure", 0.0),
                    (["TEM", "Doğan Araslı", "Esenyurt"], "esenyurt", "accident", 0.30),
                ):
                    rid = self._find_traffic_edge(hints, district_slug=d_slug)
                    if rid:
                        inc = self._traffic.set_incident(rid, inc_type, cf)
                        if inc:
                            applied["traffic_incidents"].append(
                                (rid, inc["incident_type"], inc["capacity_factor"])
                            )

            if self._health.is_initialized:
                for hints, d_slug, surge_n in (
                    (["Çam ve Sakura", "Başakşehir"], "basaksehir", 115),
                    (["Bağcılar EAH", "Bağcılar Eğitim"], "bagcilar", 55),
                ):
                    hid = self._find_health_facility(hints, district_slug=d_slug)
                    if hid:
                        added = self._health.set_surge(hid, surge_n)
                        applied["health_surges"].append((hid, added))
                iso = self._health.set_isochrone_origin(
                    lng=28.7860,
                    lat=41.0840,
                    origin_name="İkitelli OSB – Başakşehir 112 Koordinasyon",
                    district_slug="basaksehir",
                )
                applied["health_isochrone"] = iso

            if self._education.is_initialized:
                applied["education_rush_mode"] = self._education.set_rush_hour("afternoon_pickup")

        self.active_preset_id = preset_id
        self.bump_state_version()
        return applied

    # -----------------------------------------------------------------------
    # Live 5-Domain State Aggregation & Cross-Domain Cascade Calculation
    # -----------------------------------------------------------------------
    def _safe_domain_states(self) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any], dict[str, Any], dict[str, Any]]:
        water_st = (
            self._water.compute_state("all")
            if self._water.is_initialized
            else {"nodes": [], "edges": [], "affected_neighborhoods": [], "affected_facilities": [], "summary": {}}
        )
        traffic_st = (
            self._traffic.compute_state("all")
            if self._traffic.is_initialized
            else {"nodes": [], "edges": [], "active_incidents": [], "gridlocked_streets": [], "diversion_routes": [], "summary": {}}
        )
        energy_st = (
            self._energy.compute_state("all")
            if self._energy.is_initialized
            else {"nodes": [], "edges": [], "affected_neighborhoods": [], "affected_facilities": [], "load_transfers": [], "summary": {}}
        )
        health_st = (
            self._health.compute_state("all")
            if self._health.is_initialized
            else {"facilities": [], "diversion_arcs": [], "active_isochrone": None, "summary": {}}
        )
        edu_st = (
            self._education.compute_state("all")
            if self._education.is_initialized
            else {"facilities": [], "placed_facilities": [], "school_traffic_zones": [], "rush_hour_mode": "normal", "summary": {}}
        )
        return water_st, traffic_st, energy_st, health_st, edu_st

    def _domain_dep_versions(self) -> tuple[int, int, int, int, int]:
        return (
            int(getattr(self._water, "state_version", 0)) if self._water.is_initialized else 0,
            int(getattr(self._traffic, "state_version", 0)) if self._traffic.is_initialized else 0,
            int(getattr(self._energy, "state_version", 0)) if self._energy.is_initialized else 0,
            int(getattr(self._health, "state_version", 0)) if self._health.is_initialized else 0,
            int(getattr(self._education, "state_version", 0)) if self._education.is_initialized else 0,
        )

    def compute_status(self) -> dict[str, Any]:
        """Return version-cached unified 5-domain cascade status across all live engines."""
        dep_versions = self._domain_dep_versions()
        return self.get_or_compute_full_state(dep_versions, self._compute_status_uncached)

    def _compute_status_uncached(self) -> dict[str, Any]:
        """Aggregate all 5 live engines into unified crisis metrics, 3D cascade links, timeline & hotspots."""
        water_st, traffic_st, energy_st, health_st, edu_st = self._safe_domain_states()

        w_sum = water_st.get("summary") or {}
        t_sum = traffic_st.get("summary") or {}
        e_sum = energy_st.get("summary") or {}
        h_sum = health_st.get("summary") or {}
        ed_sum = edu_st.get("summary") or {}
        self.last_domain_summaries = {
            "water": w_sum,
            "traffic": t_sum,
            "energy": e_sum,
            "health": h_sum,
            "education": ed_sum,
        }

        # --- Collect real active entities per domain ---
        faulted_energy_nodes = [
            n for n in (energy_st.get("nodes") or [])
            if n.get("faulted") or n.get("status") == "fault"
        ]
        overloaded_energy_nodes = [
            n for n in (energy_st.get("nodes") or [])
            if n.get("status") == "overload"
        ]
        gen_hospitals = [
            f for f in (energy_st.get("affected_facilities") or [])
            if f.get("generator_active")
        ]

        restricted_valves = [
            n for n in (water_st.get("nodes") or [])
            if n.get("node_type") in VALVE_NODE_TYPES and n.get("status") in ("closed", "throttled")
        ]
        burst_pipes = [
            e for e in (water_st.get("edges") or [])
            if e.get("status") == "burst"
        ]

        active_incidents = list(traffic_st.get("active_incidents") or [])
        gridlocked_streets = list(traffic_st.get("gridlocked_streets") or [])

        diverting_hospitals = [
            f for f in (health_st.get("facilities") or [])
            if f.get("status") == "diverting"
        ]
        critical_hospitals = [
            f for f in (health_st.get("facilities") or [])
            if f.get("status") == "critical"
        ]
        surged_hospitals = [
            f for f in (health_st.get("facilities") or [])
            if int(f.get("surge_patients") or 0) > 0
        ]
        diversion_arcs = list(health_st.get("diversion_arcs") or [])
        active_iso = health_st.get("active_isochrone")

        rush_mode = str(edu_st.get("rush_hour_mode") or "normal")
        school_zones = list(edu_st.get("school_traffic_zones") or [])

        # --- Cross-domain deduplicated affected population, hospitals, and schools ---
        pop_by_nh: dict[tuple[str, str], int] = {}
        for nh in water_st.get("affected_neighborhoods") or []:
            key = (str(nh.get("district_slug", "")), str(nh.get("name", "")))
            pop_by_nh[key] = max(pop_by_nh.get(key, 0), int(nh.get("affected_population") or 0))
        for nh in energy_st.get("affected_neighborhoods") or []:
            key = (str(nh.get("district_slug", "")), str(nh.get("name", "")))
            pop_by_nh[key] = max(pop_by_nh.get(key, 0), int(nh.get("affected_population") or 0))
        total_affected_population = sum(pop_by_nh.values())

        # Cross-domain affected hospitals (unique by normalized name)
        affected_hospital_names: set[str] = set()
        infra_hospital_names: set[str] = set()
        for fac in (water_st.get("affected_facilities") or []) + (energy_st.get("affected_facilities") or []):
            if fac.get("domain") == "health" or "hospital" in str(fac.get("facility_type", "")):
                nm = _norm_tr(fac.get("name"))
                if nm:
                    affected_hospital_names.add(nm)
                    infra_hospital_names.add(nm)
        for fac in diverting_hospitals + critical_hospitals + surged_hospitals:
            nm = _norm_tr(fac.get("name"))
            if nm:
                affected_hospital_names.add(nm)

        # Cross-domain affected schools (unique by normalized name)
        affected_school_names: set[str] = set()
        infra_school_names: set[str] = set()
        for fac in (water_st.get("affected_facilities") or []) + (energy_st.get("affected_facilities") or []):
            if fac.get("domain") == "education" or str(fac.get("facility_type", "")) in ("high_school", "primary_school", "university", "school"):
                nm = _norm_tr(fac.get("name"))
                if nm:
                    affected_school_names.add(nm)
                    infra_school_names.add(nm)

        active_preset = self.presets_by_id().get(self.active_preset_id) if self.active_preset_id else None
        focus_district = active_preset["district_focus"] if active_preset else None

        # Active rush-hour school zones impacted (filter to focused district if single-district preset)
        relevant_school_zones = [
            z for z in school_zones
            if not focus_district or focus_district in ("istanbul", "all") or z.get("district_slug") == focus_district
        ]
        if rush_mode != "normal":
            for z in relevant_school_zones:
                nm = _norm_tr(z.get("name"))
                if nm:
                    affected_school_names.add(nm)

        # --- Per-Domain Risk Scores (0..100) ---
        # 1. Energy
        e_faults = int(e_sum.get("faulted_count") or 0)
        e_shed_mw = float(e_sum.get("shed_mw") or 0.0)
        e_blackout_nhs = int(e_sum.get("blackout_neighborhoods_count") or 0)
        e_overloaded = int(e_sum.get("overloaded_count") or 0)
        e_avg_util = float(e_sum.get("avg_utilization_pct") or 0.0)
        e_score = round(
            min(
                100.0,
                max(
                    6.0,
                    min(35.0, e_faults * 22.0)
                    + min(35.0, (e_shed_mw / 130.0) * 35.0)
                    + min(20.0, e_blackout_nhs * 5.0)
                    + min(15.0, e_overloaded * 5.0)
                    + max(0.0, (e_avg_util - 68.0) * 0.45)
                    + min(15.0, len(gen_hospitals) * 7.5),
                ),
            ),
            1,
        )
        e_status = _classify_risk_level(e_score)
        if e_faults > 0:
            e_headline = f"{e_faults} trafo arızalı · {e_shed_mw:.1f} MW yük kesintisi"
        elif e_overloaded > 0:
            e_headline = f"{e_overloaded} şebeke düğümü aşırı yüklü (%{e_avg_util:.0f})"
        else:
            e_headline = f"Şebeke dengeli · %{e_avg_util:.1f} ortalama yük"

        # 2. Water
        w_closed = int(w_sum.get("closed_valves") or 0)
        w_throttled = int(w_sum.get("throttled_valves") or 0)
        w_restricted = w_closed + w_throttled
        w_bursts = int(w_sum.get("burst_pipes") or 0)
        w_aff_pop = int(w_sum.get("affected_population") or 0)
        w_aff_nhs = int(w_sum.get("affected_neighborhoods_count") or 0)
        w_avg_p = float(w_sum.get("avg_pressure_bar") or 4.5)
        w_aff_hosp = int(w_sum.get("affected_hospitals_count") or 0)
        w_aff_sch = int(w_sum.get("affected_schools_count") or 0)
        w_score = round(
            min(
                100.0,
                max(
                    5.0,
                    min(34.0, w_closed * 18.0 + w_throttled * 12.0)
                    + min(32.0, w_bursts * 26.0)
                    + min(30.0, (w_aff_pop / 110000.0) * 30.0)
                    + min(16.0, w_aff_hosp * 5.0 + w_aff_sch * 3.0)
                    + (max(0.0, (4.2 - w_avg_p) * 8.0) if w_avg_p > 0 else 0.0),
                ),
            ),
            1,
        )
        w_status = _classify_risk_level(w_score)
        if w_bursts > 0 and w_restricted > 0:
            w_headline = f"{w_bursts} boru patlağı & {w_restricted} vana müdahalesi · {w_aff_nhs} mahalle etkilendi"
        elif w_closed > 0:
            w_headline = f"{w_closed} ana vana kapalı · {_format_tr_int(w_aff_pop)} kişi etkilendi"
        elif w_throttled > 0:
            w_headline = f"{w_throttled} vana kısıldı · ort. {w_avg_p:.2f} bar basınç"
        else:
            w_headline = f"Hidrolik basınç normal · ort. {w_avg_p:.2f} bar"

        # 3. Traffic
        t_inc = int(t_sum.get("active_incidents_count") or 0)
        t_grid = int(t_sum.get("gridlocked_roads_count") or 0)
        t_div_vph = int(t_sum.get("diverted_vehicles_vph") or 0)
        t_speed = float(t_sum.get("avg_speed_kmh") or 35.0)
        t_base_speed = float(t_sum.get("baseline_avg_speed_kmh") or max(t_speed, 35.0))
        t_cong = float(t_sum.get("congestion_index") or 40.0)
        speed_drop_ratio = max(0.0, (t_base_speed - t_speed) / max(t_base_speed, 1.0))
        t_score = round(
            min(
                100.0,
                max(
                    8.0,
                    min(38.0, t_inc * 22.0)
                    + min(30.0, t_grid * 6.5)
                    + min(20.0, (t_div_vph / 4200.0) * 20.0)
                    + min(24.0, speed_drop_ratio * 78.0)
                    + max(0.0, (t_cong - 46.0) * 0.45),
                ),
            ),
            1,
        )
        t_status = _classify_risk_level(t_score)
        if t_inc > 0:
            t_headline = f"{t_inc} arter kapalı/olaylı · {_format_tr_int(t_div_vph)} araç/s yönlendirildi"
        elif t_grid > 0:
            t_headline = f"{t_grid} sokak kilitli · ort. {t_speed:.1f} km/s"
        else:
            t_headline = f"Akış normal · ort. {t_speed:.1f} km/s"

        # 4. Health
        h_diverting = int(h_sum.get("diverting_hospitals_count") or 0)
        h_critical = int(h_sum.get("critical_hospitals_count") or 0)
        h_div_pat = int(h_sum.get("total_diverted_patients") or 0)
        h_er_occ = float(h_sum.get("avg_er_occupancy_pct") or 72.0)
        h_eta = float(h_sum.get("avg_ambulance_eta_min") or 7.2)
        h_score = round(
            min(
                100.0,
                max(
                    10.0,
                    min(38.0, h_diverting * 26.0)
                    + min(20.0, h_critical * 10.0)
                    + min(26.0, (h_div_pat / 55.0) * 26.0)
                    + max(0.0, (h_er_occ - 73.0) * 2.2)
                    + max(0.0, (h_eta - 7.8) * 3.8)
                    + min(20.0, len(infra_hospital_names) * 6.5),
                ),
            ),
            1,
        )
        h_status = _classify_risk_level(h_score)
        if h_diverting > 0:
            h_headline = f"{h_diverting} hastane sevk modunda · {h_div_pat} acil hasta yönlendirildi"
        elif len(infra_hospital_names) > 0:
            h_headline = f"{len(infra_hospital_names)} hastane altyapı kesintisinden etkilendi"
        else:
            h_headline = f"Acil servisler normal · %{h_er_occ:.1f} doluluk"

        # 5. Education
        ed_buses = int(ed_sum.get("active_shuttle_buses") or 0)
        ed_zone_cong = float(ed_sum.get("school_zone_congestion_added_pct") or 0.0)
        ed_overloaded = int(ed_sum.get("overloaded_schools_count") or 0)
        ed_monitored_campuses = int(ed_sum.get("schools_count") or 0) + int(
            ed_sum.get("universities_count") or 0
        )
        if ed_monitored_campuses <= 0:
            ed_monitored_campuses = int(
                ed_sum.get("total_facilities") or len(edu_st.get("facilities") or [])
            )
        rush_pts = 28.0 if rush_mode == "morning_dropoff" else (22.0 if rush_mode == "afternoon_pickup" else 0.0)
        traffic_spill_pts = min(16.0, t_inc * 5.0) if rush_mode != "normal" else 0.0
        ed_score = round(
            min(
                100.0,
                max(
                    8.0,
                    rush_pts
                    + min(22.0, ed_zone_cong * 0.9)
                    + min(34.0, len(infra_school_names) * 14.0)
                    + traffic_spill_pts
                    + min(10.0, ed_overloaded * 0.8),
                ),
            ),
            1,
        )
        ed_status = _classify_risk_level(ed_score)
        if rush_mode != "normal":
            mode_tr = "Sabah giriş" if rush_mode == "morning_dropoff" else "Akşam çıkış"
            impacted_campuses = len(affected_school_names) or len(relevant_school_zones)
            ed_headline = (
                f"{mode_tr} servisleri aktif · {impacted_campuses} kampüs · "
                f"{ed_buses} servis (+%{ed_zone_cong:.0f} yoğunluk)"
            )
            ed_primary_metric = f"{ed_buses} servis"
        elif len(infra_school_names) > 0:
            ed_headline = f"{len(infra_school_names)} kampüs altyapı kesintisinden etkilendi"
            ed_primary_metric = f"{len(infra_school_names)} etkilenen kampüs"
        else:
            ed_headline = (
                f"Okul akışı normal · {ed_monitored_campuses} kampüs izleniyor · "
                f"{ed_buses} aktif servis"
            )
            ed_primary_metric = f"{ed_monitored_campuses} kampüs"

        domain_impacts: dict[str, dict[str, Any]] = {
            "water": {
                "domain": "water",
                "label": DOMAIN_LABELS["water"],
                "risk_score": w_score,
                "status": w_status,
                "headline": w_headline,
                "primary_metric": f"{w_avg_p:.2f} bar" if w_aff_pop == 0 else f"{_format_tr_int(w_aff_pop)} kişi",
                "affected_count": w_aff_nhs,
            },
            "traffic": {
                "domain": "traffic",
                "label": DOMAIN_LABELS["traffic"],
                "risk_score": t_score,
                "status": t_status,
                "headline": t_headline,
                "primary_metric": f"{t_speed:.1f} km/s" if t_div_vph == 0 else f"{_format_tr_int(t_div_vph)} araç/s",
                "affected_count": t_inc + t_grid,
            },
            "energy": {
                "domain": "energy",
                "label": DOMAIN_LABELS["energy"],
                "risk_score": e_score,
                "status": e_status,
                "headline": e_headline,
                "primary_metric": f"{e_shed_mw:.1f} MW" if e_shed_mw > 0 else f"%{e_avg_util:.1f}",
                "affected_count": e_faults + e_blackout_nhs,
            },
            "health": {
                "domain": "health",
                "label": DOMAIN_LABELS["health"],
                "risk_score": h_score,
                "status": h_status,
                "headline": h_headline,
                "primary_metric": f"{h_div_pat} sevk" if h_div_pat > 0 else f"%{h_er_occ:.1f} ER",
                "affected_count": len(affected_hospital_names),
            },
            "education": {
                "domain": "education",
                "label": DOMAIN_LABELS["education"],
                "risk_score": ed_score,
                "status": ed_status,
                "headline": ed_headline,
                "primary_metric": ed_primary_metric,
                "affected_count": len(affected_school_names),
                "monitored_campuses_count": ed_monitored_campuses,
            },
        }

        # Overall weighted + peak-boosted risk score (0..100)
        weights = {
            "energy": 0.24,
            "water": 0.22,
            "traffic": 0.22,
            "health": 0.22,
            "education": 0.10,
        }
        scores_list = [domain_impacts[d]["risk_score"] for d in weights]
        weighted_avg = sum(domain_impacts[d]["risk_score"] * weights[d] for d in weights)
        top_sorted = sorted(scores_list, reverse=True)
        top2_avg = (top_sorted[0] + top_sorted[1]) / 2.0
        peak_score = top_sorted[0]
        overall_risk_score = round(
            min(100.0, max(0.0, 0.55 * weighted_avg + 0.30 * top2_avg + 0.15 * peak_score)),
            1,
        )
        risk_level = _classify_risk_level(overall_risk_score)

        # --- Build Dynamic 3D Cascade Links ---
        cascade_links = self._build_cascade_links(
            faulted_energy_nodes=faulted_energy_nodes,
            overloaded_energy_nodes=overloaded_energy_nodes,
            restricted_valves=restricted_valves,
            burst_pipes=burst_pipes,
            active_incidents=active_incidents,
            gridlocked_streets=gridlocked_streets,
            diverting_hospitals=diverting_hospitals,
            surged_hospitals=surged_hospitals,
            diversion_arcs=diversion_arcs,
            gen_hospitals=gen_hospitals,
            water_aff_facilities=list(water_st.get("affected_facilities") or []),
            energy_aff_facilities=list(energy_st.get("affected_facilities") or []),
            school_zones=relevant_school_zones,
            active_iso=active_iso,
        )

        # --- Build Chronological Timeline ---
        timeline = self._build_timeline(
            domain_impacts=domain_impacts,
            faulted_energy_nodes=faulted_energy_nodes,
            restricted_valves=restricted_valves,
            burst_pipes=burst_pipes,
            active_incidents=active_incidents,
            surged_hospitals=surged_hospitals,
            diverting_hospitals=diverting_hospitals,
            diversion_arcs=diversion_arcs,
            school_zones=relevant_school_zones,
            rush_mode=rush_mode,
            active_iso=active_iso,
            active_preset=active_preset,
        )

        # --- Build Unified Affected Hotspots for 3D Command Map ---
        affected_hotspots = self._build_hotspots(
            faulted_energy_nodes=faulted_energy_nodes,
            overloaded_energy_nodes=overloaded_energy_nodes,
            energy_aff_nhs=list(energy_st.get("affected_neighborhoods") or []),
            restricted_valves=restricted_valves,
            burst_pipes=burst_pipes,
            active_incidents=active_incidents,
            gridlocked_streets=gridlocked_streets,
            diverting_hospitals=diverting_hospitals,
            critical_hospitals=critical_hospitals,
            surged_hospitals=surged_hospitals,
            active_iso=active_iso,
            school_zones=relevant_school_zones,
            water_aff_facilities=list(water_st.get("affected_facilities") or []),
            energy_aff_facilities=list(energy_st.get("affected_facilities") or []),
        )

        totals = {
            "total_affected_population": int(total_affected_population),
            "affected_hospitals": len(affected_hospital_names),
            "affected_schools": len(affected_school_names),
            "closed_valves": int(w_restricted),
            "blocked_roads": int(t_inc),
            "faulted_substations": int(e_faults),
            "diverted_patients": int(h_div_pat),
            "total_shed_mw": round(e_shed_mw, 1),
            "diverted_vehicles_vph": int(t_div_vph),
            "active_shuttle_buses": int(ed_buses),
        }

        return {
            "city": self.city_slug,
            "active_preset": dict(active_preset) if active_preset else None,
            "overall_risk_score": overall_risk_score,
            "risk_level": risk_level,
            "domain_impacts": domain_impacts,
            "cascade_links": cascade_links,
            "timeline": timeline,
            "affected_hotspots": affected_hotspots,
            "totals": totals,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

    def _nearest_entity(
        self,
        origin_lng: float,
        origin_lat: float,
        origin_district: str | None,
        candidates: list[dict[str, Any]],
    ) -> dict[str, Any] | None:
        if not candidates:
            return None
        same_dist = [
            c for c in candidates
            if origin_district and c.get("district_slug") == origin_district
        ]
        pool = same_dist if same_dist else candidates
        return min(
            pool,
            key=lambda c: _haversine_km(
                (origin_lng, origin_lat),
                (float(c["lng"]), float(c["lat"])),
            ),
        )

    def _build_cascade_links(
        self,
        *,
        faulted_energy_nodes: list[dict[str, Any]],
        overloaded_energy_nodes: list[dict[str, Any]],
        restricted_valves: list[dict[str, Any]],
        burst_pipes: list[dict[str, Any]],
        active_incidents: list[dict[str, Any]],
        gridlocked_streets: list[dict[str, Any]],
        diverting_hospitals: list[dict[str, Any]],
        surged_hospitals: list[dict[str, Any]],
        diversion_arcs: list[dict[str, Any]],
        gen_hospitals: list[dict[str, Any]],
        water_aff_facilities: list[dict[str, Any]],
        energy_aff_facilities: list[dict[str, Any]],
        school_zones: list[dict[str, Any]],
        active_iso: dict[str, Any] | None,
    ) -> list[dict[str, Any]]:
        links: list[dict[str, Any]] = []
        seen_keys: set[tuple[str, str, str, str]] = set()
        step_counter = 0

        def add_link(
            time_offset_min: int,
            from_domain: str,
            to_domain: str,
            from_label: str,
            to_label: str,
            description: str,
            severity: str,
            from_lng: Any,
            from_lat: Any,
            to_lng: Any,
            to_lat: Any,
        ) -> None:
            nonlocal step_counter
            flng = _finite_float(from_lng, 29.0)
            flat = _finite_float(from_lat, 41.01)
            tlng = _finite_float(to_lng, 29.005)
            tlat = _finite_float(to_lat, 41.012)
            # Avoid zero-length self-arcs in 3D Deck.gl ArcLayer
            if abs(flng - tlng) < 1e-5 and abs(flat - tlat) < 1e-5:
                return
            dedup = (from_domain, to_domain, from_label, to_label)
            if dedup in seen_keys:
                return
            seen_keys.add(dedup)
            step_counter += 1
            links.append(
                {
                    "id": f"cl_{step_counter}_{from_domain}_{to_domain}",
                    "step_order": step_counter,
                    "time_offset_min": int(time_offset_min),
                    "from_domain": from_domain,
                    "to_domain": to_domain,
                    "from_label": from_label,
                    "to_label": to_label,
                    "description": description,
                    "severity": severity,
                    "from_lng": flng,
                    "from_lat": flat,
                    "to_lng": tlng,
                    "to_lat": tlat,
                }
            )

        # Normalize water point candidates (valves + burst pipe midpoints)
        water_points: list[dict[str, Any]] = []
        for v in restricted_valves:
            water_points.append(
                {
                    "label": v["name"],
                    "district_slug": v.get("district_slug"),
                    "lng": _finite_float(v.get("lng"), 29.0),
                    "lat": _finite_float(v.get("lat"), 41.01),
                    "kind": "valve",
                    "status": v.get("status"),
                }
            )
        for b in burst_pipes:
            fb = DISTRICT_FALLBACK_COORDS.get(str(b.get("district_slug", "")), (29.0, 41.01))
            mlng, mlat = _midpoint(b.get("coordinates"), fb)
            water_points.append(
                {
                    "label": f"{b['name']} (Patlak)",
                    "district_slug": b.get("district_slug"),
                    "lng": mlng,
                    "lat": mlat,
                    "kind": "burst",
                    "status": "burst",
                }
            )

        # Normalize traffic point candidates (incidents + top gridlocked streets)
        traffic_points: list[dict[str, Any]] = []
        for inc in active_incidents:
            traffic_points.append(
                {
                    "label": inc["road_name"],
                    "district_slug": inc.get("district_slug"),
                    "lng": _finite_float(inc.get("lng"), 29.0),
                    "lat": _finite_float(inc.get("lat"), 41.01),
                    "displaced_vph": inc.get("displaced_vph", 0),
                }
            )
        if not traffic_points:
            for gs in gridlocked_streets[:4]:
                traffic_points.append(
                    {
                        "label": gs["road_name"],
                        "district_slug": gs.get("district_slug"),
                        "lng": _finite_float(gs.get("lng"), 29.0),
                        "lat": _finite_float(gs.get("lat"), 41.01),
                        "displaced_vph": gs.get("diverted_added_vph", 0),
                    }
                )

        # Normalize health target candidates
        health_points: list[dict[str, Any]] = []
        seen_hids: set[str] = set()
        for h in diverting_hospitals + surged_hospitals:
            hid = str(h.get("id", ""))
            if hid in seen_hids:
                continue
            seen_hids.add(hid)
            health_points.append(
                {
                    "label": h.get("short_name") or h.get("name"),
                    "district_slug": h.get("district_slug"),
                    "lng": _finite_float(h.get("lng"), 29.0),
                    "lat": _finite_float(h.get("lat"), 41.01),
                    "er_occupancy_pct": h.get("er_occupancy_pct", 0.0),
                }
            )

        # Normalize education target candidates
        edu_points: list[dict[str, Any]] = []
        for fac in water_aff_facilities + energy_aff_facilities:
            if fac.get("domain") == "education":
                edu_points.append(
                    {
                        "label": fac["name"],
                        "district_slug": fac.get("district_slug"),
                        "lng": _finite_float(fac.get("lng"), 29.0),
                        "lat": _finite_float(fac.get("lat"), 41.01),
                        "reason": "Altyapı kesintisi kampüsü etkiledi",
                    }
                )
        for z in school_zones[:6]:
            edu_points.append(
                {
                    "label": z.get("short_name") or z.get("name"),
                    "district_slug": z.get("district_slug"),
                    "lng": _finite_float(z.get("lng"), 29.0),
                    "lat": _finite_float(z.get("lat"), 41.01),
                    "reason": f"{z.get('active_shuttle_buses', 0)} okul servisi (+%{z.get('congestion_added_pct', 0):.0f} yoğunluk)",
                }
            )

        energy_sources = faulted_energy_nodes if faulted_energy_nodes else overloaded_energy_nodes[:2]

        # 1. Energy -> Water (pump/valve pressure drop)
        for en in energy_sources[:3]:
            en_lng, en_lat = _finite_float(en.get("lng"), 29.0), _finite_float(en.get("lat"), 41.01)
            target_w = self._nearest_entity(en_lng, en_lat, en.get("district_slug"), water_points)
            if target_w:
                add_link(
                    3,
                    "energy",
                    "water",
                    en["name"],
                    target_w["label"],
                    "Enerji kesintisi İSKİ terfi/vana basıncında düşüşe yol açtı",
                    "critical",
                    en_lng,
                    en_lat,
                    target_w["lng"],
                    target_w["lat"],
                )

        # 2. Energy -> Traffic (signalization failure)
        for en in energy_sources[:3]:
            en_lng, en_lat = _finite_float(en.get("lng"), 29.0), _finite_float(en.get("lat"), 41.01)
            target_t = self._nearest_entity(en_lng, en_lat, en.get("district_slug"), traffic_points)
            if target_t:
                add_link(
                    4,
                    "energy",
                    "traffic",
                    en["name"],
                    target_t["label"],
                    "Sinyalizasyon kesintisi ana arterde trafik kilitlenmesini tetikledi",
                    "critical",
                    en_lng,
                    en_lat,
                    target_t["lng"],
                    target_t["lat"],
                )

        # 3. Energy -> Health (hospital backup generators)
        for gh in gen_hospitals[:3]:
            gh_lng, gh_lat = _finite_float(gh.get("lng"), 29.0), _finite_float(gh.get("lat"), 41.01)
            src_e = self._nearest_entity(gh_lng, gh_lat, gh.get("district_slug"), energy_sources)
            if src_e:
                add_link(
                    5,
                    "energy",
                    "health",
                    src_e["name"],
                    gh["name"],
                    "Şebeke kesintisi nedeniyle hastane acil jeneratör moduna geçti",
                    "critical",
                    src_e["lng"],
                    src_e["lat"],
                    gh_lng,
                    gh_lat,
                )

        # 4. Water -> Traffic (pipe burst / flooding road closure)
        for wp in water_points[:3]:
            target_t = self._nearest_entity(wp["lng"], wp["lat"], wp.get("district_slug"), traffic_points)
            if target_t:
                desc = (
                    "Ana isale boru patlağı ve su baskını nedeniyle arter trafiğe kapandı"
                    if wp["kind"] == "burst"
                    else "İSKİ isale müdahalesi ve su basıncı kaybı ana koridoru etkiledi"
                )
                add_link(
                    3 if not energy_sources else 6,
                    "water",
                    "traffic",
                    wp["label"],
                    target_t["label"],
                    desc,
                    "critical",
                    wp["lng"],
                    wp["lat"],
                    target_t["lng"],
                    target_t["lat"],
                )

        # 5. Water -> Health (hospital water cut / low pressure)
        water_hospitals = [
            f for f in water_aff_facilities
            if f.get("domain") == "health" or "hospital" in str(f.get("facility_type", ""))
        ]
        for wh in water_hospitals[:3]:
            wh_lng, wh_lat = _finite_float(wh.get("lng"), 29.0), _finite_float(wh.get("lat"), 41.01)
            src_w = self._nearest_entity(wh_lng, wh_lat, wh.get("district_slug"), water_points)
            if src_w:
                add_link(
                    6,
                    "water",
                    "health",
                    src_w["label"],
                    wh["name"],
                    f"Hastane su hattında basınç düşüşü ({wh.get('pressure_bar', 0.0)} bar) — yedek depo devrede",
                    "high",
                    src_w["lng"],
                    src_w["lat"],
                    wh_lng,
                    wh_lat,
                )

        # 6. Traffic -> Health (ambulance delay / ER surge)
        for tp in traffic_points[:3]:
            target_h = self._nearest_entity(tp["lng"], tp["lat"], tp.get("district_slug"), health_points)
            if target_h:
                add_link(
                    8,
                    "traffic",
                    "health",
                    tp["label"],
                    target_h["label"],
                    "Arter kapanması 112 ambulans erişimini uzattı ve acil servis yükünü artırdı",
                    "critical",
                    tp["lng"],
                    tp["lat"],
                    target_h["lng"],
                    target_h["lat"],
                )
            elif active_iso and active_iso.get("origin"):
                orig = active_iso["origin"]
                add_link(
                    8,
                    "traffic",
                    "health",
                    tp["label"],
                    orig.get("origin_name") or "112 Olay Noktası",
                    "Trafik sıkışıklığı 5/10/15 dk 112 ambulans erişim alanını daralttı",
                    "high",
                    tp["lng"],
                    tp["lat"],
                    orig.get("lng"),
                    orig.get("lat"),
                )

        # 7. Health -> Health (ER overflow patient diversion arcs)
        for arc in diversion_arcs[:3]:
            add_link(
                10,
                "health",
                "health",
                arc["from_name"],
                arc["to_name"],
                f"Acil servis taşması nedeniyle {arc['diverted_patients']} hasta sevk edildi ({arc['eta_min']} dk)",
                "critical",
                arc["from_lng"],
                arc["from_lat"],
                arc["to_lng"],
                arc["to_lat"],
            )

        # 8. Traffic / Water / Energy -> Education (school shuttle congestion or utility outage)
        for tp in traffic_points[:2]:
            target_ed = self._nearest_entity(tp["lng"], tp["lat"], tp.get("district_slug"), edu_points)
            if target_ed:
                add_link(
                    12,
                    "traffic",
                    "education",
                    tp["label"],
                    target_ed["label"],
                    f"Ana arter tıkanıklığı okul servis koridorlarını sıkıştırdı ({target_ed['reason']})",
                    "high",
                    tp["lng"],
                    tp["lat"],
                    target_ed["lng"],
                    target_ed["lat"],
                )

        if not any(lk["to_domain"] == "education" for lk in links) and edu_points:
            # Link from primary energy or water failure to affected school
            primary_src = None
            src_dom = "water"
            if energy_sources:
                primary_src = energy_sources[0]
                src_dom = "energy"
            elif water_points:
                primary_src = water_points[0]
                src_dom = "water"
            if primary_src:
                p_lng = _finite_float(primary_src.get("lng"), 29.0)
                p_lat = _finite_float(primary_src.get("lat"), 41.01)
                target_ed = self._nearest_entity(p_lng, p_lat, primary_src.get("district_slug"), edu_points)
                if target_ed:
                    add_link(
                        12,
                        src_dom,
                        "education",
                        primary_src.get("name") or primary_src.get("label") or "Altyapı Düğümü",
                        target_ed["label"],
                        target_ed["reason"],
                        "high",
                        p_lng,
                        p_lat,
                        target_ed["lng"],
                        target_ed["lat"],
                    )

        links.sort(key=lambda x: (x["time_offset_min"], x["step_order"]))
        for idx, lk in enumerate(links, start=1):
            lk["step_order"] = idx
        return links

    def _build_timeline(
        self,
        *,
        domain_impacts: dict[str, dict[str, Any]],
        faulted_energy_nodes: list[dict[str, Any]],
        restricted_valves: list[dict[str, Any]],
        burst_pipes: list[dict[str, Any]],
        active_incidents: list[dict[str, Any]],
        surged_hospitals: list[dict[str, Any]],
        diverting_hospitals: list[dict[str, Any]],
        diversion_arcs: list[dict[str, Any]],
        school_zones: list[dict[str, Any]],
        rush_mode: str,
        active_iso: dict[str, Any] | None,
        active_preset: dict[str, Any] | None,
    ) -> list[dict[str, Any]]:
        """Build chronological crisis cascade timeline (`T+00 dk` .. `T+12 dk`)."""
        preset_id = active_preset["id"] if active_preset else None
        if preset_id == "kadikoy_water_artery_crisis":
            domain_order = ["water", "traffic", "health", "education", "energy"]
        elif preset_id == "fatih_heatwave_grid_surge":
            domain_order = ["energy", "health", "traffic", "water", "education"]
        else:
            domain_order = ["energy", "water", "traffic", "health", "education"]

        time_slots = [0, 3, 6, 10, 12]
        entries: list[dict[str, Any]] = []

        for dom in domain_order:
            impact = domain_impacts[dom]
            # Include domains that are actively stressed (elevated/high/critical) or explicitly active
            is_active = impact["risk_score"] >= 25.0
            if dom == "energy" and faulted_energy_nodes:
                is_active = True
            elif dom == "water" and (restricted_valves or burst_pipes):
                is_active = True
            elif dom == "traffic" and active_incidents:
                is_active = True
            elif dom == "health" and (surged_hospitals or diverting_hospitals or active_iso):
                is_active = True
            elif dom == "education" and rush_mode != "normal":
                is_active = True

            if not is_active:
                continue

            lng, lat = DISTRICT_FALLBACK_COORDS.get(
                active_preset["district_focus"] if active_preset else "istanbul",
                (29.0, 41.015),
            )
            title = f"{impact['label']} Etkilendi"
            detail = impact["headline"]

            if dom == "energy" and faulted_energy_nodes:
                n0 = faulted_energy_nodes[0]
                lng, lat = _finite_float(n0.get("lng"), lng), _finite_float(n0.get("lat"), lat)
                title = f"{n0['name']} Devre Dışı"
                if len(faulted_energy_nodes) > 1:
                    title += f" (+{len(faulted_energy_nodes) - 1} trafo)"
            elif dom == "water" and (burst_pipes or restricted_valves):
                if burst_pipes:
                    b0 = burst_pipes[0]
                    lng, lat = _midpoint(b0.get("coordinates"), (lng, lat))
                    title = f"{b0['name']} Patlağı"
                else:
                    v0 = restricted_valves[0]
                    lng, lat = _finite_float(v0.get("lng"), lng), _finite_float(v0.get("lat"), lat)
                    title = f"{v0['name']} Müdahalesi"
            elif dom == "traffic" and active_incidents:
                i0 = active_incidents[0]
                lng, lat = _finite_float(i0.get("lng"), lng), _finite_float(i0.get("lat"), lat)
                title = f"{i0['road_name']} Kapandı/Tıkandı"
                if len(active_incidents) > 1:
                    title += f" (+{len(active_incidents) - 1} arter)"
            elif dom == "health":
                if diverting_hospitals:
                    h0 = diverting_hospitals[0]
                    lng, lat = _finite_float(h0.get("lng"), lng), _finite_float(h0.get("lat"), lat)
                    title = f"{h0['short_name']} Acil Sevk Modu"
                    if diversion_arcs:
                        detail = (
                            f"{sum(a['diverted_patients'] for a in diversion_arcs)} acil hasta "
                            f"{len(diversion_arcs)} hedef hastaneye sevk ediliyor"
                        )
                elif surged_hospitals:
                    h0 = surged_hospitals[0]
                    lng, lat = _finite_float(h0.get("lng"), lng), _finite_float(h0.get("lat"), lat)
                    title = f"{h0['short_name']} Acil Hasta Artışı"
                elif active_iso and active_iso.get("origin"):
                    orig = active_iso["origin"]
                    lng = _finite_float(orig.get("lng"), lng)
                    lat = _finite_float(orig.get("lat"), lat)
                    title = f"112 İzokron Daralması ({orig.get('origin_name')})"
            elif dom == "education" and school_zones:
                z0 = school_zones[0]
                lng, lat = _finite_float(z0.get("lng"), lng), _finite_float(z0.get("lat"), lat)
                mode_label = "Sabah Giriş" if rush_mode == "morning_dropoff" else "Akşam Çıkış"
                title = f"Okul Servis Yoğunluğu ({mode_label})"

            slot_idx = len(entries)
            offset_min = time_slots[slot_idx] if slot_idx < len(time_slots) else (slot_idx * 3)
            entries.append(
                {
                    "step": slot_idx + 1,
                    "time_label": f"T+{offset_min:02d} dk",
                    "domain": dom,
                    "title": title,
                    "detail": detail,
                    "severity": impact["status"],
                    "lng": lng,
                    "lat": lat,
                }
            )

        return entries

    def _build_hotspots(
        self,
        *,
        faulted_energy_nodes: list[dict[str, Any]],
        overloaded_energy_nodes: list[dict[str, Any]],
        energy_aff_nhs: list[dict[str, Any]],
        restricted_valves: list[dict[str, Any]],
        burst_pipes: list[dict[str, Any]],
        active_incidents: list[dict[str, Any]],
        gridlocked_streets: list[dict[str, Any]],
        diverting_hospitals: list[dict[str, Any]],
        critical_hospitals: list[dict[str, Any]],
        surged_hospitals: list[dict[str, Any]],
        active_iso: dict[str, Any] | None,
        school_zones: list[dict[str, Any]],
        water_aff_facilities: list[dict[str, Any]],
        energy_aff_facilities: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        hotspots: list[dict[str, Any]] = []
        seen_ids: set[str] = set()

        def push(
            hid: str,
            domain: str,
            label: str,
            detail: str,
            severity: str,
            radius_m: int,
            lng: Any,
            lat: Any,
        ) -> None:
            if hid in seen_ids:
                return
            seen_ids.add(hid)
            hotspots.append(
                {
                    "id": hid,
                    "domain": domain,
                    "label": label,
                    "detail": detail,
                    "severity": severity,
                    "radius_m": max(150, int(radius_m)),
                    "lng": _finite_float(lng, 29.0),
                    "lat": _finite_float(lat, 41.01),
                }
            )

        # Energy hotspots
        for n in faulted_energy_nodes:
            push(
                f"hs_e_{n['id'][:10]}",
                "energy",
                n["name"],
                f"154/34.5 kV arıza · {n.get('shed_mw', 0)} MW kesinti",
                "critical",
                520,
                n.get("lng"),
                n.get("lat"),
            )
        for n in overloaded_energy_nodes[:4]:
            push(
                f"hs_eo_{n['id'][:10]}",
                "energy",
                n["name"],
                f"Aşırı yüklenme: %{n.get('utilization_pct', 0):.1f}",
                "high",
                360,
                n.get("lng"),
                n.get("lat"),
            )
        for nh in [x for x in energy_aff_nhs if x.get("impact_level") == "blackout"][:4]:
            push(
                f"hs_eb_{nh['district_slug']}_{_norm_tr(nh['name'])[:12]}",
                "energy",
                f"{nh['name']} Enerji Kesintisi",
                f"{_format_tr_int(nh.get('affected_population', 0))} kişi · {nh.get('shed_mw', 0)} MW",
                "high",
                340,
                nh.get("lng"),
                nh.get("lat"),
            )

        # Water hotspots
        for v in restricted_valves:
            is_closed = v.get("status") == "closed"
            push(
                f"hs_wv_{v['id'][:10]}",
                "water",
                v["name"],
                "Ana vana kapalı (0 bar)" if is_closed else f"Vana kısıldı (%{int(round(float(v.get('open_ratio', 0)) * 100))})",
                "critical" if is_closed else "high",
                400,
                v.get("lng"),
                v.get("lat"),
            )
        for b in burst_pipes:
            fb = DISTRICT_FALLBACK_COORDS.get(str(b.get("district_slug", "")), (29.0, 41.01))
            mlng, mlat = _midpoint(b.get("coordinates"), fb)
            push(
                f"hs_wb_{b['id'][:10]}",
                "water",
                f"{b['name']} (Boru Patlağı)",
                f"Ø{b.get('diameter_mm', 400)} mm hat patlağı · {b.get('neighborhood', '')}",
                "critical",
                460,
                mlng,
                mlat,
            )

        # Traffic hotspots
        for inc in active_incidents:
            push(
                f"hs_ti_{inc['edge_id'][:10]}",
                "traffic",
                inc["road_name"],
                f"{inc['incident_type'].upper()} · {_format_tr_int(inc.get('displaced_vph', 0))} araç/s yönlendirildi",
                "critical" if inc.get("incident_type") == "closure" else "high",
                430,
                inc.get("lng"),
                inc.get("lat"),
            )
        for gs in gridlocked_streets[:4]:
            push(
                f"hs_tg_{gs['edge_id'][:10]}",
                "traffic",
                gs["road_name"],
                f"Kilitlenme (V/C {gs.get('vc_ratio', 0):.2f} · {gs.get('current_speed_kmh', 0):.1f} km/s)",
                "high",
                280,
                gs.get("lng"),
                gs.get("lat"),
            )

        # Health hotspots
        for h in diverting_hospitals + critical_hospitals + surged_hospitals:
            push(
                f"hs_h_{h['id'][:10]}",
                "health",
                h.get("short_name") or h["name"],
                f"Acil %{h.get('er_occupancy_pct', 0):.1f} · +{h.get('surge_patients', 0)} hasta · {h.get('diverted_out', 0)} sevk",
                "critical" if h.get("status") == "diverting" else "high",
                440,
                h.get("lng"),
                h.get("lat"),
            )
        if active_iso and active_iso.get("origin"):
            orig = active_iso["origin"]
            push(
                "hs_h_iso_origin",
                "health",
                orig.get("origin_name") or "112 Olay Noktası",
                f"112 Ambulans hızı: {active_iso.get('ambulance_speed_kmh', 0)} km/s",
                "high",
                360,
                orig.get("lng"),
                orig.get("lat"),
            )

        # Education hotspots
        for z in school_zones[:5]:
            push(
                f"hs_ed_{z['id']}",
                "education",
                z.get("short_name") or z["name"],
                f"{z.get('active_shuttle_buses', 0)} servis · +%{z.get('congestion_added_pct', 0):.1f} yoğunluk",
                "high" if z.get("severity") == "critical" else "elevated",
                int(z.get("radius_m") or 360),
                z.get("lng"),
                z.get("lat"),
            )
        for fac in water_aff_facilities + energy_aff_facilities:
            if fac.get("domain") == "education":
                push(
                    f"hs_edf_{fac['id'][:10]}",
                    "education",
                    fac["name"],
                    f"Altyapı kesintisi ({fac.get('impact_level', 'affected')})",
                    "high",
                    300,
                    fac.get("lng"),
                    fac.get("lat"),
                )

        return hotspots


cascade_engines = CityEnginePool(CascadeSimulationEngine)
cascade_engine = cascade_engines.get(DEFAULT_CITY_SLUG)

"""City-agnostic Turkish AI Command Copilot router (Faz 9).

Parses natural-language operational Turkish commands against the active city's live
simulation engines (Water, Traffic, Energy, Health, Education, Cascade) + live external
feeds (Open-Meteo, EMSC) and executes real mutations or generates executive briefings.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field

from app.cities.registry import DEFAULT_CITY_SLUG, city_registry
from app.core.redis_ws import publish_event
from app.ingestion.live_feeds import fetch_city_seismic, fetch_city_weather
from app.modules.cascade.engine import cascade_engines
from app.modules.education.engine import education_engines
from app.modules.energy.engine import energy_engines
from app.modules.health.engine import health_engines
from app.modules.traffic.engine import traffic_engines
from app.modules.water.engine import water_engines

router = APIRouter(tags=["copilot"])


class CopilotCommandRequest(BaseModel):
    prompt: str = Field(..., min_length=1, max_length=400)
    city: str = Field(default=DEFAULT_CITY_SLUG, max_length=64)


_TR_FOLD = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")


def _norm(text: str) -> str:
    return text.translate(_TR_FOLD).lower().strip()


def _extract_number(text: str, default: float) -> float:
    m = re.search(r"(\d+(?:[.,]\d+)?)", text)
    if not m:
        return default
    try:
        return float(m.group(1).replace(",", "."))
    except ValueError:
        return default


def _build_city_suggestions(city_slug: str) -> list[str]:
    pack = city_registry.get(city_slug)
    t_eng = traffic_engines.get(city_slug)
    e_eng = energy_engines.get(city_slug)
    w_eng = water_engines.get(city_slug)
    h_eng = health_engines.get(city_slug)
    c_eng = cascade_engines.get(city_slug)

    suggestions: list[str] = [f"{pack.name} güncel durum brifingi üret"]

    t_edges = t_eng.compute_state().get("edges", [])
    if t_edges:
        road = t_edges[0].get("road_name") or t_edges[0].get("name")
        if road:
            suggestions.append(f"{road} yol çalışması nedeniyle kapat")

    e_nodes = e_eng.compute_state().get("nodes", [])
    main_sub = next((n for n in e_nodes if n.get("node_type") == "main_substation"), None)
    if main_sub:
        suggestions.append(f"{main_sub['name']} arızası simüle et")

    w_nodes = w_eng.compute_state().get("nodes", [])
    main_valve = next((n for n in w_nodes if n.get("node_type") == "main_valve"), None)
    if main_valve:
        suggestions.append(f"{main_valve['name']} vanasını kapat")

    h_facs = h_eng.compute_state().get("facilities", [])
    hosp = next((f for f in h_facs if f.get("facility_type") != "asm"), None)
    if hosp:
        suggestions.append(f"{hosp['name']} acil servisine +65 hasta ekle")

    presets = c_eng.get_presets()
    if presets:
        suggestions.append(f"{presets[0].get('short_title') or presets[0].get('name')} tatbikatını başlat")

    suggestions.append("Tüm simülasyonları sıfırla")
    return suggestions[:6]


@router.get("/suggestions")
async def get_copilot_suggestions(
    city: str = Query(default=DEFAULT_CITY_SLUG),
) -> dict[str, Any]:
    """Return dynamic Turkish command suggestions tailored to the active city."""
    city_slug = city_registry.normalize_slug(city)
    pack = city_registry.get(city_slug)
    return {
        "city": city_slug,
        "city_name": pack.name,
        "suggestions": _build_city_suggestions(city_slug),
    }


@router.post("/command")
async def execute_copilot_command(
    payload: CopilotCommandRequest,
    city: str | None = Query(default=None),
) -> dict[str, Any]:
    """Interpret & execute a natural-language Turkish operational command for the active city."""
    city_slug = city_registry.normalize_slug(city or payload.city or DEFAULT_CITY_SLUG)
    pack = city_registry.get(city_slug)
    raw_prompt = payload.prompt.strip()
    q = _norm(raw_prompt)

    w_eng = water_engines.get(city_slug)
    t_eng = traffic_engines.get(city_slug)
    e_eng = energy_engines.get(city_slug)
    h_eng = health_engines.get(city_slug)
    ed_eng = education_engines.get(city_slug)
    c_eng = cascade_engines.get(city_slug)

    suggestions = _build_city_suggestions(city_slug)

    # 1. Reset All
    if any(k in q for k in ("sifirla", "reset", "normale don", "temizle")):
        c_eng.reset_all_engines()
        await c_eng.sync_state_to_redis()
        await publish_event(
            "sim.state",
            {"city": city_slug, "domain": "crisis", "action": "copilot_reset"},
            domain="crisis",
        )
        return {
            "city": city_slug,
            "intent": "reset_all",
            "reply": f"{pack.name} için tüm 5 altyapı modülü ve çapraz kriz simülasyonu normal çalışma durumuna sıfırlandı.",
            "actions_executed": ["cascade.reset_all"],
            "focus_module": "overview",
            "focus_camera": {**pack.camera.to_dict(), "presetId": city_slug},
            "briefing_cards": [],
            "markdown_report": None,
            "suggested_prompts": suggestions,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

    # 2. Executive Briefing / City Status Report
    if any(k in q for k in ("brifing", "rapor", "ozet", "durum", "analiz", "hava", "deprem")):
        weather = await fetch_city_weather(city_slug)
        seismic = await fetch_city_seismic(city_slug)
        c_status = c_eng.compute_status()
        w_sum = w_eng.compute_state().get("summary", {})
        t_sum = t_eng.compute_state().get("summary", {})
        e_sum = e_eng.compute_state().get("summary", {})
        h_sum = h_eng.compute_state().get("summary", {})
        ed_sum = ed_eng.compute_state().get("summary", {})

        risk_score = int(round(float(c_status.get("overall_risk_score", 0))))
        temp_c = weather.get("temperature_c", 0)
        w_label = weather.get("weather_label_tr", "Bilinmiyor")
        max_mag = seismic.get("max_magnitude", 0.0)
        eq_count = seismic.get("count", 0)

        cards = [
            {
                "title": "Birleşik Kriz Riski",
                "value": f"{risk_score}/100",
                "detail": str(c_status.get("risk_level", "normal")).upper(),
                "tone": "rose" if risk_score >= 60 else ("amber" if risk_score >= 30 else "emerald"),
            },
            {
                "title": "Canlı Meteoroloji",
                "value": f"{temp_c:.1f}°C",
                "detail": f"{w_label} · Rüzgar {weather.get('wind_kmh', 0):.0f} km/s",
                "tone": "cyan",
            },
            {
                "title": "Bölgesel Sismik (EMSC)",
                "value": f"M{max_mag:.1f}" if eq_count else "Sakin",
                "detail": f"Son {eq_count} kayıt",
                "tone": "amber" if max_mag >= 3.0 else "emerald",
            },
            {
                "title": "Ulaşım & Trafik",
                "value": f"%{int(round(float(t_sum.get('congestion_index', 0))))}",
                "detail": f"Ort. {float(t_sum.get('avg_speed_kmh', 0)):.1f} km/s · {t_sum.get('active_incidents_count', 0)} olay",
                "tone": "amber",
            },
            {
                "title": "Enerji Şebekesi",
                "value": f"{float(e_sum.get('total_load_mw', 0)):.0f} MW",
                "detail": f"Arıza: {e_sum.get('faulted_count', 0)} · Kesinti: {float(e_sum.get('total_shed_mw', 0)):.1f} MW",
                "tone": "purple",
            },
            {
                "title": "Su & Sağlık",
                "value": f"%{float(h_sum.get('avg_er_occupancy_pct', 0)):.0f} Acil",
                "detail": f"Kapalı Vana: {w_sum.get('closed_valves', 0)} · Sevk: {h_sum.get('active_diversions_count', 0)}",
                "tone": "emerald",
            },
        ]

        now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        md_report = "\n".join(
            [
                f"# {pack.name} Akıllı Şehir Komuta Brifingi",
                f"- **Zaman Damgası:** {now_str}",
                f"- **Birleşik Risk Skoru:** {risk_score}/100 ({c_status.get('risk_level', 'normal')})",
                f"- **Canlı Hava (Open-Meteo):** {temp_c:.1f}°C, {w_label}, Nem %{weather.get('humidity_pct', 0):.0f}, Rüzgar {weather.get('wind_kmh', 0):.1f} km/s",
                f"- **Canlı Sismik (EMSC):** {eq_count} bölgesel olay, Maksimum M{max_mag:.1f}",
                "",
                "## Altyapı Modülleri Özeti",
                f"- **Su Şebekesi:** Kapalı vana: {w_sum.get('closed_valves', 0)}, Etkilenen nüfus: {w_sum.get('affected_population', 0)}",
                f"- **Ulaşım:** Yoğunluk %{float(t_sum.get('congestion_index', 0)):.1f}, Ortalama hız {float(t_sum.get('avg_speed_kmh', 0)):.1f} km/s, Aktif olay: {t_sum.get('active_incidents_count', 0)}",
                f"- **Enerji:** Toplam yük {float(e_sum.get('total_load_mw', 0)):.1f} MW, Arızalı trafo: {e_sum.get('faulted_count', 0)}, Kesilen güç: {float(e_sum.get('total_shed_mw', 0)):.1f} MW",
                f"- **Sağlık:** Ortalama acil doluluk %{float(h_sum.get('avg_er_occupancy_pct', 0)):.1f}, Boş acil yatak: {h_sum.get('total_er_free_beds', 0)}",
                f"- **Eğitim:** Kurum sayısı: {ed_sum.get('total_facilities', 0)}, Derslik ortalaması: {float(ed_sum.get('avg_students_per_classroom', 0)):.1f}",
            ]
        )

        stress_note = (weather.get("infra_coupling") or {}).get("stress_note", "")
        reply = (
            f"{pack.name} anlık komuta brifingi hazırlandı. Birleşik risk skoru {risk_score}/100. "
            f"Canlı hava {temp_c:.1f}°C ({w_label}); bölgesel EMSC kaydında {eq_count} deprem (maks M{max_mag:.1f}) görünüyor. "
            f"{stress_note}"
        ).strip()

        return {
            "city": city_slug,
            "intent": "executive_briefing",
            "reply": reply,
            "actions_executed": ["live.weather", "live.seismic", "cascade.status"],
            "focus_module": "crisis" if risk_score >= 30 else None,
            "focus_camera": None,
            "briefing_cards": cards,
            "markdown_report": md_report,
            "suggested_prompts": suggestions,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

    # 3. Crisis / Cascade Drill Trigger
    presets = c_eng.get_presets()
    matched_preset = None
    for pr in presets:
        title_norm = _norm(f"{pr.get('id', '')} {pr.get('name', '')} {pr.get('short_title', '')}")
        if any(tok in q for tok in title_norm.split() if len(tok) >= 4):
            matched_preset = pr
            break
    if matched_preset or any(k in q for k in ("tatbikat", "kriz", "kaskad", "firtina", "sel", "senaryo baslat")):
        target_preset = matched_preset or (presets[0] if presets else None)
        if target_preset:
            res = c_eng.apply_preset(target_preset["id"])
            await c_eng.sync_state_to_redis()
            await publish_event(
                "sim.state",
                {"city": city_slug, "domain": "crisis", "action": "copilot_cascade", "preset_id": target_preset["id"]},
                domain="crisis",
            )
            cam = target_preset.get("camera")
            return {
                "city": city_slug,
                "intent": "cascade_run",
                "reply": (
                    f"'{target_preset['name']}' çapraz kriz tatbikatı {pack.name} üzerinde başlatıldı! "
                    f"Birleşik risk skoru {int(round(res.get('overall_risk_score', 0)))}/100 seviyesine yükseldi."
                ),
                "actions_executed": [f"cascade.run({target_preset['id']})"],
                "focus_module": "crisis",
                "focus_camera": {**cam, "presetId": "custom"} if isinstance(cam, dict) else None,
                "briefing_cards": [
                    {
                        "title": "Risk Skoru",
                        "value": f"{int(round(res.get('overall_risk_score', 0)))}/100",
                        "detail": str(res.get("risk_level", "critical")).upper(),
                        "tone": "rose",
                    },
                    {
                        "title": "Etkilenen Nüfus",
                        "value": f"{int((res.get('totals') or {}).get('total_affected_population', 0)):,}",
                        "detail": "5 modül toplamı",
                        "tone": "amber",
                    },
                ],
                "markdown_report": None,
                "suggested_prompts": suggestions,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }

    # 4. Water Valve Control
    if any(k in q for k in ("vana", "su kes", "isale", "suyu ac", "suyu kapat", "boru")):
        w_nodes = w_eng.compute_state().get("nodes", [])
        valves = [n for n in w_nodes if n.get("node_type") in ("main_valve", "zone_valve", "pump_station")]
        target_valve = None
        for v in valves:
            v_hay = _norm(f"{v.get('name', '')} {v.get('district_slug', '')} {v.get('neighborhood', '')}")
            if any(tok in q for tok in v_hay.split() if len(tok) >= 4):
                target_valve = v
                break
        if target_valve is None and valves:
            target_valve = valves[0]

        if target_valve:
            is_open = "ac" in q and "kapat" not in q and "kes" not in q
            ratio = 1.0 if is_open else 0.0
            w_eng.set_valve_open_ratio(target_valve["id"], ratio)
            res = w_eng.compute_state()
            await w_eng.sync_state_to_redis()
            await publish_event(
                "sim.state",
                {"city": city_slug, "domain": "water", "action": "copilot_valve", "valve_id": target_valve["id"]},
                domain="water",
            )
            w_sum = res.get("summary", {})
            return {
                "city": city_slug,
                "intent": "water_valve",
                "reply": (
                    f"{target_valve['name']} {'açıldı (%100)' if is_open else 'kapatıldı (%0)'}. "
                    f"Etkilenen nüfus: {int(w_sum.get('affected_population', 0)):,} kişi, "
                    f"susuz/düşük basınçlı mahalle: {w_sum.get('affected_neighborhoods_count', 0)}."
                ),
                "actions_executed": [f"water.valve({target_valve['id']}, open_ratio={ratio})"],
                "focus_module": "water",
                "focus_camera": {
                    "lng": target_valve["lng"],
                    "lat": target_valve["lat"],
                    "zoom": 14.3,
                    "pitch": 56,
                    "bearing": 14,
                    "duration": 1300,
                    "presetId": "custom",
                },
                "briefing_cards": [
                    {
                        "title": "Vana Durumu",
                        "value": "AÇIK" if is_open else "KAPALI",
                        "detail": target_valve["name"],
                        "tone": "emerald" if is_open else "rose",
                    },
                    {
                        "title": "Etkilenen Nüfus",
                        "value": f"{int(w_sum.get('affected_population', 0)):,}",
                        "detail": f"{w_sum.get('affected_neighborhoods_count', 0)} mahalle",
                        "tone": "cyan",
                    },
                ],
                "markdown_report": None,
                "suggested_prompts": suggestions,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }

    # 5. Traffic Road Closure / Roadwork / Accident
    if any(k in q for k in ("yol", "cadde", "bulvar", "kaza", "calisma", "trafik", "arter", "kapat")):
        t_edges = t_eng.compute_state().get("edges", [])
        target_edge = None
        for e in t_edges:
            e_hay = _norm(f"{e.get('road_name', '')} {e.get('name', '')} {e.get('district_slug', '')}")
            if any(tok in q for tok in e_hay.split() if len(tok) >= 4):
                target_edge = e
                break
        if target_edge is None and t_edges:
            target_edge = t_edges[0]

        if target_edge:
            inc_type = "accident" if "kaza" in q else ("full_closure" if "tam kapat" in q else "roadwork")
            t_eng.set_incident(target_edge["id"], inc_type)
            res = t_eng.compute_state()
            await t_eng.sync_state_to_redis()
            await publish_event(
                "sim.state",
                {"city": city_slug, "domain": "traffic", "action": "copilot_incident", "edge_id": target_edge["id"]},
                domain="traffic",
            )
            t_sum = res.get("summary", {})
            coords = target_edge.get("coordinates") or []
            mid = coords[len(coords) // 2] if coords else [pack.camera.lng, pack.camera.lat]
            return {
                "city": city_slug,
                "intent": "traffic_incident",
                "reply": (
                    f"{target_edge['road_name']} üzerinde '{inc_type}' olayı uygulandı. "
                    f"Yoğunluk endeksi %{float(t_sum.get('congestion_index', 0)):.1f}, "
                    f"alternatif güzergahlara yönlendirilen trafik: {int(t_sum.get('diverted_vehicles_vph', 0)):,} araç/saat."
                ),
                "actions_executed": [f"traffic.incident({target_edge['id']}, {inc_type})"],
                "focus_module": "traffic",
                "focus_camera": {
                    "lng": float(mid[0]),
                    "lat": float(mid[1]),
                    "zoom": 14.5,
                    "pitch": 56,
                    "bearing": 16,
                    "duration": 1300,
                    "presetId": "custom",
                },
                "briefing_cards": [
                    {
                        "title": "Yoğunluk Endeksi",
                        "value": f"%{int(round(float(t_sum.get('congestion_index', 0))))}",
                        "detail": f"Ort. {float(t_sum.get('avg_speed_kmh', 0)):.1f} km/s",
                        "tone": "amber",
                    },
                    {
                        "title": "Yönlendirilen Trafik",
                        "value": f"{int(t_sum.get('diverted_vehicles_vph', 0)):,} a/s",
                        "detail": f"{t_sum.get('gridlocked_count', 0)} kilitli arter",
                        "tone": "rose",
                    },
                ],
                "markdown_report": None,
                "suggested_prompts": suggestions,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }

    # 6. Energy Substation Fault / Peak Load
    if any(k in q for k in ("trafo", "elektrik", "enerji", "fider", "kesinti", "pik", "yuk")):
        e_nodes = e_eng.compute_state().get("nodes", [])
        if "pik" in q or "carpan" in q or "%" in raw_prompt:
            pct = _extract_number(raw_prompt, 125.0)
            mult = pct / 100.0 if pct > 3 else pct
            mult = max(0.75, min(1.5, mult))
            e_eng.set_peak_load(mult)
            res = e_eng.compute_state()
            await e_eng.sync_state_to_redis()
            e_sum = res.get("summary", {})
            return {
                "city": city_slug,
                "intent": "energy_peak",
                "reply": (
                    f"{pack.name} enerji şebekesi pik yük çarpanı ×{mult:.2f} olarak güncellendi. "
                    f"Toplam şebeke yükü: {float(e_sum.get('total_load_mw', 0)):.1f} MW."
                ),
                "actions_executed": [f"energy.peak_load({mult:.2f})"],
                "focus_module": "energy",
                "focus_camera": None,
                "briefing_cards": [
                    {
                        "title": "Toplam Yük",
                        "value": f"{float(e_sum.get('total_load_mw', 0)):.0f} MW",
                        "detail": f"Çarpan ×{mult:.2f}",
                        "tone": "purple",
                    },
                ],
                "markdown_report": None,
                "suggested_prompts": suggestions,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }

        target_node = None
        for n in e_nodes:
            n_hay = _norm(f"{n.get('name', '')} {n.get('district_slug', '')}")
            if any(tok in q for tok in n_hay.split() if len(tok) >= 4):
                target_node = n
                break
        if target_node is None:
            target_node = next((n for n in e_nodes if n.get("node_type") == "main_substation"), e_nodes[0] if e_nodes else None)

        if target_node:
            e_eng.set_node_fault(target_node["id"], True)
            res = e_eng.compute_state()
            await e_eng.sync_state_to_redis()
            await publish_event(
                "sim.state",
                {"city": city_slug, "domain": "energy", "action": "copilot_fault", "node_id": target_node["id"]},
                domain="energy",
            )
            e_sum = res.get("summary", {})
            return {
                "city": city_slug,
                "intent": "energy_fault",
                "reply": (
                    f"{target_node['name']} için trafo arızası simüle edildi. "
                    f"Kesilen güç: {float(e_sum.get('total_shed_mw', 0)):.1f} MW, "
                    f"yedek fider aktarımı: {float(e_sum.get('total_transferred_mw', 0)):.1f} MW, "
                    f"etkilenen abone: {int(e_sum.get('affected_customers', 0)):,}."
                ),
                "actions_executed": [f"energy.fault({target_node['id']}, True)"],
                "focus_module": "energy",
                "focus_camera": {
                    "lng": target_node["lng"],
                    "lat": target_node["lat"],
                    "zoom": 14.3,
                    "pitch": 56,
                    "bearing": 14,
                    "duration": 1300,
                    "presetId": "custom",
                },
                "briefing_cards": [
                    {
                        "title": "Kesilen Enerji",
                        "value": f"{float(e_sum.get('total_shed_mw', 0)):.1f} MW",
                        "detail": f"Yedek: +{float(e_sum.get('total_transferred_mw', 0)):.1f} MW",
                        "tone": "purple",
                    },
                    {
                        "title": "Etkilenen Abone",
                        "value": f"{int(e_sum.get('affected_customers', 0)):,}",
                        "detail": f"{e_sum.get('blackout_neighborhoods_count', 0)} kesinti bölgesi",
                        "tone": "rose",
                    },
                ],
                "markdown_report": None,
                "suggested_prompts": suggestions,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }

    # 7. Health ER Surge
    if any(k in q for k in ("hastane", "acil", "hasta", "112", "ambulans", "saglik")):
        h_facs = h_eng.compute_state().get("facilities", [])
        hospitals = [f for f in h_facs if f.get("facility_type") != "asm"]
        target_hosp = None
        for h in hospitals:
            h_hay = _norm(f"{h.get('name', '')} {h.get('district_slug', '')}")
            if any(tok in q for tok in h_hay.split() if len(tok) >= 4):
                target_hosp = h
                break
        if target_hosp is None and hospitals:
            target_hosp = hospitals[0]

        if target_hosp:
            added = int(max(10, min(200, _extract_number(raw_prompt, 65))))
            h_eng.set_surge(target_hosp["id"], added)
            res = h_eng.compute_state()
            await h_eng.sync_state_to_redis()
            await publish_event(
                "sim.state",
                {"city": city_slug, "domain": "health", "action": "copilot_surge", "hospital_id": target_hosp["id"]},
                domain="health",
            )
            h_sum = res.get("summary", {})
            return {
                "city": city_slug,
                "intent": "health_surge",
                "reply": (
                    f"{target_hosp['name']} acil servisine +{added} hasta yükü simüle edildi. "
                    f"Aktif otomatik hasta sevki: {h_sum.get('active_diversions_count', 0)}, "
                    f"ortalama acil doluluk: %{float(h_sum.get('avg_er_occupancy_pct', 0)):.1f}."
                ),
                "actions_executed": [f"health.surge({target_hosp['id']}, +{added})"],
                "focus_module": "health",
                "focus_camera": {
                    "lng": target_hosp["lng"],
                    "lat": target_hosp["lat"],
                    "zoom": 13.8,
                    "pitch": 54,
                    "bearing": 12,
                    "duration": 1300,
                    "presetId": "custom",
                },
                "briefing_cards": [
                    {
                        "title": "Acil Doluluk",
                        "value": f"%{float(h_sum.get('avg_er_occupancy_pct', 0)):.1f}",
                        "detail": f"Boş yatak: {h_sum.get('total_er_free_beds', 0)}",
                        "tone": "emerald",
                    },
                    {
                        "title": "Sevk Edilen",
                        "value": f"{h_sum.get('total_diverted_patients', 0)} hasta",
                        "detail": f"{h_sum.get('active_diversions_count', 0)} sevk hattı",
                        "tone": "rose",
                    },
                ],
                "markdown_report": None,
                "suggested_prompts": suggestions,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }

    # 8. Education School Shuttle Rush-Hour
    if any(k in q for k in ("okul", "servis", "egitim", "kampus", "sabah")):
        mode = "normal" if "kapat" in q or "normal" in q else "morning_dropoff"
        ed_eng.set_rush_hour(mode)
        res = ed_eng.compute_state()
        await ed_eng.sync_state_to_redis()
        ed_sum = res.get("summary", {})
        return {
            "city": city_slug,
            "intent": "education_rush_hour",
            "reply": (
                f"{pack.name} için okul servis trafiği modu '{'Sabah Bırakma (07:30–09:00)' if mode == 'morning_dropoff' else 'Normal'}' "
                f"olarak ayarlandı. Aktif servis: {ed_sum.get('active_shuttle_buses', 0)}."
            ),
            "actions_executed": [f"education.rush_hour({mode})"],
            "focus_module": "education",
            "focus_camera": None,
            "briefing_cards": [
                {
                    "title": "Okul Servis Modu",
                    "value": "SABAH PİK" if mode == "morning_dropoff" else "NORMAL",
                    "detail": f"{ed_sum.get('active_shuttle_buses', 0)} servis aracı",
                    "tone": "cyan",
                },
            ],
            "markdown_report": None,
            "suggested_prompts": suggestions,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

    # Fallback helpful guide with city-specific quick commands
    return {
        "city": city_slug,
        "intent": "help",
        "reply": (
            f"Komutunuzu tam eşleştiremedim. {pack.name} için vana kapatma, yol çalışması, "
            "trafo arızası, acil servis yoğunluğu, kriz tatbikatı veya şehir durum brifingi komutlarını "
            "aşağıdaki hızlı önerilerden biriyle deneyebilirsiniz."
        ),
        "actions_executed": [],
        "focus_module": None,
        "focus_camera": None,
        "briefing_cards": [],
        "markdown_report": None,
        "suggested_prompts": suggestions,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }

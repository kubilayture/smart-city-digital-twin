"""City-agnostic Turkish AI Command Copilot service.

Separates natural-language intent dispatch, engine execution, and executive
briefing generation cleanly from the FastAPI HTTP layer (SRP / OCP).
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any

from app.cities.base import CityPack
from app.cities.registry import city_registry
from app.core.redis_ws import publish_event
from app.ingestion.live_feeds import fetch_city_seismic, fetch_city_weather
from app.modules.cascade.engine import cascade_engines
from app.modules.education.engine import education_engines
from app.modules.energy.engine import energy_engines
from app.modules.health.engine import health_engines
from app.modules.traffic.engine import traffic_engines
from app.modules.water.engine import water_engines

_TR_FOLD = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")


def normalize_tr(text: str) -> str:
    return text.translate(_TR_FOLD).lower().strip()


def extract_number(text: str, default: float) -> float:
    match = re.search(r"(\d+(?:[.,]\d+)?)", text)
    if not match:
        return default
    try:
        return float(match.group(1).replace(",", "."))
    except ValueError:
        return default


def _build_response(
    *,
    city_slug: str,
    intent: str,
    reply: str,
    actions: list[str],
    suggestions: list[str],
    focus_module: str | None = None,
    focus_camera: dict[str, Any] | None = None,
    briefing_cards: list[dict[str, Any]] | None = None,
    markdown_report: str | None = None,
) -> dict[str, Any]:
    return {
        "city": city_slug,
        "intent": intent,
        "reply": reply,
        "actions_executed": actions,
        "focus_module": focus_module,
        "focus_camera": focus_camera,
        "briefing_cards": briefing_cards or [],
        "markdown_report": markdown_report,
        "suggested_prompts": suggestions,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


class CopilotCommandService:
    """Orchestrates city-scoped natural-language commands across all 6 engines."""

    def build_suggestions(self, city_slug: str) -> list[str]:
        pack = city_registry.get(city_slug)
        suggestions: list[str] = [f"{pack.name} güncel durum brifingi üret"]

        t_edges = traffic_engines.get(city_slug).compute_state().get("edges", [])
        if t_edges:
            road = t_edges[0].get("road_name") or t_edges[0].get("name")
            if road:
                suggestions.append(f"{road} yol çalışması nedeniyle kapat")

        e_nodes = energy_engines.get(city_slug).compute_state().get("nodes", [])
        main_sub = next((n for n in e_nodes if n.get("node_type") == "main_substation"), None)
        if main_sub:
            suggestions.append(f"{main_sub['name']} arızası simüle et")

        w_nodes = water_engines.get(city_slug).compute_state().get("nodes", [])
        main_valve = next((n for n in w_nodes if n.get("node_type") == "main_valve"), None)
        if main_valve:
            suggestions.append(f"{main_valve['name']} vanasını kapat")

        h_facs = health_engines.get(city_slug).compute_state().get("facilities", [])
        hosp = next((f for f in h_facs if f.get("facility_type") != "asm"), None)
        if hosp:
            suggestions.append(f"{hosp['name']} acil servisine +65 hasta ekle")

        presets = cascade_engines.get(city_slug).get_presets()
        if presets:
            title = presets[0].get("short_title") or presets[0].get("name")
            suggestions.append(f"{title} tatbikatını başlat")

        suggestions.append("Tüm simülasyonları sıfırla")
        return suggestions[:6]

    async def execute(self, prompt: str, city: str) -> dict[str, Any]:
        city_slug = city_registry.normalize_slug(city)
        pack = city_registry.get(city_slug)
        raw_prompt = prompt.strip()
        q = normalize_tr(raw_prompt)
        suggestions = self.build_suggestions(city_slug)

        handlers = (
            self._handle_reset,
            self._handle_briefing,
            self._handle_cascade,
            self._handle_water,
            self._handle_traffic,
            self._handle_energy,
            self._handle_health,
            self._handle_education,
        )
        for handler in handlers:
            result = await handler(city_slug, pack, raw_prompt, q, suggestions)
            if result is not None:
                return result

        return _build_response(
            city_slug=city_slug,
            intent="help",
            reply=(
                f"Komutunuzu tam eşleştiremedim. {pack.name} için vana kapatma, yol çalışması, "
                "trafo arızası, acil servis yoğunluğu, kriz tatbikatı veya şehir durum brifingi "
                "komutlarını aşağıdaki hızlı önerilerden biriyle deneyebilirsiniz."
            ),
            actions=[],
            suggestions=suggestions,
        )

    async def _handle_reset(
        self, city_slug: str, pack: CityPack, _raw: str, q: str, suggestions: list[str]
    ) -> dict[str, Any] | None:
        if not any(k in q for k in ("sifirla", "reset", "normale don", "temizle")):
            return None

        c_eng = cascade_engines.get(city_slug)
        c_eng.reset_all_engines()
        await c_eng.sync_state_to_redis()
        await publish_event(
            "sim.state",
            {"city": city_slug, "domain": "crisis", "action": "copilot_reset"},
            domain="crisis",
        )
        return _build_response(
            city_slug=city_slug,
            intent="reset_all",
            reply=f"{pack.name} için tüm 5 altyapı modülü ve çapraz kriz simülasyonu normal çalışma durumuna sıfırlandı.",
            actions=["cascade.reset_all"],
            suggestions=suggestions,
            focus_module="overview",
            focus_camera={**pack.camera.to_dict(), "presetId": city_slug},
        )

    async def _handle_briefing(
        self, city_slug: str, pack: CityPack, _raw: str, q: str, suggestions: list[str]
    ) -> dict[str, Any] | None:
        if not any(k in q for k in ("brifing", "rapor", "ozet", "durum", "analiz", "hava", "deprem")):
            return None

        weather = await fetch_city_weather(city_slug)
        seismic = await fetch_city_seismic(city_slug)
        c_status = cascade_engines.get(city_slug).compute_status()
        w_sum = water_engines.get(city_slug).compute_state().get("summary", {})
        t_sum = traffic_engines.get(city_slug).compute_state().get("summary", {})
        e_sum = energy_engines.get(city_slug).compute_state().get("summary", {})
        h_sum = health_engines.get(city_slug).compute_state().get("summary", {})
        ed_sum = education_engines.get(city_slug).compute_state().get("summary", {})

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

        return _build_response(
            city_slug=city_slug,
            intent="executive_briefing",
            reply=reply,
            actions=["live.weather", "live.seismic", "cascade.status"],
            suggestions=suggestions,
            focus_module="crisis" if risk_score >= 30 else None,
            briefing_cards=cards,
            markdown_report=md_report,
        )

    async def _handle_cascade(
        self, city_slug: str, pack: CityPack, _raw: str, q: str, suggestions: list[str]
    ) -> dict[str, Any] | None:
        c_eng = cascade_engines.get(city_slug)
        presets = c_eng.get_presets()
        matched_preset = next(
            (
                pr
                for pr in presets
                if any(
                    tok in q
                    for tok in normalize_tr(
                        f"{pr.get('id', '')} {pr.get('name', '')} {pr.get('short_title', '')}"
                    ).split()
                    if len(tok) >= 4
                )
            ),
            None,
        )
        if not matched_preset and not any(
            k in q for k in ("tatbikat", "kriz", "kaskad", "firtina", "sel", "senaryo baslat")
        ):
            return None

        target_preset = matched_preset or (presets[0] if presets else None)
        if not target_preset:
            return None

        c_eng.apply_preset(target_preset["id"])
        res = c_eng.compute_status()
        await c_eng.sync_state_to_redis()
        await publish_event(
            "sim.state",
            {
                "city": city_slug,
                "domain": "crisis",
                "action": "copilot_cascade",
                "preset_id": target_preset["id"],
            },
            domain="crisis",
        )
        cam = target_preset.get("camera")
        score = int(round(res.get("overall_risk_score", 0)))
        return _build_response(
            city_slug=city_slug,
            intent="cascade_run",
            reply=(
                f"'{target_preset['name']}' çapraz kriz tatbikatı {pack.name} üzerinde başlatıldı! "
                f"Birleşik risk skoru {score}/100 seviyesine yükseldi."
            ),
            actions=[f"cascade.run({target_preset['id']})"],
            suggestions=suggestions,
            focus_module="crisis",
            focus_camera={**cam, "presetId": "custom"} if isinstance(cam, dict) else None,
            briefing_cards=[
                {
                    "title": "Risk Skoru",
                    "value": f"{score}/100",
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
        )

    async def _handle_water(
        self, city_slug: str, _pack: CityPack, _raw: str, q: str, suggestions: list[str]
    ) -> dict[str, Any] | None:
        if not any(k in q for k in ("vana", "su kes", "isale", "suyu ac", "suyu kapat", "boru")):
            return None

        w_eng = water_engines.get(city_slug)
        valves = [
            n
            for n in w_eng.compute_state().get("nodes", [])
            if n.get("node_type") in ("main_valve", "zone_valve", "pump_station")
        ]
        target = next(
            (
                v
                for v in valves
                if any(
                    tok in q
                    for tok in normalize_tr(
                        f"{v.get('name', '')} {v.get('district_slug', '')} {v.get('neighborhood', '')}"
                    ).split()
                    if len(tok) >= 4
                )
            ),
            valves[0] if valves else None,
        )
        if not target:
            return None

        is_open = "ac" in q and "kapat" not in q and "kes" not in q
        ratio = 1.0 if is_open else 0.0
        w_eng.set_valve_open_ratio(target["id"], ratio)
        w_sum = w_eng.compute_state().get("summary", {})
        await w_eng.sync_state_to_redis()
        await publish_event(
            "sim.state",
            {"city": city_slug, "domain": "water", "action": "copilot_valve", "valve_id": target["id"]},
            domain="water",
        )
        return _build_response(
            city_slug=city_slug,
            intent="water_valve",
            reply=(
                f"{target['name']} {'açıldı (%100)' if is_open else 'kapatıldı (%0)'}. "
                f"Etkilenen nüfus: {int(w_sum.get('affected_population', 0)):,} kişi, "
                f"susuz/düşük basınçlı mahalle: {w_sum.get('affected_neighborhoods_count', 0)}."
            ),
            actions=[f"water.valve({target['id']}, open_ratio={ratio})"],
            suggestions=suggestions,
            focus_module="water",
            focus_camera={
                "lng": target["lng"],
                "lat": target["lat"],
                "zoom": 14.3,
                "pitch": 56,
                "bearing": 14,
                "duration": 1300,
                "presetId": "custom",
            },
            briefing_cards=[
                {
                    "title": "Vana Durumu",
                    "value": "AÇIK" if is_open else "KAPALI",
                    "detail": target["name"],
                    "tone": "emerald" if is_open else "rose",
                },
                {
                    "title": "Etkilenen Nüfus",
                    "value": f"{int(w_sum.get('affected_population', 0)):,}",
                    "detail": f"{w_sum.get('affected_neighborhoods_count', 0)} mahalle",
                    "tone": "cyan",
                },
            ],
        )

    async def _handle_traffic(
        self, city_slug: str, pack: CityPack, _raw: str, q: str, suggestions: list[str]
    ) -> dict[str, Any] | None:
        if not any(k in q for k in ("yol", "cadde", "bulvar", "kaza", "calisma", "trafik", "arter", "kapat")):
            return None

        t_eng = traffic_engines.get(city_slug)
        edges = t_eng.compute_state().get("edges", [])
        target = next(
            (
                e
                for e in edges
                if any(
                    tok in q
                    for tok in normalize_tr(
                        f"{e.get('road_name', '')} {e.get('name', '')} {e.get('district_slug', '')}"
                    ).split()
                    if len(tok) >= 4
                )
            ),
            edges[0] if edges else None,
        )
        if not target:
            return None

        inc_type = "accident" if "kaza" in q else ("closure" if "tam kapat" in q else "roadwork")
        t_eng.set_incident(target["id"], inc_type)
        t_sum = t_eng.compute_state().get("summary", {})
        await t_eng.sync_state_to_redis()
        await publish_event(
            "sim.state",
            {"city": city_slug, "domain": "traffic", "action": "copilot_incident", "edge_id": target["id"]},
            domain="traffic",
        )
        coords = target.get("coordinates") or []
        mid = coords[len(coords) // 2] if coords else [pack.camera.lng, pack.camera.lat]
        return _build_response(
            city_slug=city_slug,
            intent="traffic_incident",
            reply=(
                f"{target['road_name']} üzerinde '{inc_type}' olayı uygulandı. "
                f"Yoğunluk endeksi %{float(t_sum.get('congestion_index', 0)):.1f}, "
                f"alternatif güzergahlara yönlendirilen trafik: {int(t_sum.get('diverted_vehicles_vph', 0)):,} araç/saat."
            ),
            actions=[f"traffic.incident({target['id']}, {inc_type})"],
            suggestions=suggestions,
            focus_module="traffic",
            focus_camera={
                "lng": float(mid[0]),
                "lat": float(mid[1]),
                "zoom": 14.5,
                "pitch": 56,
                "bearing": 16,
                "duration": 1300,
                "presetId": "custom",
            },
            briefing_cards=[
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
        )

    async def _handle_energy(
        self, city_slug: str, pack: CityPack, raw_prompt: str, q: str, suggestions: list[str]
    ) -> dict[str, Any] | None:
        if not any(k in q for k in ("trafo", "elektrik", "enerji", "fider", "kesinti", "pik", "yuk")):
            return None

        e_eng = energy_engines.get(city_slug)
        if "pik" in q or "carpan" in q or "%" in raw_prompt:
            pct = extract_number(raw_prompt, 125.0)
            mult = max(0.75, min(1.5, pct / 100.0 if pct > 3 else pct))
            e_eng.set_peak_load(mult)
            e_sum = e_eng.compute_state().get("summary", {})
            await e_eng.sync_state_to_redis()
            return _build_response(
                city_slug=city_slug,
                intent="energy_peak",
                reply=(
                    f"{pack.name} enerji şebekesi pik yük çarpanı ×{mult:.2f} olarak güncellendi. "
                    f"Toplam şebeke yükü: {float(e_sum.get('total_load_mw', 0)):.1f} MW."
                ),
                actions=[f"energy.peak_load({mult:.2f})"],
                suggestions=suggestions,
                focus_module="energy",
                briefing_cards=[
                    {
                        "title": "Toplam Yük",
                        "value": f"{float(e_sum.get('total_load_mw', 0)):.0f} MW",
                        "detail": f"Çarpan ×{mult:.2f}",
                        "tone": "purple",
                    }
                ],
            )

        nodes = e_eng.compute_state().get("nodes", [])
        target = next(
            (
                n
                for n in nodes
                if any(
                    tok in q
                    for tok in normalize_tr(f"{n.get('name', '')} {n.get('district_slug', '')}").split()
                    if len(tok) >= 4
                )
            ),
            next(
                (n for n in nodes if n.get("node_type") == "main_substation"),
                nodes[0] if nodes else None,
            ),
        )
        if not target:
            return None

        e_eng.set_node_fault(target["id"], True)
        e_sum = e_eng.compute_state().get("summary", {})
        await e_eng.sync_state_to_redis()
        await publish_event(
            "sim.state",
            {"city": city_slug, "domain": "energy", "action": "copilot_fault", "node_id": target["id"]},
            domain="energy",
        )
        return _build_response(
            city_slug=city_slug,
            intent="energy_fault",
            reply=(
                f"{target['name']} için trafo arızası simüle edildi. "
                f"Kesilen güç: {float(e_sum.get('shed_mw', 0)):.1f} MW, "
                f"etkilenen nüfus: {int(e_sum.get('affected_population', 0)):,}."
            ),
            actions=[f"energy.fault({target['id']}, True)"],
            suggestions=suggestions,
            focus_module="energy",
            focus_camera={
                "lng": target["lng"],
                "lat": target["lat"],
                "zoom": 14.3,
                "pitch": 56,
                "bearing": 14,
                "duration": 1300,
                "presetId": "custom",
            },
            briefing_cards=[
                {
                    "title": "Kesilen Enerji",
                    "value": f"{float(e_sum.get('shed_mw', 0)):.1f} MW",
                    "detail": f"Aktif aktarım: {e_sum.get('active_transfers_count', 0)}",
                    "tone": "purple",
                },
                {
                    "title": "Etkilenen Nüfus",
                    "value": f"{int(e_sum.get('affected_population', 0)):,}",
                    "detail": f"{e_sum.get('blackout_neighborhoods_count', 0)} kesinti bölgesi",
                    "tone": "rose",
                },
            ],
        )

    async def _handle_health(
        self, city_slug: str, _pack: CityPack, raw_prompt: str, q: str, suggestions: list[str]
    ) -> dict[str, Any] | None:
        if not any(k in q for k in ("hastane", "acil", "hasta", "112", "ambulans", "saglik")):
            return None

        h_eng = health_engines.get(city_slug)
        hospitals = [
            f for f in h_eng.compute_state().get("facilities", []) if f.get("facility_type") != "asm"
        ]
        target = next(
            (
                h
                for h in hospitals
                if any(
                    tok in q
                    for tok in normalize_tr(f"{h.get('name', '')} {h.get('district_slug', '')}").split()
                    if len(tok) >= 4
                )
            ),
            hospitals[0] if hospitals else None,
        )
        if not target:
            return None

        added = int(max(10, min(200, extract_number(raw_prompt, 65))))
        h_eng.set_surge(target["id"], added)
        h_sum = h_eng.compute_state().get("summary", {})
        await h_eng.sync_state_to_redis()
        await publish_event(
            "sim.state",
            {"city": city_slug, "domain": "health", "action": "copilot_surge", "hospital_id": target["id"]},
            domain="health",
        )
        return _build_response(
            city_slug=city_slug,
            intent="health_surge",
            reply=(
                f"{target['name']} acil servisine +{added} hasta yükü simüle edildi. "
                f"Aktif otomatik hasta sevki: {h_sum.get('active_diversions_count', 0)}, "
                f"ortalama acil doluluk: %{float(h_sum.get('avg_er_occupancy_pct', 0)):.1f}."
            ),
            actions=[f"health.surge({target['id']}, +{added})"],
            suggestions=suggestions,
            focus_module="health",
            focus_camera={
                "lng": target["lng"],
                "lat": target["lat"],
                "zoom": 13.8,
                "pitch": 54,
                "bearing": 12,
                "duration": 1300,
                "presetId": "custom",
            },
            briefing_cards=[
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
        )

    async def _handle_education(
        self, city_slug: str, pack: CityPack, _raw: str, q: str, suggestions: list[str]
    ) -> dict[str, Any] | None:
        if not any(k in q for k in ("okul", "servis", "egitim", "kampus", "sabah")):
            return None

        ed_eng = education_engines.get(city_slug)
        mode = "normal" if "kapat" in q or "normal" in q else "morning_dropoff"
        ed_eng.set_rush_hour(mode)
        ed_sum = ed_eng.compute_state().get("summary", {})
        await ed_eng.sync_state_to_redis()
        return _build_response(
            city_slug=city_slug,
            intent="education_rush_hour",
            reply=(
                f"{pack.name} için okul servis trafiği modu "
                f"'{'Sabah Bırakma (07:30–09:00)' if mode == 'morning_dropoff' else 'Normal'}' "
                f"olarak ayarlandı. Aktif servis: {ed_sum.get('active_shuttle_buses', 0)}."
            ),
            actions=[f"education.rush_hour({mode})"],
            suggestions=suggestions,
            focus_module="education",
            briefing_cards=[
                {
                    "title": "Okul Servis Modu",
                    "value": "SABAH PİK" if mode == "morning_dropoff" else "NORMAL",
                    "detail": f"{ed_sum.get('active_shuttle_buses', 0)} servis aracı",
                    "tone": "cyan",
                }
            ],
        )


copilot_service = CopilotCommandService()

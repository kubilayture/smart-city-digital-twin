"""City-agnostic Turkish AI Command Copilot orchestrator service (SRP / DIP).

Dispatches all state mutations through transactional domain services & `CascadeService`
so every Copilot command acquires per-city lock, persists PostgreSQL, syncs Redis,
creates canonical alerts, and publishes WebSocket `sim.state` events consistently.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.cities.base import CityPack
from app.cities.registry import city_registry
from app.core.simulation.runtime import CityRuntime, sim_registry
from app.ingestion.live_feeds import fetch_city_seismic, fetch_city_weather
from app.modules.cascade.engine import cascade_engines
from app.modules.cascade.service import cascade_service
from app.modules.copilot.briefing import (
    build_copilot_envelope,
    build_executive_briefing,
    build_focus_camera,
)
from app.modules.copilot.intent_parser import (
    ParsedIntent,
    match_entity_by_tokens,
    parse_copilot_intent,
)
from app.modules.education import service as education_service
from app.modules.education.schemas import RushHourRequest
from app.modules.energy import service as energy_service
from app.modules.energy.schemas import PeakLoadRequest, SubstationFaultRequest
from app.modules.health import service as health_service
from app.modules.health.schemas import SurgeSimulateRequest
from app.modules.traffic import service as traffic_service
from app.modules.traffic.schemas import IncidentSimulateRequest
from app.modules.water import service as water_service
from app.modules.water.schemas import VALVE_NODE_TYPES, ValveSimulateRequest


class CopilotCommandService:
    """Interprets Turkish commands via `intent_parser` and executes via domain services."""

    def build_suggestions(self, city_slug: str) -> list[str]:
        norm = city_registry.normalize_slug(city_slug)
        pack, rt = city_registry.get(norm), sim_registry.get(norm)
        suggestions: list[str] = [f"{pack.name} güncel durum brifingi üret"]

        if rt.traffic.is_initialized:
            edges = rt.traffic.compute_state("all").get("edges", [])
            if edges and (edges[0].get("road_name") or edges[0].get("name")):
                road = edges[0].get("road_name") or edges[0].get("name")
                suggestions.append(f"{road} yol çalışması nedeniyle kapat")
        if rt.energy.is_initialized:
            nodes = rt.energy.compute_state("all").get("nodes", [])
            sub = next((n for n in nodes if n.get("node_type") == "main_substation"), None)
            if sub:
                suggestions.append(f"{sub['name']} arızası simüle et")
        if rt.water.is_initialized:
            nodes = rt.water.compute_state("all").get("nodes", [])
            valve = next((n for n in nodes if n.get("node_type") == "main_valve"), None)
            if valve:
                suggestions.append(f"{valve['name']} vanasını kapat")
        if rt.health.is_initialized:
            facs = rt.health.compute_state("all").get("facilities", [])
            hosp = next((f for f in facs if f.get("facility_type") != "asm"), None)
            if hosp:
                suggestions.append(f"{hosp['name']} acil servisine +65 hasta ekle")

        presets = cascade_engines.get(norm).get_presets()
        if presets:
            suggestions.append(f"{presets[0].get('short_title') or presets[0].get('name')} tatbikatını başlat")
        suggestions.append("Tüm simülasyonları sıfırla")
        return suggestions[:6]

    async def execute(
        self,
        prompt: str,
        city: str,
        *,
        runtime: CityRuntime | None = None,
        db: AsyncSession | None = None,
    ) -> dict[str, Any]:
        city_slug = city_registry.normalize_slug(city)
        pack = city_registry.get(city_slug)
        rt = runtime or sim_registry.get(city_slug)
        suggestions = self.build_suggestions(city_slug)
        parsed = parse_copilot_intent(prompt, cascade_engines.get(city_slug).get_presets())

        dispatch = {
            "reset_all": lambda: self._exec_reset(rt, db, pack, suggestions),
            "executive_briefing": lambda: self._exec_briefing(rt, pack, suggestions),
            "cascade_run": lambda: self._exec_cascade(rt, db, pack, parsed.matched_preset_id, suggestions),
            "water_valve": lambda: self._exec_water(rt, db, parsed, suggestions),
            "traffic_incident": lambda: self._exec_traffic(rt, db, pack, parsed, suggestions),
            "energy_peak": lambda: self._exec_energy(rt, db, pack, parsed, suggestions),
            "energy_fault": lambda: self._exec_energy(rt, db, pack, parsed, suggestions),
            "health_surge": lambda: self._exec_health(rt, db, parsed, suggestions),
            "education_rush_hour": lambda: self._exec_education(rt, db, pack, parsed, suggestions),
        }
        handler = dispatch.get(parsed.intent)
        if handler is not None:
            res = await handler()
            if res is not None:
                return res

        return build_copilot_envelope(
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

    async def _exec_reset(
        self, rt: CityRuntime, db: AsyncSession | None, pack: CityPack, suggestions: list[str]
    ) -> dict[str, Any]:
        if db is not None:
            await cascade_service.reset_all(rt, db, action_name="copilot_reset")
        else:
            c_eng = cascade_engines.get(rt.city_slug)
            c_eng.reset_all_engines()
            await c_eng.sync_state_to_redis()
        return build_copilot_envelope(
            city_slug=rt.city_slug, intent="reset_all",
            reply=f"{pack.name} için tüm 5 altyapı modülü ve çapraz kriz simülasyonu normal çalışma durumuna sıfırlandı.",
            actions=["cascade.reset_all"], suggestions=suggestions,
            focus_module="overview", focus_camera={**pack.camera.to_dict(), "presetId": rt.city_slug},
        )

    async def _exec_briefing(
        self, rt: CityRuntime, pack: CityPack, suggestions: list[str]
    ) -> dict[str, Any]:
        weather = await fetch_city_weather(rt.city_slug)
        seismic = await fetch_city_seismic(rt.city_slug)
        reply, cards, md_report, focus = build_executive_briefing(
            pack=pack, weather=weather, seismic=seismic,
            cascade_status=cascade_engines.get(rt.city_slug).compute_status(),
            water_summary=rt.water.compute_state("all").get("summary", {}),
            traffic_summary=rt.traffic.compute_state("all").get("summary", {}),
            energy_summary=rt.energy.compute_state("all").get("summary", {}),
            health_summary=rt.health.compute_state("all").get("summary", {}),
            education_summary=rt.education.compute_state("all").get("summary", {}),
        )
        return build_copilot_envelope(
            city_slug=rt.city_slug, intent="executive_briefing", reply=reply,
            actions=["live.weather", "live.seismic", "cascade.status"], suggestions=suggestions,
            focus_module=focus, briefing_cards=cards, markdown_report=md_report,
        )

    async def _exec_cascade(
        self, rt: CityRuntime, db: AsyncSession | None, pack: CityPack,
        preset_id: str | None, suggestions: list[str],
    ) -> dict[str, Any] | None:
        if not preset_id:
            return None
        c_eng = cascade_engines.get(rt.city_slug)
        target = c_eng.presets_by_id().get(preset_id)
        if not target:
            return None
        if db is not None:
            res = await cascade_service.run_preset(rt, db, preset_id, action_name="copilot_cascade")
        else:
            c_eng.apply_preset(preset_id)
            res = c_eng.compute_status()
            await c_eng.sync_state_to_redis()
        cam = target.get("camera")
        score = int(round(res.get("overall_risk_score", 0)))
        return build_copilot_envelope(
            city_slug=rt.city_slug, intent="cascade_run",
            reply=f"'{target['name']}' çapraz kriz tatbikatı {pack.name} üzerinde başlatıldı! Birleşik risk skoru {score}/100 seviyesine yükseldi.",
            actions=[f"cascade.run({preset_id})"], suggestions=suggestions, focus_module="crisis",
            focus_camera={**cam, "presetId": "custom"} if isinstance(cam, dict) else None,
            briefing_cards=[
                {"title": "Risk Skoru", "value": f"{score}/100", "detail": str(res.get("risk_level", "critical")).upper(), "tone": "rose"},
                {"title": "Etkilenen Nüfus", "value": f"{int((res.get('totals') or {}).get('total_affected_population', 0)):,}", "detail": "5 modül toplamı", "tone": "amber"},
            ],
        )

    async def _exec_water(
        self, rt: CityRuntime, db: AsyncSession | None, parsed: ParsedIntent, suggestions: list[str]
    ) -> dict[str, Any] | None:
        valves = [n for n in rt.water.compute_state("all").get("nodes", []) if n.get("node_type") in VALVE_NODE_TYPES]
        target = match_entity_by_tokens(valves, parsed.normalized, ("name", "district_slug", "neighborhood"))
        if not target:
            return None
        ratio = 1.0 if parsed.open_action else 0.0
        if db is not None:
            state = await water_service.simulate_valve(rt, db, ValveSimulateRequest(valve_id=target["id"], open_ratio=ratio))
        else:
            rt.water.set_valve_open_ratio(target["id"], ratio)
            state = rt.water.compute_state("all")
            await rt.water.sync_state_to_redis()
        w_sum = state.get("summary", {})
        return build_copilot_envelope(
            city_slug=rt.city_slug, intent="water_valve",
            reply=f"{target['name']} {'açıldı (%100)' if parsed.open_action else 'kapatıldı (%0)'}. Etkilenen nüfus: {int(w_sum.get('affected_population', 0)):,} kişi, susuz/düşük basınçlı mahalle: {w_sum.get('affected_neighborhoods_count', 0)}.",
            actions=[f"water.valve({target['id']}, open_ratio={ratio})"], suggestions=suggestions,
            focus_module="water", focus_camera=build_focus_camera(target["lng"], target["lat"]),
            briefing_cards=[
                {"title": "Vana Durumu", "value": "AÇIK" if parsed.open_action else "KAPALI", "detail": target["name"], "tone": "emerald" if parsed.open_action else "rose"},
                {"title": "Etkilenen Nüfus", "value": f"{int(w_sum.get('affected_population', 0)):,}", "detail": f"{w_sum.get('affected_neighborhoods_count', 0)} mahalle", "tone": "cyan"},
            ],
        )

    async def _exec_traffic(
        self, rt: CityRuntime, db: AsyncSession | None, pack: CityPack, parsed: ParsedIntent, suggestions: list[str]
    ) -> dict[str, Any] | None:
        edges = rt.traffic.compute_state("all").get("edges", [])
        target = match_entity_by_tokens(edges, parsed.normalized, ("road_name", "name", "district_slug"))
        if not target:
            return None
        inc_type = parsed.incident_type or "roadwork"
        if db is not None:
            state = await traffic_service.simulate_incident(rt, db, IncidentSimulateRequest(edge_id=target["id"], incident_type=inc_type))
        else:
            rt.traffic.set_incident(target["id"], inc_type)
            state = rt.traffic.compute_state("all")
            await rt.traffic.sync_state_to_redis()
        t_sum = state.get("summary", {})
        coords = target.get("coordinates") or []
        mid = coords[len(coords) // 2] if coords else [pack.camera.lng, pack.camera.lat]
        return build_copilot_envelope(
            city_slug=rt.city_slug, intent="traffic_incident",
            reply=f"{target['road_name']} üzerinde '{inc_type}' olayı uygulandı. Yoğunluk endeksi %{float(t_sum.get('congestion_index', 0)):.1f}, alternatif güzergahlara yönlendirilen trafik: {int(t_sum.get('diverted_vehicles_vph', 0)):,} araç/saat.",
            actions=[f"traffic.incident({target['id']}, {inc_type})"], suggestions=suggestions,
            focus_module="traffic", focus_camera=build_focus_camera(mid[0], mid[1], zoom=14.5, bearing=16),
            briefing_cards=[
                {"title": "Yoğunluk Endeksi", "value": f"%{int(round(float(t_sum.get('congestion_index', 0))))}", "detail": f"Ort. {float(t_sum.get('avg_speed_kmh', 0)):.1f} km/s", "tone": "amber"},
                {"title": "Yönlendirilen Trafik", "value": f"{int(t_sum.get('diverted_vehicles_vph', 0)):,} a/s", "detail": f"{t_sum.get('gridlocked_roads_count', 0)} kilitli arter", "tone": "rose"},
            ],
        )

    async def _exec_energy(
        self, rt: CityRuntime, db: AsyncSession | None, pack: CityPack, parsed: ParsedIntent, suggestions: list[str]
    ) -> dict[str, Any] | None:
        if parsed.intent == "energy_peak":
            mult = float(parsed.numeric_value or 1.25)
            state = (
                await energy_service.simulate_peak_load(rt, db, PeakLoadRequest(multiplier=mult))
                if db is not None
                else (rt.energy.set_peak_load(mult) or rt.energy.compute_state("all"))
            )
            e_sum = state.get("summary", {})
            return build_copilot_envelope(
                city_slug=rt.city_slug, intent="energy_peak",
                reply=f"{pack.name} enerji şebekesi pik yük çarpanı ×{mult:.2f} olarak güncellendi. Toplam şebeke yükü: {float(e_sum.get('total_load_mw', 0)):.1f} MW.",
                actions=[f"energy.peak_load({mult:.2f})"], suggestions=suggestions, focus_module="energy",
                briefing_cards=[{"title": "Toplam Yük", "value": f"{float(e_sum.get('total_load_mw', 0)):.0f} MW", "detail": f"Çarpan ×{mult:.2f}", "tone": "purple"}],
            )
        nodes = rt.energy.compute_state("all").get("nodes", [])
        target = match_entity_by_tokens(nodes, parsed.normalized, ("name", "district_slug"), lambda n: n.get("node_type") == "main_substation")
        if not target:
            return None
        state = (
            await energy_service.simulate_fault(rt, db, SubstationFaultRequest(node_id=target["id"], faulted=True))
            if db is not None
            else (rt.energy.set_node_fault(target["id"], True) or rt.energy.compute_state("all"))
        )
        e_sum = state.get("summary", {})
        return build_copilot_envelope(
            city_slug=rt.city_slug, intent="energy_fault",
            reply=f"{target['name']} için trafo arızası simüle edildi. Kesilen güç: {float(e_sum.get('shed_mw', 0)):.1f} MW, etkilenen nüfus: {int(e_sum.get('affected_population', 0)):,}.",
            actions=[f"energy.fault({target['id']}, True)"], suggestions=suggestions,
            focus_module="energy", focus_camera=build_focus_camera(target["lng"], target["lat"]),
            briefing_cards=[
                {"title": "Kesilen Enerji", "value": f"{float(e_sum.get('shed_mw', 0)):.1f} MW", "detail": f"Aktif aktarım: {e_sum.get('active_transfers_count', 0)}", "tone": "purple"},
                {"title": "Etkilenen Nüfus", "value": f"{int(e_sum.get('affected_population', 0)):,}", "detail": f"{e_sum.get('blackout_neighborhoods_count', 0)} kesinti bölgesi", "tone": "rose"},
            ],
        )

    async def _exec_health(
        self, rt: CityRuntime, db: AsyncSession | None, parsed: ParsedIntent, suggestions: list[str]
    ) -> dict[str, Any] | None:
        hospitals = [f for f in rt.health.compute_state("all").get("facilities", []) if f.get("facility_type") != "asm"]
        target = match_entity_by_tokens(hospitals, parsed.normalized, ("name", "district_slug"))
        if not target:
            return None
        added = int(parsed.numeric_value or 65)
        state = (
            await health_service.simulate_surge(rt, db, SurgeSimulateRequest(hospital_id=target["id"], added_patients=added))
            if db is not None
            else (rt.health.set_surge(target["id"], added) or rt.health.compute_state("all"))
        )
        h_sum = state.get("summary", {})
        return build_copilot_envelope(
            city_slug=rt.city_slug, intent="health_surge",
            reply=f"{target['name']} acil servisine +{added} hasta yükü simüle edildi. Aktif otomatik hasta sevki: {h_sum.get('active_diversions_count', 0)}, ortalama acil doluluk: %{float(h_sum.get('avg_er_occupancy_pct', 0)):.1f}.",
            actions=[f"health.surge({target['id']}, +{added})"], suggestions=suggestions,
            focus_module="health", focus_camera=build_focus_camera(target["lng"], target["lat"], zoom=13.8, pitch=54, bearing=12),
            briefing_cards=[
                {"title": "Acil Doluluk", "value": f"%{float(h_sum.get('avg_er_occupancy_pct', 0)):.1f}", "detail": f"Boş yatak: {h_sum.get('free_er_beds', 0)}", "tone": "emerald"},
                {"title": "Sevk Edilen", "value": f"{h_sum.get('total_diverted_patients', 0)} hasta", "detail": f"{h_sum.get('active_diversions_count', 0)} sevk hattı", "tone": "rose"},
            ],
        )

    async def _exec_education(
        self, rt: CityRuntime, db: AsyncSession | None, pack: CityPack, parsed: ParsedIntent, suggestions: list[str]
    ) -> dict[str, Any]:
        mode = parsed.rush_mode or "morning_dropoff"
        state = (
            await education_service.simulate_rush_hour(rt, db, RushHourRequest(mode=mode))
            if db is not None
            else (rt.education.set_rush_hour(mode) or rt.education.compute_state("all"))
        )
        ed_sum = state.get("summary", {})
        return build_copilot_envelope(
            city_slug=rt.city_slug, intent="education_rush_hour",
            reply=f"{pack.name} için okul servis trafiği modu '{'Sabah Bırakma (07:30–09:00)' if mode == 'morning_dropoff' else 'Normal'}' olarak ayarlandı. Aktif servis: {ed_sum.get('active_shuttle_buses', 0)}.",
            actions=[f"education.rush_hour({mode})"], suggestions=suggestions, focus_module="education",
            briefing_cards=[{"title": "Okul Servis Modu", "value": "SABAH PİK" if mode == "morning_dropoff" else "NORMAL", "detail": f"{ed_sum.get('active_shuttle_buses', 0)} servis aracı", "tone": "cyan"}],
        )


copilot_service = CopilotCommandService()

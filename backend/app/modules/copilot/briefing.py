"""Pure executive briefing card & Markdown report builder for AI Command Copilot."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any

from app.cities.base import CityPack


def build_executive_briefing(
    *,
    pack: CityPack,
    weather: Mapping[str, Any],
    seismic: Mapping[str, Any],
    cascade_status: Mapping[str, Any],
    water_summary: Mapping[str, Any],
    traffic_summary: Mapping[str, Any],
    energy_summary: Mapping[str, Any],
    health_summary: Mapping[str, Any],
    education_summary: Mapping[str, Any],
) -> tuple[str, list[dict[str, Any]], str, str | None]:
    """Assemble `(reply, briefing_cards, markdown_report, focus_module)` from typed summaries."""
    risk_score = int(round(float(cascade_status.get("overall_risk_score", 0))))
    risk_level = str(cascade_status.get("risk_level", "normal"))
    temp_c = float(weather.get("temperature_c", 0.0))
    w_label = str(weather.get("weather_label_tr", "Bilinmiyor"))
    humidity = float(weather.get("humidity_pct", 0.0))
    wind_kmh = float(weather.get("wind_kmh", 0.0))
    max_mag = float(seismic.get("max_magnitude", 0.0))
    eq_count = int(seismic.get("count", 0))

    water_agency = pack.branding.get("water_agency") or "Su Şebekesi"
    shed_mw = float(energy_summary.get("shed_mw", 0.0))
    total_load_mw = float(energy_summary.get("total_load_mw", 0.0))
    faulted_count = int(energy_summary.get("faulted_count", 0))
    free_er_beds = int(health_summary.get("free_er_beds", 0))
    avg_er_occ = float(health_summary.get("avg_er_occupancy_pct", 0.0))
    active_divs = int(health_summary.get("active_diversions_count", 0))
    congestion = float(traffic_summary.get("congestion_index", 0.0))
    avg_speed = float(traffic_summary.get("avg_speed_kmh", 0.0))
    gridlocked = int(traffic_summary.get("gridlocked_roads_count", 0))
    active_inc = int(traffic_summary.get("active_incidents_count", 0))
    closed_valves = int(water_summary.get("closed_valves", 0))
    water_pop = int(water_summary.get("affected_population", 0))

    cards = [
        {
            "title": "Birleşik Kriz Riski",
            "value": f"{risk_score}/100",
            "detail": risk_level.upper(),
            "tone": "rose" if risk_score >= 60 else ("amber" if risk_score >= 30 else "emerald"),
        },
        {
            "title": "Canlı Meteoroloji",
            "value": f"{temp_c:.1f}°C",
            "detail": f"{w_label} · Rüzgar {wind_kmh:.0f} km/s",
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
            "value": f"%{int(round(congestion))}",
            "detail": f"Ort. {avg_speed:.1f} km/s · {active_inc} olay · {gridlocked} kilitli",
            "tone": "amber",
        },
        {
            "title": "Enerji Şebekesi",
            "value": f"{total_load_mw:.0f} MW",
            "detail": f"Arıza: {faulted_count} · Kesinti: {shed_mw:.1f} MW",
            "tone": "purple",
        },
        {
            "title": f"{water_agency} & Sağlık",
            "value": f"%{avg_er_occ:.0f} Acil",
            "detail": f"Kapalı Vana: {closed_valves} · Boş Yatak: {free_er_beds} · Sevk: {active_divs}",
            "tone": "emerald",
        },
    ]

    now_str = datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")
    md_report = "\n".join(
        [
            f"# {pack.name} Akıllı Şehir Komuta Brifingi",
            f"- **Zaman Damgası:** {now_str}",
            f"- **Birleşik Risk Skoru:** {risk_score}/100 ({risk_level})",
            f"- **Canlı Hava (Open-Meteo):** {temp_c:.1f}°C, {w_label}, Nem %{humidity:.0f}, Rüzgar {wind_kmh:.1f} km/s",
            f"- **Canlı Sismik (EMSC):** {eq_count} bölgesel olay, Maksimum M{max_mag:.1f}",
            "",
            "## Altyapı Modülleri Özeti",
            f"- **{water_agency}:** Kapalı vana: {closed_valves}, Etkilenen nüfus: {water_pop}",
            f"- **Ulaşım:** Yoğunluk %{congestion:.1f}, Ortalama hız {avg_speed:.1f} km/s, Aktif olay: {active_inc}, Kilitli arter: {gridlocked}",
            f"- **Enerji:** Toplam yük {total_load_mw:.1f} MW, Arızalı trafo: {faulted_count}, Kesilen güç: {shed_mw:.1f} MW",
            f"- **Sağlık:** Ortalama acil doluluk %{avg_er_occ:.1f}, Boş acil yatak: {free_er_beds}",
            f"- **Eğitim:** Kurum sayısı: {education_summary.get('total_facilities', 0)}, Derslik ortalaması: {float(education_summary.get('avg_students_per_classroom', 0)):.1f}",
        ]
    )

    stress_note = str((weather.get("infra_coupling") or {}).get("stress_note", ""))
    reply = (
        f"{pack.name} anlık komuta brifingi hazırlandı. Birleşik risk skoru {risk_score}/100. "
        f"Canlı hava {temp_c:.1f}°C ({w_label}); bölgesel EMSC kaydında {eq_count} deprem (maks M{max_mag:.1f}) görünüyor. "
        f"{stress_note}"
    ).strip()

    focus_module = "crisis" if risk_score >= 30 else None
    return reply, cards, md_report, focus_module


def build_copilot_envelope(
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
    """Build standard JSON response envelope for `/api/v1/copilot/command`."""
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
        "timestamp": datetime.now(UTC).isoformat(),
    }


def build_focus_camera(
    lng: float,
    lat: float,
    zoom: float = 14.3,
    pitch: float = 56,
    bearing: float = 14,
) -> dict[str, Any]:
    """Build a MapLibre flyTo focus payload for Copilot actions."""
    return {
        "lng": float(lng),
        "lat": float(lat),
        "zoom": zoom,
        "pitch": pitch,
        "bearing": bearing,
        "duration": 1300,
        "presetId": "custom",
    }

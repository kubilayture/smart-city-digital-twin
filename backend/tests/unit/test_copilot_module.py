"""Offline unit tests for AI Command Copilot intent parser and executive briefing."""

from __future__ import annotations

from app.cities.ankara.pack import CITY_PACK as ANKARA_PACK
from app.cities.istanbul.pack import CITY_PACK as ISTANBUL_PACK
from app.modules.copilot.briefing import build_executive_briefing
from app.modules.copilot.intent_parser import extract_number, parse_copilot_intent


def test_intent_parser_classifies_turkish_commands_deterministically() -> None:
    presets = [{"id": "marmara_72_full_istanbul_drill", "name": "Marmara Deprem Tatbikatı", "short_title": "Marmara Tatbikatı"}]

    assert parse_copilot_intent("Tüm simülasyonları sıfırla", presets).intent == "reset_all"
    assert parse_copilot_intent("Güncel durum brifingi üret", presets).intent == "executive_briefing"

    c = parse_copilot_intent("Marmara tatbikatını başlat", presets)
    assert c.intent == "cascade_run"
    assert c.matched_preset_id == "marmara_72_full_istanbul_drill"

    w_close = parse_copilot_intent("Kadıköy ana vanasını kapat", presets)
    assert w_close.intent == "water_valve" and w_close.open_action is False
    w_open = parse_copilot_intent("Kadıköy vanasını aç", presets)
    assert w_open.intent == "water_valve" and w_open.open_action is True

    t = parse_copilot_intent("Bağdat Caddesi kaza nedeniyle kapat", presets)
    assert t.intent == "traffic_incident" and t.incident_type == "accident"

    ep = parse_copilot_intent("Enerji pik yük %135 yap", presets)
    assert ep.intent == "energy_peak" and abs((ep.numeric_value or 0) - 1.35) < 1e-6

    ef = parse_copilot_intent("Beşiktaş trafo arızası simüle et", presets)
    assert ef.intent == "energy_fault"

    h = parse_copilot_intent("Çapa acil servisine +85 hasta ekle", presets)
    assert h.intent == "health_surge" and h.numeric_value == 85.0

    ed = parse_copilot_intent("Okul sabah servis trafiğini başlat", presets)
    assert ed.intent == "education_rush_hour" and ed.rush_mode == "morning_dropoff"

    assert extract_number("pik %140,5", 100.0) == 140.5


def test_executive_briefing_reports_non_zero_corrected_summary_keys() -> None:
    reply, cards, md, focus = build_executive_briefing(
        pack=ANKARA_PACK,
        weather={"temperature_c": 11.4, "weather_label_tr": "Parçalı Bulutlu", "humidity_pct": 54, "wind_kmh": 14.0},
        seismic={"count": 3, "max_magnitude": 2.6},
        cascade_status={"overall_risk_score": 64.0, "risk_level": "high"},
        water_summary={"closed_valves": 2, "affected_population": 31000},
        traffic_summary={"congestion_index": 58.2, "avg_speed_kmh": 26.4, "active_incidents_count": 2, "gridlocked_roads_count": 4},
        energy_summary={"total_load_mw": 2480.0, "faulted_count": 1, "shed_mw": 74.5},
        health_summary={"avg_er_occupancy_pct": 86.2, "free_er_beds": 142, "active_diversions_count": 2},
        education_summary={"total_facilities": 12, "avg_students_per_classroom": 27.4},
    )

    assert "Ankara" in reply
    assert focus == "crisis"
    assert "74.5 MW" in md
    assert "142" in md
    assert "Kilitli arter: 4" in md
    assert "ASKİ" in md
    assert any("74.5 MW" in c["detail"] for c in cards)
    assert any("142" in c["detail"] for c in cards)
    assert any("4 kilitli" in c["detail"] for c in cards)

    _, _, ist_md, _ = build_executive_briefing(
        pack=ISTANBUL_PACK,
        weather={"temperature_c": 15.0, "weather_label_tr": "Açık", "humidity_pct": 60, "wind_kmh": 10.0},
        seismic={"count": 0, "max_magnitude": 0.0},
        cascade_status={"overall_risk_score": 12.0, "risk_level": "normal"},
        water_summary={}, traffic_summary={}, energy_summary={}, health_summary={}, education_summary={},
    )
    assert "İSKİ" in ist_md

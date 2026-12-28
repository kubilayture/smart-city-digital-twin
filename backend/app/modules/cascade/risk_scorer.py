"""Pure 5-domain crisis risk scoring and cross-domain impact deduplication (zero IO)."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from app.cities.base import CityPack
from app.core.text import format_tr_int, normalize_tr
from app.modules.water.schemas import VALVE_NODE_TYPES

DOMAIN_WEIGHTS: dict[str, float] = {
    "energy": 0.24,
    "water": 0.22,
    "traffic": 0.22,
    "health": 0.22,
    "education": 0.10,
}


def classify_risk_level(score: float) -> str:
    """Map a 0..100 numeric cascade risk score to a severity tier."""
    if score >= 75.0:
        return "critical"
    if score >= 50.0:
        return "high"
    if score >= 25.0:
        return "elevated"
    return "normal"


def domain_labels_for_pack(city_pack: CityPack | None) -> dict[str, str]:
    """Build city-branded Turkish domain display labels from `city_pack.branding`."""
    water_agency = (city_pack.branding.get("water_agency") if city_pack else None) or "Su Şebekesi"
    return {
        "energy": "Enerji & Şebeke",
        "water": f"Su & {water_agency}",
        "traffic": "Ulaşım & Trafik",
        "health": "Sağlık & 112 Acil",
        "education": "Eğitim & Kampüs",
    }


def extract_active_signals(
    domain_states: Mapping[str, Mapping[str, Any]],
    *,
    focus_district: str | None,
    city_slug: str,
) -> dict[str, Any]:
    """Extract stressed/active entities across all 5 live domain states."""
    water_st = domain_states.get("water") or {}
    traffic_st = domain_states.get("traffic") or {}
    energy_st = domain_states.get("energy") or {}
    health_st = domain_states.get("health") or {}
    edu_st = domain_states.get("education") or {}

    school_zones = list(edu_st.get("school_traffic_zones") or [])
    is_citywide = not focus_district or focus_district in ("all", city_slug)
    relevant_zones = [z for z in school_zones if is_citywide or z.get("district_slug") == focus_district]

    return {
        "faulted_energy_nodes": [
            n for n in (energy_st.get("nodes") or []) if n.get("faulted") or n.get("status") == "fault"
        ],
        "overloaded_energy_nodes": [
            n for n in (energy_st.get("nodes") or []) if n.get("status") == "overload"
        ],
        "gen_hospitals": [
            f for f in (energy_st.get("affected_facilities") or []) if f.get("generator_active")
        ],
        "restricted_valves": [
            n
            for n in (water_st.get("nodes") or [])
            if n.get("node_type") in VALVE_NODE_TYPES and n.get("status") in ("closed", "throttled")
        ],
        "burst_pipes": [e for e in (water_st.get("edges") or []) if e.get("status") == "burst"],
        "active_incidents": list(traffic_st.get("active_incidents") or []),
        "gridlocked_streets": list(traffic_st.get("gridlocked_streets") or []),
        "diverting_hospitals": [f for f in (health_st.get("facilities") or []) if f.get("status") == "diverting"],
        "critical_hospitals": [f for f in (health_st.get("facilities") or []) if f.get("status") == "critical"],
        "surged_hospitals": [f for f in (health_st.get("facilities") or []) if int(f.get("surge_patients") or 0) > 0],
        "diversion_arcs": list(health_st.get("diversion_arcs") or []),
        "active_iso": health_st.get("active_isochrone"),
        "rush_mode": str(edu_st.get("rush_hour_mode") or "normal"),
        "relevant_school_zones": relevant_zones,
    }


def _deduplicate_cross_domain_impacts(
    water_st: Mapping[str, Any],
    energy_st: Mapping[str, Any],
    signals: Mapping[str, Any],
) -> tuple[int, set[str], set[str], set[str], set[str]]:
    pop_by_nh: dict[tuple[str, str], int] = {}
    for st in (water_st, energy_st):
        for nh in st.get("affected_neighborhoods") or []:
            key = (str(nh.get("district_slug", "")), str(nh.get("name", "")))
            pop_by_nh[key] = max(pop_by_nh.get(key, 0), int(nh.get("affected_population") or 0))

    aff_hosps: set[str] = set()
    infra_hosps: set[str] = set()
    aff_schools: set[str] = set()
    infra_schools: set[str] = set()

    for fac in list(water_st.get("affected_facilities") or []) + list(energy_st.get("affected_facilities") or []):
        nm = normalize_tr(str(fac.get("name") or ""))
        if not nm:
            continue
        ftype = str(fac.get("facility_type", ""))
        if fac.get("domain") == "health" or "hospital" in ftype:
            aff_hosps.add(nm)
            infra_hosps.add(nm)
        if fac.get("domain") == "education" or ftype in ("high_school", "primary_school", "university", "school"):
            aff_schools.add(nm)
            infra_schools.add(nm)

    for fac in (
        list(signals["diverting_hospitals"])
        + list(signals["critical_hospitals"])
        + list(signals["surged_hospitals"])
    ):
        nm = normalize_tr(str(fac.get("name") or ""))
        if nm:
            aff_hosps.add(nm)

    if signals["rush_mode"] != "normal":
        for zone in signals["relevant_school_zones"]:
            nm = normalize_tr(str(zone.get("name") or ""))
            if nm:
                aff_schools.add(nm)

    return sum(pop_by_nh.values()), aff_hosps, infra_hosps, aff_schools, infra_schools


def _score_energy(e_sum: Mapping[str, Any], gen_count: int, label: str) -> tuple[dict[str, Any], int, float]:
    faults = int(e_sum.get("faulted_count") or 0)
    shed_mw = float(e_sum.get("shed_mw") or 0.0)
    blackout_nhs = int(e_sum.get("blackout_neighborhoods_count") or 0)
    overloaded = int(e_sum.get("overloaded_count") or 0)
    avg_util = float(e_sum.get("avg_utilization_pct") or 0.0)
    raw = (
        min(35.0, faults * 22.0)
        + min(35.0, (shed_mw / 130.0) * 35.0)
        + min(20.0, blackout_nhs * 5.0)
        + min(15.0, overloaded * 5.0)
        + max(0.0, (avg_util - 68.0) * 0.45)
        + min(15.0, gen_count * 7.5)
    )
    score = round(min(100.0, max(6.0, raw)), 1)
    if faults > 0:
        headline = f"{faults} trafo arızalı · {shed_mw:.1f} MW yük kesintisi"
    elif overloaded > 0:
        headline = f"{overloaded} şebeke düğümü aşırı yüklü (%{avg_util:.0f})"
    else:
        headline = f"Şebeke dengeli · %{avg_util:.1f} ortalama yük"
    impact = {
        "domain": "energy", "label": label, "risk_score": score, "status": classify_risk_level(score),
        "headline": headline, "primary_metric": f"{shed_mw:.1f} MW" if shed_mw > 0 else f"%{avg_util:.1f}",
        "affected_count": faults + blackout_nhs,
    }
    return impact, faults, shed_mw


def _score_water(w_sum: Mapping[str, Any], label: str) -> tuple[dict[str, Any], int]:
    closed = int(w_sum.get("closed_valves") or 0)
    throttled = int(w_sum.get("throttled_valves") or 0)
    restricted = closed + throttled
    bursts = int(w_sum.get("burst_pipes") or 0)
    aff_pop = int(w_sum.get("affected_population") or 0)
    aff_nhs = int(w_sum.get("affected_neighborhoods_count") or 0)
    avg_p = float(w_sum.get("avg_pressure_bar") or 4.5)
    aff_hosp = int(w_sum.get("affected_hospitals_count") or 0)
    aff_sch = int(w_sum.get("affected_schools_count") or 0)
    raw = (
        min(34.0, closed * 18.0 + throttled * 12.0)
        + min(32.0, bursts * 26.0)
        + min(30.0, (aff_pop / 110000.0) * 30.0)
        + min(16.0, aff_hosp * 5.0 + aff_sch * 3.0)
        + (max(0.0, (4.2 - avg_p) * 8.0) if avg_p > 0 else 0.0)
    )
    score = round(min(100.0, max(5.0, raw)), 1)
    if bursts > 0 and restricted > 0:
        headline = f"{bursts} boru patlağı & {restricted} vana müdahalesi · {aff_nhs} mahalle etkilendi"
    elif closed > 0:
        headline = f"{closed} ana vana kapalı · {format_tr_int(aff_pop)} kişi etkilendi"
    elif throttled > 0:
        headline = f"{throttled} vana kısıldı · ort. {avg_p:.2f} bar basınç"
    else:
        headline = f"Hidrolik basınç normal · ort. {avg_p:.2f} bar"
    impact = {
        "domain": "water", "label": label, "risk_score": score, "status": classify_risk_level(score),
        "headline": headline,
        "primary_metric": f"{avg_p:.2f} bar" if aff_pop == 0 else f"{format_tr_int(aff_pop)} kişi",
        "affected_count": aff_nhs,
    }
    return impact, restricted


def _score_traffic(t_sum: Mapping[str, Any], label: str) -> tuple[dict[str, Any], int, int]:
    inc = int(t_sum.get("active_incidents_count") or 0)
    grid = int(t_sum.get("gridlocked_roads_count") or 0)
    div_vph = int(t_sum.get("diverted_vehicles_vph") or 0)
    speed = float(t_sum.get("avg_speed_kmh") or 35.0)
    base_speed = float(t_sum.get("baseline_avg_speed_kmh") or max(speed, 35.0))
    cong = float(t_sum.get("congestion_index") or 40.0)
    speed_drop = max(0.0, (base_speed - speed) / max(base_speed, 1.0))
    raw = (
        min(38.0, inc * 22.0) + min(30.0, grid * 6.5) + min(20.0, (div_vph / 4200.0) * 20.0)
        + min(24.0, speed_drop * 78.0) + max(0.0, (cong - 46.0) * 0.45)
    )
    score = round(min(100.0, max(8.0, raw)), 1)
    if inc > 0:
        headline = f"{inc} arter kapalı/olaylı · {format_tr_int(div_vph)} araç/s yönlendirildi"
    elif grid > 0:
        headline = f"{grid} sokak kilitli · ort. {speed:.1f} km/s"
    else:
        headline = f"Akış normal · ort. {speed:.1f} km/s"
    impact = {
        "domain": "traffic", "label": label, "risk_score": score, "status": classify_risk_level(score),
        "headline": headline,
        "primary_metric": f"{speed:.1f} km/s" if div_vph == 0 else f"{format_tr_int(div_vph)} araç/s",
        "affected_count": inc + grid,
    }
    return impact, inc, div_vph


def _score_health(
    h_sum: Mapping[str, Any], aff_hosps: set[str], infra_hosps: set[str], label: str
) -> tuple[dict[str, Any], int]:
    diverting = int(h_sum.get("diverting_hospitals_count") or 0)
    critical = int(h_sum.get("critical_hospitals_count") or 0)
    div_pat = int(h_sum.get("total_diverted_patients") or 0)
    er_occ = float(h_sum.get("avg_er_occupancy_pct") or 72.0)
    eta = float(h_sum.get("avg_ambulance_eta_min") or 7.2)
    raw = (
        min(38.0, diverting * 26.0) + min(20.0, critical * 10.0) + min(26.0, (div_pat / 55.0) * 26.0)
        + max(0.0, (er_occ - 73.0) * 2.2) + max(0.0, (eta - 7.8) * 3.8) + min(20.0, len(infra_hosps) * 6.5)
    )
    score = round(min(100.0, max(10.0, raw)), 1)
    if diverting > 0:
        headline = f"{diverting} hastane sevk modunda · {div_pat} acil hasta yönlendirildi"
    elif infra_hosps:
        headline = f"{len(infra_hosps)} hastane altyapı kesintisinden etkilendi"
    else:
        headline = f"Acil servisler normal · %{er_occ:.1f} doluluk"
    impact = {
        "domain": "health", "label": label, "risk_score": score, "status": classify_risk_level(score),
        "headline": headline,
        "primary_metric": f"{div_pat} sevk" if div_pat > 0 else f"%{er_occ:.1f} ER",
        "affected_count": len(aff_hosps),
    }
    return impact, div_pat


def _score_education(
    ed_sum: Mapping[str, Any], edu_st: Mapping[str, Any], signals: Mapping[str, Any],
    aff_schools: set[str], infra_schools: set[str], traffic_incidents: int, label: str,
) -> tuple[dict[str, Any], int]:
    rush_mode = str(signals["rush_mode"])
    buses = int(ed_sum.get("active_shuttle_buses") or 0)
    zone_cong = float(ed_sum.get("school_zone_congestion_added_pct") or 0.0)
    overloaded = int(ed_sum.get("overloaded_schools_count") or 0)
    campuses = int(ed_sum.get("schools_count") or 0) + int(ed_sum.get("universities_count") or 0)
    if campuses <= 0:
        campuses = int(ed_sum.get("total_facilities") or len(edu_st.get("facilities") or []))
    rush_pts = 28.0 if rush_mode == "morning_dropoff" else (22.0 if rush_mode == "afternoon_pickup" else 0.0)
    raw = (
        rush_pts + min(22.0, zone_cong * 0.9) + min(34.0, len(infra_schools) * 14.0)
        + (min(16.0, traffic_incidents * 5.0) if rush_mode != "normal" else 0.0) + min(10.0, overloaded * 0.8)
    )
    score = round(min(100.0, max(8.0, raw)), 1)
    if rush_mode != "normal":
        mode_tr = "Sabah giriş" if rush_mode == "morning_dropoff" else "Akşam çıkış"
        impacted = len(aff_schools) or len(signals["relevant_school_zones"])
        headline = f"{mode_tr} servisleri aktif · {impacted} kampüs · {buses} servis (+%{zone_cong:.0f} yoğunluk)"
        metric = f"{buses} servis"
    elif infra_schools:
        headline = f"{len(infra_schools)} kampüs altyapı kesintisinden etkilendi"
        metric = f"{len(infra_schools)} etkilenen kampüs"
    else:
        headline = f"Okul akışı normal · {campuses} kampüs izleniyor · {buses} aktif servis"
        metric = f"{campuses} kampüs"
    impact = {
        "domain": "education", "label": label, "risk_score": score, "status": classify_risk_level(score),
        "headline": headline, "primary_metric": metric,
        "affected_count": len(aff_schools), "monitored_campuses_count": campuses,
    }
    return impact, buses


def compute_cascade_risk_and_totals(
    domain_states: Mapping[str, Mapping[str, Any]],
    city_pack: CityPack | None,
    *,
    active_preset: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Compute per-domain impacts, weighted overall risk score, and deduplicated totals."""
    city_slug = city_pack.slug if city_pack else ""
    focus_district = str(active_preset["district_focus"]) if active_preset else None
    labels = domain_labels_for_pack(city_pack)
    signals = extract_active_signals(domain_states, focus_district=focus_district, city_slug=city_slug)

    water_st, traffic_st = domain_states.get("water") or {}, domain_states.get("traffic") or {}
    energy_st, health_st = domain_states.get("energy") or {}, domain_states.get("health") or {}
    edu_st = domain_states.get("education") or {}
    w_sum, t_sum = dict(water_st.get("summary") or {}), dict(traffic_st.get("summary") or {})
    e_sum, h_sum = dict(energy_st.get("summary") or {}), dict(health_st.get("summary") or {})
    ed_sum = dict(edu_st.get("summary") or {})

    total_pop, aff_hosps, infra_hosps, aff_schools, infra_schools = _deduplicate_cross_domain_impacts(
        water_st, energy_st, signals
    )
    e_imp, e_faults, e_shed = _score_energy(e_sum, len(signals["gen_hospitals"]), labels["energy"])
    w_imp, w_restricted = _score_water(w_sum, labels["water"])
    t_imp, t_inc, t_div_vph = _score_traffic(t_sum, labels["traffic"])
    h_imp, h_div_pat = _score_health(h_sum, aff_hosps, infra_hosps, labels["health"])
    ed_imp, ed_buses = _score_education(
        ed_sum, edu_st, signals, aff_schools, infra_schools, t_inc, labels["education"]
    )
    domain_impacts = {"water": w_imp, "traffic": t_imp, "energy": e_imp, "health": h_imp, "education": ed_imp}

    weighted_avg = sum(domain_impacts[d]["risk_score"] * DOMAIN_WEIGHTS[d] for d in DOMAIN_WEIGHTS)
    top_sorted = sorted((domain_impacts[d]["risk_score"] for d in DOMAIN_WEIGHTS), reverse=True)
    overall = round(
        min(100.0, max(0.0, 0.55 * weighted_avg + 0.30 * ((top_sorted[0] + top_sorted[1]) / 2.0) + 0.15 * top_sorted[0])),
        1,
    )
    return {
        "domain_impacts": domain_impacts,
        "overall_risk_score": overall,
        "risk_level": classify_risk_level(overall),
        "signals": signals,
        "domain_summaries": {"water": w_sum, "traffic": t_sum, "energy": e_sum, "health": h_sum, "education": ed_sum},
        "totals": {
            "total_affected_population": int(total_pop),
            "affected_hospitals": len(aff_hosps),
            "affected_schools": len(aff_schools),
            "closed_valves": int(w_restricted),
            "blocked_roads": int(t_inc),
            "faulted_substations": int(e_faults),
            "diverted_patients": int(h_div_pat),
            "total_shed_mw": round(e_shed, 1),
            "diverted_vehicles_vph": int(t_div_vph),
            "active_shuttle_buses": int(ed_buses),
        },
    }

"""Inverse simulation: municipal capital budget & marginal ROI investment optimizer."""

from __future__ import annotations

from typing import Any

from app.cities.registry import city_registry
from app.core.simulation.runtime import CityRuntime


def _build_candidate_projects(runtime: CityRuntime) -> list[dict[str, Any]]:
    """Inspect live city bottlenecks across all 5 domains + flood basins and propose capex projects."""
    candidates: list[dict[str, Any]] = []
    pack = city_registry.get(runtime.city_slug)

    # 1. Energy: backup ring feeder on top stressed substations
    if runtime.energy.is_initialized:
        net = runtime.energy.compute_state("all")
        top_subs = sorted(
            net.get("nodes") or [],
            key=lambda n: float(n.get("utilization_pct") or 0.0),
            reverse=True,
        )[:2]
        for idx, sub in enumerate(top_subs):
            cost = 52.0 if idx == 0 else 44.0
            protected = max(18_000, int(sub.get("served_customers") or 35_000) * 2)
            risk_drop = round(11.5 if idx == 0 else 8.8, 1)
            candidates.append(
                {
                    "id": f"roi-energy-{sub['id']}",
                    "domain": "energy",
                    "domain_label": "Enerji",
                    "title": f"{sub['name']} Yedek 34.5 kV Ring Fideri",
                    "action_detail": "Trafo arızasında otomatik yük aktarım kapasitesini +%40 artırır.",
                    "district_slug": sub.get("district_slug", ""),
                    "lng": float(sub["lng"]),
                    "lat": float(sub["lat"]),
                    "cost_m_tl": cost,
                    "protected_population": protected,
                    "risk_reduction_pts": risk_drop,
                    "domain_deltas": {"energy": -18.0, "water": -4.0, "health": -3.0},
                }
            )

    # 2. Water: PRV & backup ring on top main valves
    if runtime.water.is_initialized:
        net = runtime.water.compute_state("all")
        mains = [n for n in (net.get("nodes") or []) if n.get("node_type") == "main_valve"]
        mains.sort(key=lambda n: float(n.get("pressure_bar") or 0.0), reverse=True)
        for idx, v in enumerate(mains[:2]):
            cost = 38.0 if idx == 0 else 32.0
            protected = 46_000 if idx == 0 else 34_000
            risk_drop = 9.5 if idx == 0 else 7.4
            candidates.append(
                {
                    "id": f"roi-water-{v['id']}",
                    "domain": "water",
                    "domain_label": "Su",
                    "title": f"{v['name']} Basınç Kırıcı (PRV) & Yedek Ring",
                    "action_detail": "Ana hat arızasında basınç kaybını ve kayıp-kaçak oranını azaltır.",
                    "district_slug": v.get("district_slug", ""),
                    "lng": float(v["lng"]),
                    "lat": float(v["lat"]),
                    "cost_m_tl": cost,
                    "protected_population": protected,
                    "risk_reduction_pts": risk_drop,
                    "domain_deltas": {"water": -17.0, "health": -3.5},
                }
            )

    # 3. Health: new 112 ambulance station near highest-occupancy hospital
    if runtime.health.is_initialized:
        net = runtime.health.compute_state("all")
        hosps = [f for f in (net.get("facilities") or []) if int(f.get("bed_capacity") or 0) > 0]
        hosps.sort(key=lambda h: float(h.get("er_occupancy_pct") or 0.0), reverse=True)
        for idx, h in enumerate(hosps[:2]):
            cost = 42.0 if idx == 0 else 36.0
            protected = 58_000 if idx == 0 else 41_000
            risk_drop = 10.2 if idx == 0 else 7.8
            candidates.append(
                {
                    "id": f"roi-health-{h['id']}",
                    "domain": "health",
                    "domain_label": "Sağlık",
                    "title": f"{h['name']} Ek 112 İstasyonu & Acil Yatak Ünitesi",
                    "action_detail": "112 varış süresini -2.1 dk kısaltır, taşma sevk riskini düşürür.",
                    "district_slug": h.get("district_slug", ""),
                    "lng": float(h["lng"]),
                    "lat": float(h["lat"]),
                    "cost_m_tl": cost,
                    "protected_population": protected,
                    "risk_reduction_pts": risk_drop,
                    "domain_deltas": {"health": -19.0, "traffic": -2.0},
                }
            )

    # 4. Traffic: adaptive smart intersections on top congested corridors
    if runtime.traffic.is_initialized:
        net = runtime.traffic.compute_state("all")
        edges = sorted(
            net.get("edges") or [],
            key=lambda e: float(e.get("vc_ratio") or 0.0),
            reverse=True,
        )[:2]
        for idx, e in enumerate(edges):
            coords = e.get("coordinates") or []
            if not coords:
                continue
            mid = coords[len(coords) // 2]
            cost = 26.0 if idx == 0 else 22.0
            protected = 39_000 if idx == 0 else 29_000
            risk_drop = 7.6 if idx == 0 else 6.1
            candidates.append(
                {
                    "id": f"roi-traffic-{e['id']}",
                    "domain": "traffic",
                    "domain_label": "Ulaşım",
                    "title": f"{e['name']} Akıllı Kavşak & Dinamik Sinyalizasyon",
                    "action_detail": "BPR darboğaz gecikmesini %24 azaltır, 112 koridor hızını artırır.",
                    "district_slug": e.get("district_slug", ""),
                    "lng": float(mid[0]),
                    "lat": float(mid[1]),
                    "cost_m_tl": cost,
                    "protected_population": protected,
                    "risk_reduction_pts": risk_drop,
                    "domain_deltas": {"traffic": -15.0, "health": -4.0, "education": -2.5},
                }
            )

    # 5. Flood / Disaster: stormwater tunnel at top flood-prone basin
    basins = list(pack.hazard_profile.get("flood_basins") or [])
    for idx, b in enumerate(basins[:2]):
        cost = 48.0 if idx == 0 else 40.0
        protected = int(b.get("population_exposed") or 32_000)
        risk_drop = 10.8 if idx == 0 else 8.2
        candidates.append(
            {
                "id": f"roi-flood-{b['id']}",
                "domain": "disaster",
                "domain_label": "Afet / Drenaj",
                "title": f"{b['name']} Yağmur Suyu Kuşaklama Tüneli",
                "action_detail": "Drenaj kapasitesini +25 mm/sa artırarak alt geçit kapanmasını önler.",
                "district_slug": b.get("district_slug", ""),
                "lng": float(b["lng"]),
                "lat": float(b["lat"]),
                "cost_m_tl": cost,
                "protected_population": protected,
                "risk_reduction_pts": risk_drop,
                "domain_deltas": {"water": -7.0, "traffic": -9.0, "energy": -6.0},
            }
        )

    # 6. Education: relief campus in most overcrowded school cluster
    if runtime.education.is_initialized:
        net = runtime.education.compute_state("all")
        schools = sorted(
            net.get("facilities") or [],
            key=lambda f: float(f.get("students_per_classroom") or 0.0),
            reverse=True,
        )[:1]
        for sc in schools:
            candidates.append(
                {
                    "id": f"roi-edu-{sc['id']}",
                    "domain": "education",
                    "domain_label": "Eğitim",
                    "title": f"{sc['name']} Bölgesi 24 Derslikli Yeni Kampüs",
                    "action_detail": "Sınıf mevcudunu -5.2 öğrenci azaltır, servis yoğunluğunu düşürür.",
                    "district_slug": sc.get("district_slug", ""),
                    "lng": float(sc["lng"]),
                    "lat": float(sc["lat"]),
                    "cost_m_tl": 58.0,
                    "protected_population": 28_500,
                    "risk_reduction_pts": 8.0,
                    "domain_deltas": {"education": -18.0, "traffic": -3.0},
                }
            )

    return candidates


def optimize_municipal_budget(
    runtime: CityRuntime,
    *,
    budget_m_tl: float = 150.0,
    focus: str = "balanced",
    baseline_domain_scores: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Select the highest-ROI municipal investments fitting within `budget_m_tl`."""
    budget = max(30.0, min(600.0, float(budget_m_tl)))
    focus_norm = (focus or "balanced").strip().lower()

    candidates = _build_candidate_projects(runtime)
    for c in candidates:
        focus_mult = 1.55 if (focus_norm != "balanced" and c["domain"] == focus_norm) else 1.0
        # Weighted marginal impact per Million TL
        raw_benefit = (c["protected_population"] / 4000.0) + (c["risk_reduction_pts"] * 1.4)
        c["roi_score"] = round((raw_benefit * focus_mult) / max(1.0, c["cost_m_tl"]) * 10.0, 2)

    candidates.sort(key=lambda c: c["roi_score"], reverse=True)

    selected: list[dict[str, Any]] = []
    remaining = budget
    for c in candidates:
        if c["cost_m_tl"] <= remaining:
            selected.append({**c, "selected": True})
            remaining = round(remaining - c["cost_m_tl"], 1)

    # Baseline 5-domain risk scores (use live cascade scores, or realistic stressed baseline if 0)
    domains = ("water", "traffic", "energy", "health", "education")
    before_scores: dict[str, float] = {}
    for d in domains:
        live_val = float((baseline_domain_scores or {}).get(d, 0.0))
        before_scores[d] = round(max(36.0, live_val), 1)

    after_scores = dict(before_scores)
    for proj in selected:
        for d, delta in (proj.get("domain_deltas") or {}).items():
            if d in after_scores:
                after_scores[d] = round(max(8.0, after_scores[d] + float(delta)), 1)

    before_overall = round(sum(before_scores.values()) / len(domains), 1)
    after_overall = round(sum(after_scores.values()) / len(domains), 1)
    total_protected = sum(int(p["protected_population"]) for p in selected)
    budget_used = round(budget - remaining, 1)

    return {
        "city": runtime.city_slug,
        "budget_m_tl": budget,
        "focus": focus_norm,
        "selected_projects": selected,
        "alternative_projects": [
            {**c, "selected": False}
            for c in candidates
            if c["id"] not in {p["id"] for p in selected}
        ][:4],
        "before_scores": before_scores,
        "after_scores": after_scores,
        "summary": {
            "selected_count": len(selected),
            "budget_used_m_tl": budget_used,
            "budget_remaining_m_tl": remaining,
            "total_protected_population": total_protected,
            "before_overall_risk": before_overall,
            "after_overall_risk": after_overall,
            "risk_drop_pts": round(max(0.0, before_overall - after_overall), 1),
            "people_per_m_tl": int(round(total_protected / max(1.0, budget_used))),
        },
    }

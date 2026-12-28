"""Pure 3D Deck.gl cross-domain cascade arc generator (city-branded, zero IO)."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from app.cities.base import CityPack
from app.core.spatial.geo_math import haversine_km, midpoint
from app.core.text import finite_float


def _fallback_coords(city_pack: CityPack | None) -> tuple[float, float]:
    if city_pack is not None:
        return (round(float(city_pack.camera.lng), 6), round(float(city_pack.camera.lat), 6))
    return (0.0, 0.0)


def _nearest_entity(
    origin_lng: float,
    origin_lat: float,
    origin_district: str | None,
    candidates: Sequence[Mapping[str, Any]],
) -> Mapping[str, Any] | None:
    if not candidates:
        return None
    same_dist = [c for c in candidates if origin_district and c.get("district_slug") == origin_district]
    pool = same_dist if same_dist else candidates
    return min(
        pool,
        key=lambda c: haversine_km((origin_lng, origin_lat), (float(c["lng"]), float(c["lat"]))),
    )


def _normalize_target_pools(
    signals: Mapping[str, Any],
    water_aff_facilities: Sequence[Mapping[str, Any]],
    energy_aff_facilities: Sequence[Mapping[str, Any]],
    fb: tuple[float, float],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    fb_lng, fb_lat = fb
    water_points: list[dict[str, Any]] = [
        {
            "label": v["name"],
            "district_slug": v.get("district_slug"),
            "lng": round(finite_float(v.get("lng"), fb_lng), 6),
            "lat": round(finite_float(v.get("lat"), fb_lat), 6),
            "kind": "valve",
            "status": v.get("status"),
        }
        for v in signals.get("restricted_valves") or ()
    ]
    for burst in signals.get("burst_pipes") or ():
        mlng, mlat = midpoint(burst.get("coordinates"), fb)
        water_points.append(
            {
                "label": f"{burst['name']} (Patlak)",
                "district_slug": burst.get("district_slug"),
                "lng": mlng,
                "lat": mlat,
                "kind": "burst",
                "status": "burst",
            }
        )

    traffic_points: list[dict[str, Any]] = [
        {
            "label": inc["road_name"],
            "district_slug": inc.get("district_slug"),
            "lng": round(finite_float(inc.get("lng"), fb_lng), 6),
            "lat": round(finite_float(inc.get("lat"), fb_lat), 6),
            "displaced_vph": inc.get("displaced_vph", 0),
        }
        for inc in signals.get("active_incidents") or ()
    ]
    if not traffic_points:
        for gs in list(signals.get("gridlocked_streets") or ())[:4]:
            traffic_points.append(
                {
                    "label": gs["road_name"],
                    "district_slug": gs.get("district_slug"),
                    "lng": round(finite_float(gs.get("lng"), fb_lng), 6),
                    "lat": round(finite_float(gs.get("lat"), fb_lat), 6),
                    "displaced_vph": gs.get("diverted_added_vph", 0),
                }
            )

    health_points: list[dict[str, Any]] = []
    seen_hids: set[str] = set()
    for hosp in list(signals.get("diverting_hospitals") or ()) + list(signals.get("surged_hospitals") or ()):
        hid = str(hosp.get("id", ""))
        if hid in seen_hids:
            continue
        seen_hids.add(hid)
        health_points.append(
            {
                "label": hosp.get("short_name") or hosp.get("name"),
                "district_slug": hosp.get("district_slug"),
                "lng": round(finite_float(hosp.get("lng"), fb_lng), 6),
                "lat": round(finite_float(hosp.get("lat"), fb_lat), 6),
                "er_occupancy_pct": hosp.get("er_occupancy_pct", 0.0),
            }
        )

    edu_points: list[dict[str, Any]] = [
        {
            "label": fac["name"],
            "district_slug": fac.get("district_slug"),
            "lng": round(finite_float(fac.get("lng"), fb_lng), 6),
            "lat": round(finite_float(fac.get("lat"), fb_lat), 6),
            "reason": "Altyapı kesintisi kampüsü etkiledi",
        }
        for fac in list(water_aff_facilities) + list(energy_aff_facilities)
        if fac.get("domain") == "education"
    ]
    for zone in list(signals.get("relevant_school_zones") or ())[:6]:
        edu_points.append(
            {
                "label": zone.get("short_name") or zone.get("name"),
                "district_slug": zone.get("district_slug"),
                "lng": round(finite_float(zone.get("lng"), fb_lng), 6),
                "lat": round(finite_float(zone.get("lat"), fb_lat), 6),
                "reason": (
                    f"{zone.get('active_shuttle_buses', 0)} okul servisi "
                    f"(+%{float(zone.get('congestion_added_pct') or 0):.0f} yoğunluk)"
                ),
            }
        )
    return water_points, traffic_points, health_points, edu_points


def build_cascade_links(
    *,
    signals: Mapping[str, Any],
    water_aff_facilities: Sequence[Mapping[str, Any]],
    energy_aff_facilities: Sequence[Mapping[str, Any]],
    city_pack: CityPack | None,
) -> list[dict[str, Any]]:
    """Build ordered, deduplicated 3D cascade arcs across all 5 infrastructure domains."""
    fb = _fallback_coords(city_pack)
    fb_lng, fb_lat = fb
    water_agency = (city_pack.branding.get("water_agency") if city_pack else None) or "Su İdaresi"

    water_points, traffic_points, health_points, edu_points = _normalize_target_pools(
        signals, water_aff_facilities, energy_aff_facilities, fb
    )
    faulted_energy = list(signals.get("faulted_energy_nodes") or ())
    overloaded_energy = list(signals.get("overloaded_energy_nodes") or ())
    energy_sources = faulted_energy if faulted_energy else overloaded_energy[:2]

    links: list[dict[str, Any]] = []
    seen_keys: set[tuple[str, str, str, str]] = set()
    step_counter = 0

    def add_link(
        offset_min: int, from_dom: str, to_dom: str, from_lbl: str, to_lbl: str,
        desc: str, severity: str, from_lng: Any, from_lat: Any, to_lng: Any, to_lat: Any,
    ) -> None:
        nonlocal step_counter
        flng = round(finite_float(from_lng, fb_lng), 6)
        flat = round(finite_float(from_lat, fb_lat), 6)
        tlng = round(finite_float(to_lng, fb_lng + 0.005), 6)
        tlat = round(finite_float(to_lat, fb_lat + 0.002), 6)
        if abs(flng - tlng) < 1e-5 and abs(flat - tlat) < 1e-5:
            return
        dedup = (from_dom, to_dom, from_lbl, to_lbl)
        if dedup in seen_keys:
            return
        seen_keys.add(dedup)
        step_counter += 1
        links.append(
            {
                "id": f"cl_{step_counter}_{from_dom}_{to_dom}",
                "step_order": step_counter,
                "time_offset_min": int(offset_min),
                "from_domain": from_dom,
                "to_domain": to_dom,
                "from_label": from_lbl,
                "to_label": to_lbl,
                "description": desc,
                "severity": severity,
                "from_lng": flng,
                "from_lat": flat,
                "to_lng": tlng,
                "to_lat": tlat,
            }
        )

    # 1. Energy -> Water & 2. Energy -> Traffic
    for en in energy_sources[:3]:
        en_lng, en_lat = round(finite_float(en.get("lng"), fb_lng), 6), round(finite_float(en.get("lat"), fb_lat), 6)
        target_w = _nearest_entity(en_lng, en_lat, en.get("district_slug"), water_points)
        if target_w:
            add_link(
                3, "energy", "water", en["name"], target_w["label"],
                f"Enerji kesintisi {water_agency} terfi/vana basıncında düşüşe yol açtı",
                "critical", en_lng, en_lat, target_w["lng"], target_w["lat"],
            )
        target_t = _nearest_entity(en_lng, en_lat, en.get("district_slug"), traffic_points)
        if target_t:
            add_link(
                4, "energy", "traffic", en["name"], target_t["label"],
                "Sinyalizasyon kesintisi ana arterde trafik kilitlenmesini tetikledi",
                "critical", en_lng, en_lat, target_t["lng"], target_t["lat"],
            )

    # 3. Energy -> Health (backup generators)
    for gh in list(signals.get("gen_hospitals") or ())[:3]:
        gh_lng, gh_lat = round(finite_float(gh.get("lng"), fb_lng), 6), round(finite_float(gh.get("lat"), fb_lat), 6)
        src_e = _nearest_entity(gh_lng, gh_lat, gh.get("district_slug"), energy_sources)
        if src_e:
            add_link(
                5, "energy", "health", src_e["name"], gh["name"],
                "Şebeke kesintisi nedeniyle hastane acil jeneratör moduna geçti",
                "critical", src_e.get("lng"), src_e.get("lat"), gh_lng, gh_lat,
            )

    # 4. Water -> Traffic
    for wp in water_points[:3]:
        target_t = _nearest_entity(wp["lng"], wp["lat"], wp.get("district_slug"), traffic_points)
        if target_t:
            desc = (
                "Ana isale boru patlağı ve su baskını nedeniyle arter trafiğe kapandı"
                if wp["kind"] == "burst"
                else f"{water_agency} isale müdahalesi ve su basıncı kaybı ana koridoru etkiledi"
            )
            add_link(
                3 if not energy_sources else 6, "water", "traffic", wp["label"], target_t["label"],
                desc, "critical", wp["lng"], wp["lat"], target_t["lng"], target_t["lat"],
            )

    # 5. Water -> Health
    water_hospitals = [
        f for f in water_aff_facilities if f.get("domain") == "health" or "hospital" in str(f.get("facility_type", ""))
    ]
    for wh in water_hospitals[:3]:
        wh_lng, wh_lat = round(finite_float(wh.get("lng"), fb_lng), 6), round(finite_float(wh.get("lat"), fb_lat), 6)
        src_w = _nearest_entity(wh_lng, wh_lat, wh.get("district_slug"), water_points)
        if src_w:
            add_link(
                6, "water", "health", src_w["label"], wh["name"],
                f"Hastane su hattında basınç düşüşü ({wh.get('pressure_bar', 0.0)} bar) — yedek depo devrede",
                "high", src_w["lng"], src_w["lat"], wh_lng, wh_lat,
            )

    # 6. Traffic -> Health & 7. Health -> Health
    active_iso = signals.get("active_iso")
    for tp in traffic_points[:3]:
        target_h = _nearest_entity(tp["lng"], tp["lat"], tp.get("district_slug"), health_points)
        if target_h:
            add_link(
                8, "traffic", "health", tp["label"], target_h["label"],
                "Arter kapanması 112 ambulans erişimini uzattı ve acil servis yükünü artırdı",
                "critical", tp["lng"], tp["lat"], target_h["lng"], target_h["lat"],
            )
        elif active_iso and active_iso.get("origin"):
            orig = active_iso["origin"]
            add_link(
                8, "traffic", "health", tp["label"], orig.get("origin_name") or "112 Olay Noktası",
                "Trafik sıkışıklığı 5/10/15 dk 112 ambulans erişim alanını daralttı",
                "high", tp["lng"], tp["lat"], orig.get("lng"), orig.get("lat"),
            )

    for arc in list(signals.get("diversion_arcs") or ())[:3]:
        add_link(
            10, "health", "health", arc["from_name"], arc["to_name"],
            f"Acil servis taşması nedeniyle {arc['diverted_patients']} hasta sevk edildi ({arc['eta_min']} dk)",
            "critical", arc["from_lng"], arc["from_lat"], arc["to_lng"], arc["to_lat"],
        )

    # 8. Traffic / Energy / Water -> Education
    for tp in traffic_points[:2]:
        target_ed = _nearest_entity(tp["lng"], tp["lat"], tp.get("district_slug"), edu_points)
        if target_ed:
            add_link(
                12, "traffic", "education", tp["label"], target_ed["label"],
                f"Ana arter tıkanıklığı okul servis koridorlarını sıkıştırdı ({target_ed['reason']})",
                "high", tp["lng"], tp["lat"], target_ed["lng"], target_ed["lat"],
            )

    if not any(lk["to_domain"] == "education" for lk in links) and edu_points:
        primary_src, src_dom = (energy_sources[0], "energy") if energy_sources else (
            (water_points[0], "water") if water_points else (None, "water")
        )
        if primary_src:
            p_lng, p_lat = round(finite_float(primary_src.get("lng"), fb_lng), 6), round(finite_float(primary_src.get("lat"), fb_lat), 6)
            target_ed = _nearest_entity(p_lng, p_lat, primary_src.get("district_slug"), edu_points)
            if target_ed:
                add_link(
                    12, src_dom, "education",
                    primary_src.get("name") or primary_src.get("label") or "Altyapı Düğümü",
                    target_ed["label"], target_ed["reason"], "high",
                    p_lng, p_lat, target_ed["lng"], target_ed["lat"],
                )

    links.sort(key=lambda item: (item["time_offset_min"], item["step_order"]))
    for idx, lk in enumerate(links, start=1):
        lk["step_order"] = idx
    return links

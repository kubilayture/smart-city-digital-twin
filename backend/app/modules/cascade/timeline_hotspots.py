"""Pure chronological crisis timeline and unified 3D hotspot builders (zero IO)."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from app.cities.base import CityPack
from app.core.spatial.geo_math import midpoint
from app.core.text import finite_float, format_tr_int, normalize_tr
from app.modules.cascade.schemas import CascadePresetSpec

DEFAULT_TIMELINE_ORDER: tuple[str, ...] = ("energy", "water", "traffic", "health", "education")
TIME_SLOTS_MIN: tuple[int, ...] = (0, 3, 6, 10, 12)


def resolve_fallback_coords(
    city_pack: CityPack | None,
    active_spec: CascadePresetSpec | None = None,
) -> tuple[float, float]:
    """Resolve city-aware fallback `(lng, lat)` from preset camera, pilot district, or city camera."""
    if active_spec is not None:
        cam = active_spec.camera
        if cam.get("lng") is not None and cam.get("lat") is not None:
            return (round(float(cam["lng"]), 6), round(float(cam["lat"]), 6))
        if city_pack is not None:
            for pilot in city_pack.pilots:
                if pilot.slug == active_spec.district_focus:
                    return (round(float(pilot.camera.lng), 6), round(float(pilot.camera.lat), 6))
    if city_pack is not None:
        return (round(float(city_pack.camera.lng), 6), round(float(city_pack.camera.lat), 6))
    return (0.0, 0.0)


def _timeline_domain_order(active_spec: CascadePresetSpec | None) -> tuple[str, ...]:
    if active_spec is None:
        return DEFAULT_TIMELINE_ORDER
    if active_spec.timeline_order:
        ordered = [d for d in active_spec.timeline_order if d in DEFAULT_TIMELINE_ORDER]
        for dom in DEFAULT_TIMELINE_ORDER:
            if dom not in ordered:
                ordered.append(dom)
        return tuple(ordered)
    if active_spec.domains_involved:
        ordered = [d for d in active_spec.domains_involved if d in DEFAULT_TIMELINE_ORDER]
        for dom in DEFAULT_TIMELINE_ORDER:
            if dom not in ordered:
                ordered.append(dom)
        return tuple(ordered)
    return DEFAULT_TIMELINE_ORDER


def build_timeline(
    *,
    domain_impacts: Mapping[str, Mapping[str, Any]],
    signals: Mapping[str, Any],
    active_spec: CascadePresetSpec | None,
    city_pack: CityPack | None,
) -> list[dict[str, Any]]:
    """Build chronological crisis cascade timeline (`T+00 dk` .. `T+12 dk`)."""
    fb_lng, fb_lat = resolve_fallback_coords(city_pack, active_spec)
    faulted_energy = list(signals.get("faulted_energy_nodes") or ())
    restricted_valves = list(signals.get("restricted_valves") or ())
    burst_pipes = list(signals.get("burst_pipes") or ())
    active_incidents = list(signals.get("active_incidents") or ())
    surged_hospitals = list(signals.get("surged_hospitals") or ())
    diverting_hospitals = list(signals.get("diverting_hospitals") or ())
    diversion_arcs = list(signals.get("diversion_arcs") or ())
    school_zones = list(signals.get("relevant_school_zones") or ())
    rush_mode = str(signals.get("rush_mode") or "normal")
    active_iso = signals.get("active_iso")

    entries: list[dict[str, Any]] = []
    for dom in _timeline_domain_order(active_spec):
        impact = domain_impacts[dom]
        is_active = float(impact["risk_score"]) >= 25.0
        if dom == "energy" and faulted_energy:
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

        lng, lat = fb_lng, fb_lat
        title = f"{impact['label']} Etkilendi"
        detail = str(impact["headline"])

        if dom == "energy" and faulted_energy:
            n0 = faulted_energy[0]
            lng, lat = round(finite_float(n0.get("lng"), lng), 6), round(finite_float(n0.get("lat"), lat), 6)
            title = f"{n0['name']} Devre Dışı"
            if len(faulted_energy) > 1:
                title += f" (+{len(faulted_energy) - 1} trafo)"
        elif dom == "water" and (burst_pipes or restricted_valves):
            if burst_pipes:
                b0 = burst_pipes[0]
                lng, lat = midpoint(b0.get("coordinates"), (lng, lat))
                title = f"{b0['name']} Patlağı"
            else:
                v0 = restricted_valves[0]
                lng, lat = round(finite_float(v0.get("lng"), lng), 6), round(finite_float(v0.get("lat"), lat), 6)
                title = f"{v0['name']} Müdahalesi"
        elif dom == "traffic" and active_incidents:
            i0 = active_incidents[0]
            lng, lat = round(finite_float(i0.get("lng"), lng), 6), round(finite_float(i0.get("lat"), lat), 6)
            title = f"{i0['road_name']} Kapandı/Tıkandı"
            if len(active_incidents) > 1:
                title += f" (+{len(active_incidents) - 1} arter)"
        elif dom == "health":
            if diverting_hospitals:
                h0 = diverting_hospitals[0]
                lng, lat = round(finite_float(h0.get("lng"), lng), 6), round(finite_float(h0.get("lat"), lat), 6)
                title = f"{h0['short_name']} Acil Sevk Modu"
                if diversion_arcs:
                    detail = (
                        f"{sum(int(a['diverted_patients']) for a in diversion_arcs)} acil hasta "
                        f"{len(diversion_arcs)} hedef hastaneye sevk ediliyor"
                    )
            elif surged_hospitals:
                h0 = surged_hospitals[0]
                lng, lat = round(finite_float(h0.get("lng"), lng), 6), round(finite_float(h0.get("lat"), lat), 6)
                title = f"{h0['short_name']} Acil Hasta Artışı"
            elif active_iso and active_iso.get("origin"):
                orig = active_iso["origin"]
                lng = round(finite_float(orig.get("lng"), lng), 6)
                lat = round(finite_float(orig.get("lat"), lat), 6)
                title = f"112 İzokron Daralması ({orig.get('origin_name')})"
        elif dom == "education" and school_zones:
            z0 = school_zones[0]
            lng, lat = round(finite_float(z0.get("lng"), lng), 6), round(finite_float(z0.get("lat"), lat), 6)
            mode_label = "Sabah Giriş" if rush_mode == "morning_dropoff" else "Akşam Çıkış"
            title = f"Okul Servis Yoğunluğu ({mode_label})"

        slot_idx = len(entries)
        offset_min = TIME_SLOTS_MIN[slot_idx] if slot_idx < len(TIME_SLOTS_MIN) else (slot_idx * 3)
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


def build_hotspots(
    *,
    signals: Mapping[str, Any],
    energy_aff_nhs: Sequence[Mapping[str, Any]],
    water_aff_facilities: Sequence[Mapping[str, Any]],
    energy_aff_facilities: Sequence[Mapping[str, Any]],
    city_pack: CityPack | None,
) -> list[dict[str, Any]]:
    """Build unified 3D command-map hotspots across all 5 active domains."""
    fb = resolve_fallback_coords(city_pack)
    fb_lng, fb_lat = fb
    hotspots: list[dict[str, Any]] = []
    seen_ids: set[str] = set()

    def push(
        hid: str, domain: str, label: str, detail: str, severity: str, radius_m: int, lng: Any, lat: Any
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
                "lng": round(finite_float(lng, fb_lng), 6),
                "lat": round(finite_float(lat, fb_lat), 6),
            }
        )

    for n in signals.get("faulted_energy_nodes") or ():
        push(
            f"hs_e_{str(n['id'])[:10]}", "energy", n["name"],
            f"154/34.5 kV arıza · {n.get('shed_mw', 0)} MW kesinti", "critical", 520, n.get("lng"), n.get("lat"),
        )
    for n in list(signals.get("overloaded_energy_nodes") or ())[:4]:
        push(
            f"hs_eo_{str(n['id'])[:10]}", "energy", n["name"],
            f"Aşırı yüklenme: %{float(n.get('utilization_pct') or 0):.1f}", "high", 360, n.get("lng"), n.get("lat"),
        )
    for nh in [x for x in energy_aff_nhs if x.get("impact_level") == "blackout"][:4]:
        push(
            f"hs_eb_{nh['district_slug']}_{normalize_tr(str(nh['name']))[:12]}", "energy",
            f"{nh['name']} Enerji Kesintisi",
            f"{format_tr_int(nh.get('affected_population', 0))} kişi · {nh.get('shed_mw', 0)} MW",
            "high", 340, nh.get("lng"), nh.get("lat"),
        )

    for v in signals.get("restricted_valves") or ():
        is_closed = v.get("status") == "closed"
        pct = int(round(float(v.get("open_ratio") or 0) * 100))
        push(
            f"hs_wv_{str(v['id'])[:10]}", "water", v["name"],
            "Ana vana kapalı (0 bar)" if is_closed else f"Vana kısıldı (%{pct})",
            "critical" if is_closed else "high", 400, v.get("lng"), v.get("lat"),
        )
    for b in signals.get("burst_pipes") or ():
        mlng, mlat = midpoint(b.get("coordinates"), fb)
        push(
            f"hs_wb_{str(b['id'])[:10]}", "water", f"{b['name']} (Boru Patlağı)",
            f"Ø{b.get('diameter_mm', 400)} mm hat patlağı · {b.get('neighborhood', '')}",
            "critical", 460, mlng, mlat,
        )

    for inc in signals.get("active_incidents") or ():
        push(
            f"hs_ti_{str(inc['edge_id'])[:10]}", "traffic", inc["road_name"],
            f"{str(inc['incident_type']).upper()} · {format_tr_int(inc.get('displaced_vph', 0))} araç/s yönlendirildi",
            "critical" if inc.get("incident_type") == "closure" else "high", 430, inc.get("lng"), inc.get("lat"),
        )
    for gs in list(signals.get("gridlocked_streets") or ())[:4]:
        push(
            f"hs_tg_{str(gs['edge_id'])[:10]}", "traffic", gs["road_name"],
            f"Kilitlenme (V/C {float(gs.get('vc_ratio') or 0):.2f} · {float(gs.get('current_speed_kmh') or 0):.1f} km/s)",
            "high", 280, gs.get("lng"), gs.get("lat"),
        )

    for h in (
        list(signals.get("diverting_hospitals") or ())
        + list(signals.get("critical_hospitals") or ())
        + list(signals.get("surged_hospitals") or ())
    ):
        push(
            f"hs_h_{str(h['id'])[:10]}", "health", h.get("short_name") or h["name"],
            f"Acil %{float(h.get('er_occupancy_pct') or 0):.1f} · +{h.get('surge_patients', 0)} hasta · {h.get('diverted_out', 0)} sevk",
            "critical" if h.get("status") == "diverting" else "high", 440, h.get("lng"), h.get("lat"),
        )
    active_iso = signals.get("active_iso")
    if active_iso and active_iso.get("origin"):
        orig = active_iso["origin"]
        push(
            "hs_h_iso_origin", "health", orig.get("origin_name") or "112 Olay Noktası",
            f"112 Ambulans hızı: {active_iso.get('ambulance_speed_kmh', 0)} km/s",
            "high", 360, orig.get("lng"), orig.get("lat"),
        )

    for z in list(signals.get("relevant_school_zones") or ())[:5]:
        push(
            f"hs_ed_{z['id']}", "education", z.get("short_name") or z["name"],
            f"{z.get('active_shuttle_buses', 0)} servis · +%{float(z.get('congestion_added_pct') or 0):.1f} yoğunluk",
            "high" if z.get("severity") == "critical" else "elevated", int(z.get("radius_m") or 360),
            z.get("lng"), z.get("lat"),
        )
    for fac in list(water_aff_facilities) + list(energy_aff_facilities):
        if fac.get("domain") == "education":
            push(
                f"hs_edf_{str(fac['id'])[:10]}", "education", fac["name"],
                f"Altyapı kesintisi ({fac.get('impact_level', 'affected')})",
                "high", 300, fac.get("lng"), fac.get("lat"),
            )
    return hotspots

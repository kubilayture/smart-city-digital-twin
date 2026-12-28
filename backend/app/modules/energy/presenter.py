"""Pure serialization and district projection for Energy Power Grid state."""

from __future__ import annotations

from collections.abc import Mapping
from collections.abc import Set as AbstractSet
from typing import Any

from app.cities.registry import city_registry
from app.core.text import finite_float
from app.modules.energy.schemas import DEFAULT_GENERATION_MIX, EnergyLoadFlowResult, EnergyTopology

_IMPACT_SEVERITY_RANK = {"blackout": 0, "overload": 1, "backup_powered": 2}


def _round_finite(val: Any, fallback: float) -> float:
    return round(finite_float(val, fallback), 6)


def _build_summary(
    nodes_out: list[dict[str, Any]],
    affected_neighborhoods: list[dict[str, Any]],
    affected_facilities: list[dict[str, Any]],
    transfers_out: list[dict[str, Any]],
) -> dict[str, Any]:
    total_subs = total_trs = faulted = overloaded = backup_powered = 0
    total_load_mw = total_cap_mw = total_shed_mw = 0.0
    active_sub_utils: list[float] = []

    for n in nodes_out:
        st = n["status"]
        if n["node_type"] == "main_substation":
            total_subs += 1
            total_cap_mw += float(n["capacity_mva"])
            if st != "fault":
                total_load_mw += float(n["current_load_mw"])
                active_sub_utils.append(float(n["utilization_pct"]))
        else:
            total_trs += 1
            total_shed_mw += float(n["shed_mw"])

        if st == "fault":
            faulted += 1
        elif st == "overload":
            overloaded += 1
        elif st == "backup_powered":
            backup_powered += 1

    hospitals = sum(
        1 for f in affected_facilities if f["domain"] == "health" or "hospital" in str(f["facility_type"])
    )
    schools = sum(
        1
        for f in affected_facilities
        if f["domain"] == "education" or f["facility_type"] in ("high_school", "university", "school")
    )
    avg_util = round(sum(active_sub_utils) / len(active_sub_utils), 1) if active_sub_utils else 0.0

    return {
        "total_nodes": len(nodes_out), "total_substations": total_subs, "total_transformers": total_trs,
        "faulted_count": faulted, "overloaded_count": overloaded,
        "blackout_neighborhoods_count": sum(1 for nh in affected_neighborhoods if nh["impact_level"] == "blackout"),
        "backup_powered_count": backup_powered,
        "affected_population": sum(int(nh["affected_population"]) for nh in affected_neighborhoods),
        "shed_mw": round(total_shed_mw, 1), "total_load_mw": round(total_load_mw, 1),
        "total_capacity_mw": round(total_cap_mw, 1), "avg_utilization_pct": avg_util,
        "affected_hospitals_count": hospitals, "affected_schools_count": schools,
        "active_transfers_count": len(transfers_out),
    }


def _enrich_generation_mix(city_slug: str, total_load_mw: float, load_multiplier: float) -> list[dict[str, Any]]:
    pack = city_registry.get(city_slug)
    base_mix = pack.generation_mix or list(DEFAULT_GENERATION_MIX)
    city_base_mw = float(pack.demo_presets.get("energy_base_mw") or pack.resolve_kpi_profile().default_mw)
    mix_total_mw = max(total_load_mw, city_base_mw * load_multiplier)
    return [
        {**item, "mw": round(mix_total_mw * float(item.get("share_pct", 0.0)) / 100.0, 1)}
        for item in base_mix
    ]


def _serialize_nodes(
    topology: EnergyTopology,
    load_flow: EnergyLoadFlowResult,
    tripped_nodes: AbstractSet[str],
    fb_lng: float,
    fb_lat: float,
) -> tuple[list[dict[str, Any]], dict[tuple[str, str], list[str]]]:
    graph = topology.graph
    nodes_out: list[dict[str, Any]] = []
    transformers_by_nh: dict[tuple[str, str], list[str]] = {}

    for nid, data in graph.nodes(data=True):
        d_slug = data["district_slug"]
        status, load, util = load_flow.node_status[nid], load_flow.node_load_mw[nid], load_flow.node_util_pct[nid]
        is_faulted = nid in tripped_nodes

        if data["node_type"] != "main_substation":
            for nh_name in data["served_neighborhoods"]:
                transformers_by_nh.setdefault((d_slug, nh_name), []).append(nid)

        p_id = load_flow.transformer_powered_by.get(nid)
        p_name = graph.nodes[p_id]["name"] if p_id and p_id in graph else None
        props = {
            **data["properties"], "utilization_pct": util, "current_load_mw": load,
            "powered_by_substation_id": p_id, "powered_by_substation_name": p_name, "is_faulted": is_faulted,
        }
        nodes_out.append(
            {
                "id": nid, "code": data["code"], "name": data["name"], "node_type": data["node_type"],
                "district_slug": d_slug, "neighborhood": data["neighborhood"],
                "served_neighborhoods": data["served_neighborhoods"], "voltage_kv": data["voltage_kv"],
                "capacity_mva": float(data["capacity_mva"]), "base_load_mw": data["base_load_mw"],
                "current_load_mw": load, "demand_mw": load_flow.transformer_demand_mw.get(nid, load),
                "shed_mw": round(load_flow.transformer_shed_mw.get(nid, 0.0), 2),
                "utilization_pct": util, "served_customers": data["served_customers"],
                "nearby_water_nodes": data["nearby_water_nodes"], "operator": data["operator"],
                "powered_by_substation_id": p_id, "powered_by_substation_name": p_name,
                "faulted": is_faulted, "status": status,
                "lng": _round_finite(data["lng"], fb_lng), "lat": _round_finite(data["lat"], fb_lat),
                "properties": props,
            }
        )

    nodes_out.sort(key=lambda n: (0 if n["node_type"] == "main_substation" else 1, n["district_slug"], n["name"]))
    return nodes_out, transformers_by_nh


def _aggregate_neighborhoods(
    topology: EnergyTopology,
    load_flow: EnergyLoadFlowResult,
    transformers_by_nh: dict[tuple[str, str], list[str]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    graph = topology.graph
    affected_nhs: list[dict[str, Any]] = []
    geojson_features: list[dict[str, Any]] = []

    for nh_key in sorted(transformers_by_nh.keys()):
        d_slug, nh_name = nh_key
        t_ids = transformers_by_nh[nh_key]
        statuses = [load_flow.node_status[tid] for tid in t_ids]
        if any(st in ("fault", "blackout") for st in statuses):
            impact_level = "blackout"
        elif any(st == "backup_powered" for st in statuses):
            impact_level = "backup_powered"
        elif any(st == "overload" for st in statuses):
            impact_level = "overload"
        else:
            continue

        nh_meta = topology.neighborhoods.get(nh_key)
        first_tr = graph.nodes[t_ids[0]]
        nh_lng = _round_finite(nh_meta["lng"] if nh_meta else first_tr["lng"], first_tr["lng"])
        nh_lat = _round_finite(nh_meta["lat"] if nh_meta else first_tr["lat"], first_tr["lat"])
        total_pop = int(nh_meta["population"]) if nh_meta else 15000

        nh_shed_mw = round(
            sum(
                load_flow.transformer_shed_mw.get(tid, 0.0) / max(1, len(graph.nodes[tid]["served_neighborhoods"]))
                for tid in t_ids if load_flow.transformer_shed_mw.get(tid, 0.0) > 0.0
            ),
            2,
        )
        affected_pop = (
            total_pop if impact_level == "blackout"
            else (int(round(total_pop * 0.30)) if impact_level == "overload" else 0)
        )
        geom = nh_meta["geometry"] if nh_meta else None
        max_util = max((load_flow.node_util_pct.get(tid, 0.0) for tid in t_ids), default=0.0)
        affected_nhs.append({
            "name": nh_name, "district_slug": d_slug, "impact_level": impact_level,
            "affected_population": affected_pop, "total_population": total_pop,
            "shed_mw": nh_shed_mw, "utilization_pct": max_util, "transformer_ids": t_ids,
            "lng": nh_lng, "lat": nh_lat, "geometry": geom,
        })
        if geom is not None:
            geojson_features.append({
                "type": "Feature", "geometry": geom,
                "properties": {
                    "name": nh_name, "district_slug": d_slug, "impact_level": impact_level,
                    "affected_population": affected_pop, "total_population": total_pop,
                    "shed_mw": nh_shed_mw, "lng": nh_lng, "lat": nh_lat,
                },
            })

    affected_nhs.sort(
        key=lambda x: (_IMPACT_SEVERITY_RANK.get(x["impact_level"], 3), -x["affected_population"], x["name"])
    )
    return affected_nhs, geojson_features


def present_energy_state(
    topology: EnergyTopology,
    load_flow: EnergyLoadFlowResult,
    tripped_nodes: AbstractSet[str],
) -> dict[str, Any]:
    """Serialize full-city electrical grid state into the API network payload."""
    pack = city_registry.get(topology.city_slug)
    fb_lng, fb_lat = float(pack.camera.lng), float(pack.camera.lat)

    nodes_out, transformers_by_nh = _serialize_nodes(topology, load_flow, tripped_nodes, fb_lng, fb_lat)

    edges_out: list[dict[str, Any]] = []
    for _, _, e_data in topology.graph.edges(data=True):
        eid = e_data["id"]
        cap = max(float(e_data["capacity_mva"]), 1.0)
        flow_mw = load_flow.edge_flow_mw.get(eid, 0.0)
        edges_out.append(
            {
                "id": eid, "code": e_data["code"], "name": e_data["name"], "edge_type": e_data["edge_type"],
                "source_node_id": e_data["source_node_id"], "target_node_id": e_data["target_node_id"],
                "district_slug": e_data["district_slug"],
                "neighborhood": str(e_data.get("neighborhood") or e_data.get("corridor") or ""),
                "voltage_kv": e_data["voltage_kv"], "capacity_mva": cap, "capacity_mw": cap,
                "flow_mw": flow_mw, "current_load_mw": flow_mw,
                "utilization_pct": load_flow.edge_util_pct.get(eid, 0.0),
                "corridor": e_data["corridor"], "status": load_flow.edge_status.get(eid, "normal"),
                "coordinates": e_data["coordinates"],
            }
        )

    affected_nhs, geojson_features = _aggregate_neighborhoods(topology, load_flow, transformers_by_nh)

    affected_facilities: list[dict[str, Any]] = []
    for fac in topology.facilities:
        tr_id = fac["energy_node_id"]
        tr_status = load_flow.node_status.get(tr_id, "normal")
        if tr_status not in ("fault", "blackout", "overload", "backup_powered"):
            continue
        is_outage = tr_status in ("fault", "blackout")
        affected_facilities.append(
            {
                "id": fac["id"], "name": fac["name"], "facility_type": fac["facility_type"],
                "domain": fac["domain"], "district_slug": fac["district_slug"],
                "neighborhood": fac["neighborhood"], "energy_node_id": tr_id,
                "energy_node_name": fac["energy_node_name"], "transformer_status": tr_status,
                "impact_level": "blackout" if is_outage else tr_status,
                "generator_active": bool(fac["is_hospital"] and is_outage),
                "lng": _round_finite(fac["lng"], fb_lng), "lat": _round_finite(fac["lat"], fb_lat),
            }
        )
    affected_facilities.sort(
        key=lambda f: (
            0 if f["generator_active"] else 1,
            _IMPACT_SEVERITY_RANK.get(f["impact_level"], 3),
            0 if f["domain"] == "health" else 1,
            f["name"],
        )
    )

    transfers_out = [
        {
            **x,
            "from_node_id": x["from_substation_id"], "from_name": x["from_substation_name"],
            "to_node_id": x["to_transformer_id"], "to_name": x["to_transformer_name"],
            "backup_utilization_pct": round(load_flow.node_util_pct.get(x["from_substation_id"], 0.0), 1),
        }
        for x in load_flow.active_transfers
    ]
    summary = _build_summary(nodes_out, affected_nhs, affected_facilities, transfers_out)

    return {
        "city": topology.city_slug, "district": "all",
        "load_multiplier": load_flow.load_multiplier, "auto_load_transfer": load_flow.auto_load_transfer,
        "nodes": nodes_out, "edges": edges_out, "load_transfers": transfers_out,
        "generation_mix": _enrich_generation_mix(topology.city_slug, summary["total_load_mw"], load_flow.load_multiplier),
        "affected_neighborhoods": affected_nhs,
        "affected_neighborhood_geojson": {"type": "FeatureCollection", "features": geojson_features},
        "affected_facilities": affected_facilities, "summary": summary,
    }


def filter_energy_state_for_district(
    full_state: dict[str, Any],
    district_slug: str,
    *,
    node_districts: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """Derive a single-district grid payload in O(N) from full city state."""
    target = (district_slug or "all").strip().lower()
    if target == "all":
        return dict(full_state)

    node_d_map = node_districts if node_districts is not None else {n["id"]: n["district_slug"] for n in full_state["nodes"]}
    nodes_out = [n for n in full_state["nodes"] if n["district_slug"] == target]
    transfers_out = [x for x in full_state["load_transfers"] if x["district_slug"] == target]
    active_transfer_eids = {x["edge_id"] for x in transfers_out}

    edges_out = [
        e for e in full_state["edges"]
        if e["district_slug"] == target
        or e["id"] in active_transfer_eids
        or (
            e["edge_type"] in ("hv_line", "backup_tie")
            and (node_d_map.get(e["source_node_id"]) == target or node_d_map.get(e["target_node_id"]) == target)
        )
    ]
    affected_nhs = [nh for nh in full_state["affected_neighborhoods"] if nh["district_slug"] == target]
    geojson_features = [
        feat for feat in full_state["affected_neighborhood_geojson"]["features"]
        if feat["properties"]["district_slug"] == target
    ]
    affected_facilities = [f for f in full_state["affected_facilities"] if f["district_slug"] == target]
    summary = _build_summary(nodes_out, affected_nhs, affected_facilities, transfers_out)

    return {
        "city": full_state["city"], "district": target,
        "load_multiplier": full_state["load_multiplier"], "auto_load_transfer": full_state["auto_load_transfer"],
        "nodes": nodes_out, "edges": edges_out, "load_transfers": transfers_out,
        "generation_mix": full_state["generation_mix"], "affected_neighborhoods": affected_nhs,
        "affected_neighborhood_geojson": {"type": "FeatureCollection", "features": geojson_features},
        "affected_facilities": affected_facilities, "summary": summary,
    }

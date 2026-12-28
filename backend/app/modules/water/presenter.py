"""Pure serialization and district projection for Water Digital Twin state."""

from __future__ import annotations

from collections.abc import Mapping
from collections.abc import Set as AbstractSet
from typing import Any

from app.modules.water.schemas import VALVE_NODE_TYPES, WaterHydraulicResult, WaterTopology

_STREET_SEVERITY_RANK = {"burst": 3, "no_water": 2, "low_pressure": 1}
_STREET_SORT_ORDER = {"burst": 0, "no_water": 1, "low_pressure": 2}


def _build_summary(
    nodes_out: list[dict[str, Any]],
    edges_out: list[dict[str, Any]],
    affected_neighborhoods: list[dict[str, Any]],
    affected_streets: list[dict[str, Any]],
    affected_facilities: list[dict[str, Any]],
    *,
    edge_losses: Mapping[str, float] | None = None,
    affected_edge_ids: AbstractSet[str] | None = None,
) -> dict[str, Any]:
    total_valves = closed_valves = throttled_valves = 0
    pressure_samples: list[float] = []
    for n in nodes_out:
        if n["node_type"] in VALVE_NODE_TYPES:
            total_valves += 1
            if n["status"] == "closed":
                closed_valves += 1
            elif n["status"] == "throttled":
                throttled_valves += 1
        else:
            pressure_samples.append(float(n["pressure_bar"]))

    burst_pipes = affected_pipes = 0
    flow_loss_ls = 0.0
    for e in edges_out:
        eid = e["id"]
        if e["status"] == "burst":
            burst_pipes += 1
        is_aff = (
            eid in affected_edge_ids
            if affected_edge_ids is not None
            else e["status"] in ("burst", "no_water", "low_pressure")
        )
        if is_aff:
            affected_pipes += 1
        if edge_losses is not None:
            flow_loss_ls += edge_losses.get(eid, 0.0)
        elif is_aff:
            flow_loss_ls += max(0.0, float(e["base_flow_ls"]) - float(e["flow_ls"]))

    hospitals = sum(
        1 for f in affected_facilities if f["domain"] == "health" or "hospital" in str(f["facility_type"])
    )
    schools = sum(
        1
        for f in affected_facilities
        if f["domain"] == "education" or f["facility_type"] in ("high_school", "university", "school")
    )
    avg_p = round(sum(pressure_samples) / len(pressure_samples), 2) if pressure_samples else 0.0

    return {
        "total_nodes": len(nodes_out),
        "total_pipes": len(edges_out),
        "total_valves": total_valves,
        "closed_valves": closed_valves,
        "throttled_valves": throttled_valves,
        "burst_pipes": burst_pipes,
        "affected_pipes": affected_pipes,
        "affected_neighborhoods_count": len(affected_neighborhoods),
        "affected_streets_count": len(affected_streets),
        "affected_population": sum(int(nh["affected_population"]) for nh in affected_neighborhoods),
        "affected_hospitals_count": hospitals,
        "affected_schools_count": schools,
        "avg_pressure_bar": avg_p,
        "flow_loss_ls": round(flow_loss_ls, 1),
    }


def _aggregate_neighborhoods(
    topology: WaterTopology,
    all_nodes_by_nh: dict[tuple[str, str], list[dict[str, Any]]],
    junctions_by_nh: dict[tuple[str, str], list[dict[str, Any]]],
    edge_impacts_by_nh: dict[tuple[str, str], list[dict[str, Any]]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    affected_nhs: list[dict[str, Any]] = []
    geojson_features: list[dict[str, Any]] = []

    for nh_key in sorted(set(all_nodes_by_nh.keys()) | set(edge_impacts_by_nh.keys())):
        d_slug, nh_name = nh_key
        j_nodes = junctions_by_nh.get(nh_key, [])
        nh_edges = edge_impacts_by_nh.get(nh_key, [])
        probe_nodes = j_nodes if j_nodes else all_nodes_by_nh.get(nh_key, [])

        has_cut = any(n["status"] == "no_water" for n in probe_nodes)
        has_low = any(n["status"] == "low_pressure" for n in probe_nodes)
        has_burst = any(e["status"] == "burst" for e in nh_edges)

        if has_cut:
            impact_level = "no_water"
        elif has_low or has_burst or any(e["status"] in _STREET_SEVERITY_RANK for e in nh_edges):
            impact_level = "low_pressure"
        else:
            continue

        nh_meta = topology.neighborhoods.get(nh_key)
        total_pop = int(nh_meta["population"]) if nh_meta else 15000
        affected_pop = total_pop if impact_level == "no_water" else int(round(total_pop * 0.45))
        if j_nodes:
            nh_pressure = round(min(n["pressure_bar"] for n in j_nodes), 2)
        elif nh_edges:
            nh_pressure = round(min(e["pressure_bar"] for e in nh_edges), 2)
        else:
            nh_pressure = 0.0

        nh_streets = sorted({e["street_name"] for e in nh_edges}) or sorted(
            {str(n["properties"].get("street_name")) for n in j_nodes if n["properties"].get("street_name")}
        )
        geom = nh_meta["geometry"] if nh_meta else None
        affected_nhs.append(
            {
                "name": nh_name, "district_slug": d_slug, "impact_level": impact_level,
                "affected_population": affected_pop, "total_population": total_pop,
                "pressure_bar": nh_pressure, "affected_streets": nh_streets, "geometry": geom,
            }
        )
        if geom is not None:
            geojson_features.append(
                {
                    "type": "Feature",
                    "geometry": geom,
                    "properties": {
                        "name": nh_name, "district_slug": d_slug, "impact_level": impact_level,
                        "affected_population": affected_pop, "pressure_bar": nh_pressure,
                        "affected_streets": nh_streets,
                    },
                }
            )

    affected_nhs.sort(key=lambda x: (0 if x["impact_level"] == "no_water" else 1, -x["affected_population"]))
    return affected_nhs, geojson_features


def present_water_state(
    topology: WaterTopology,
    hydraulic: WaterHydraulicResult,
    valve_open_ratios: Mapping[str, float],
    burst_edges: AbstractSet[str],
) -> dict[str, Any]:
    """Serialize full-city hydraulic state into the API network payload."""
    _ = burst_edges
    nodes_out: list[dict[str, Any]] = []
    junctions_by_nh: dict[tuple[str, str], list[dict[str, Any]]] = {}
    all_nodes_by_nh: dict[tuple[str, str], list[dict[str, Any]]] = {}

    for node_id, data in topology.graph.nodes(data=True):
        is_valve = data["node_type"] in VALVE_NODE_TYPES
        open_ratio = float(valve_open_ratios.get(node_id, 1.0)) if is_valve else 1.0
        props = dict(data["properties"])
        props["open_ratio"] = open_ratio
        props["incoming_pressure_bar"] = round(hydraulic.incoming_pressure.get(node_id, 0.0), 2)

        n_item = {
            "id": node_id, "name": data["name"], "node_type": data["node_type"],
            "district_slug": data["district_slug"], "neighborhood": data["neighborhood"],
            "open_ratio": open_ratio, "pressure_bar": hydraulic.node_pressures.get(node_id, 0.0),
            "status": hydraulic.node_statuses.get(node_id, "normal"),
            "lng": data["lng"], "lat": data["lat"], "properties": props,
        }
        nodes_out.append(n_item)
        nh_key = (data["district_slug"], data["neighborhood"])
        all_nodes_by_nh.setdefault(nh_key, []).append(n_item)
        if data["node_type"] == "junction":
            junctions_by_nh.setdefault(nh_key, []).append(n_item)

    edges_out: list[dict[str, Any]] = []
    street_impacts: dict[tuple[str, str, str], dict[str, Any]] = {}
    edge_impacts_by_nh: dict[tuple[str, str], list[dict[str, Any]]] = {}

    for u, v, e_data in topology.graph.edges(data=True):
        edge_id = e_data["id"]
        d_slug = e_data["district_slug"]
        e_status = hydraulic.edge_statuses.get(edge_id, "normal")
        e_pressure = hydraulic.edge_pressures.get(edge_id, 0.0)
        edge_item = {
            "id": edge_id, "name": e_data["name"], "street_name": e_data["street_name"],
            "edge_type": e_data["edge_type"], "diameter_mm": e_data["diameter_mm"],
            "source_node_id": u, "target_node_id": v, "district_slug": d_slug,
            "neighborhood": e_data["neighborhood"], "flow_ls": hydraulic.edge_flows.get(edge_id, 0.0),
            "base_flow_ls": float(e_data["base_flow_ls"]), "pressure_bar": e_pressure,
            "status": e_status, "coordinates": e_data["coordinates"],
        }
        edges_out.append(edge_item)
        if e_status in _STREET_SEVERITY_RANK:
            edge_impacts_by_nh.setdefault((d_slug, e_data["neighborhood"]), []).append(edge_item)
            st_key = (d_slug, e_data["street_name"], e_data["neighborhood"])
            prev = street_impacts.get(st_key)
            if prev is None or _STREET_SEVERITY_RANK[e_status] > _STREET_SEVERITY_RANK[prev["status"]]:
                street_impacts[st_key] = {
                    "street_name": e_data["street_name"], "district_slug": d_slug,
                    "neighborhood": e_data["neighborhood"], "status": e_status,
                    "pressure_bar": e_pressure, "diameter_mm": e_data["diameter_mm"],
                }

    affected_nhs, geojson_features = _aggregate_neighborhoods(
        topology, all_nodes_by_nh, junctions_by_nh, edge_impacts_by_nh
    )

    affected_facilities: list[dict[str, Any]] = []
    for fac in topology.facilities:
        wn_status = hydraulic.node_statuses.get(fac["water_node_id"], "normal")
        if wn_status not in ("no_water", "low_pressure"):
            continue
        affected_facilities.append(
            {
                "id": fac["id"], "name": fac["name"], "facility_type": fac["facility_type"],
                "domain": fac["domain"], "district_slug": fac["district_slug"],
                "neighborhood": fac["neighborhood"], "impact_level": wn_status,
                "pressure_bar": hydraulic.node_pressures.get(fac["water_node_id"], 0.0),
                "lng": fac["lng"], "lat": fac["lat"],
            }
        )
    affected_facilities.sort(
        key=lambda f: (0 if f["impact_level"] == "no_water" else 1, 0 if f["domain"] == "health" else 1, f["name"])
    )
    affected_streets = sorted(
        street_impacts.values(),
        key=lambda s: (_STREET_SORT_ORDER.get(s["status"], 3), s["district_slug"], s["street_name"]),
    )
    summary = _build_summary(
        nodes_out, edges_out, affected_nhs, affected_streets, affected_facilities,
        edge_losses=hydraulic.edge_losses, affected_edge_ids=hydraulic.affected_edge_ids,
    )

    return {
        "city": topology.city_slug, "district": "all",
        "nodes": nodes_out, "edges": edges_out, "summary": summary,
        "affected_neighborhoods": affected_nhs,
        "affected_neighborhood_geojson": {"type": "FeatureCollection", "features": geojson_features},
        "affected_streets": affected_streets, "affected_facilities": affected_facilities,
    }


def filter_water_state_for_district(
    full_state: dict[str, Any],
    district_slug: str,
    *,
    edge_losses: Mapping[str, float] | None = None,
    affected_edge_ids: AbstractSet[str] | None = None,
) -> dict[str, Any]:
    """Derive a single-district water state payload in O(N) from full city state."""
    target = (district_slug or "all").strip().lower()
    if target == "all":
        return dict(full_state)

    nodes_out = [n for n in full_state["nodes"] if n["district_slug"] == target]
    edges_out = [e for e in full_state["edges"] if e["district_slug"] == target]
    affected_nhs = [nh for nh in full_state["affected_neighborhoods"] if nh["district_slug"] == target]
    geojson_features = [
        feat for feat in full_state["affected_neighborhood_geojson"]["features"]
        if feat["properties"]["district_slug"] == target
    ]
    affected_streets = [s for s in full_state["affected_streets"] if s["district_slug"] == target]
    affected_facilities = [f for f in full_state["affected_facilities"] if f["district_slug"] == target]
    summary = _build_summary(
        nodes_out, edges_out, affected_nhs, affected_streets, affected_facilities,
        edge_losses=edge_losses, affected_edge_ids=affected_edge_ids,
    )

    return {
        "city": full_state["city"], "district": target,
        "nodes": nodes_out, "edges": edges_out, "summary": summary,
        "affected_neighborhoods": affected_nhs,
        "affected_neighborhood_geojson": {"type": "FeatureCollection", "features": geojson_features},
        "affected_streets": affected_streets, "affected_facilities": affected_facilities,
    }

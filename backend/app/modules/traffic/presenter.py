"""Pure traffic state presenter: edge/node classification, gridlocks, KPIs, and entity queries."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import networkx as nx

from app.core.simulation.protocols import EntityRef
from app.core.spatial.geo_math import midpoint
from app.core.text import normalize_tr
from app.modules.traffic.schemas import (
    INCIDENT_STATUS_MAP,
    MIN_SPEED_KMH,
    TRAFFIC_EDGE_TYPES,
    TRAFFIC_NODE_TYPES,
    TrafficFlowResult,
)
from app.modules.traffic.solver import bpr_metrics, classify_vc_status

_STATUS_TO_NODE_RANK: dict[str, int] = {
    "free": 0, "moderate": 0, "congested": 1, "gridlock": 2,
    "accident": 3, "roadwork": 3, "closed": 3,
}
_RANK_TO_NODE_STATUS: dict[int, str] = {
    0: "normal", 1: "congested", 2: "gridlock", 3: "incident",
}


def _summarize_edges(
    edges_out: list[dict[str, Any]],
    active_incidents: list[dict[str, Any]],
    gridlocked_streets: list[dict[str, Any]],
    *, detour_overhead_vh: float, baseline_avg_speed: float | None,
) -> dict[str, Any]:
    """Compute standardized congestion index, speed, delay, and diversion KPIs from edge items."""
    gridlocked_count = congested_count = 0
    speed_w_sum = free_w_sum = vc_w_sum = open_len_sum = edge_delay_vh = 0.0

    for edge in edges_out:
        e_status = edge["status"]
        if e_status == "gridlock":
            gridlocked_count += 1
        elif e_status == "congested":
            congested_count += 1
        if e_status != "closed":
            l_km = float(edge["length_km"])
            speed_w_sum += float(edge["current_speed_kmh"]) * l_km
            free_w_sum += float(edge["free_flow_speed_kmh"]) * l_km
            vc_w_sum += min(float(edge["vc_ratio"]), 2.0) * l_km
            open_len_sum += l_km
            edge_delay_vh += (float(edge["current_flow_vph"]) * float(edge["delay_min"])) / 60.0

    avg_speed_kmh = round(speed_w_sum / open_len_sum, 1) if open_len_sum > 0 else 0.0
    avg_free_speed = free_w_sum / open_len_sum if open_len_sum > 0 else 50.0
    avg_vc = vc_w_sum / open_len_sum if open_len_sum > 0 else 0.0

    vc_comp = min(1.0, avg_vc / 1.15) * 65.0
    speed_drop_comp = max(0.0, 1.0 - (avg_speed_kmh / max(avg_free_speed, 1.0))) * 35.0
    incident_bonus = min(15.0, len(active_incidents) * 4.5)
    congestion_index = round(min(100.0, max(0.0, vc_comp + speed_drop_comp + incident_bonus)), 1)

    diverted_vph = int(round(sum(i["displaced_vph"] for i in active_incidents)))
    affected_nhs = {
        (i["district_slug"], i["neighborhood"]) for i in active_incidents
    } | {
        (s["district_slug"], s["neighborhood"]) for s in gridlocked_streets
    }
    return {
        "total_roads": len(edges_out),
        "active_incidents_count": len(active_incidents),
        "gridlocked_roads_count": gridlocked_count,
        "congested_roads_count": congested_count,
        "diverted_vehicles_vph": diverted_vph,
        "avg_speed_kmh": avg_speed_kmh,
        "baseline_avg_speed_kmh": baseline_avg_speed if baseline_avg_speed is not None else avg_speed_kmh,
        "congestion_index": congestion_index,
        "total_delay_vehicle_hours": round(edge_delay_vh + detour_overhead_vh, 1),
        "affected_neighborhoods_count": len(affected_nhs),
    }


def present_full_traffic_state(
    *, city_slug: str, demand_multiplier: float, graph: nx.Graph,
    incidents: dict[str, dict[str, Any]], flow_result: TrafficFlowResult,
    baseline_avg_speeds: dict[str, float], transit_lines: list[dict[str, Any]],
    default_center: tuple[float, float] = (0.0, 0.0),
) -> tuple[dict[str, Any], dict[str, float]]:
    """Assemble full citywide traffic state payload and per-district detour overhead map."""
    final_t_min: dict[str, float] = {}
    final_vc: dict[str, float] = {}
    edges_out: list[dict[str, Any]] = []
    gridlocked_streets: list[dict[str, Any]] = []
    node_worst_rank: dict[str, int] = {n: 0 for n in graph.nodes}

    for u, v, e_data in graph.edges(data=True):
        eid, d_slug = e_data["id"], e_data["district_slug"]
        inc = incidents.get(eid)
        flow, diverted = flow_result.edge_flow[eid], flow_result.edge_diverted[eid]
        cap, eff_cap = float(e_data["capacity_vph"]), flow_result.edge_eff_cap[eid]
        length_km, v_free, t0_min = (
            float(e_data["length_km"]), float(e_data["free_flow_speed_kmh"]), flow_result.edge_t0[eid],
        )

        if inc is not None:
            inc_type, cf = inc["incident_type"], float(inc["capacity_factor"])
            e_status = INCIDENT_STATUS_MAP[inc_type]
            if cf <= 0.0:
                vc = speed_kmh = t_min = delay_min = 0.0
            else:
                _, _, _, speed_bpr, _ = bpr_metrics(
                    length_km, v_free, flow_result.edge_original_flow[eid], eff_cap
                )
                speed_kmh = round(min(speed_bpr, max(MIN_SPEED_KMH, v_free * max(0.22, cf * 1.15))), 1)
                t_min = (length_km / max(speed_kmh, MIN_SPEED_KMH)) * 60.0
                delay_min = max(0.0, t_min - t0_min)
                vc = flow / max(eff_cap, 1.0)
        else:
            inc_type, cf = None, 1.0
            _, vc, t_min, speed_kmh, delay_min = bpr_metrics(length_km, v_free, flow, eff_cap)
            e_status = classify_vc_status(vc)

        final_t_min[eid], final_vc[eid] = t_min, vc
        n_rank = _STATUS_TO_NODE_RANK.get(e_status, 0)
        node_worst_rank[u] = max(node_worst_rank[u], n_rank)
        node_worst_rank[v] = max(node_worst_rank[v], n_rank)

        edges_out.append({
            "id": eid, "name": e_data["road_name"], "road_name": e_data["road_name"],
            "road_class": e_data["road_class"], "lanes": e_data["lanes"],
            "source_node_id": e_data["source_node_id"], "target_node_id": e_data["target_node_id"],
            "district_slug": d_slug, "neighborhood": e_data["neighborhood"],
            "length_km": round(length_km, 2), "capacity_vph": round(cap, 0),
            "effective_capacity_vph": round(eff_cap, 0), "base_flow_vph": round(float(e_data["base_flow_vph"]), 0),
            "current_flow_vph": round(flow, 0), "diverted_added_vph": round(diverted, 0),
            "free_flow_speed_kmh": round(v_free, 1), "current_speed_kmh": round(speed_kmh, 1),
            "free_flow_time_min": round(t0_min, 2), "travel_time_min": round(t_min, 2),
            "delay_min": round(delay_min, 2), "vc_ratio": round(vc, 2), "status": e_status,
            "incident_type": inc_type, "capacity_factor": cf, "coordinates": e_data.get("coordinates", []),
        })

        if e_status == "gridlock" or (diverted > 100.0 and e_status == "congested"):
            gs_mid = list(midpoint(e_data.get("coordinates"), fallback=default_center))
            gridlocked_streets.append({
                "edge_id": eid, "road_name": e_data["road_name"], "road_class": e_data["road_class"],
                "district_slug": d_slug, "neighborhood": e_data["neighborhood"], "vc_ratio": round(vc, 2),
                "current_flow_vph": round(flow, 0), "capacity_vph": round(cap, 0),
                "diverted_added_vph": round(diverted, 0), "current_speed_kmh": round(speed_kmh, 1),
                "free_flow_speed_kmh": round(v_free, 1), "delay_min": round(delay_min, 2),
                "status": e_status, "lng": gs_mid[0], "lat": gs_mid[1], "center": gs_mid,
            })

    gridlocked_streets.sort(key=lambda s: (-s["vc_ratio"], -s["diverted_added_vph"]))

    diversion_routes: list[dict[str, Any]] = []
    detour_overhead_vh = 0.0
    detour_by_district: dict[str, float] = {}
    for route in flow_result.raw_diversions:
        route_t_min = sum(final_t_min.get(peid, 0.0) for peid in route["edge_ids"])
        orig_t0 = flow_result.edge_t0.get(route["incident_edge_id"], 1.0)
        max_vc = max((final_vc.get(peid, 0.0) for peid in route["edge_ids"]), default=0.0)
        r_detour_vh = (route["diverted_vph"] * route["detour_base_overhead_min"]) / 60.0
        detour_overhead_vh += r_detour_vh
        r_dslug = route["district_slug"]
        detour_by_district[r_dslug] = detour_by_district.get(r_dslug, 0.0) + r_detour_vh
        diversion_routes.append({
            "id": route["id"], "incident_edge_id": route["incident_edge_id"],
            "incident_road_name": route["incident_road_name"], "district_slug": r_dslug,
            "rank": route["rank"], "route_rank": route["rank"], "share_pct": route["share_pct"],
            "diverted_vph": route["diverted_vph"], "extra_delay_min": round(max(0.3, route_t_min - orig_t0), 1),
            "travel_time_min": round(route_t_min, 1), "length_km": route["length_km"],
            "max_vc_ratio": round(max_vc, 2), "streets": route["streets"],
            "edge_ids": route["edge_ids"], "coordinates": route["coordinates"],
        })

    active_incidents = sorted(
        flow_result.incident_stats.values(), key=lambda i: (-i["displaced_vph"], i["road_name"])
    )
    nodes_out = [
        {
            "id": nid, "name": data["name"], "node_type": data["node_type"],
            "district_slug": data["district_slug"], "neighborhood": data["neighborhood"],
            "lng": data["lng"], "lat": data["lat"], "degree": int(graph.degree(nid)),
            "status": _RANK_TO_NODE_STATUS.get(node_worst_rank.get(nid, 0), "normal"),
            "properties": dict(data.get("properties") or {}),
        }
        for nid, data in graph.nodes(data=True)
    ]

    summary = _summarize_edges(
        edges_out, active_incidents, gridlocked_streets,
        detour_overhead_vh=detour_overhead_vh, baseline_avg_speed=baseline_avg_speeds.get("all"),
    )
    payload = {
        "city": city_slug, "district": "all", "demand_multiplier": demand_multiplier,
        "nodes": nodes_out, "edges": edges_out, "transit_lines": transit_lines,
        "active_incidents": active_incidents, "diversion_routes": diversion_routes,
        "gridlocked_streets": gridlocked_streets, "summary": summary,
    }
    return payload, detour_by_district


def filter_traffic_state_for_district(
    *, full_state: dict[str, Any], district_filter: str,
    baseline_avg_speeds: dict[str, float], detour_vh_by_district: dict[str, float],
) -> dict[str, Any]:
    """Project cached citywide traffic state down to a single district in O(E) time."""
    edges_out = [e for e in full_state["edges"] if e["district_slug"] == district_filter]
    nodes_out = [n for n in full_state["nodes"] if n["district_slug"] == district_filter]
    active_incidents = [i for i in full_state["active_incidents"] if i["district_slug"] == district_filter]
    diversion_routes = [r for r in full_state["diversion_routes"] if r["district_slug"] == district_filter]
    gridlocked_streets = [g for g in full_state["gridlocked_streets"] if g["district_slug"] == district_filter]
    summary = _summarize_edges(
        edges_out, active_incidents, gridlocked_streets,
        detour_overhead_vh=detour_vh_by_district.get(district_filter, 0.0),
        baseline_avg_speed=baseline_avg_speeds.get(district_filter),
    )
    return {
        "city": full_state["city"], "district": district_filter,
        "demand_multiplier": full_state["demand_multiplier"], "nodes": nodes_out,
        "edges": edges_out, "transit_lines": full_state["transit_lines"],
        "active_incidents": active_incidents, "diversion_routes": diversion_routes,
        "gridlocked_streets": gridlocked_streets, "summary": summary,
    }


def edge_to_entity_ref(e_data: dict[str, Any], default_center: tuple[float, float]) -> EntityRef:
    mid_lng, mid_lat = midpoint(e_data.get("coordinates"), fallback=default_center)
    return EntityRef(
        id=str(e_data["id"]), domain="traffic", entity_type=str(e_data.get("road_class") or "road"),
        name=str(e_data.get("road_name") or e_data.get("name") or ""),
        district_slug=str(e_data.get("district_slug") or ""),
        neighborhood=str(e_data.get("neighborhood") or ""), lng=mid_lng, lat=mid_lat,
        metadata={"base_flow_vph": float(e_data.get("base_flow_vph") or 0.0), "kind": "edge"},
    )


def node_to_entity_ref(n_data: dict[str, Any]) -> EntityRef:
    return EntityRef(
        id=str(n_data["id"]), domain="traffic", entity_type=str(n_data.get("node_type") or "intersection"),
        name=str(n_data.get("name") or ""), district_slug=str(n_data.get("district_slug") or ""),
        neighborhood=str(n_data.get("neighborhood") or ""),
        lng=float(n_data["lng"]) if n_data.get("lng") is not None else None,
        lat=float(n_data["lat"]) if n_data.get("lat") is not None else None,
        metadata={"kind": "node"},
    )


def query_traffic_entities(
    graph: nx.Graph, default_center: tuple[float, float], *,
    entity_type: str | None = None, district: str | None = None,
    name_contains: str | None = None, name_hints: Sequence[str] | None = None,
) -> list[EntityRef]:
    """Pure entity query across road edges and intersection nodes."""
    eff_type = (entity_type or "").strip().lower()
    eff_district = (district or "").strip().lower()
    norm_sub = normalize_tr(name_contains or "")
    norm_hints = [normalize_tr(h) for h in (name_hints or ()) if normalize_tr(h)]
    matched: list[tuple[int, float, EntityRef]] = []

    def _rank(hay: str) -> int | None:
        if norm_sub and norm_sub not in hay:
            return None
        return 0 if not norm_hints else next((i for i, h in enumerate(norm_hints) if h in hay), None)

    if not eff_type or eff_type in ("all", "edge", "road", *TRAFFIC_EDGE_TYPES):
        for _, _, e_data in graph.edges(data=True):
            if (eff_type in TRAFFIC_EDGE_TYPES and e_data.get("road_class") != eff_type) or (
                eff_district and eff_district != "all" and e_data.get("district_slug") != eff_district
            ):
                continue
            rank = _rank(normalize_tr(f"{e_data.get('road_name', '')} {e_data.get('name', '')} {e_data.get('neighborhood', '')}"))
            if rank is not None:
                matched.append((rank, -float(e_data.get("base_flow_vph") or 0.0), edge_to_entity_ref(e_data, default_center)))

    if eff_type in ("all", "node", *TRAFFIC_NODE_TYPES):
        for _, n_data in graph.nodes(data=True):
            if (eff_type in TRAFFIC_NODE_TYPES and n_data.get("node_type") != eff_type) or (
                eff_district and eff_district != "all" and n_data.get("district_slug") != eff_district
            ):
                continue
            rank = _rank(normalize_tr(f"{n_data.get('name', '')} {n_data.get('neighborhood', '')}"))
            if rank is not None:
                matched.append((rank, 0.0, node_to_entity_ref(n_data)))

    matched.sort(key=lambda item: (item[0], item[1], item[2].name))
    return [ref for _, _, ref in matched]

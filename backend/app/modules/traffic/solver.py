"""Pure, IO-free BPR congestion physics & k-shortest simple-path diversion solver."""

from __future__ import annotations

import itertools
from typing import Any

import networkx as nx

from app.core.spatial.geo_math import midpoint
from app.modules.traffic.schemas import (
    BPR_ALPHA,
    BPR_BETA,
    EDUCATION_RUSH_DEMAND_UPLIFT,
    K_ALTERNATIVE_ROUTES,
    MIN_SPEED_KMH,
    ROUTE_RANK_BIAS,
    TrafficFlowResult,
)


def bpr_metrics(
    length_km: float, free_flow_speed_kmh: float, flow_vph: float, effective_capacity_vph: float,
) -> tuple[float, float, float, float, float]:
    """Compute Bureau of Public Roads `(t0_min, vc_ratio, travel_time_min, speed_kmh, delay_min)`."""
    v_free = max(MIN_SPEED_KMH, float(free_flow_speed_kmh))
    t0_min = (length_km / v_free) * 60.0
    vc = flow_vph / max(effective_capacity_vph, 1.0)
    raw_t_min = t0_min * (1.0 + BPR_ALPHA * (min(vc, 6.0) ** BPR_BETA))
    speed_kmh = max(MIN_SPEED_KMH, min(v_free, length_km / max(raw_t_min / 60.0, 1e-6)))
    t_min = (length_km / speed_kmh) * 60.0
    return t0_min, vc, t_min, speed_kmh, max(0.0, t_min - t0_min)


def classify_vc_status(vc_ratio: float) -> str:
    """Classify volume-to-capacity ratio into `free` | `moderate` | `congested` | `gridlock`."""
    if vc_ratio >= 1.05:
        return "gridlock"
    if vc_ratio >= 0.85:
        return "congested"
    return "moderate" if vc_ratio >= 0.65 else "free"


def compute_baseline_avg_speeds(
    graph: nx.Graph, valid_districts: tuple[str, ...],
) -> dict[str, float]:
    """Precompute length-weighted baseline speeds (demand=1.0, zero incidents) per district."""
    speed_sums: dict[str, float] = {"all": 0.0}
    weight_sums: dict[str, float] = {"all": 0.0}

    for _, _, e_data in graph.edges(data=True):
        _, _, _, speed_kmh, _ = bpr_metrics(
            float(e_data["length_km"]), float(e_data["free_flow_speed_kmh"]),
            float(e_data["base_flow_vph"]), float(e_data["capacity_vph"]),
        )
        w, d_slug = float(e_data["length_km"]), str(e_data["district_slug"])
        speed_sums["all"] += speed_kmh * w
        weight_sums["all"] += w
        speed_sums[d_slug] = speed_sums.get(d_slug, 0.0) + speed_kmh * w
        weight_sums[d_slug] = weight_sums.get(d_slug, 0.0) + w

    return {
        d: round(speed_sums.get(d, 0.0) / weight_sums[d], 1) if weight_sums.get(d, 0.0) > 0.0 else 0.0
        for d in valid_districts
    }


def compute_effective_demand_multiplier(
    demand_multiplier: float, education_rush_mode: str = "normal",
) -> float:
    """Apply school shuttle rush-hour uplift (`+8%`) when education rush hour is active."""
    if (education_rush_mode or "normal").strip().lower() != "normal":
        return round(float(demand_multiplier) * EDUCATION_RUSH_DEMAND_UPLIFT, 3)
    return float(demand_multiplier)


def stitch_path_coordinates(graph: nx.Graph, path_nodes: list[str]) -> list[list[float]]:
    """Stitch multi-vertex edge polylines continuously along `path_nodes`."""
    stitched: list[list[float]] = []
    for i in range(len(path_nodes) - 1):
        u, v = path_nodes[i], path_nodes[i + 1]
        e_data = graph.edges[u, v]
        coords: list[list[float]] = e_data.get("coordinates") or []
        if not coords:
            u_n, v_n = graph.nodes[u], graph.nodes[v]
            seg = [[u_n["lng"], u_n["lat"]], [v_n["lng"], v_n["lat"]]]
        elif e_data.get("source_node_id") == u:
            seg = list(coords)
        else:
            seg = list(reversed(coords))
        stitched.extend(seg[1:] if stitched else seg)
    return stitched


def build_routing_graph(
    edges_iter: Any, inc_eid: str, incidents: dict[str, dict[str, Any]],
    edge_flow: dict[str, float], edge_eff_cap: dict[str, float],
) -> nx.Graph:
    """Build weighted temporary routing graph excluding closed roads and `inc_eid`."""
    routing_g = nx.Graph()
    for a, b, e_data in edges_iter:
        eid = e_data["id"]
        if eid == inc_eid:
            continue
        other_inc = incidents.get(eid)
        if other_inc is not None and float(other_inc["capacity_factor"]) <= 0.0:
            continue
        _, _, cur_t_min, _, _ = bpr_metrics(
            float(e_data["length_km"]), float(e_data["free_flow_speed_kmh"]),
            edge_flow[eid], max(edge_eff_cap[eid], 1.0),
        )
        weight = max(0.05, cur_t_min)
        if other_inc is not None:
            weight *= 8.0 / max(float(other_inc["capacity_factor"]), 0.08)
        routing_g.add_edge(a, b, weight=weight, edge_id=eid)
    return routing_g


def find_k_shortest_paths(
    routing_g: nx.Graph, u: str, v: str, k: int = K_ALTERNATIVE_ROUTES,
) -> list[tuple[list[str], float]]:
    """Return up to `k` shortest simple paths between `u` and `v` with total travel-time cost."""
    if u not in routing_g or v not in routing_g:
        return []
    alt_paths: list[tuple[list[str], float]] = []
    try:
        for path in itertools.islice(nx.shortest_simple_paths(routing_g, u, v, weight="weight"), k):
            cost = sum(float(routing_g.edges[path[i], path[i + 1]]["weight"]) for i in range(len(path) - 1))
            alt_paths.append((path, max(0.1, cost)))
    except (nx.NetworkXNoPath, nx.NodeNotFound):
        return []
    return alt_paths


def _find_incident_alternatives(
    graph: nx.Graph, u: str, v: str, inc_eid: str, incidents: dict[str, dict[str, Any]],
    edge_flow: dict[str, float], edge_eff_cap: dict[str, float], use_ego_graph: bool,
) -> list[tuple[list[str], float]]:
    if use_ego_graph:
        local_nodes = set(nx.ego_graph(graph, u, radius=4).nodes()) | set(nx.ego_graph(graph, v, radius=4).nodes())
        local_g = build_routing_graph(graph.subgraph(local_nodes).edges(data=True), inc_eid, incidents, edge_flow, edge_eff_cap)
        alt_paths = find_k_shortest_paths(local_g, u, v)
        if alt_paths:
            return alt_paths
    full_g = build_routing_graph(graph.edges(data=True), inc_eid, incidents, edge_flow, edge_eff_cap)
    return find_k_shortest_paths(full_g, u, v)


def solve_traffic_flows(
    *,
    graph: nx.Graph,
    edges_by_id: dict[str, tuple[str, str]],
    incidents: dict[str, dict[str, Any]],
    demand_multiplier: float,
    education_rush_mode: str = "normal",
    default_center: tuple[float, float] = (0.0, 0.0),
) -> TrafficFlowResult:
    """Assign scaled baseline flows and redistribute displaced incident volume via k-shortest paths."""
    eff_demand = compute_effective_demand_multiplier(demand_multiplier, education_rush_mode)
    edge_flow: dict[str, float] = {}
    edge_diverted: dict[str, float] = {}
    edge_eff_cap: dict[str, float] = {}
    edge_original_flow: dict[str, float] = {}
    edge_t0: dict[str, float] = {}

    for _, _, e_data in graph.edges(data=True):
        eid = e_data["id"]
        init_flow = float(e_data["base_flow_vph"]) * eff_demand
        edge_original_flow[eid] = init_flow
        edge_diverted[eid] = 0.0
        edge_t0[eid] = (float(e_data["length_km"]) / max(float(e_data["free_flow_speed_kmh"]), MIN_SPEED_KMH)) * 60.0

        inc = incidents.get(eid)
        if inc is not None:
            cf = float(inc["capacity_factor"])
            eff_cap = float(e_data["capacity_vph"]) * cf
            edge_eff_cap[eid] = eff_cap
            edge_flow[eid] = min(init_flow, eff_cap) if cf > 0.0 else 0.0
        else:
            edge_eff_cap[eid] = float(e_data["capacity_vph"])
            edge_flow[eid] = init_flow

    raw_diversions: list[dict[str, Any]] = []
    incident_stats: dict[str, dict[str, Any]] = {}
    use_ego_graph = graph.number_of_nodes() > 100

    for inc_eid, inc_meta in incidents.items():
        pair = edges_by_id.get(inc_eid)
        if pair is None:
            continue
        u, v = pair
        inc_edge = graph.edges[u, v]
        cf = float(inc_meta["capacity_factor"])
        init_flow, eff_cap = edge_original_flow[inc_eid], edge_eff_cap[inc_eid]
        passable_flow = min(init_flow, eff_cap) if cf > 0.0 else 0.0
        displaced_vph = max(0.0, init_flow - passable_flow)

        alt_paths = (
            _find_incident_alternatives(graph, u, v, inc_eid, incidents, edge_flow, edge_eff_cap, use_ego_graph)
            if displaced_vph > 0.0
            else []
        )

        if alt_paths and displaced_vph > 0.0:
            min_cost = min(c for _, c in alt_paths)
            raw_weights = [
                (ROUTE_RANK_BIAS[idx] if idx < len(ROUTE_RANK_BIAS) else 0.15) * ((min_cost / cost) ** 1.5)
                for idx, (_, cost) in enumerate(alt_paths)
            ]
            w_sum = sum(raw_weights) or 1.0

            for idx, ((path, _), rw) in enumerate(zip(alt_paths, raw_weights, strict=False)):
                share = rw / w_sum
                route_vph = displaced_vph * share
                path_edge_ids: list[str] = []
                streets: list[str] = []
                base_route_t0 = route_len_km = 0.0

                for i in range(len(path) - 1):
                    e_data = graph.edges[path[i], path[i + 1]]
                    peid = e_data["id"]
                    edge_flow[peid] += route_vph
                    edge_diverted[peid] += route_vph
                    path_edge_ids.append(peid)
                    if not streets or streets[-1] != e_data["road_name"]:
                        streets.append(e_data["road_name"])
                    base_route_t0 += edge_t0[peid]
                    route_len_km += float(e_data["length_km"])

                raw_diversions.append({
                    "id": f"{inc_eid}_alt_{idx + 1}", "incident_edge_id": inc_eid,
                    "incident_road_name": inc_edge["road_name"], "district_slug": inc_edge["district_slug"],
                    "rank": idx + 1, "share_pct": round(share * 100.0, 1),
                    "diverted_vph": round(route_vph, 0), "edge_ids": path_edge_ids, "streets": streets,
                    "length_km": round(route_len_km, 2),
                    "detour_base_overhead_min": max(0.0, base_route_t0 - edge_t0[inc_eid]),
                    "coordinates": stitch_path_coordinates(graph, path),
                })

        inc_mid = list(midpoint(inc_edge.get("coordinates"), fallback=default_center))
        incident_stats[inc_eid] = {
            "edge_id": inc_eid, "road_name": inc_edge["road_name"], "road_class": inc_edge["road_class"],
            "district_slug": inc_edge["district_slug"], "neighborhood": inc_edge["neighborhood"],
            "incident_type": inc_meta["incident_type"], "capacity_factor": cf,
            "original_flow_vph": round(init_flow, 0), "passable_flow_vph": round(passable_flow, 0),
            "displaced_vph": round(displaced_vph, 0), "diversion_count": len(alt_paths),
            "lng": inc_mid[0], "lat": inc_mid[1], "center": inc_mid,
            "coordinates": inc_edge.get("coordinates", []),
        }

    return TrafficFlowResult(
        effective_demand_multiplier=eff_demand, edge_flow=edge_flow, edge_diverted=edge_diverted,
        edge_eff_cap=edge_eff_cap, edge_original_flow=edge_original_flow, edge_t0=edge_t0,
        raw_diversions=raw_diversions, incident_stats=incident_stats,
    )

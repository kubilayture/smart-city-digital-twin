"""Pure, synchronous, IO-free hydraulic graph solver for Water Digital Twin.

Implements max-pressure Dijkstra head propagation with:
- Non-linear valve orifice head-loss curve
- Pipe diameter/class friction head loss
- Local upstream depressurization and downstream cut-off on pipe bursts
- Standby redundant check-valve cross-tie rerouting
"""

from __future__ import annotations

import heapq
from collections.abc import Mapping
from collections.abc import Set as AbstractSet
from typing import Any

from app.modules.water.schemas import (
    SOURCE_NODE_TYPES,
    VALVE_NODE_TYPES,
    WaterHydraulicResult,
    WaterTopology,
)


def compute_friction_loss(length_km: float, diameter_mm: int, edge_type: str) -> float:
    """Compute realistic hydraulic head loss (bar) along a pipe segment."""
    if edge_type == "transmission" or diameter_mm >= 800:
        return round(max(0.12, min(0.38, 0.10 + length_km * 0.14)), 3)
    if edge_type == "distribution" or diameter_mm >= 400:
        return round(max(0.18, min(0.52, 0.16 + length_km * 0.24)), 3)
    return round(max(0.20, min(0.58, 0.20 + length_km * 0.28)), 3)


def edge_friction_loss(edge_data: Mapping[str, Any]) -> float:
    """Return explicit edge friction loss if supplied, else derive from geometry & diameter."""
    explicit = edge_data.get("friction_loss_bar")
    if explicit is not None:
        return float(explicit)
    return compute_friction_loss(
        float(edge_data.get("length_km", 0.25)),
        int(edge_data.get("diameter_mm", 350)),
        str(edge_data.get("edge_type", "distribution")),
    )


def classify_pressure(pressure_bar: float) -> str:
    """Classify hydraulic pressure into operational service tiers."""
    if pressure_bar < 0.5:
        return "no_water"
    if pressure_bar < 2.5:
        return "low_pressure"
    return "normal"


def solve_water_hydraulics(
    topology: WaterTopology,
    valve_open_ratios: Mapping[str, float],
    burst_edges: AbstractSet[str],
) -> WaterHydraulicResult:
    """Run deterministic max-pressure hydraulic propagation across the topology graph."""
    graph = topology.graph

    # 1. Nodes directly upstream of any active pipe burst (depressurization zone)
    burst_source_nodes: set[str] = set()
    for eid in burst_edges:
        pair = topology.edges_by_id.get(eid)
        if pair is not None:
            burst_source_nodes.add(pair[0])

    # 2. Max-pressure Dijkstra propagation from reservoir & pump sources
    incoming_pressure: dict[str, float] = {n: 0.0 for n in graph.nodes}
    outgoing_pressure: dict[str, float] = {n: 0.0 for n in graph.nodes}
    settled: set[str] = set()
    heap: list[tuple[float, str]] = []

    for node_id, data in graph.nodes(data=True):
        if data["node_type"] in SOURCE_NODE_TYPES:
            p0 = float(data["base_pressure_bar"])
            incoming_pressure[node_id] = p0
            heapq.heappush(heap, (-p0, node_id))

    while heap:
        neg_p, u = heapq.heappop(heap)
        if u in settled:
            continue
        settled.add(u)

        in_p = max(0.0, -neg_p)
        incoming_pressure[u] = in_p

        u_data = graph.nodes[u]
        is_valve = u_data["node_type"] in VALVE_NODE_TYPES
        open_ratio = float(valve_open_ratios.get(u, 1.0)) if is_valve else 1.0

        if open_ratio <= 0.0:
            out_p = 0.0
        elif open_ratio < 0.99:
            out_p = in_p * (open_ratio**0.85)
        else:
            out_p = in_p

        if u in burst_source_nodes and out_p > 0.0:
            out_p = max(0.75, min(2.15, out_p * 0.42))

        outgoing_pressure[u] = out_p
        if out_p <= 0.0:
            continue

        for _, v, e_data in graph.out_edges(u, data=True):
            if e_data["id"] in burst_edges:
                continue

            if e_data.get("is_backup"):
                delivered_p = min(2.15, max(0.0, out_p * 0.40 - 0.15))
            else:
                delivered_p = max(0.0, out_p - edge_friction_loss(e_data))

            if delivered_p > incoming_pressure[v]:
                incoming_pressure[v] = delivered_p
                heapq.heappush(heap, (-delivered_p, v))

    # 3. Node pressures & operational statuses
    node_pressures: dict[str, float] = {}
    node_statuses: dict[str, str] = {}
    for node_id, data in graph.nodes(data=True):
        is_valve = data["node_type"] in VALVE_NODE_TYPES
        open_ratio = float(valve_open_ratios.get(node_id, 1.0)) if is_valve else 1.0
        eff_p = round(outgoing_pressure.get(node_id, 0.0), 2)
        node_pressures[node_id] = eff_p

        if is_valve and open_ratio <= 0.0:
            node_statuses[node_id] = "closed"
        elif is_valve and open_ratio < 0.99:
            node_statuses[node_id] = "throttled"
        else:
            node_statuses[node_id] = classify_pressure(eff_p)

    # 4. Edge pressures, delivered flows, leak losses, and statuses
    edge_pressures: dict[str, float] = {}
    edge_flows: dict[str, float] = {}
    edge_statuses: dict[str, str] = {}
    edge_losses: dict[str, float] = {}
    affected_edge_ids: set[str] = set()

    for u, v, e_data in graph.edges(data=True):
        edge_id = e_data["id"]
        base_flow = float(e_data["base_flow_ls"])
        is_backup = bool(e_data.get("is_backup", False))
        u_out_p = outgoing_pressure.get(u, 0.0)
        v_in_p = incoming_pressure.get(v, 0.0)
        v_status = node_statuses.get(v, "normal")
        edge_loss = 0.0
        edge_affected = False

        if edge_id in burst_edges:
            e_status = "burst"
            e_pressure = 0.0
            e_flow = 0.0
            edge_affected = True
            if u_out_p > 0.1:
                edge_loss = base_flow * 1.65 * min(1.0, u_out_p / 3.5)
        elif is_backup:
            if v_in_p >= 2.5:
                e_pressure = round(
                    min(u_out_p, v_in_p) if u_out_p >= 2.5 else max(2.5, v_in_p * 0.85),
                    2,
                )
                e_status = "normal"
                e_flow = round(base_flow * 0.25, 1) if u_out_p >= 2.5 else 0.0
            elif u_out_p > 0.0 and v_in_p >= 0.5:
                e_pressure = round(v_in_p, 2)
                e_status = "low_pressure"
                e_flow = round(base_flow * 0.95, 1)
                edge_affected = True
            else:
                e_pressure = 0.0
                e_status = "no_water"
                e_flow = 0.0
                edge_affected = True
                edge_loss = base_flow * 0.25
        else:
            transmitted_p = max(0.0, u_out_p - edge_friction_loss(e_data))
            e_pressure = round(transmitted_p, 2)
            e_status = classify_pressure(e_pressure)

            if e_status == "no_water":
                e_flow = 0.0
                edge_affected = True
                edge_loss = base_flow
            elif v_status == "closed":
                e_flow = 0.0
            elif v_status == "throttled":
                ratio = float(valve_open_ratios.get(v, 1.0))
                e_flow = round(base_flow * ratio, 1)
                edge_loss = base_flow * (1.0 - ratio) * 0.5
                if e_status == "low_pressure":
                    edge_affected = True
            elif e_status == "low_pressure":
                scale = max(0.25, min(0.85, e_pressure / 3.5))
                e_flow = round(base_flow * scale, 1)
                edge_affected = True
                edge_loss = base_flow * (1.0 - scale)
            else:
                e_flow = round(base_flow, 1)

        edge_pressures[edge_id] = e_pressure
        edge_flows[edge_id] = e_flow
        edge_statuses[edge_id] = e_status
        if edge_affected:
            affected_edge_ids.add(edge_id)
        if edge_loss > 0.0:
            edge_losses[edge_id] = edge_loss

    return WaterHydraulicResult(
        incoming_pressure=incoming_pressure,
        outgoing_pressure=outgoing_pressure,
        node_pressures=node_pressures,
        node_statuses=node_statuses,
        edge_pressures=edge_pressures,
        edge_flows=edge_flows,
        edge_statuses=edge_statuses,
        edge_losses=edge_losses,
        affected_edge_ids=frozenset(affected_edge_ids),
    )

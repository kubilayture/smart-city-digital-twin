"""Pure, synchronous, IO-free electrical load-flow & N-1 34.5 kV backup-tie solver.

Computes substation/transformer loading, cascading outages, hospital-priority
automatic 34.5 kV backup-tie transfers, and line utilization without any IO.
"""

from __future__ import annotations

from collections.abc import Set as AbstractSet
from typing import Any

from app.modules.energy.schemas import (
    BACKUP_HEADROOM_LIMIT,
    MAX_LOAD_MULTIPLIER,
    MIN_LOAD_MULTIPLIER,
    OVERLOAD_THRESHOLD_PCT,
    EnergyLoadFlowResult,
    EnergyTopology,
)


def solve_energy_grid(
    topology: EnergyTopology,
    tripped_nodes: AbstractSet[str],
    load_multiplier: float = 1.0,
    auto_load_transfer: bool = True,
) -> EnergyLoadFlowResult:
    """Run deterministic electrical load-flow, outage propagation & backup-tie transfer."""
    graph = topology.graph
    mult = round(max(MIN_LOAD_MULTIPLIER, min(MAX_LOAD_MULTIPLIER, float(load_multiplier))), 2)

    # 1. Scaled transformer demands & primary substation allocation
    substation_load_mw: dict[str, float] = {}
    transformer_demand_mw: dict[str, float] = {}
    transformer_state: dict[str, str] = {}
    transformer_powered_by: dict[str, str | None] = {}
    transformer_shed_mw: dict[str, float] = {}
    unserved_candidates: list[str] = []

    for nid, data in graph.nodes(data=True):
        if data["node_type"] == "main_substation":
            substation_load_mw[nid] = 0.0
        elif data["node_type"] == "transformer":
            demand = round(float(data["base_load_mw"]) * mult, 2)
            transformer_demand_mw[nid] = demand

            if nid in tripped_nodes:
                transformer_state[nid] = "fault"
                transformer_powered_by[nid] = None
                transformer_shed_mw[nid] = demand
            else:
                primary_sub = topology.primary_substation_by_transformer.get(nid)
                if primary_sub and primary_sub not in tripped_nodes:
                    transformer_state[nid] = "energized"
                    transformer_powered_by[nid] = primary_sub
                    transformer_shed_mw[nid] = 0.0
                    substation_load_mw[primary_sub] = (
                        substation_load_mw.get(primary_sub, 0.0) + demand
                    )
                else:
                    transformer_state[nid] = "unserved_candidate"
                    transformer_powered_by[nid] = None
                    transformer_shed_mw[nid] = demand
                    unserved_candidates.append(nid)

    # Guard: healthy main substations without attached MV transformers keep baseline load
    for nid, data in graph.nodes(data=True):
        if data["node_type"] != "main_substation" or nid in tripped_nodes:
            continue
        if (
            not topology.transformers_by_substation.get(nid)
            and substation_load_mw.get(nid, 0.0) <= 0.0
        ):
            base_mw = float(data["base_load_mw"])
            fallback_base = base_mw if base_mw > 0.0 else round(float(data["capacity_mva"]) * 0.54, 1)
            substation_load_mw[nid] = round(fallback_base * mult, 2)

    # 2. Hospital-priority N-1 34.5 kV backup-tie load transfer
    unserved_candidates.sort(
        key=lambda tid: (
            0 if tid in topology.hospital_transformers else 1,
            str(graph.nodes[tid].get("code") or tid),
        )
    )

    active_transfers: list[dict[str, Any]] = []
    edge_transfer_info: dict[str, dict[str, Any]] = {}

    for tid in unserved_candidates:
        demand = transformer_demand_mw[tid]
        primary_sub = topology.primary_substation_by_transformer.get(tid)
        best_candidate: tuple[float, str, str, str, dict[str, Any]] | None = None

        if auto_load_transfer:
            for neighbor_id in graph.neighbors(tid):
                e_data = graph.edges[tid, neighbor_id]
                if e_data["edge_type"] != "backup_tie":
                    continue
                if graph.nodes[neighbor_id]["node_type"] != "transformer":
                    continue
                if neighbor_id in tripped_nodes or transformer_state.get(neighbor_id) != "energized":
                    continue
                backup_sub = transformer_powered_by.get(neighbor_id)
                if not backup_sub or backup_sub == primary_sub or backup_sub in tripped_nodes:
                    continue

                tie_cap_mw = float(e_data.get("capacity_mva", 48.0)) * 0.92
                if demand > tie_cap_mw:
                    continue

                backup_cap_mw = float(graph.nodes[backup_sub]["capacity_mva"]) * 0.92
                projected_load = substation_load_mw.get(backup_sub, 0.0) + demand
                projected_util = projected_load / max(backup_cap_mw, 1.0)

                if projected_util <= BACKUP_HEADROOM_LIMIT:
                    if best_candidate is None or projected_util < best_candidate[0]:
                        best_candidate = (
                            projected_util,
                            backup_sub,
                            neighbor_id,
                            e_data["id"],
                            e_data,
                        )

        if best_candidate is not None:
            _, backup_sub, via_tr_id, tie_edge_id, tie_edge = best_candidate
            substation_load_mw[backup_sub] = substation_load_mw.get(backup_sub, 0.0) + demand
            transformer_state[tid] = "backup_powered"
            transformer_powered_by[tid] = backup_sub
            transformer_shed_mw[tid] = 0.0

            t_node = graph.nodes[tid]
            via_node = graph.nodes[via_tr_id]
            bsub_node = graph.nodes[backup_sub]
            transfer_rec = {
                "id": f"xfer_{tie_edge_id}_{tid}",
                "edge_id": tie_edge_id,
                "edge_name": tie_edge["name"],
                "district_slug": t_node["district_slug"],
                "from_substation_id": backup_sub,
                "from_substation_name": bsub_node["name"],
                "via_transformer_id": via_tr_id,
                "via_transformer_name": via_node["name"],
                "to_transformer_id": tid,
                "to_transformer_name": t_node["name"],
                "neighborhood": t_node["neighborhood"],
                "transferred_mw": round(demand, 2),
                "backup_substation_util_pct": 0.0,
                "coordinates": tie_edge["coordinates"],
            }
            edge_transfer_info[tie_edge_id] = transfer_rec
            active_transfers.append(transfer_rec)
        else:
            transformer_state[tid] = "blackout"
            transformer_powered_by[tid] = None
            transformer_shed_mw[tid] = demand

    # 3. Node status & utilization classification
    node_status: dict[str, str] = {}
    node_load_mw: dict[str, float] = {}
    node_util_pct: dict[str, float] = {}

    for nid, data in graph.nodes(data=True):
        cap = max(float(data["capacity_mva"]), 1.0)
        if data["node_type"] == "main_substation":
            if nid in tripped_nodes:
                node_status[nid] = "fault"
                node_load_mw[nid] = 0.0
                node_util_pct[nid] = 0.0
            else:
                load = round(substation_load_mw.get(nid, 0.0), 2)
                util = round((load / cap) * 100.0, 1)
                node_load_mw[nid] = load
                node_util_pct[nid] = util
                node_status[nid] = "overload" if util >= OVERLOAD_THRESHOLD_PCT else "normal"
        else:
            t_state = transformer_state.get(nid, "blackout")
            if t_state in ("fault", "blackout"):
                node_status[nid] = t_state
                node_load_mw[nid] = 0.0
                node_util_pct[nid] = 0.0
            else:
                load = round(transformer_demand_mw[nid], 2)
                util = round((load / cap) * 100.0, 1)
                node_load_mw[nid] = load
                node_util_pct[nid] = util
                if t_state == "backup_powered":
                    node_status[nid] = "backup_powered"
                else:
                    node_status[nid] = "overload" if util >= OVERLOAD_THRESHOLD_PCT else "normal"

    for xfer in active_transfers:
        xfer["backup_substation_util_pct"] = node_util_pct.get(xfer["from_substation_id"], 0.0)

    # 4. Line power-flow & utilization classification (hv_line, mv_feeder, backup_tie)
    edge_status: dict[str, str] = {}
    edge_flow_mw: dict[str, float] = {}
    edge_util_pct: dict[str, float] = {}

    for _, _, e_data in graph.edges(data=True):
        eid = e_data["id"]
        e_type = e_data["edge_type"]
        src_id = e_data["source_node_id"]
        dst_id = e_data["target_node_id"]
        cap = max(float(e_data["capacity_mva"]), 1.0)

        if e_type == "hv_line":
            if node_status[src_id] == "fault" or node_status[dst_id] == "fault":
                e_st, flow_mw, util_pct = "de_energized", 0.0, 0.0
            else:
                flow_mw = round(
                    abs(node_load_mw[src_id] - node_load_mw[dst_id]) * 0.35 + 18.0 * mult,
                    1,
                )
                util_pct = round((flow_mw / cap) * 100.0, 1)
                e_st = (
                    "overload"
                    if (
                        util_pct >= OVERLOAD_THRESHOLD_PCT
                        or node_status[src_id] == "overload"
                        or node_status[dst_id] == "overload"
                    )
                    else "normal"
                )
        elif e_type == "mv_feeder":
            sub_id = src_id if graph.nodes[src_id]["node_type"] == "main_substation" else dst_id
            tr_id = dst_id if sub_id == src_id else src_id
            if node_status[sub_id] == "fault" or node_status[tr_id] in (
                "fault",
                "blackout",
                "backup_powered",
            ):
                e_st, flow_mw, util_pct = "de_energized", 0.0, 0.0
            else:
                flow_mw = round(node_load_mw[tr_id], 2)
                util_pct = round((flow_mw / cap) * 100.0, 1)
                e_st = (
                    "overload"
                    if (util_pct >= OVERLOAD_THRESHOLD_PCT or node_status[tr_id] == "overload")
                    else "normal"
                )
        else:  # backup_tie
            if eid in edge_transfer_info:
                e_st = "backup_transfer"
                flow_mw = round(float(edge_transfer_info[eid]["transferred_mw"]), 2)
                util_pct = round((flow_mw / cap) * 100.0, 1)
            elif node_status[src_id] in ("fault", "blackout") and node_status[dst_id] in (
                "fault",
                "blackout",
            ):
                e_st, flow_mw, util_pct = "de_energized", 0.0, 0.0
            else:
                e_st, flow_mw, util_pct = "standby", 0.0, 0.0

        edge_status[eid] = e_st
        edge_flow_mw[eid] = flow_mw
        edge_util_pct[eid] = util_pct

    return EnergyLoadFlowResult(
        load_multiplier=mult,
        auto_load_transfer=auto_load_transfer,
        substation_load_mw=substation_load_mw,
        transformer_demand_mw=transformer_demand_mw,
        transformer_state=transformer_state,
        transformer_powered_by=transformer_powered_by,
        transformer_shed_mw=transformer_shed_mw,
        node_status=node_status,
        node_load_mw=node_load_mw,
        node_util_pct=node_util_pct,
        active_transfers=active_transfers,
        edge_transfer_info=edge_transfer_info,
        edge_status=edge_status,
        edge_flow_mw=edge_flow_mw,
        edge_util_pct=edge_util_pct,
    )

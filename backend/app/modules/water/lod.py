"""Level-of-Detail (LOD) culling policy for the Water Digital Twin module."""

from __future__ import annotations

from typing import Any

from app.core.spatial.lod import DefaultLodPolicy


class WaterLodPolicy(DefaultLodPolicy):
    """DomainLodPolicy for hydraulic network nodes and pipes across zoom tiers 0/1/2."""

    domain: str = "water"
    _LOD0_NODES = frozenset({"reservoir", "pump", "main_valve"})
    _LOD1_NODES = frozenset({"reservoir", "pump", "main_valve", "zone_valve"})
    _CRITICAL_STATUSES = frozenset(
        {"closed", "throttled", "burst", "no_water", "low_pressure", "fault"}
    )

    def passes_node(self, item: dict[str, Any], lod: int) -> bool:
        if lod >= 2:
            return True
        status = str(item.get("status") or "").lower()
        open_ratio = item.get("open_ratio")
        if status in self._CRITICAL_STATUSES or (
            isinstance(open_ratio, (int, float)) and open_ratio < 0.99
        ):
            return True
        node_type = str(item.get("node_type") or "").lower()
        allowed = self._LOD0_NODES if lod == 0 else self._LOD1_NODES
        return node_type in allowed

    def passes_edge(self, item: dict[str, Any], lod: int) -> bool:
        if lod >= 2:
            return True
        if str(item.get("status") or "").lower() in self._CRITICAL_STATUSES:
            return True
        edge_type = str(item.get("edge_type") or "").lower()
        return edge_type == "transmission" if lod == 0 else edge_type in {"transmission", "distribution"}


water_lod_policy = WaterLodPolicy()

"""OCP Level-of-Detail (LOD) policy for the Traffic simulation domain."""

from __future__ import annotations

from typing import Any

from app.core.spatial.lod import DefaultLodPolicy, lod_registry


class TrafficLodPolicy(DefaultLodPolicy):
    """Zoom-tier LOD policy keeping highways, hubs, incidents, and gridlocks visible."""

    domain: str = "traffic"
    _LOD0_NODES: frozenset[str] = frozenset({"interchange", "hub"})
    _INCIDENT_STATUSES: frozenset[str] = frozenset({"closed", "accident", "roadwork", "incident"})

    def passes_node(self, item: dict[str, Any], lod: int) -> bool:
        if lod >= 2:
            return True
        status = str(item.get("status") or "").lower()
        if status in self._INCIDENT_STATUSES or status == "gridlock":
            return True
        ntype = str(item.get("node_type") or "").lower()
        return ntype in self._LOD0_NODES if lod == 0 else (ntype in self._LOD0_NODES or status == "congested")

    def passes_edge(self, item: dict[str, Any], lod: int) -> bool:
        if lod >= 2:
            return True
        status = str(item.get("status") or "").lower()
        if item.get("incident_type") is not None or status in self._INCIDENT_STATUSES:
            return True
        rclass = str(item.get("road_class") or item.get("edge_type") or "").lower()
        return (
            rclass == "highway"
            if lod == 0
            else (rclass in {"highway", "arterial"} or status == "gridlock")
        )

    def passes_gridlock(self, item: dict[str, Any], lod: int) -> bool:
        return (
            lod >= 1
            or str(item.get("road_class") or "").lower() == "highway"
            or str(item.get("status") or "").lower() in self._INCIDENT_STATUSES
        )


traffic_lod_policy = TrafficLodPolicy()
lod_registry.register(traffic_lod_policy)

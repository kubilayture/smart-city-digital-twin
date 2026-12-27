"""Level-of-Detail (LOD) culling policy for the Energy Power Grid module."""

from __future__ import annotations

from typing import Any

from app.core.spatial.lod import DefaultLodPolicy


class EnergyLodPolicy(DefaultLodPolicy):
    """DomainLodPolicy for 154 kV / 34.5 kV grid nodes and lines across zoom tiers 0/1/2."""

    domain: str = "energy"
    _CRITICAL_STATUSES = frozenset(
        {
            "fault",
            "faulted",
            "blackout",
            "overload",
            "overloaded",
            "backup_powered",
            "de_energized",
            "backup_transfer",
        }
    )

    def passes_node(self, item: dict[str, Any], lod: int) -> bool:
        if lod >= 2 or bool(item.get("faulted")):
            return True
        if str(item.get("status") or "").lower() in self._CRITICAL_STATUSES:
            return True
        node_type = str(item.get("node_type") or "").lower()
        return node_type == "main_substation" if lod == 0 else node_type in {"main_substation", "transformer"}

    def passes_edge(self, item: dict[str, Any], lod: int) -> bool:
        if lod >= 2:
            return True
        if str(item.get("status") or "").lower() in self._CRITICAL_STATUSES:
            return True
        edge_type = str(item.get("edge_type") or "").lower()
        return edge_type == "hv_line" if lod == 0 else edge_type in {"hv_line", "mv_feeder"}


energy_lod_policy = EnergyLodPolicy()

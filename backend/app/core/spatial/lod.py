"""OCP-compliant Level-of-Detail (LOD) policy registry and payload projector."""

from __future__ import annotations

from typing import Any, Protocol, runtime_checkable

from app.core.spatial.bbox import BBox, item_intersects_bbox


@runtime_checkable
class DomainLodPolicy(Protocol):
    """Per-domain zoom LOD predicate contract (Open/Closed Principle)."""

    domain: str
    def passes_node(self, item: dict[str, Any], lod: int) -> bool: ...
    def passes_edge(self, item: dict[str, Any], lod: int) -> bool: ...
    def passes_facility(self, item: dict[str, Any], lod: int) -> bool: ...
    def passes_gridlock(self, item: dict[str, Any], lod: int) -> bool: ...


class DefaultLodPolicy:
    """Permissive fallback LOD policy passing all entities at every zoom tier."""

    domain: str = "default"
    def passes_node(self, item: dict[str, Any], lod: int) -> bool: return True
    def passes_edge(self, item: dict[str, Any], lod: int) -> bool: return True
    def passes_facility(self, item: dict[str, Any], lod: int) -> bool: return True
    def passes_gridlock(self, item: dict[str, Any], lod: int) -> bool: return True


class WaterLodPolicy(DefaultLodPolicy):
    domain = "water"
    _LOD0 = frozenset({"reservoir", "pump", "main_valve"})
    _LOD1 = frozenset({"reservoir", "pump", "main_valve", "zone_valve"})
    _CRIT = frozenset({"closed", "throttled", "burst", "no_water", "low_pressure", "fault"})

    def passes_node(self, item: dict[str, Any], lod: int) -> bool:
        if lod >= 2:
            return True
        status, open_ratio = str(item.get("status") or "").lower(), item.get("open_ratio")
        if status in self._CRIT or (isinstance(open_ratio, (int, float)) and open_ratio < 0.99):
            return True
        return str(item.get("node_type") or "").lower() in (self._LOD0 if lod == 0 else self._LOD1)

    def passes_edge(self, item: dict[str, Any], lod: int) -> bool:
        if lod >= 2 or str(item.get("status") or "").lower() in self._CRIT:
            return True
        etype = str(item.get("edge_type") or "").lower()
        return etype == "transmission" if lod == 0 else etype in {"transmission", "distribution"}


class TrafficLodPolicy(DefaultLodPolicy):
    domain = "traffic"
    _LOD0 = frozenset({"interchange", "hub"})
    _INC = frozenset({"closed", "accident", "roadwork", "incident"})

    def passes_node(self, item: dict[str, Any], lod: int) -> bool:
        if lod >= 2:
            return True
        status = str(item.get("status") or "").lower()
        if status in self._INC or status == "gridlock":
            return True
        ntype = str(item.get("node_type") or "").lower()
        return ntype in self._LOD0 if lod == 0 else (ntype in self._LOD0 or status == "congested")

    def passes_edge(self, item: dict[str, Any], lod: int) -> bool:
        if lod >= 2:
            return True
        status = str(item.get("status") or "").lower()
        if item.get("incident_type") is not None or status in self._INC:
            return True
        rclass = str(item.get("road_class") or item.get("edge_type") or "").lower()
        return rclass == "highway" if lod == 0 else (rclass in {"highway", "arterial"} or status == "gridlock")

    def passes_gridlock(self, item: dict[str, Any], lod: int) -> bool:
        return lod >= 1 or str(item.get("road_class") or "").lower() == "highway" or str(item.get("status") or "").lower() in self._INC


class EnergyLodPolicy(DefaultLodPolicy):
    domain = "energy"
    _CRIT = frozenset({"fault", "faulted", "blackout", "overload", "overloaded", "backup_powered", "de_energized", "backup_transfer"})

    def passes_node(self, item: dict[str, Any], lod: int) -> bool:
        if lod >= 2 or bool(item.get("faulted")) or str(item.get("status") or "").lower() in self._CRIT:
            return True
        ntype = str(item.get("node_type") or "").lower()
        return ntype == "main_substation" if lod == 0 else ntype in {"main_substation", "transformer"}

    def passes_edge(self, item: dict[str, Any], lod: int) -> bool:
        if lod >= 2 or str(item.get("status") or "").lower() in self._CRIT:
            return True
        etype = str(item.get("edge_type") or "").lower()
        return etype == "hv_line" if lod == 0 else etype in {"hv_line", "mv_feeder"}


class HealthLodPolicy(DefaultLodPolicy):
    domain = "health"
    _LOD0 = frozenset({"city_hospital", "training_hospital", "university_hospital"})
    _EXCL_LOD1 = frozenset({"asm", "pharmacy"})
    _CRIT = frozenset({"diverting", "critical"})

    def passes_facility(self, item: dict[str, Any], lod: int) -> bool:
        if lod >= 2:
            return True
        if str(item.get("status") or "").lower() in self._CRIT or any(int(item.get(k) or 0) > 0 for k in ("surge_patients", "diverted_out", "diverted_in")):
            return True
        ftype = str(item.get("facility_type") or "").lower()
        return ftype in self._LOD0 if lod == 0 else ftype not in self._EXCL_LOD1


class EducationLodPolicy(DefaultLodPolicy):
    domain = "education"
    _LOD1 = frozenset({"university", "high_school", "primary_school", "school"})

    def passes_facility(self, item: dict[str, Any], lod: int) -> bool:
        if lod >= 2:
            return True
        if str(item.get("status") or "").lower() == "overloaded" or bool(item.get("is_planned")) or bool(item.get("is_placed")):
            return True
        ftype = str(item.get("facility_type") or "").lower()
        return ftype == "university" if lod == 0 else ftype in self._LOD1


class LodPolicyRegistry:
    """Registry mapping domain slugs to their `DomainLodPolicy` implementation."""

    def __init__(self, policies: tuple[DomainLodPolicy, ...] = ()) -> None:
        self._policies: dict[str, DomainLodPolicy] = {}
        self._fallback = DefaultLodPolicy()
        for policy in policies:
            self.register(policy)

    def register(self, policy: DomainLodPolicy) -> None:
        self._policies[policy.domain.strip().lower()] = policy

    def get(self, domain: str) -> DomainLodPolicy:
        return self._policies.get((domain or "").strip().lower(), self._fallback)

    def registered_domains(self) -> tuple[str, ...]:
        return tuple(sorted(self._policies.keys()))


lod_registry = LodPolicyRegistry((WaterLodPolicy(), TrafficLodPolicy(), EnergyLodPolicy(), HealthLodPolicy(), EducationLodPolicy()))

_ALWAYS_KEEP_LOD_ARRAYS = (
    "diversion_routes", "diversion_arcs", "relief_arcs", "load_transfers",
    "affected_facilities", "school_traffic_zones", "active_incidents", "placed_facilities",
)


def project_network_payload(
    full_payload: dict[str, Any], *, domain: str, lod: int = 2,
    bbox: BBox | None = None, state_version: int = 0, registry: LodPolicyRegistry | None = None,
) -> dict[str, Any]:
    """Non-mutating LOD tier (0/1/2) and viewport BBox projection preserving KPIs & alerts."""
    eff_lod = max(0, min(2, int(lod)))
    policy = (registry or lod_registry).get(domain)
    projected: dict[str, Any] = dict(full_payload)
    total_entities = returned_entities = 0

    for key, pred in (
        ("nodes", policy.passes_node), ("edges", policy.passes_edge),
        ("facilities", policy.passes_facility), ("gridlocked_streets", policy.passes_gridlock),
    ):
        items = full_payload.get(key)
        if not isinstance(items, list):
            continue
        total_entities += len(items)
        filtered = list(items) if (eff_lod == 2 and bbox is None) else [
            it for it in items if isinstance(it, dict) and pred(it, eff_lod) and item_intersects_bbox(it, bbox)
        ]
        projected[key] = filtered
        returned_entities += len(filtered)

    for array_key in _ALWAYS_KEEP_LOD_ARRAYS:
        items = full_payload.get(array_key)
        if not isinstance(items, list):
            continue
        total_entities += len(items)
        filtered = list(items) if bbox is None else [it for it in items if isinstance(it, dict) and item_intersects_bbox(it, bbox)]
        projected[array_key] = filtered
        returned_entities += len(filtered)

    aff_nhs = full_payload.get("affected_neighborhoods")
    if isinstance(aff_nhs, list) and isinstance(full_payload.get("affected_neighborhood_geojson"), dict):
        projected["affected_neighborhoods"] = [
            {k: v for k, v in nh.items() if k != "geometry"} if isinstance(nh, dict) and "geometry" in nh else nh
            for nh in aff_nhs
        ]

    culled_pct = round(((total_entities - returned_entities) / total_entities) * 100.0, 1) if total_entities > 0 else 0.0
    projected["meta"] = {
        "lod": eff_lod, "bbox": list(bbox) if bbox is not None else None,
        "state_version": int(state_version), "total_entities": total_entities,
        "returned_entities": returned_entities, "culled_ratio_pct": culled_pct,
    }
    return projected

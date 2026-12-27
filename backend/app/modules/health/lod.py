"""Domain-owned Level-of-Detail (LOD) policy for Health Digital Twin payloads."""

from __future__ import annotations

from typing import Any

from app.core.spatial.lod import DefaultLodPolicy


class HealthLodPolicy(DefaultLodPolicy):
    """Zoom-tier LOD filter preserving critical, surging, and diverting hospitals."""

    domain: str = "health"

    _LOD0_FACILITY_TYPES: frozenset[str] = frozenset(
        {"city_hospital", "training_hospital", "university_hospital"}
    )
    _EXCLUDED_LOD1_TYPES: frozenset[str] = frozenset({"asm", "pharmacy"})
    _CRITICAL_STATUSES: frozenset[str] = frozenset({"diverting", "critical"})
    _ACTIVE_EVENT_KEYS: tuple[str, ...] = ("surge_patients", "diverted_out", "diverted_in")

    def passes_facility(self, item: dict[str, Any], lod: int) -> bool:
        if lod >= 2:
            return True
        status = str(item.get("status") or "").lower()
        if status in self._CRITICAL_STATUSES or any(
            int(item.get(key) or 0) > 0 for key in self._ACTIVE_EVENT_KEYS
        ):
            return True
        ftype = str(item.get("facility_type") or "").lower()
        if lod == 0:
            return ftype in self._LOD0_FACILITY_TYPES
        return ftype not in self._EXCLUDED_LOD1_TYPES


HEALTH_LOD_POLICY = HealthLodPolicy()

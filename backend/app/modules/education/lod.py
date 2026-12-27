"""OCP Level-of-Detail (LOD) policy for the Education simulation domain."""

from __future__ import annotations

from typing import Any

from app.core.spatial.lod import DefaultLodPolicy, lod_registry


class EducationLodPolicy(DefaultLodPolicy):
    """Zoom-tier LOD policy keeping universities & overloaded/placed facilities visible at low zoom."""

    domain: str = "education"
    _LOD1_TYPES: frozenset[str] = frozenset({"university", "high_school", "primary_school", "school"})

    def passes_facility(self, item: dict[str, Any], lod: int) -> bool:
        if lod >= 2:
            return True
        if (
            str(item.get("status") or "").lower() == "overloaded"
            or bool(item.get("is_planned"))
            or bool(item.get("is_placed"))
        ):
            return True
        ftype = str(item.get("facility_type") or "").lower()
        return ftype == "university" if lod == 0 else ftype in self._LOD1_TYPES


education_lod_policy = EducationLodPolicy()
lod_registry.register(education_lod_policy)

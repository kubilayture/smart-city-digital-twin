"""Backward-compatible re-export shim for simulation cache, BBox, and LOD projection.

New code should import directly from:
- `app.core.simulation.cache` (`StateCacheMixin`, `VersionedDistrictCache`)
- `app.core.spatial.bbox` (`BBox`, `parse_bbox`, `point_in_bbox`, `coords_intersect_bbox`, `geojson_feature_intersects_bbox`)
- `app.core.spatial.lod` (`DomainLodPolicy`, `LodPolicyRegistry`, `lod_registry`, `project_network_payload`)
"""

from __future__ import annotations

from app.core.simulation.cache import StateCacheMixin, VersionedDistrictCache
from app.core.spatial.bbox import (
    BBox,
    coords_intersect_bbox,
    geojson_feature_intersects_bbox,
    item_intersects_bbox,
    parse_bbox,
    point_in_bbox,
)
from app.core.spatial.lod import (
    DefaultLodPolicy,
    DomainLodPolicy,
    LodPolicyRegistry,
    lod_registry,
    project_network_payload,
)

__all__ = [
    "BBox",
    "DefaultLodPolicy",
    "DomainLodPolicy",
    "LodPolicyRegistry",
    "StateCacheMixin",
    "VersionedDistrictCache",
    "coords_intersect_bbox",
    "geojson_feature_intersects_bbox",
    "item_intersects_bbox",
    "lod_registry",
    "parse_bbox",
    "point_in_bbox",
    "project_network_payload",
]

"""Reusable dirty-flag simulation state cache and game-engine LOD + spatial BBox culling.

Provides:
- `StateCacheMixin`: O(1) version-keyed memoization for simulation engines so identical
  read requests avoid re-running graph propagation or spatial intersections.
- `parse_bbox`, `point_in_bbox`, `coords_intersect_bbox`: Zero-dependency WGS84 spatial
  bounding-box validation and fast AABB intersection tests.
- `project_network_payload`: Non-mutating LOD tier (0/1/2) and viewport BBox projection
  for all 5 urban domains (`water`, `traffic`, `energy`, `health`, `education`), preserving
  citywide KPIs and critical incidents/alerts at every zoom level.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from typing import Any

BBox = tuple[float, float, float, float]  # (minx, miny, maxx, maxy)


class StateCacheMixin:
    """Dirty-flag / dependency-version cache mixin for domain simulation engines.

    Safe to mix into existing engine classes even without calling `super().__init__()`:
    class-level defaults ensure attribute reads work immediately and instance assignments
    stay isolated per engine instance.
    """

    _state_version: int = 0
    _cached_dep_key: tuple[int, ...] | None = None
    _cached_full_state: dict[str, Any] | None = None

    @property
    def state_version(self) -> int:
        """Current monotonically increasing state version for this engine."""
        return self._state_version

    def bump_state_version(self) -> int:
        """Increment state version and invalidate cached full-state payload."""
        self._state_version = int(self._state_version) + 1
        self._cached_full_state = None
        self._cached_dep_key = None
        return self._state_version

    def get_or_compute_full_state(
        self,
        dep_versions: tuple[int, ...] = (),
        compute_fn: Callable[[], dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """Return O(1) memoized full state when `(self._state_version, *dep_versions)` matches."""
        if compute_fn is None:
            raise ValueError("compute_fn must be provided")
        dep_key = (int(self._state_version), *(int(v) for v in dep_versions))
        if self._cached_full_state is not None and self._cached_dep_key == dep_key:
            return self._cached_full_state

        computed = compute_fn()
        self._cached_full_state = computed
        self._cached_dep_key = dep_key
        return computed


# ---------------------------------------------------------------------------
# Fast zero-dependency spatial bounding-box utilities
# ---------------------------------------------------------------------------


def parse_bbox(bbox_str: str | None) -> BBox | None:
    """Parse and validate a `minx,miny,maxx,maxy` WGS84 bounding-box string.

    Returns `(minx, miny, maxx, maxy)` or `None` if empty/invalid/out-of-bounds.
    """
    if not bbox_str:
        return None
    parts = bbox_str.strip().split(",")
    if len(parts) != 4:
        return None
    try:
        minx, miny, maxx, maxy = (float(p.strip()) for p in parts)
    except ValueError:
        return None

    if not (
        math.isfinite(minx)
        and math.isfinite(miny)
        and math.isfinite(maxx)
        and math.isfinite(maxy)
    ):
        return None
    if minx >= maxx or miny >= maxy:
        return None
    if minx < -180.0 or maxx > 180.0 or miny < -90.0 or maxy > 90.0:
        return None
    return (minx, miny, maxx, maxy)


def point_in_bbox(lng: float, lat: float, bbox: BBox) -> bool:
    """Fast point-in-AABB test for `(lng, lat)` against `(minx, miny, maxx, maxy)`."""
    minx, miny, maxx, maxy = bbox
    return minx <= lng <= maxx and miny <= lat <= maxy


def coords_intersect_bbox(coords: list[list[float]], bbox: BBox) -> bool:
    """Fast AABB envelope intersection test for a polyline or polygon ring coordinate list."""
    if not coords:
        return False

    minx, miny, maxx, maxy = bbox
    p_minx = math.inf
    p_miny = math.inf
    p_maxx = -math.inf
    p_maxy = -math.inf

    has_pt = False
    for pt in coords:
        if not isinstance(pt, (list, tuple)) or len(pt) < 2:
            continue
        try:
            x = float(pt[0])
            y = float(pt[1])
        except (TypeError, ValueError):
            continue
        has_pt = True
        if x < p_minx:
            p_minx = x
        if x > p_maxx:
            p_maxx = x
        if y < p_miny:
            p_miny = y
        if y > p_maxy:
            p_maxy = y

    if not has_pt:
        return False
    return not (p_maxx < minx or p_minx > maxx or p_maxy < miny or p_miny > maxy)


def _item_in_bbox(item: dict[str, Any], bbox: BBox | None) -> bool:
    """Test whether a domain spatial entity intersects `bbox` (True if `bbox` is None)."""
    if bbox is None:
        return True

    # 1. Polyline / edge / diversion / transfer coordinates
    coords = item.get("coordinates")
    if isinstance(coords, list) and coords:
        return coords_intersect_bbox(coords, bbox)

    # 2. Polygon zone GeoJSON (e.g. school_traffic_zones)
    geojson = item.get("geojson")
    if isinstance(geojson, dict) and geojson.get("type") == "Polygon":
        rings = geojson.get("coordinates")
        if isinstance(rings, list) and rings and isinstance(rings[0], list):
            return coords_intersect_bbox(rings[0], bbox)

    # 3. Directed arc endpoints (health diversion_arcs, education relief_arcs)
    if (
        "from_lng" in item
        and "from_lat" in item
        and "to_lng" in item
        and "to_lat" in item
    ):
        try:
            return coords_intersect_bbox(
                [
                    [float(item["from_lng"]), float(item["from_lat"])],
                    [float(item["to_lng"]), float(item["to_lat"])],
                ],
                bbox,
            )
        except (TypeError, ValueError):
            pass

    # 4. Point coordinates (nodes, facilities, incidents, gridlocked streets)
    lng = item.get("lng")
    lat = item.get("lat")
    if lng is not None and lat is not None:
        try:
            return point_in_bbox(float(lng), float(lat), bbox)
        except (TypeError, ValueError):
            pass

    center = item.get("center")
    if isinstance(center, (list, tuple)) and len(center) >= 2:
        try:
            return point_in_bbox(float(center[0]), float(center[1]), bbox)
        except (TypeError, ValueError):
            pass

    return True


# ---------------------------------------------------------------------------
# Domain LOD tier predicates (critical / active alert entities ALWAYS pass!)
# ---------------------------------------------------------------------------

_WATER_LOD0_NODES = frozenset({"reservoir", "pump", "main_valve"})
_WATER_LOD1_NODES = frozenset({"reservoir", "pump", "main_valve", "zone_valve"})
_WATER_CRITICAL_STATUSES = frozenset(
    {"closed", "throttled", "burst", "no_water", "low_pressure", "fault"}
)

_TRAFFIC_LOD0_NODES = frozenset({"interchange", "hub"})
_TRAFFIC_INCIDENT_STATUSES = frozenset({"closed", "accident", "roadwork", "incident"})

_ENERGY_CRITICAL_STATUSES = frozenset(
    {"fault", "faulted", "blackout", "overload", "overloaded", "backup_powered", "de_energized", "backup_transfer"}
)

_HEALTH_LOD0_TYPES = frozenset(
    {"city_hospital", "training_hospital", "university_hospital"}
)
_HEALTH_EXCLUDED_LOD1_TYPES = frozenset({"asm", "pharmacy"})
_HEALTH_CRITICAL_STATUSES = frozenset({"diverting", "critical"})

_EDU_LOD1_TYPES = frozenset({"university", "high_school", "primary_school", "school"})


def _passes_node_lod(domain: str, item: dict[str, Any], lod: int) -> bool:
    if lod >= 2:
        return True

    node_type = str(item.get("node_type") or "").lower()
    status = str(item.get("status") or "").lower()

    if domain == "water":
        open_ratio = item.get("open_ratio")
        is_critical = (
            status in _WATER_CRITICAL_STATUSES
            or (isinstance(open_ratio, (int, float)) and open_ratio < 0.99)
        )
        if is_critical:
            return True
        if lod == 0:
            return node_type in _WATER_LOD0_NODES
        return node_type in _WATER_LOD1_NODES

    if domain == "traffic":
        if status in _TRAFFIC_INCIDENT_STATUSES or status == "gridlock":
            return True
        if lod == 0:
            return node_type in _TRAFFIC_LOD0_NODES
        return node_type in _TRAFFIC_LOD0_NODES or status == "congested"

    if domain == "energy":
        is_critical = bool(item.get("faulted")) or status in _ENERGY_CRITICAL_STATUSES
        if is_critical:
            return True
        if lod == 0:
            return node_type == "main_substation"
        return node_type in {"main_substation", "transformer"}

    return True


def _passes_edge_lod(domain: str, item: dict[str, Any], lod: int) -> bool:
    if lod >= 2:
        return True

    status = str(item.get("status") or "").lower()

    if domain == "water":
        if status in _WATER_CRITICAL_STATUSES:
            return True
        edge_type = str(item.get("edge_type") or "").lower()
        if lod == 0:
            return edge_type == "transmission"
        return edge_type in {"transmission", "distribution"}

    if domain == "traffic":
        has_incident = (
            item.get("incident_type") is not None
            or status in _TRAFFIC_INCIDENT_STATUSES
        )
        if has_incident:
            return True
        road_class = str(item.get("road_class") or item.get("edge_type") or "").lower()
        if lod == 0:
            return road_class == "highway"
        return road_class in {"highway", "arterial"} or status == "gridlock"

    if domain == "energy":
        if status in _ENERGY_CRITICAL_STATUSES:
            return True
        edge_type = str(item.get("edge_type") or "").lower()
        if lod == 0:
            return edge_type == "hv_line"
        return edge_type in {"hv_line", "mv_feeder"}

    return True


def _passes_facility_lod(domain: str, item: dict[str, Any], lod: int) -> bool:
    if lod >= 2:
        return True

    f_type = str(item.get("facility_type") or "").lower()
    status = str(item.get("status") or "").lower()

    if domain == "health":
        is_critical = (
            status in _HEALTH_CRITICAL_STATUSES
            or int(item.get("surge_patients") or 0) > 0
            or int(item.get("diverted_out") or 0) > 0
            or int(item.get("diverted_in") or 0) > 0
        )
        if is_critical:
            return True
        if lod == 0:
            return f_type in _HEALTH_LOD0_TYPES
        return f_type not in _HEALTH_EXCLUDED_LOD1_TYPES

    if domain == "education":
        is_critical = (
            status == "overloaded"
            or bool(item.get("is_planned"))
            or bool(item.get("is_placed"))
        )
        if is_critical:
            return True
        if lod == 0:
            return f_type == "university"
        return f_type in _EDU_LOD1_TYPES

    return True


def _passes_gridlock_lod(item: dict[str, Any], lod: int) -> bool:
    if lod >= 1:
        return True
    road_class = str(item.get("road_class") or "").lower()
    status = str(item.get("status") or "").lower()
    return road_class == "highway" or status in _TRAFFIC_INCIDENT_STATUSES


# Spatial arrays eligible for LOD/BBox culling & entity accounting
_ALWAYS_KEEP_LOD_ARRAYS = (
    "diversion_routes",
    "diversion_arcs",
    "relief_arcs",
    "load_transfers",
    "affected_facilities",
    "school_traffic_zones",
    "active_incidents",
    "placed_facilities",
)


def project_network_payload(
    full_payload: dict[str, Any],
    *,
    domain: str,
    lod: int = 2,
    bbox: BBox | None = None,
    state_version: int = 0,
) -> dict[str, Any]:
    """Project a full domain simulation payload by LOD tier (0/1/2) and optional viewport BBox.

    - Preserves `summary`, `city`, `district`, and all citywide KPI aggregates untouched.
    - Preserves active incidents, faults, closed/burst pipes, diverting hospitals, overloaded
      or planned schools, load transfers, arcs, and isochrones across all LOD levels.
    - Strips redundant raw `geometry` keys from `affected_neighborhoods` when
      `affected_neighborhood_geojson` already supplies those polygons (35–50% payload savings).
    - Never mutates `full_payload`.
    - Default `lod=2, bbox=None` is 100% backward compatible (0 spatial entities culled).
    """
    eff_lod = max(0, min(2, int(lod)))
    dom = (domain or "").strip().lower()

    projected: dict[str, Any] = dict(full_payload)
    total_entities = 0
    returned_entities = 0

    # 1. Nodes
    nodes = full_payload.get("nodes")
    if isinstance(nodes, list):
        total_entities += len(nodes)
        if eff_lod == 2 and bbox is None:
            filtered_nodes = list(nodes)
        else:
            filtered_nodes = [
                n
                for n in nodes
                if isinstance(n, dict)
                and _passes_node_lod(dom, n, eff_lod)
                and _item_in_bbox(n, bbox)
            ]
        projected["nodes"] = filtered_nodes
        returned_entities += len(filtered_nodes)

    # 2. Edges
    edges = full_payload.get("edges")
    if isinstance(edges, list):
        total_entities += len(edges)
        if eff_lod == 2 and bbox is None:
            filtered_edges = list(edges)
        else:
            filtered_edges = [
                e
                for e in edges
                if isinstance(e, dict)
                and _passes_edge_lod(dom, e, eff_lod)
                and _item_in_bbox(e, bbox)
            ]
        projected["edges"] = filtered_edges
        returned_entities += len(filtered_edges)

    # 3. Facilities
    facilities = full_payload.get("facilities")
    if isinstance(facilities, list):
        total_entities += len(facilities)
        if eff_lod == 2 and bbox is None:
            filtered_facs = list(facilities)
        else:
            filtered_facs = [
                f
                for f in facilities
                if isinstance(f, dict)
                and _passes_facility_lod(dom, f, eff_lod)
                and _item_in_bbox(f, bbox)
            ]
        projected["facilities"] = filtered_facs
        returned_entities += len(filtered_facs)

    # 4. Gridlocked streets (LOD-aware + bbox)
    gridlocked = full_payload.get("gridlocked_streets")
    if isinstance(gridlocked, list):
        total_entities += len(gridlocked)
        if eff_lod == 2 and bbox is None:
            filtered_grid = list(gridlocked)
        else:
            filtered_grid = [
                g
                for g in gridlocked
                if isinstance(g, dict)
                and _passes_gridlock_lod(g, eff_lod)
                and _item_in_bbox(g, bbox)
            ]
        projected["gridlocked_streets"] = filtered_grid
        returned_entities += len(filtered_grid)

    # 5. Active critical/alert spatial arrays (always survive LOD, bbox-filtered when bbox given)
    for array_key in _ALWAYS_KEEP_LOD_ARRAYS:
        items = full_payload.get(array_key)
        if not isinstance(items, list):
            continue
        total_entities += len(items)
        if bbox is None:
            filtered_items = list(items)
        else:
            filtered_items = [
                it for it in items if isinstance(it, dict) and _item_in_bbox(it, bbox)
            ]
        projected[array_key] = filtered_items
        returned_entities += len(filtered_items)

    # 6. Strip duplicate raw `geometry` keys inside `affected_neighborhoods` when GeoJSON is present
    aff_nhs = full_payload.get("affected_neighborhoods")
    aff_geojson = full_payload.get("affected_neighborhood_geojson")
    if isinstance(aff_nhs, list) and isinstance(aff_geojson, dict):
        projected["affected_neighborhoods"] = [
            {k: v for k, v in nh.items() if k != "geometry"}
            if isinstance(nh, dict) and "geometry" in nh
            else nh
            for nh in aff_nhs
        ]

    culled_ratio_pct = (
        round(((total_entities - returned_entities) / total_entities) * 100.0, 1)
        if total_entities > 0
        else 0.0
    )

    projected["meta"] = {
        "lod": eff_lod,
        "bbox": list(bbox) if bbox is not None else None,
        "state_version": int(state_version),
        "total_entities": total_entities,
        "returned_entities": returned_entities,
        "culled_ratio_pct": culled_ratio_pct,
    }
    return projected

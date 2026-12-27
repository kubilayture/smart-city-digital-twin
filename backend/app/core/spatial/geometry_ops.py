"""Shared Shapely polygon, clamping, smoothing, and Voronoi partitioning operations."""

from __future__ import annotations

import math
from collections.abc import Sequence

from shapely.geometry import GeometryCollection, LineString, MultiPoint, MultiPolygon, Point, Polygon
from shapely.geometry.base import BaseGeometry
from shapely.ops import nearest_points, unary_union, voronoi_diagram
from shapely.validation import make_valid


def extract_polygons(geom: BaseGeometry) -> list[Polygon]:
    """Flatten any Shapely geometry into its non-empty constituent Polygon objects."""
    if geom.is_empty:
        return []
    if isinstance(geom, Polygon):
        return [geom]
    if isinstance(geom, MultiPolygon):
        return [p for p in geom.geoms if not p.is_empty]
    if isinstance(geom, GeometryCollection):
        out: list[Polygon] = []
        for sub in geom.geoms:
            out.extend(extract_polygons(sub))
        return out
    return []


def as_multipolygon(geom: BaseGeometry, min_area: float = 1e-10) -> MultiPolygon | None:
    """Repair and convert a geometry to a MultiPolygon, filtering degenerate slivers."""
    polys = [p for p in extract_polygons(make_valid(geom)) if p.area > min_area]
    return MultiPolygon(polys) if polys else None


def primary_polygon(geom: BaseGeometry) -> BaseGeometry:
    """Return the largest constituent Polygon from a MultiPolygon/Collection, or `geom`."""
    polys = extract_polygons(geom)
    return max(polys, key=lambda p: p.area) if polys else geom


def clamp_inside(
    lng: float, lat: float, poly: BaseGeometry, *, inward_buf: float = 0.0012
) -> tuple[float, float]:
    """Guarantee a `(lng, lat)` coordinate sits cleanly inside `poly`."""
    pt = Point(lng, lat)
    if poly.covers(pt):
        return (round(lng, 6), round(lat, 6))
    eroded = poly.buffer(-inward_buf)
    target = eroded if (not eroded.is_empty and eroded.area > 1e-9) else poly
    snapped, _ = nearest_points(target, pt)
    return (round(float(snapped.x), 6), round(float(snapped.y), 6))


def separate_if_close(
    coord: tuple[float, float],
    existing: Sequence[tuple[float, float]],
    poly: BaseGeometry,
    min_deg: float = 0.0022,
) -> tuple[float, float]:
    """Nudge a point slightly inside `poly` if it overlaps another coordinate."""
    x, y = coord
    for attempt in range(8):
        if all(math.hypot(x - ex, y - ey) >= min_deg for ex, ey in existing):
            return (round(x, 6), round(y, 6))
        angle = attempt * (math.pi / 4.0) + 0.4
        x, y = clamp_inside(
            coord[0] + math.cos(angle) * min_deg * 1.15,
            coord[1] + math.sin(angle) * min_deg * 1.15,
            poly,
            inward_buf=0.0008,
        )
    return (round(x, 6), round(y, 6))


def curved_line(p1: tuple[float, float], p2: tuple[float, float], bend: float = 0.08) -> LineString:
    """Create a 3-vertex gently arched LineString between two `(lng, lat)` points."""
    dx, dy = p2[0] - p1[0], p2[1] - p1[1]
    mid = (round((p1[0] + p2[0]) * 0.5 - dy * bend, 6), round((p1[1] + p2[1]) * 0.5 + dx * bend, 6))
    return LineString([p1, mid, p2])


def chaikin_interior_ring(
    coords: Sequence[tuple[float, float]],
    outer_boundary: BaseGeometry,
    boundary_tol: float = 0.00035,
) -> list[tuple[float, float]]:
    """Apply 1-pass Chaikin chamfer ONLY to vertices strictly inside the outer boundary."""
    if len(coords) < 5:
        return list(coords)
    pts = list(coords[:-1]) if coords[0] == coords[-1] else list(coords)
    n = len(pts)
    if n < 4:
        return list(coords)
    smoothed: list[tuple[float, float]] = []
    for i in range(n):
        p_prev, p_curr, p_next = pts[(i - 1) % n], pts[i], pts[(i + 1) % n]
        if outer_boundary.distance(Point(p_curr)) <= boundary_tol:
            smoothed.append(p_curr)
            continue
        smoothed.append((p_curr[0] * 0.82 + p_prev[0] * 0.18, p_curr[1] * 0.82 + p_prev[1] * 0.18))
        smoothed.append((p_curr[0] * 0.82 + p_next[0] * 0.18, p_curr[1] * 0.82 + p_next[1] * 0.18))
    if len(smoothed) < 3:
        return list(coords)
    smoothed.append(smoothed[0])
    return smoothed


def smooth_interior_polygon(
    geom: BaseGeometry,
    parent_geom: BaseGeometry,
    outer_boundary: BaseGeometry,
    boundary_tol: float = 0.00035,
) -> BaseGeometry:
    """Smooth strictly-interior Voronoi edges while preserving the outer ADM2 border."""
    polys = extract_polygons(geom)
    if not polys:
        return geom
    smoothed_polys: list[Polygon] = []
    for poly in polys:
        ext = chaikin_interior_ring([(float(x), float(y)) for x, y in poly.exterior.coords], outer_boundary, boundary_tol)
        if len(ext) < 4:
            smoothed_polys.append(poly)
            continue
        cand = make_valid(Polygon(ext, [list(r.coords) for r in poly.interiors]))
        sub_polys = extract_polygons(make_valid(cand.intersection(parent_geom)))
        smoothed_polys.extend(sub_polys if sub_polys else [poly])
    if not smoothed_polys:
        return geom
    return make_valid(smoothed_polys[0] if len(smoothed_polys) == 1 else MultiPolygon(smoothed_polys))


def partition_voronoi(
    parent_geom: BaseGeometry,
    anchors: Sequence[tuple[float, float]],
    *,
    smooth_interior: bool = True,
    envelope_buffer: float = 0.35,
) -> list[MultiPolygon]:
    """Partition `parent_geom` into gap-free, non-overlapping MultiPolygons around `anchors`."""
    valid_parent = make_valid(parent_geom)
    if not anchors:
        return []
    if len(anchors) == 1:
        mp = as_multipolygon(valid_parent)
        return [mp] if mp is not None else [MultiPolygon([valid_parent.convex_hull])]

    safe_pts = [
        Point(lng, lat) if valid_parent.covers(Point(lng, lat)) else nearest_points(valid_parent, Point(lng, lat))[0]
        for lng, lat in anchors
    ]
    vor = voronoi_diagram(MultiPoint(safe_pts), envelope=valid_parent.envelope.buffer(envelope_buffer))
    cells = [g for g in vor.geoms if isinstance(g, Polygon) and not g.is_empty]

    raw_parts: list[BaseGeometry] = []
    used: set[int] = set()
    for pt in safe_pts:
        matched = next((i for i, c in enumerate(cells) if i not in used and c.covers(pt)), None)
        if matched is None:
            matched = min((i for i in range(len(cells)) if i not in used), key=lambda i: cells[i].distance(pt), default=0)
        used.add(matched)
        raw_parts.append(make_valid(cells[matched].intersection(valid_parent)))

    outer_boundary = valid_parent.boundary
    claimed: BaseGeometry | None = None
    final_parts: list[BaseGeometry] = []
    for idx, part in enumerate(raw_parts):
        piece = smooth_interior_polygon(part, valid_parent, outer_boundary) if smooth_interior else part
        if claimed is not None and not claimed.is_empty:
            piece = make_valid(piece.difference(claimed))
        if piece.is_empty or not extract_polygons(piece):
            piece = part if claimed is None else make_valid(part.difference(claimed))
        if piece.is_empty or not extract_polygons(piece):
            piece = make_valid(safe_pts[idx].buffer(0.0025).intersection(valid_parent))
        final_parts.append(piece)
        claimed = piece if claimed is None else make_valid(unary_union([claimed, piece]))

    if claimed is not None and not claimed.is_empty:
        for sliver in extract_polygons(make_valid(valid_parent.difference(claimed))):
            if sliver.area <= 1e-10:
                continue
            best = max(range(len(final_parts)), key=lambda i: (final_parts[i].intersection(sliver).length, -final_parts[i].distance(sliver)))
            final_parts[best] = make_valid(unary_union([final_parts[best], sliver]))

    result: list[MultiPolygon] = []
    for idx, geom in enumerate(final_parts):
        mp = as_multipolygon(geom)
        if mp is None:
            fb = make_valid(safe_pts[idx].buffer(0.0025).intersection(valid_parent))
            mp = as_multipolygon(fb) or MultiPolygon([safe_pts[idx].buffer(0.0015)])
        result.append(mp)
    return result

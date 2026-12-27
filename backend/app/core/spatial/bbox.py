"""Zero-dependency WGS84 spatial bounding-box validation and AABB intersection tests."""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import Any

BBox = tuple[float, float, float, float]  # (minx, miny, maxx, maxy)


def parse_bbox(bbox_str: str | None) -> BBox | None:
    """Parse and validate a `minx,miny,maxx,maxy` WGS84 bounding-box string.

    Returns `(minx, miny, maxx, maxy)` or `None` if empty, malformed, or out-of-bounds.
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

    if not all(math.isfinite(v) for v in (minx, miny, maxx, maxy)):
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


def coords_intersect_bbox(coords: Sequence[Sequence[float]], bbox: BBox) -> bool:
    """Fast AABB envelope intersection test for a polyline or ring coordinate sequence."""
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


def _geometry_intersects_bbox(geom: dict[str, Any], bbox: BBox) -> bool:
    gtype = geom.get("type")
    coords = geom.get("coordinates")

    if gtype == "Point":
        if isinstance(coords, (list, tuple)) and len(coords) >= 2:
            try:
                return point_in_bbox(float(coords[0]), float(coords[1]), bbox)
            except (TypeError, ValueError):
                return False
        return False

    if gtype in ("MultiPoint", "LineString"):
        return isinstance(coords, list) and coords_intersect_bbox(coords, bbox)

    if gtype in ("MultiLineString", "Polygon"):
        if not isinstance(coords, list):
            return False
        return any(isinstance(part, list) and coords_intersect_bbox(part, bbox) for part in coords)

    if gtype == "MultiPolygon":
        if not isinstance(coords, list):
            return False
        return any(
            isinstance(ring, list) and coords_intersect_bbox(ring, bbox)
            for poly in coords
            if isinstance(poly, list)
            for ring in poly
        )

    if gtype == "GeometryCollection":
        geoms = geom.get("geometries")
        return isinstance(geoms, list) and any(
            isinstance(sub, dict) and _geometry_intersects_bbox(sub, bbox) for sub in geoms
        )

    return True


def geojson_feature_intersects_bbox(feature: dict[str, Any], bbox: BBox | None) -> bool:
    """Test whether a GeoJSON Feature or Geometry dict intersects `bbox`."""
    if bbox is None:
        return True
    if not isinstance(feature, dict):
        return False
    geom = feature.get("geometry") if feature.get("type") == "Feature" else feature
    if not isinstance(geom, dict):
        return False
    return _geometry_intersects_bbox(geom, bbox)


def item_intersects_bbox(item: dict[str, Any], bbox: BBox | None) -> bool:
    """Test whether a serialized domain entity dict intersects `bbox`."""
    if bbox is None:
        return True

    coords = item.get("coordinates")
    if isinstance(coords, list) and coords:
        return coords_intersect_bbox(coords, bbox)

    geojson = item.get("geojson")
    if isinstance(geojson, dict) and geojson.get("type"):
        return geojson_feature_intersects_bbox(geojson, bbox)

    if all(k in item for k in ("from_lng", "from_lat", "to_lng", "to_lat")):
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

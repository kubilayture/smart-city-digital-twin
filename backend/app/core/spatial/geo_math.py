"""Pure spherical & planar geospatial math helpers (WGS84, zero IO)."""

from __future__ import annotations

import math
from collections.abc import Sequence

from app.core.text import finite_float

EARTH_RADIUS_KM = 6371.0
KM_PER_LAT_DEG = 111.32


def haversine_latlng_km(
    lat1: float,
    lng1: float,
    lat2: float,
    lng2: float,
) -> float:
    """Great-circle distance in kilometers between `(lat1, lng1)` and `(lat2, lng2)`."""
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dlat = math.radians(lat2 - lat1)
    dlng = math.radians(lng2 - lng1)
    a = (
        math.sin(dlat / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(dlng / 2.0) ** 2
    )
    return EARTH_RADIUS_KM * 2.0 * math.asin(min(1.0, math.sqrt(max(0.0, a))))


def haversine_km(
    p1: Sequence[float],
    p2: Sequence[float],
) -> float:
    """Great-circle distance in kilometers between `(lng, lat)` coordinate pairs."""
    return haversine_latlng_km(float(p1[1]), float(p1[0]), float(p2[1]), float(p2[0]))


def polyline_length_km(
    coords: Sequence[Sequence[float]],
    *,
    min_km: float = 0.0,
) -> float:
    """Compute cumulative haversine length in kilometers for a `(lng, lat)` polyline."""
    if len(coords) < 2:
        return round(max(min_km, 0.0), 4)
    total = 0.0
    for i in range(len(coords) - 1):
        total += haversine_km(coords[i], coords[i + 1])
    return round(max(min_km, total), 4)


def midpoint(
    coords: Sequence[Sequence[float]] | None,
    fallback: tuple[float, float] = (0.0, 0.0),
) -> tuple[float, float]:
    """Return the middle vertex `(lng, lat)` of a coordinate list, or `fallback`."""
    if not coords:
        return (round(float(fallback[0]), 6), round(float(fallback[1]), 6))
    mid = coords[len(coords) // 2]
    if not isinstance(mid, (list, tuple)) or len(mid) < 2:
        return (round(float(fallback[0]), 6), round(float(fallback[1]), 6))
    return (
        round(finite_float(mid[0], fallback[0]), 6),
        round(finite_float(mid[1], fallback[1]), 6),
    )


def polygon_area_km2(ring: Sequence[Sequence[float]], ref_lat: float) -> float:
    """Compute area in km^2 for a closed `(lng, lat)` ring via local equirectangular projection."""
    if len(ring) < 4:
        return 0.0
    km_per_lng = max(20.0, KM_PER_LAT_DEG * math.cos(math.radians(ref_lat)))
    area2 = 0.0
    for i in range(len(ring) - 1):
        x1 = float(ring[i][0]) * km_per_lng
        y1 = float(ring[i][1]) * KM_PER_LAT_DEG
        x2 = float(ring[i + 1][0]) * km_per_lng
        y2 = float(ring[i + 1][1]) * KM_PER_LAT_DEG
        area2 += x1 * y2 - x2 * y1
    return abs(area2) * 0.5


def make_ring_coords(
    lng: float,
    lat: float,
    radius_m: float,
    vertices: int = 24,
) -> list[list[float]]:
    """Build a closed GeoJSON ring around `(lng, lat)` with given radius in meters."""
    o_lng = finite_float(lng, 0.0)
    o_lat = finite_float(lat, 0.0)
    r_km = max(0.05, finite_float(radius_m, 500.0) / 1000.0)
    n_verts = max(3, int(vertices))

    km_per_lng = max(20.0, KM_PER_LAT_DEG * math.cos(math.radians(o_lat)))
    ring: list[list[float]] = []
    for i in range(n_verts):
        theta = (2.0 * math.pi * i) / n_verts
        v_lng = round(o_lng + (r_km * math.cos(theta)) / km_per_lng, 6)
        v_lat = round(o_lat + (r_km * math.sin(theta)) / KM_PER_LAT_DEG, 6)
        ring.append([v_lng, v_lat])
    ring.append(list(ring[0]))
    return ring

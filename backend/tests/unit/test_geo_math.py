"""Offline unit tests for core/text.py, core/spatial/geo_math.py, geometry_ops.py, and CitySpatialIndex."""

from __future__ import annotations

import math

from shapely.geometry import MultiPolygon, Point, Polygon

from app.core.spatial.geo_math import (
    haversine_km,
    haversine_latlng_km,
    make_ring_coords,
    midpoint,
    polygon_area_km2,
    polyline_length_km,
)
from app.core.spatial.geometry_ops import (
    as_multipolygon,
    clamp_inside,
    curved_line,
    extract_polygons,
    partition_voronoi,
    primary_polygon,
    separate_if_close,
)
from app.core.spatial.index import CitySpatialIndex
from app.core.text import finite_float, format_tr_int, normalize_tr


def test_text_helpers() -> None:
    assert normalize_tr("  İSTANBUL Çankaya Şişli Ğüöı  ") == "istanbul cankaya sisli guoi"
    assert normalize_tr("") == ""
    assert format_tr_int(0) == "0"
    assert format_tr_int(15655924) == "15.655.924"
    assert format_tr_int(1234.6) == "1.235"
    assert format_tr_int(float("nan")) == "0"
    assert finite_float("42.5") == 42.5
    assert finite_float(float("inf"), fallback=-1.0) == -1.0
    assert finite_float("invalid", fallback=3.14) == 3.14


def test_geo_math_distances_rings_and_area() -> None:
    # Kadıköy (29.028, 40.990) -> Beşiktaş (29.005, 41.043) is ~6.2 km
    d1 = haversine_km((29.028, 40.990), (29.005, 41.043))
    d2 = haversine_latlng_km(40.990, 29.028, 41.043, 29.005)
    assert math.isclose(d1, d2, rel_tol=1e-9)
    assert 5.8 < d1 < 6.6
    assert haversine_km((29.0, 41.0), (29.0, 41.0)) == 0.0

    line = [[29.0, 41.0], [29.01, 41.0], [29.01, 41.01]]
    length = polyline_length_km(line)
    assert 1.5 < length < 2.4
    assert midpoint(line) == (29.01, 41.0)
    assert midpoint([], fallback=(32.85, 39.92)) == (32.85, 39.92)

    ring = make_ring_coords(29.028, 40.990, radius_m=1000.0, vertices=32)
    assert len(ring) == 33
    assert ring[0] == ring[-1]
    area = polygon_area_km2(ring, ref_lat=40.990)
    # Circle of r=1km has area ~pi (~3.14 km2); 32-gon slightly below pi
    assert 3.0 < area < 3.25


def test_geometry_ops_clamping_and_voronoi() -> None:
    square = Polygon([(29.0, 41.0), (29.1, 41.0), (29.1, 41.1), (29.0, 41.1)])
    small = Polygon([(29.2, 41.0), (29.21, 41.0), (29.21, 41.01), (29.2, 41.01)])
    mp = MultiPolygon([square, small])

    assert len(extract_polygons(mp)) == 2
    assert primary_polygon(mp).area == square.area
    assert as_multipolygon(square) is not None

    inside = clamp_inside(29.5, 41.5, square)
    assert square.covers(Point(inside))

    nudged = separate_if_close((29.05, 41.05), [(29.05, 41.05)], square, min_deg=0.002)
    assert math.hypot(nudged[0] - 29.05, nudged[1] - 41.05) >= 0.0019

    arc = curved_line((29.0, 41.0), (29.1, 41.0), bend=0.1)
    assert len(arc.coords) == 3

    parts = partition_voronoi(square, [(29.025, 41.05), (29.075, 41.05)], smooth_interior=True)
    assert len(parts) == 2
    total_area = sum(p.area for p in parts)
    assert math.isclose(total_area, square.area, rel_tol=0.02)
    assert parts[0].intersection(parts[1]).area < 1e-8


def test_city_spatial_index_lookup_and_population_coverage() -> None:
    nh_poly = Polygon([(29.00, 40.98), (29.02, 40.98), (29.02, 41.00), (29.00, 41.00)])
    d1_poly = Polygon([(29.00, 40.98), (29.04, 40.98), (29.04, 41.00), (29.00, 41.00)])
    d2_poly = Polygon([(29.04, 40.98), (29.08, 40.98), (29.08, 41.00), (29.04, 41.00)])

    neighborhoods = [
        {
            "name": "Caferağa",
            "district_slug": "kadikoy",
            "district_name": "Kadıköy",
            "population": 24_000,
            "center_lng": 29.01,
            "center_lat": 40.99,
            "polygon": nh_poly,
            "poly_area": nh_poly.area,
        }
    ]
    districts = {
        "kadikoy": {
            "slug": "kadikoy",
            "name": "Kadıköy",
            "population": 480_000,
            "center_lng": 29.02,
            "center_lat": 40.99,
            "polygon": d1_poly,
            "poly_area": d1_poly.area,
        },
        "atasehir": {
            "slug": "atasehir",
            "name": "Ataşehir",
            "population": 400_000,
            "center_lng": 29.06,
            "center_lat": 40.99,
            "polygon": d2_poly,
            "poly_area": d2_poly.area,
        },
    }

    idx = CitySpatialIndex(neighborhoods, districts, default_city_name="İstanbul")

    # 1. Point inside Caferağa neighborhood
    assert idx.resolve_location_context(29.01, 40.99) == ("kadikoy", "Caferağa")
    assert idx.resolve_location_context(29.01, 40.99, label_mode="origin") == ("kadikoy", "Caferağa (Kadıköy)")

    # 2. Point inside non-neighborhood district Ataşehir
    assert idx.resolve_location_context(29.06, 40.99) == ("atasehir", "Ataşehir")
    assert idx.resolve_location_context(29.06, 40.99, label_mode="origin") == ("atasehir", "Ataşehir 112 Noktası")

    # 3. Covered population: half of Caferağa (12,000) + half of Ataşehir (200,000)
    half_nh = Polygon([(29.00, 40.98), (29.01, 40.98), (29.01, 41.00), (29.00, 41.00)])
    assert idx.estimate_covered_population(half_nh) == 12_000

    half_d2 = Polygon([(29.04, 40.98), (29.06, 40.98), (29.06, 41.00), (29.04, 41.00)])
    assert idx.estimate_covered_population(half_d2) == 200_000

    # 4. Empty spatial index gracefully uses density fallback
    empty_idx = CitySpatialIndex()
    ring = make_ring_coords(32.85, 39.92, radius_m=1000.0, vertices=24)
    est = empty_idx.estimate_covered_population(ring, ref_lat=39.92, fallback_density_per_km2=10_000.0)
    assert 29_000 < est < 33_000

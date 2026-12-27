"""Shared Shapely STRtree spatial index for reverse-geocoding & population coverage."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import Any

from shapely import STRtree
from shapely.geometry import Point, Polygon
from shapely.geometry.base import BaseGeometry

from app.core.spatial.geo_math import haversine_km, polygon_area_km2


class CitySpatialIndex:
    """O(log N) STRtree index over one city's neighborhoods and districts."""

    def __init__(
        self,
        neighborhoods: Sequence[dict[str, Any]] = (),
        districts: dict[str, dict[str, Any]] | None = None,
        *,
        default_city_name: str = "Şehir",
    ) -> None:
        self.default_city_name = default_city_name
        self.neighborhoods: list[dict[str, Any]] = []
        self.districts: dict[str, dict[str, Any]] = {}
        self._nh_tree: STRtree | None = None
        self._districts_list: list[dict[str, Any]] = []
        self._district_tree: STRtree | None = None
        self._non_nh_districts_list: list[dict[str, Any]] = []
        self._non_nh_district_tree: STRtree | None = None
        self.rebuild(neighborhoods, districts or {})

    def rebuild(
        self,
        neighborhoods: Sequence[dict[str, Any]],
        districts: dict[str, dict[str, Any]],
    ) -> None:
        """Rebuild all STRtree spatial indexes from loaded neighborhood & district records."""
        self.neighborhoods = [n for n in neighborhoods if n.get("polygon") is not None]
        self.districts = dict(districts)
        self._nh_tree = STRtree([nh["polygon"] for nh in self.neighborhoods]) if self.neighborhoods else None

        self._districts_list = [d for d in self.districts.values() if d.get("polygon") is not None]
        self._district_tree = STRtree([d["polygon"] for d in self._districts_list]) if self._districts_list else None

        covered = {nh["district_slug"] for nh in self.neighborhoods}
        self._non_nh_districts_list = [
            d for slug, d in self.districts.items() if slug not in covered and d.get("polygon") is not None
        ]
        self._non_nh_district_tree = (
            STRtree([d["polygon"] for d in self._non_nh_districts_list])
            if self._non_nh_districts_list
            else None
        )

    def _district_label(self, slug: str, fallback: str = "") -> str:
        d_info = self.districts.get(slug)
        return str(d_info["name"]) if (d_info and d_info.get("name")) else (fallback or slug.title())

    def resolve_location_context(
        self,
        lng: float,
        lat: float,
        *,
        preferred_district: str | None = None,
        label_mode: str = "neighborhood",
        fallback_facilities: Iterable[dict[str, Any]] = (),
        max_nearest_nh_km: float = 2.5,
    ) -> tuple[str, str]:
        """Resolve `(district_slug, location_label)` via O(log N) STRtree spatial lookup."""
        pt = Point(lng, lat)

        def _fmt_nh(nh: dict[str, Any]) -> tuple[str, str]:
            d_slug = str(nh["district_slug"])
            if label_mode == "origin":
                d_label = str(nh.get("district_name") or self._district_label(d_slug))
                return d_slug, f"{nh['name']} ({d_label})"
            return d_slug, str(nh["name"])

        def _fmt_dist(slug: str, name: str) -> tuple[str, str]:
            if label_mode == "origin":
                return slug, f"{name} 112 Noktası"
            same_nh = [n for n in self.neighborhoods if n["district_slug"] == slug]
            if same_nh:
                nearest = min(same_nh, key=lambda n: haversine_km((lng, lat), (n["center_lng"], n["center_lat"])))
                return slug, str(nearest["name"])
            return slug, name

        if self._nh_tree is not None:
            for idx in self._nh_tree.query(pt, predicate="intersects"):
                nh = self.neighborhoods[int(idx)]
                if nh["polygon"].covers(pt):
                    return _fmt_nh(nh)

        if self._district_tree is not None:
            for idx in self._district_tree.query(pt, predicate="intersects"):
                d_info = self._districts_list[int(idx)]
                if d_info["polygon"].covers(pt):
                    return _fmt_dist(str(d_info["slug"]), str(d_info["name"]))

        if self.neighborhoods:
            nearest_nh = min(
                self.neighborhoods,
                key=lambda n: haversine_km((lng, lat), (n["center_lng"], n["center_lat"])),
            )
            if haversine_km((lng, lat), (nearest_nh["center_lng"], nearest_nh["center_lat"])) <= max_nearest_nh_km:
                return _fmt_nh(nearest_nh)

        if preferred_district and preferred_district != "all" and preferred_district in self.districts:
            d_name = self._district_label(preferred_district)
            return preferred_district, (f"{d_name} 112 Noktası" if label_mode == "origin" else d_name)

        if self.districts:
            nearest_d = min(
                self.districts.values(),
                key=lambda d: haversine_km((lng, lat), (d["center_lng"], d["center_lat"])),
            )
            d_slug, d_name = str(nearest_d["slug"]), str(nearest_d["name"])
            return d_slug, (f"{d_name} 112 Noktası" if label_mode == "origin" else d_name)

        fac_list = list(fallback_facilities)
        if fac_list:
            nearest_fac = min(fac_list, key=lambda f: haversine_km((lng, lat), (f["lng"], f["lat"])))
            return (
                str(nearest_fac.get("district_slug") or "all"),
                str(nearest_fac.get("neighborhood") or nearest_fac.get("district_name") or "Merkez"),
            )

        return ("all", f"{self.default_city_name} 112 Olay Noktası") if label_mode == "origin" else ("all", "Merkez")

    @staticmethod
    def _sum_tree_overlap(
        tree: STRtree | None,
        records: list[dict[str, Any]],
        target_geom: BaseGeometry,
    ) -> float:
        if tree is None:
            return 0.0
        total = 0.0
        for idx in tree.query(target_geom, predicate="intersects"):
            rec = records[int(idx)]
            poly = rec["polygon"]
            poly_area = max(float(rec.get("poly_area") or poly.area), 1e-12)
            inter = target_geom.intersection(poly)
            if not inter.is_empty:
                total += float(rec.get("population") or 0) * min(1.0, float(inter.area) / poly_area)
        return total

    def estimate_covered_population(
        self,
        geom: BaseGeometry | Sequence[Sequence[float]],
        *,
        ref_lat: float | None = None,
        fallback_density_per_km2: float = 16500.0,
        min_floor: int = 0,
        safety_floor: float = 0.0,
    ) -> int:
        """Compute population covered by `geom` via O(log N) STRtree area-weighted overlap."""
        target_geom = geom if isinstance(geom, BaseGeometry) else Polygon(geom)
        if target_geom.is_empty:
            return max(min_floor, 0)

        if not self.neighborhoods and not self.districts:
            lat = ref_lat if ref_lat is not None else float(target_geom.centroid.y)
            if isinstance(target_geom, Polygon):
                ring = [[float(x), float(y)] for x, y in target_geom.exterior.coords]
                area_km2 = polygon_area_km2(ring, lat)
            else:
                area_km2 = float(target_geom.area) * (111.32 ** 2) * 0.75
            return max(min_floor, int(round(area_km2 * fallback_density_per_km2)))

        total_pop = self._sum_tree_overlap(self._nh_tree, self.neighborhoods, target_geom)
        total_pop += self._sum_tree_overlap(self._non_nh_district_tree, self._non_nh_districts_list, target_geom)
        if safety_floor > 0.0 and total_pop < safety_floor:
            total_pop = safety_floor
        return max(min_floor, int(round(total_pop)))

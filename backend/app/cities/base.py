"""Base contracts for self-contained modular City Packs."""

from __future__ import annotations

import math
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession


@dataclass(frozen=True)
class CameraConfig:
    lng: float
    lat: float
    zoom: float
    pitch: float = 48.0
    bearing: float = -12.0
    duration: int = 1600

    def to_dict(self) -> dict[str, Any]:
        return {
            "lng": self.lng,
            "lat": self.lat,
            "zoom": self.zoom,
            "pitch": self.pitch,
            "bearing": self.bearing,
            "duration": self.duration,
        }


@dataclass(frozen=True)
class PilotDistrictConfig:
    slug: str
    name: str
    camera: CameraConfig
    default_water_demo_label: str = ""
    default_traffic_demo_label: str = ""
    default_energy_demo_label: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "slug": self.slug,
            "name": self.name,
            "camera": self.camera.to_dict(),
            "default_water_demo_label": self.default_water_demo_label,
            "default_traffic_demo_label": self.default_traffic_demo_label,
            "default_energy_demo_label": self.default_energy_demo_label,
        }


@dataclass(frozen=True)
class OpenDataConfig:
    portal_name: str
    portal_type: str  # "ckan" | "static" | "custom"
    base_url: str | None = None
    domain_queries: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "portal_name": self.portal_name,
            "portal_type": self.portal_type,
            "base_url": self.base_url,
            "domain_queries": dict(self.domain_queries),
        }


@dataclass(frozen=True)
class CityKpiProfile:
    """Single source of truth for per-city baseline KPIs shared by API & telemetry worker."""

    peak_cap_mw: float
    default_mw: float
    default_flow_m3s: float
    default_dam_pct: float
    default_traffic_idx: float
    default_er_pct: float
    default_edu_pct: float
    ambulance_eta_min: float
    schools_secondary: str

    @property
    def eta_str(self) -> str:
        return f"{self.ambulance_eta_min:.1f} dk"

    def to_dict(self) -> dict[str, Any]:
        return {
            "peak_cap_mw": self.peak_cap_mw,
            "default_mw": self.default_mw,
            "default_flow_m3s": self.default_flow_m3s,
            "default_dam_pct": self.default_dam_pct,
            "default_traffic_idx": self.default_traffic_idx,
            "default_er_pct": self.default_er_pct,
            "default_edu_pct": self.default_edu_pct,
            "ambulance_eta_min": self.ambulance_eta_min,
            "eta_str": self.eta_str,
            "schools_secondary": self.schools_secondary,
        }

    @classmethod
    def from_population(cls, population: int) -> CityKpiProfile:
        """Proportional KPI baseline fallback for future city packs."""
        pop_ratio = max(0.05, float(population) / 15_655_924.0)
        schools = max(120, int(round(3142 * pop_ratio)))
        students_m = round(2.86 * pop_ratio, 2)
        return cls(
            peak_cap_mw=round(max(450.0, 8400.0 * pop_ratio), 0),
            default_mw=round(max(320.0, 6400.0 * pop_ratio), 0),
            default_flow_m3s=round(36.0 * pop_ratio, 1),
            default_dam_pct=61.5,
            default_traffic_idx=round(min(68.0, 32.0 + 30.0 * pop_ratio), 1),
            default_er_pct=69.0,
            default_edu_pct=97.2,
            ambulance_eta_min=6.9,
            schools_secondary=f"{schools:,} Okul Aktif · {students_m:.2f}M öğrenci".replace(",", "."),
        )


def default_urban_anisotropy(
    lng: float,
    lat: float,
    _side: str,
    theta: float,
    _minutes: int,
) -> float:
    """Generic urban road-mesh directional shaping without coastline/strait attenuation."""
    arterial = (
        1.0
        + 0.13 * math.cos(2.0 * (theta - 0.30))
        + 0.07 * math.cos(4.0 * (theta - 0.14))
        + 0.05 * math.sin(3.0 * theta + 0.55)
    )
    phase = ((lng * 137.5) + (lat * 251.3)) % (2.0 * math.pi)
    grid_jitter = 0.04 * math.sin(5.0 * theta + phase)
    return max(0.56, min(1.22, arterial + grid_jitter))


@dataclass(frozen=True)
class CityGeographyPolicy:
    """Declarative geographic & hydrology policy preventing Istanbul assumptions from leaking."""

    has_strait_crossing: bool = False
    strait_name: str = ""
    strait_sides: tuple[str, ...] = ()
    strait_detour_factor: float = 1.0
    strait_extra_km: float = 0.0
    strait_overhead_min: float = 0.0
    coastline_attenuation: bool = False
    hydrology_basin_label: str = ""
    hydrology_basin_offset_lat: float = 0.25
    hydrology_basin_offset_lng: float = -0.05
    fallback_temp_c: float = 11.0
    fallback_apparent_c: float = 9.5
    anisotropy_fn: Callable[[float, float, str, float, int], float] | None = None
    side_classifier: Callable[[float, float, str | None], str] | None = None

    def crosses_strait(self, origin_side: str, dest_side: str) -> bool:
        """Return True ONLY when this city has a strait crossing and endpoints span opposite sides."""
        if not self.has_strait_crossing or len(self.strait_sides) < 2:
            return False
        o_side = (origin_side or "").strip().lower()
        d_side = (dest_side or "").strip().lower()
        return o_side != d_side and o_side in self.strait_sides and d_side in self.strait_sides

    def directional_anisotropy(
        self,
        lng: float,
        lat: float,
        side: str,
        theta: float,
        minutes: int,
    ) -> float:
        """Compute directional road/geography anisotropy factor for isochrone shaping."""
        fn = self.anisotropy_fn or default_urban_anisotropy
        return fn(lng, lat, side, theta, minutes)

    def classify_side(
        self,
        lng: float,
        lat: float,
        district_slug: str | None = None,
        default: str = "merkez",
    ) -> str:
        """Classify a point or district into a geographic side using this city's policy."""
        if self.side_classifier is not None:
            return self.side_classifier(lng, lat, district_slug)
        return default

    def hydrology_coords(self, weather_coords: tuple[float, float]) -> tuple[float, float]:
        """Compute watershed sampling `(lat, lng)` from city center weather coordinates."""
        lat, lng = weather_coords
        return (
            round(lat + self.hydrology_basin_offset_lat, 3),
            round(lng + self.hydrology_basin_offset_lng, 3),
        )


@dataclass
class CityPack:
    """Self-contained descriptor & seeder for one province/city module."""

    slug: str
    name: str
    plate_code: str
    region: str
    population: int
    camera: CameraConfig
    bbox: list[float]
    branding: dict[str, str]
    pilots: list[PilotDistrictConfig]
    open_data: OpenDataConfig
    kpi_profile: CityKpiProfile | None = None
    geography_policy: CityGeographyPolicy = field(default_factory=CityGeographyPolicy)
    dams: list[dict[str, Any]] = field(default_factory=list)
    transit_lines: list[dict[str, Any]] = field(default_factory=list)
    generation_mix: list[dict[str, Any]] = field(default_factory=list)
    cascade_presets: list[dict[str, Any]] = field(default_factory=list)
    landmarks: tuple[dict[str, Any], ...] = ()
    demo_presets: dict[str, Any] = field(default_factory=dict)
    hazard_profile: dict[str, Any] = field(default_factory=dict)
    weather_coords: tuple[float, float] = (41.015, 28.979)  # (lat, lng)
    seismic_bbox: dict[str, float] = field(default_factory=dict)
    seed_fn: Callable[[AsyncSession], Awaitable[None]] | None = None
    enabled: bool = True

    def resolve_kpi_profile(self) -> CityKpiProfile:
        """Return explicit `kpi_profile` or a deterministic population-scaled fallback."""
        return self.kpi_profile or CityKpiProfile.from_population(self.population)

    def to_manifest(self) -> dict[str, Any]:
        return {
            "slug": self.slug,
            "name": self.name,
            "plate_code": self.plate_code,
            "region": self.region,
            "population": self.population,
            "camera": self.camera.to_dict(),
            "bbox": self.bbox,
            "branding": dict(self.branding),
            "pilots": [p.to_dict() for p in self.pilots],
            "pilot_slugs": [p.slug for p in self.pilots],
            "open_data": self.open_data.to_dict(),
            "landmarks": [dict(lm) for lm in self.landmarks],
            "demo_presets": dict(self.demo_presets),
            "weather_coords": {"lat": self.weather_coords[0], "lng": self.weather_coords[1]},
            "enabled": self.enabled,
        }

"""Base contracts for self-contained modular City Packs."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable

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
    dams: list[dict[str, Any]] = field(default_factory=list)
    transit_lines: list[dict[str, Any]] = field(default_factory=list)
    generation_mix: list[dict[str, Any]] = field(default_factory=list)
    cascade_presets: list[dict[str, Any]] = field(default_factory=list)
    weather_coords: tuple[float, float] = (41.015, 28.979)  # (lat, lng)
    seismic_bbox: dict[str, float] = field(default_factory=dict)
    seed_fn: Callable[[AsyncSession], Awaitable[None]] | None = None
    enabled: bool = True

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
            "weather_coords": {"lat": self.weather_coords[0], "lng": self.weather_coords[1]},
            "enabled": self.enabled,
        }

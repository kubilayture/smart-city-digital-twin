"""Modular City-Pack Plugin Architecture.

Any new province/city can be added by creating a self-contained folder under
`app/cities/<city_slug>/pack.py` exporting `CITY_PACK: CityPack`.
No edits to core engines, routers, or other city packs are required.
"""

from app.cities.base import (
    CameraConfig,
    CityGeographyPolicy,
    CityKpiProfile,
    CityPack,
    OpenDataConfig,
    PilotDistrictConfig,
)
from app.cities.registry import city_registry

__all__ = [
    "CameraConfig",
    "CityGeographyPolicy",
    "CityKpiProfile",
    "CityPack",
    "OpenDataConfig",
    "PilotDistrictConfig",
    "city_registry",
]

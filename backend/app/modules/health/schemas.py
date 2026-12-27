"""Typed constants, dataclasses, entity queries, and request schemas for Health."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from pydantic import BaseModel, Field

from app.core.simulation.protocols import EntityRef, TrafficSpeedContext
from app.core.text import finite_float, normalize_tr

BASE_AMBULANCE_SPEED_KMH = 44.0
ROAD_DETOUR_FACTOR = 1.32
AMBULANCE_TURNOUT_MIN = 1.2
MAX_DIVERSION_DISTANCE_KM = 15.0
OVERFLOW_TRIGGER_RATIO = 0.96
OVERFLOW_TARGET_RATIO = 0.95
RECEIVER_MAX_OCCUPANCY_RATIO = 0.92
MAX_SURGE_PATIENTS = 150

ISOCHRONE_VERTICES = 64
ISOCHRONE_BANDS_MIN: tuple[int, ...] = (15, 10, 5)  # Outer -> inner for map layering

ISOCHRONE_STYLE: dict[int, dict[str, Any]] = {
    15: {"color": "#f59e0b", "fill_opacity": 0.14, "stroke_opacity": 0.55},
    10: {"color": "#38bdf8", "fill_opacity": 0.22, "stroke_opacity": 0.72},
    5: {"color": "#10b981", "fill_opacity": 0.34, "stroke_opacity": 0.90},
}

ISOCHRONE_BANDS: tuple[dict[str, Any], ...] = tuple(
    {"minutes": mins, "label": f"{mins} dk", "band": f"{mins}min", **ISOCHRONE_STYLE[mins]}
    for mins in ISOCHRONE_BANDS_MIN
)

# Backward-compatible display label fallback imported by health/router.py until Phase B4.
DISTRICT_DISPLAY_NAMES: dict[str, str] = {
    "all": "Şehir Geneli",
    "kadikoy": "Kadıköy",
    "besiktas": "Beşiktaş",
    "fatih": "Fatih",
    "basaksehir": "Başakşehir",
    "kartal": "Kartal",
    "sisli": "Şişli",
    "beyoglu": "Beyoğlu",
    "pendik": "Pendik",
    "umraniye": "Ümraniye",
    "cankaya": "Çankaya",
    "yenimahalle": "Yenimahalle",
}

DEFAULT_TRAFFIC_CONTEXT = TrafficSpeedContext(
    speed_factor=0.94,
    congestion_index=46.0,
    avg_speed_kmh=32.8,
    baseline_speed_kmh=34.9,
)


@dataclass(frozen=True)
class AmbulanceTrip:
    """Estimated ambulance road distance and travel time between two coordinates."""

    road_distance_km: float
    eta_min: float
    crossed_strait: bool = False


@dataclass(frozen=True)
class IsochroneRequest:
    """Normalized active 112 ambulance isochrone origin specification."""

    lng: float
    lat: float
    origin_name: str = "112 Olay Noktası"
    district_slug: str = "all"

    def to_dict(self) -> dict[str, Any]:
        return {
            "lng": self.lng,
            "lat": self.lat,
            "origin_name": self.origin_name,
            "district_slug": self.district_slug,
        }


@dataclass
class HealthTopology:
    """In-memory snapshot of one city's health facilities, neighborhoods, and districts."""

    city_slug: str
    districts: dict[str, dict[str, Any]] = field(default_factory=dict)
    neighborhoods: list[dict[str, Any]] = field(default_factory=list)
    facilities: dict[str, dict[str, Any]] = field(default_factory=dict)


def facility_to_entity_ref(fac: Mapping[str, Any]) -> EntityRef:
    """Convert an internal health facility record to a narrow immutable `EntityRef`."""
    return EntityRef(
        id=str(fac["id"]),
        domain="health",
        entity_type=str(fac["facility_type"]),
        name=str(fac["name"]),
        district_slug=str(fac.get("district_slug") or ""),
        neighborhood=str(fac.get("neighborhood") or ""),
        lng=finite_float(fac.get("lng")),
        lat=finite_float(fac.get("lat")),
        metadata={
            "short_name": fac.get("short_name", fac["name"]),
            "er_beds": int(fac.get("er_beds") or 0),
            "bed_capacity": int(fac.get("bed_capacity") or 0),
            "trauma_level": int(fac.get("trauma_level") or 2),
            "side": str(fac.get("side") or ""),
        },
    )


def query_health_facilities(
    facilities: Mapping[str, Mapping[str, Any]],
    *,
    entity_type: str | None = None,
    district: str | None = None,
    name_contains: str | None = None,
    kind: str | None = None,
    district_slug: str | None = None,
    name_hints: Sequence[str] | None = None,
) -> list[EntityRef]:
    """Pure `EntityQueryPort` filter & ranker over loaded health facilities."""
    target_type = (entity_type or kind or "").strip().lower() or None
    if target_type in ("all", "facility"):
        target_type = None
    target_dist = (district or district_slug or "").strip().lower() or None
    if target_dist == "all":
        target_dist = None

    hints = [norm_q] if (name_contains and (norm_q := normalize_tr(name_contains))) else []
    if name_hints:
        hints.extend(n for h in name_hints if (n := normalize_tr(h)))

    matched: list[tuple[int, int, Mapping[str, Any]]] = []
    for fac in facilities.values():
        ftype = str(fac.get("facility_type") or "").lower()
        if target_dist and str(fac.get("district_slug") or "").lower() != target_dist:
            continue
        if target_type:
            if target_type == "hospital" and ftype == "asm":
                continue
            if target_type != "hospital" and ftype != target_type:
                continue
        if hints:
            hay = normalize_tr(f"{fac.get('name', '')} {fac.get('short_name', '')}")
            hit_rank = next((idx for idx, h in enumerate(hints) if h in hay), None)
            if hit_rank is None:
                continue
        else:
            hit_rank = 0
        matched.append((hit_rank, -int(fac.get("er_beds") or 0), fac))

    matched.sort(key=lambda item: (item[0], item[1], str(item[2].get("name") or "")))
    return [facility_to_entity_ref(item[2]) for item in matched]


class IsochroneSimulateRequest(BaseModel):
    lng: float = Field(..., ge=-180.0, le=180.0, description="Origin longitude")
    lat: float = Field(..., ge=-90.0, le=90.0, description="Origin latitude")
    origin_name: str | None = Field(default=None, max_length=160)
    district: str | None = Field(default=None)
    city: str | None = Field(default=None)


class SurgeSimulateRequest(BaseModel):
    hospital_id: str = Field(..., min_length=1)
    added_patients: int = Field(..., ge=0, le=MAX_SURGE_PATIENTS)
    district: str | None = Field(default=None)
    city: str | None = Field(default=None)


class ResetSimulateRequest(BaseModel):
    district: str | None = Field(default=None)
    city: str | None = Field(default=None)

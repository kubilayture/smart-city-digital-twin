"""Istanbul-specific Bosphorus/Marmara geography policy, anisotropy, and side classifier."""

from __future__ import annotations

import math

from app.cities.base import CityGeographyPolicy

ASIAN_SIDE_DISTRICTS: frozenset[str] = frozenset(
    {
        "adalar",
        "atasehir",
        "beykoz",
        "cekmekoy",
        "kadikoy",
        "kartal",
        "maltepe",
        "pendik",
        "sancaktepe",
        "sultanbeyli",
        "sile",
        "tuzla",
        "umraniye",
        "uskudar",
    }
)

EUROPEAN_SIDE_DISTRICTS: frozenset[str] = frozenset(
    {
        "arnavutkoy",
        "avcilar",
        "bagcilar",
        "bahcelievler",
        "bakirkoy",
        "basaksehir",
        "bayrampasa",
        "besiktas",
        "beylikduzu",
        "beyoglu",
        "buyukcekmece",
        "catalca",
        "esenler",
        "esenyurt",
        "eyupsultan",
        "fatih",
        "gaziosmanpasa",
        "gungoren",
        "kagithane",
        "kucukcekmece",
        "sariyer",
        "silivri",
        "sultangazi",
        "sisli",
        "zeytinburnu",
    }
)


def classify_istanbul_side(
    lng: float,
    lat: float,
    district_slug: str | None = None,
) -> str:
    """Classify an Istanbul coordinate or district as `'asia'` or `'europe'`."""
    norm = (district_slug or "").strip().lower()
    if norm in ASIAN_SIDE_DISTRICTS:
        return "asia"
    if norm in EUROPEAN_SIDE_DISTRICTS:
        return "europe"
    bosphorus_lng = 29.005 + max(0.0, (lat - 41.005) * 0.52)
    return "asia" if lng >= bosphorus_lng else "europe"


def istanbul_directional_anisotropy(
    lng: float,
    lat: float,
    side: str,
    theta: float,
    minutes: int,
) -> float:
    """Compute Istanbul arterial-corridor & Marmara/Bosphorus directional isochrone shaping."""
    arterial = (
        1.0
        + 0.13 * math.cos(2.0 * (theta - 0.30))
        + 0.07 * math.cos(4.0 * (theta - 0.14))
        + 0.05 * math.sin(3.0 * theta + 0.55)
    )
    phase = ((lng * 137.5) + (lat * 251.3)) % (2.0 * math.pi)
    grid_jitter = 0.04 * math.sin(5.0 * theta + phase)

    dx_unit = math.cos(theta)
    dy_unit = math.sin(theta)
    coast_atten = 1.0

    # Marmara Sea lies south of central Istanbul (lat < 41.03)
    if lat < 41.03 and dy_unit < -0.25:
        marmara_proximity = max(0.0, min(1.0, (41.03 - lat) / 0.06))
        coast_atten *= 1.0 - (0.34 * marmara_proximity * abs(dy_unit))

    # Bosphorus strait directional attenuation (bridge relief on 15-min band)
    bosphorus_lng = 29.005 + max(0.0, (lat - 41.005) * 0.52)
    dist_to_strait_deg = abs(lng - bosphorus_lng)
    if dist_to_strait_deg < 0.06:
        strait_prox = 1.0 - (dist_to_strait_deg / 0.06)
        bridge_relief = 0.12 if minutes >= 15 else 0.0
        if side == "europe" and dx_unit > 0.25:
            coast_atten *= 1.0 - max(0.08, (0.32 - bridge_relief)) * strait_prox * dx_unit
        elif side == "asia" and dx_unit < -0.25:
            coast_atten *= 1.0 - max(0.08, (0.32 - bridge_relief)) * strait_prox * abs(dx_unit)

    return max(0.56, min(1.22, (arterial + grid_jitter) * coast_atten))


ISTANBUL_GEOGRAPHY_POLICY = CityGeographyPolicy(
    has_strait_crossing=True,
    strait_name="İstanbul Boğazı",
    strait_sides=("europe", "asia"),
    strait_detour_factor=1.48,
    strait_extra_km=3.2,
    strait_overhead_min=4.5,
    coastline_attenuation=True,
    hydrology_basin_label="Kuzey Baraj Havzaları (Terkos/Ömerli)",
    hydrology_basin_offset_lat=0.18,
    hydrology_basin_offset_lng=-0.04,
    fallback_temp_c=12.4,
    fallback_apparent_c=11.2,
    anisotropy_fn=istanbul_directional_anisotropy,
    side_classifier=classify_istanbul_side,
)

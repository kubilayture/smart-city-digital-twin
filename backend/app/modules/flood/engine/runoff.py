"""City-agnostic SCS-CN (Curve Number) urban surface runoff & underpass flood model."""

from __future__ import annotations

from typing import Any


def scs_cn_runoff_mm(total_rain_mm: float, curve_number: float) -> float:
    """Compute direct surface runoff depth (mm) using USDA SCS-CN method."""
    p = max(0.0, float(total_rain_mm))
    cn = max(55.0, min(98.0, float(curve_number)))
    s = (25400.0 / cn) - 254.0
    ia = 0.2 * s
    if p <= ia:
        return 0.0
    q = ((p - ia) ** 2) / (p - ia + s)
    return round(max(0.0, q), 2)


def compute_basin_inundation(
    basin: dict[str, Any],
    *,
    rain_mm_per_hour: float,
    duration_hours: float,
) -> dict[str, Any]:
    """Evaluate surface runoff, ponding depth, road closure & substation risk for one basin."""
    rate = max(0.0, min(150.0, float(rain_mm_per_hour)))
    dur = max(0.5, min(12.0, float(duration_hours)))
    total_rain = rate * dur

    cn = float(basin.get("curve_number") or 90.0)
    drainage_cap = max(8.0, float(basin.get("drainage_cap_mmh") or 25.0))
    impervious_pct = float(basin.get("impervious_pct") or 85.0)
    basin_type = str(basin.get("basin_type") or "underpass")

    runoff_mm = scs_cn_runoff_mm(total_rain, cn)
    drained_mm = drainage_cap * dur * 0.85
    excess_mm = max(0.0, runoff_mm - drained_mm)

    # Topographic concentration multiplier: underpasses & creek valleys accumulate runoff
    topo_factor = 1.45 if basin_type == "underpass" else 1.25 if basin_type == "creek_valley" else 1.15
    imp_factor = 0.85 + (impervious_pct / 100.0) * 0.35
    water_depth_m = round(min(2.1, (excess_mm / 100.0) * topo_factor * imp_factor), 2)

    if water_depth_m >= 0.80:
        severity = "critical"
        status_label = "Ağır Su Baskını"
        hex_color = "#dc2626"
    elif water_depth_m >= 0.35:
        severity = "high"
        status_label = "Alt Geçit Kapalı"
        hex_color = "#f97316"
    elif water_depth_m >= 0.12:
        severity = "warning"
        status_label = "Su Birikintisi"
        hex_color = "#38bdf8"
    else:
        severity = "normal"
        status_label = "Drenaj Yeterli"
        hex_color = "#10b981"

    exposed_base = int(basin.get("population_exposed") or 18000)
    depth_ratio = min(1.0, water_depth_m / 1.25)
    affected_pop = int(round(exposed_base * depth_ratio)) if water_depth_m >= 0.12 else 0

    return {
        "id": str(basin["id"]),
        "name": str(basin["name"]),
        "district_slug": str(basin["district_slug"]),
        "basin_type": basin_type,
        "lng": float(basin["lng"]),
        "lat": float(basin["lat"]),
        "radius_m": int(basin.get("radius_m") or 900),
        "drainage_cap_mmh": drainage_cap,
        "curve_number": cn,
        "impervious_pct": impervious_pct,
        "total_rain_mm": round(total_rain, 1),
        "runoff_mm": runoff_mm,
        "excess_runoff_mm": round(excess_mm, 1),
        "water_depth_m": water_depth_m,
        "road_closed": water_depth_m >= 0.35,
        "substation_at_risk": water_depth_m >= 0.65,
        "affected_population": affected_pop,
        "severity": severity,
        "status_label": status_label,
        "hex": hex_color,
        "road_keywords": list(basin.get("road_keywords") or []),
        "substation_keywords": list(basin.get("substation_keywords") or []),
    }

"""City-agnostic seismic GMPE attenuation, MMI intensity, and fragility damage model."""

from __future__ import annotations

import math
from typing import Any


def haversine_km(lng1: float, lat1: float, lng2: float, lat2: float) -> float:
    """Great-circle distance in kilometers."""
    r = 6371.0
    p1 = math.radians(lat1)
    p2 = math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2.0) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2.0) ** 2
    return 2.0 * r * math.asin(min(1.0, math.sqrt(a)))


def compute_pga_g(
    magnitude: float,
    epicentral_dist_km: float,
    depth_km: float = 11.0,
    soil_amplification: float = 1.0,
) -> float:
    """Simplified crustal GMPE returning soil-amplified Peak Ground Acceleration (g)."""
    m = max(4.5, min(8.2, float(magnitude)))
    depth = max(3.0, min(60.0, float(depth_km)))
    r_hypo = math.sqrt(max(0.0, epicentral_dist_km) ** 2 + depth**2 + 6.5**2)
    # Calibrated for Marmara / Anatolian strike-slip crustal attenuation (M7.2 @ 18km ~ 0.45g rock)
    log10_pga = 0.56 * m - 1.46 * math.log10(r_hypo) - 2.52
    pga_rock = 10.0**log10_pga
    soil = max(0.75, min(1.65, float(soil_amplification)))
    return round(max(0.004, min(1.35, pga_rock * soil)), 4)


def pga_to_mmi(pga_g: float) -> float:
    """Convert Peak Ground Acceleration (g) to Modified Mercalli Intensity (I–X)."""
    pga_cm_s2 = max(0.5, float(pga_g) * 980.665)
    log_a = math.log10(pga_cm_s2)
    # Worden et al. (2012) piecewise empirical relation
    if log_a <= 1.57:
        mmi = 1.78 + 1.55 * log_a
    else:
        mmi = -1.60 + 3.70 * log_a
    return round(max(1.0, min(10.0, mmi)), 2)


def mmi_roman_and_meta(mmi: float) -> dict[str, Any]:
    """Return Roman numeral, Turkish intensity label, and hex color for MMI value."""
    if mmi >= 8.5:
        return {"roman": "IX", "label": "Şiddetli Yıkıcı", "severity": "critical", "hex": "#dc2626"}
    if mmi >= 7.5:
        return {"roman": "VIII", "label": "Yıkıcı", "severity": "critical", "hex": "#ef4444"}
    if mmi >= 6.5:
        return {"roman": "VII", "label": "Çok Güçlü", "severity": "high", "hex": "#f97316"}
    if mmi >= 5.5:
        return {"roman": "VI", "label": "Güçlü", "severity": "moderate", "hex": "#f59e0b"}
    if mmi >= 4.5:
        return {"roman": "V", "label": "Orta", "severity": "low", "hex": "#eab308"}
    return {"roman": "IV", "label": "Hafif", "severity": "minimal", "hex": "#38bdf8"}


def _normal_cdf(z: float) -> float:
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


def estimate_damage_rates(pga_g: float, soil_amplification: float = 1.0) -> dict[str, float]:
    """Log-normal seismic fragility curve returning building damage & road debris probabilities."""
    pga = max(0.005, float(pga_g))
    # Slightly higher fragility on older/alluvial urban stock
    stock_vuln = 1.0 + max(0.0, soil_amplification - 1.0) * 0.35
    eff_pga = pga * stock_vuln

    heavy = _normal_cdf((math.log(eff_pga) - math.log(0.58)) / 0.52) * 0.14
    moderate = _normal_cdf((math.log(eff_pga) - math.log(0.32)) / 0.55) * 0.28
    moderate = max(0.0, moderate - heavy)
    displaced_rate = min(0.45, heavy * 3.8 + moderate * 0.85)
    debris_prob = min(0.88, _normal_cdf((math.log(eff_pga) - math.log(0.38)) / 0.48))
    return {
        "heavy_damage_pct": round(heavy * 100.0, 2),
        "moderate_damage_pct": round(moderate * 100.0, 2),
        "displaced_pct": round(displaced_rate * 100.0, 2),
        "debris_blockage_prob": round(debris_prob, 3),
    }

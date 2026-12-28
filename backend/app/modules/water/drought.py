"""City-agnostic 30-180 day drought & Day-Zero dam storage mass-balance projection."""

from __future__ import annotations

from typing import Any

CRITICAL_FILL_THRESHOLD_PCT = 15.0


def project_drought_scenario(
    *,
    city_slug: str,
    city_name: str,
    dams: list[dict[str, Any]],
    hydrology: dict[str, Any] | None = None,
    horizon_days: int = 180,
    rainfall_anomaly_pct: float = -30.0,
    temp_anomaly_c: float = 1.5,
    leak_reduction_enabled: bool = False,
    night_prv_enabled: bool = False,
    irrigation_ban_enabled: bool = False,
    tiered_tariff_enabled: bool = False,
) -> dict[str, Any]:
    """Simulate daily dam storage balance with and without municipal water conservation policies."""
    days = max(30, min(365, int(horizon_days)))
    rain_anom = max(-70.0, min(50.0, float(rainfall_anomaly_pct)))
    temp_anom = max(-2.0, min(5.0, float(temp_anomaly_c)))

    total_cap_hm3 = sum(float(d.get("capacity_hm3") or d.get("max_volume_hm3") or 0.0) for d in dams)
    if total_cap_hm3 <= 0.0:
        total_cap_hm3 = 800.0

    current_vol_hm3 = 0.0
    for d in dams:
        cap = float(d.get("capacity_hm3") or d.get("max_volume_hm3") or 0.0)
        if "current_volume_hm3" in d and d["current_volume_hm3"] is not None:
            current_vol_hm3 += float(d["current_volume_hm3"])
        else:
            fill = float(d.get("fill_pct") or 60.0) / 100.0
            current_vol_hm3 += cap * fill
    if current_vol_hm3 <= 0.0:
        current_vol_hm3 = total_cap_hm3 * 0.60

    # Derive daily urban consumption (hm3/day): ~0.36% of total reservoir capacity at baseline
    daily_supply_m3 = sum(float(d.get("daily_supply_m3") or 0.0) for d in dams)
    if daily_supply_m3 > 10_000:
        base_demand_hm3 = daily_supply_m3 / 1_000_000.0
    else:
        base_demand_hm3 = total_cap_hm3 * 0.0036

    # Live Open-Meteo 14-day hydrology baseline
    hydro = hydrology or {}
    past_rain = float(hydro.get("past_7d_rain_mm") or 12.0)
    next_rain = float(hydro.get("next_7d_rain_mm") or 10.0)
    et0_14d = float(hydro.get("total_14d_et0_mm") or 26.0)
    net_14d = float(hydro.get("net_balance_mm") or (past_rain + next_rain - et0_14d))

    # Calibrate daily natural inflow & evaporation in hm3/day
    avg_daily_rain_mm = max(0.2, (past_rain + next_rain) / 14.0)
    base_inflow_hm3 = base_demand_hm3 * min(1.05, max(0.22, 0.42 + avg_daily_rain_mm * 0.06))
    eff_inflow_hm3 = max(0.02, base_inflow_hm3 * (1.0 + rain_anom / 100.0))

    avg_daily_et0 = max(0.5, et0_14d / 14.0)
    base_evap_hm3 = total_cap_hm3 * 0.00055 * (1.0 + max(0.0, avg_daily_et0 - 1.5) * 0.14)
    eff_evap_hm3 = base_evap_hm3 * (1.0 + max(-0.2, temp_anom * 0.11))

    # Temperature also nudges urban water demand (+2.2% per +1C)
    temp_demand_mult = 1.0 + max(-0.08, temp_anom * 0.022)
    baseline_demand = base_demand_hm3 * temp_demand_mult

    # Municipal demand-side conservation policies
    policy_savings_pct = 0.0
    active_policies: list[dict[str, Any]] = []
    if leak_reduction_enabled:
        policy_savings_pct += 8.5
        active_policies.append({"id": "leak_reduction", "label": "Kayıp-Kaçak (%22→%14)", "saving_pct": 8.5})
    if night_prv_enabled:
        policy_savings_pct += 4.5
        active_policies.append({"id": "night_prv", "label": "Gece PRV Basınç Yönetimi", "saving_pct": 4.5})
    if irrigation_ban_enabled:
        policy_savings_pct += 5.0
        active_policies.append({"id": "irrigation_ban", "label": "Park & Bahçe Sulama Kısıtı", "saving_pct": 5.0})
    if tiered_tariff_enabled:
        policy_savings_pct += 6.0
        active_policies.append({"id": "tiered_tariff", "label": "Kademeli Tasarruf Tarifesi", "saving_pct": 6.0})

    mitigated_demand = baseline_demand * max(0.65, 1.0 - policy_savings_pct / 100.0)

    vol_base = current_vol_hm3
    vol_mit = current_vol_hm3
    base_day_zero: int | None = None
    mit_day_zero: int | None = None
    series: list[dict[str, Any]] = []
    sample_step = 5 if days <= 200 else 10

    for day_idx in range(0, days + 1):
        pct_base = round(max(0.0, min(100.0, (vol_base / total_cap_hm3) * 100.0)), 1)
        pct_mit = round(max(0.0, min(100.0, (vol_mit / total_cap_hm3) * 100.0)), 1)

        if base_day_zero is None and pct_base <= CRITICAL_FILL_THRESHOLD_PCT:
            base_day_zero = day_idx
        if mit_day_zero is None and pct_mit <= CRITICAL_FILL_THRESHOLD_PCT:
            mit_day_zero = day_idx

        if day_idx == 0 or day_idx == days or day_idx % sample_step == 0:
            series.append(
                {
                    "day": day_idx,
                    "label": f"{day_idx}. Gün",
                    "baseline_fill_pct": pct_base,
                    "mitigated_fill_pct": pct_mit,
                    "baseline_volume_hm3": round(vol_base, 1),
                    "mitigated_volume_hm3": round(vol_mit, 1),
                }
            )

        # Surface area decreases slightly as reservoirs drop, slightly tempering evaporation
        evap_base_today = eff_evap_hm3 * (0.45 + 0.55 * (pct_base / 100.0))
        evap_mit_today = eff_evap_hm3 * (0.45 + 0.55 * (pct_mit / 100.0))
        vol_base = max(0.0, min(total_cap_hm3, vol_base + eff_inflow_hm3 - baseline_demand - evap_base_today))
        vol_mit = max(0.0, min(total_cap_hm3, vol_mit + eff_inflow_hm3 - mitigated_demand - evap_mit_today))

    # Compute days gained (extend horizon estimate if base hits day zero before horizon)
    if base_day_zero is not None and mit_day_zero is not None:
        days_gained = max(0, mit_day_zero - base_day_zero)
    elif base_day_zero is not None and mit_day_zero is None:
        days_gained = max(0, days - base_day_zero)
    else:
        days_gained = int(round((vol_mit - vol_base) / max(0.05, baseline_demand)))

    cumulative_saved_hm3 = round(max(0.0, (baseline_demand - mitigated_demand) * days), 1)
    saved_hm3 = round(max(cumulative_saved_hm3, vol_mit - vol_base), 1)
    initial_pct = round((current_vol_hm3 / total_cap_hm3) * 100.0, 1)

    return {
        "city": city_slug,
        "city_name": city_name,
        "horizon_days": days,
        "critical_threshold_pct": CRITICAL_FILL_THRESHOLD_PCT,
        "parameters": {
            "rainfall_anomaly_pct": rain_anom,
            "temp_anomaly_c": temp_anom,
            "leak_reduction_enabled": leak_reduction_enabled,
            "night_prv_enabled": night_prv_enabled,
            "irrigation_ban_enabled": irrigation_ban_enabled,
            "tiered_tariff_enabled": tiered_tariff_enabled,
        },
        "hydrology_seed": {
            "past_7d_rain_mm": round(past_rain, 1),
            "next_7d_rain_mm": round(next_rain, 1),
            "total_14d_et0_mm": round(et0_14d, 1),
            "net_balance_mm": round(net_14d, 1),
        },
        "active_policies": active_policies,
        "summary": {
            "initial_fill_pct": initial_pct,
            "total_capacity_hm3": round(total_cap_hm3, 1),
            "final_baseline_pct": series[-1]["baseline_fill_pct"],
            "final_mitigated_pct": series[-1]["mitigated_fill_pct"],
            "baseline_day_zero": base_day_zero,
            "mitigated_day_zero": mit_day_zero,
            "days_gained": days_gained,
            "policy_savings_pct": round(policy_savings_pct, 1),
            "saved_water_hm3": saved_hm3,
            "daily_demand_hm3": round(mitigated_demand, 2),
        },
        "series": series,
    }

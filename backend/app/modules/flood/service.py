"""Service layer orchestrating urban flash flood simulation, live rainfall coupling & alerts."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.messaging.alerts import alert_service
from app.core.redis_ws import publish_event
from app.core.simulation.runtime import CityRuntime
from app.ingestion.weather_feed import fetch_city_weather
from app.modules.flood.engine import flood_engines


async def get_flood_status(runtime: CityRuntime) -> dict[str, Any]:
    return flood_engines.get(runtime.city_slug).get_status()


def _apply_flood_coupling(runtime: CityRuntime, basins: list[dict[str, Any]]) -> list[str]:
    """Close flooded underpass arterials in Traffic and fault flooded substations in Energy."""
    actions: list[str] = []
    closed_basins = [b for b in basins if b["road_closed"]][:3]
    if runtime.traffic.is_initialized and closed_basins:
        for b in closed_basins:
            road_hit = None
            for kw in b.get("road_keywords") or []:
                hits = runtime.traffic.find_entities(
                    entity_type="road", district=b["district_slug"], name_contains=kw
                )
                if hits:
                    road_hit = hits[0]
                    break
            if not road_hit:
                fallback = runtime.traffic.find_entities(entity_type="road", district=b["district_slug"])
                road_hit = fallback[0] if fallback else None
            if road_hit:
                runtime.traffic.set_incident(road_hit.id, "closure", 0.0)
                actions.append(f"Su basan arter kapandı (Ulaşım): {road_hit.name}")

    risky_subs = [b for b in basins if b["substation_at_risk"]][:2]
    if runtime.energy.is_initialized and risky_subs:
        for b in risky_subs:
            sub_hit = None
            for kw in b.get("substation_keywords") or []:
                hits = runtime.energy.find_entities(entity_type="main_substation", name_contains=kw)
                if hits:
                    sub_hit = hits[0]
                    break
            if not sub_hit:
                fallback = runtime.energy.find_entities(
                    entity_type="main_substation", district=b["district_slug"]
                )
                sub_hit = fallback[0] if fallback else None
            if sub_hit:
                runtime.energy.set_node_fault(sub_hit.id, True)
                actions.append(f"Su baskını trafo kesintisi (Enerji): {sub_hit.name}")

    return actions


async def simulate_flood(
    runtime: CityRuntime,
    db: AsyncSession,
    *,
    rain_mm_per_hour: float | None = None,
    duration_hours: float = 2.0,
    use_live_rain: bool = False,
    couple_infrastructure: bool = True,
) -> dict[str, Any]:
    """Run SCS-CN flash flood simulation under the city's asyncio.Lock."""
    async with runtime.lock:
        eng = flood_engines.get(runtime.city_slug)
        source_label = "Manuel Yağış Senaryosu"
        eff_rate = float(rain_mm_per_hour if rain_mm_per_hour is not None else 48.0)

        if use_live_rain:
            weather = await fetch_city_weather(runtime.city_slug, force_refresh=False)
            live_mm = float(weather.get("precipitation_mm") or 0.0)
            if live_mm >= 5.0:
                eff_rate = live_mm
                source_label = f"Canlı Open-Meteo Yağışı ({live_mm:.1f} mm/sa)"
            else:
                eff_rate = max(32.0, live_mm + 35.0)
                source_label = f"Open-Meteo + Sağanak Stres Testi ({eff_rate:.1f} mm/sa)"

        preview = eng.simulate(
            rain_mm_per_hour=eff_rate,
            duration_hours=duration_hours,
            couple_infrastructure=couple_infrastructure,
            source_label=source_label,
            coupled_actions=[],
        )

        if couple_infrastructure:
            coupled_actions = _apply_flood_coupling(runtime, preview["basins"])
            result = eng.simulate(
                rain_mm_per_hour=eff_rate,
                duration_hours=duration_hours,
                couple_infrastructure=True,
                source_label=source_label,
                coupled_actions=coupled_actions,
            )
            await runtime.traffic.sync_state_to_redis()
            await runtime.energy.sync_state_to_redis()
        else:
            result = preview

        summary = result["summary"]
        worst = result["basins"][0] if result["basins"] else None
        coords = [worst["lng"], worst["lat"]] if worst else None
        sev = "critical" if summary["max_water_depth_m"] >= 0.8 else "warning"
        await alert_service.create_and_broadcast(
            db,
            city_slug=runtime.city_slug,
            domain="crisis",
            severity=sev,
            title=f"Kentsel Sel Simülasyonu ({eff_rate:.0f} mm/sa · {duration_hours:.1f} sa)",
            message=(
                f"{summary['flooded_basins_count']} havzada su baskını, "
                f"{summary['closed_underpasses_count']} alt geçit kapalı, "
                f"maks. derinlik {summary['max_water_depth_m']:.2f} m, "
                f"{summary['affected_population']:,} etkilenen kişi."
            ),
            district=runtime.district_label(runtime.water, "all"),
            affected_summary={
                "max_water_depth_m": summary["max_water_depth_m"],
                "closed_underpasses_count": summary["closed_underpasses_count"],
                "affected_population": summary["affected_population"],
            },
            coords=coords,
            commit=True,
            event_type="alerts.new",
        )
        await publish_event(
            "sim.state",
            {"city": runtime.city_slug, "domain": "crisis", "action": "flood_simulate"},
            domain="crisis",
        )
        return result


async def reset_flood(
    runtime: CityRuntime,
    *,
    reset_coupled: bool = True,
) -> dict[str, Any]:
    async with runtime.lock:
        result = flood_engines.get(runtime.city_slug).reset()
        if reset_coupled:
            for eng in (runtime.traffic, runtime.energy):
                if eng.is_initialized:
                    eng.reset_state()
                    await eng.sync_state_to_redis()
        await publish_event(
            "sim.state",
            {"city": runtime.city_slug, "domain": "crisis", "action": "flood_reset"},
            domain="crisis",
        )
        return result

"""Service layer orchestrating earthquake simulation, 4-domain coupling & alerts."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.messaging.alerts import alert_service
from app.core.redis_ws import publish_event
from app.core.simulation.runtime import CityRuntime
from app.modules.earthquake.engine import earthquake_engines


async def _ensure_engine(runtime: CityRuntime, db: AsyncSession):
    eng = earthquake_engines.get(runtime.city_slug)
    if not eng.is_initialized:
        await eng.initialize(db)
    return eng


async def get_earthquake_status(runtime: CityRuntime, db: AsyncSession) -> dict[str, Any]:
    eng = await _ensure_engine(runtime, db)
    return eng.get_status()


def _apply_infrastructure_coupling(
    runtime: CityRuntime,
    district_impacts: list[dict[str, Any]],
    magnitude: float,
) -> list[str]:
    """Inject realistic debris closures, ER mass-casualty surge, pipe burst & substation trip."""
    actions: list[str] = []
    if not district_impacts:
        return actions

    top_districts = [d for d in district_impacts if d["mmi"] >= 6.0][:3]
    if not top_districts:
        top_districts = district_impacts[:1]

    # 1. Traffic: debris road closures in top 2 impacted districts
    if runtime.traffic.is_initialized:
        closed = 0
        for d in top_districts[:2]:
            roads = runtime.traffic.find_entities(entity_type="road", district=d["district_slug"])
            if not roads:
                roads = runtime.traffic.find_entities(entity_type="road")
            if roads:
                runtime.traffic.set_incident(roads[0].id, "closure", 0.0)
                actions.append(f"Enkaz kapanması (Ulaşım): {roads[0].name}")
                closed += 1
        if closed > 0:
            runtime.traffic.set_demand_multiplier(min(1.45, 1.15 + max(0.0, magnitude - 6.0) * 0.15))

    # 2. Health: ER mass-casualty surge at top 2 impacted hospitals
    if runtime.health.is_initialized:
        surge_pts = int(min(115, max(45, (magnitude - 5.5) * 48)))
        for d in top_districts[:2]:
            hosps = runtime.health.find_entities(entity_type="hospital", district=d["district_slug"])
            if not hosps:
                hosps = runtime.health.find_entities(entity_type="hospital")
            if hosps:
                runtime.health.set_surge(hosps[0].id, surge_pts)
                actions.append(f"Acil yaralı akışı (+{surge_pts}): {hosps[0].name}")

    # 3. Water: high-PGA main pipe rupture in hardest-hit district
    if runtime.water.is_initialized and magnitude >= 6.2:
        primary_slug = top_districts[0]["district_slug"]
        pipes = [
            p
            for p in runtime.water.find_entities(entity_type="pipe", district=primary_slug)
            if not p.metadata.get("is_backup")
        ]
        if not pipes:
            pipes = [
                p
                for p in runtime.water.find_entities(entity_type="pipe")
                if not p.metadata.get("is_backup")
            ]
        if pipes:
            runtime.water.set_burst_edge(pipes[0].id, True)
            actions.append(f"İsale hattı hasarı (Su): {pipes[0].name}")

    # 4. Energy: substation trip in hardest-hit district
    if runtime.energy.is_initialized and magnitude >= 6.0:
        primary_slug = top_districts[0]["district_slug"]
        subs = runtime.energy.find_entities(entity_type="main_substation", district=primary_slug)
        if not subs:
            subs = runtime.energy.find_entities(entity_type="main_substation")
        if subs:
            runtime.energy.set_node_fault(subs[0].id, True)
            actions.append(f"Trafo koruması / arıza (Enerji): {subs[0].name}")

    return actions


async def simulate_earthquake(
    runtime: CityRuntime,
    db: AsyncSession,
    *,
    scenario_id: str | None = None,
    magnitude: float | None = None,
    depth_km: float | None = None,
    lng: float | None = None,
    lat: float | None = None,
    couple_infrastructure: bool = True,
) -> dict[str, Any]:
    """Execute GMPE seismic simulation under the city's asyncio.Lock."""
    async with runtime.lock:
        eng = await _ensure_engine(runtime, db)
        presets = {p["id"]: p for p in eng.list_presets()}
        chosen = presets.get(scenario_id or "") if scenario_id else None

        eff_lng = float(lng if lng is not None else (chosen["lng"] if chosen else eng.list_presets()[0]["lng"]))
        eff_lat = float(lat if lat is not None else (chosen["lat"] if chosen else eng.list_presets()[0]["lat"]))
        eff_mag = float(magnitude if magnitude is not None else (chosen["default_magnitude"] if chosen else 7.0))
        eff_depth = float(depth_km if depth_km is not None else (chosen["default_depth_km"] if chosen else 11.0))
        eff_name = chosen["name"] if chosen else f"Özel Merkez Üssü (M{eff_mag:.1f})"

        # First compute seismic intensities to know hardest-hit districts
        preview = eng.simulate(
            magnitude=eff_mag,
            depth_km=eff_depth,
            lng=eff_lng,
            lat=eff_lat,
            scenario_id=scenario_id,
            scenario_name=eff_name,
            couple_infrastructure=couple_infrastructure,
            coupled_actions=[],
        )

        coupled_actions: list[str] = []
        if couple_infrastructure:
            coupled_actions = _apply_infrastructure_coupling(
                runtime, preview["district_impacts"], eff_mag
            )
            result = eng.simulate(
                magnitude=eff_mag,
                depth_km=eff_depth,
                lng=eff_lng,
                lat=eff_lat,
                scenario_id=scenario_id,
                scenario_name=eff_name,
                couple_infrastructure=True,
                coupled_actions=coupled_actions,
            )
            for domain_engine in (runtime.water, runtime.traffic, runtime.energy, runtime.health):
                await domain_engine.sync_state_to_redis()
        else:
            result = preview

        summary = result["summary"]
        sev = "critical" if summary["max_mmi"] >= 7.0 else "warning"
        await alert_service.create_and_broadcast(
            db,
            city_slug=runtime.city_slug,
            domain="crisis",
            severity=sev,
            title=f"Deprem Simülasyonu: {eff_name} (M{eff_mag:.1f})",
            message=(
                f"Maks. Şiddet MMI {summary['max_mmi_roman']} ({summary['max_pga_g']:.2f}g) • "
                f"{summary['heavy_damaged_buildings']:,} ağır hasarlı bina tahmini • "
                f"{summary['displaced_population']:,} toplanma ihtiyacı"
            ),
            district=runtime.district_label(runtime.water, "all"),
            affected_summary={
                "magnitude": eff_mag,
                "max_mmi": summary["max_mmi"],
                "displaced_population": summary["displaced_population"],
            },
            coords=[eff_lng, eff_lat],
            commit=True,
            event_type="alerts.new",
        )
        await publish_event(
            "sim.state",
            {"city": runtime.city_slug, "domain": "crisis", "action": "earthquake_simulate"},
            domain="crisis",
        )
        return result


async def reset_earthquake(
    runtime: CityRuntime,
    db: AsyncSession,
    *,
    reset_coupled: bool = True,
) -> dict[str, Any]:
    async with runtime.lock:
        eng = await _ensure_engine(runtime, db)
        result = eng.reset()
        if reset_coupled:
            for domain_engine in runtime.ordered_engines:
                if domain_engine.is_initialized:
                    domain_engine.reset_state()
                    await domain_engine.sync_state_to_redis()
        await publish_event(
            "sim.state",
            {"city": runtime.city_slug, "domain": "crisis", "action": "earthquake_reset"},
            domain="crisis",
        )
        return result

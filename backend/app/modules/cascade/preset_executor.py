"""City-agnostic declarative preset executor using `EntityQueryPort` (OCP / ISP).

Executes structured `CascadePresetSpec` steps across any city's 5 domain engines
without hardcoded preset IDs or direct access to engine graph/dict internals.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from app.core.simulation.protocols import EntityRef
from app.modules.cascade.schemas import CascadeActionStep, CascadePresetSpec


def _first_match_by_hints(
    engine: Any,
    *,
    entity_type: str | None,
    district: str | None,
    name_hints: Sequence[str],
    exclude_backup: bool = False,
) -> EntityRef | None:
    """Query `EntityQueryPort.find_entities` trying each hint in priority order."""
    for hint in name_hints:
        if not hint:
            continue
        hits = engine.find_entities(entity_type=entity_type, district=district, name_contains=hint)
        if exclude_backup:
            hits = [ref for ref in hits if not ref.metadata.get("is_backup")]
        if hits:
            return hits[0]
    return None


def _resolve_energy_node(
    energy: Any,
    *,
    district: str | None,
    name_hints: Sequence[str],
    entity_type: str = "main_substation",
) -> str | None:
    hit = _first_match_by_hints(energy, entity_type=entity_type, district=district, name_hints=name_hints)
    if hit:
        return hit.id

    candidates = energy.find_entities(entity_type=entity_type, district=district)
    if candidates:
        return candidates[0].id

    if district and entity_type == "main_substation":
        tx_hit = _first_match_by_hints(energy, entity_type="transformer", district=district, name_hints=name_hints)
        if tx_hit:
            return tx_hit.id
        txs = energy.find_entities(entity_type="transformer", district=district)
        if txs:
            return txs[0].id

    if district:
        citywide = energy.find_entities(entity_type=entity_type)
        if citywide:
            return citywide[0].id
    return None


def _resolve_water_valve(
    water: Any,
    *,
    district: str | None,
    name_hints: Sequence[str],
    prefer_main: bool = True,
) -> str | None:
    if prefer_main:
        hit = _first_match_by_hints(water, entity_type="main_valve", district=district, name_hints=name_hints)
        if hit:
            return hit.id
        mains = water.find_entities(entity_type="main_valve", district=district)
        if mains:
            return mains[0].id

    hit = _first_match_by_hints(water, entity_type="valve", district=district, name_hints=name_hints)
    if hit:
        return hit.id
    valves = water.find_entities(entity_type="valve", district=district)
    if valves:
        return valves[0].id
    if district:
        citywide = water.find_entities(entity_type="main_valve") or water.find_entities(entity_type="valve")
        if citywide:
            return citywide[0].id
    return None


def _resolve_water_pipe(
    water: Any,
    *,
    district: str | None,
    name_hints: Sequence[str],
    prefer_edge_types: Sequence[str] = ("transmission", "distribution"),
) -> str | None:
    hit = _first_match_by_hints(
        water, entity_type="pipe", district=district, name_hints=name_hints, exclude_backup=True
    )
    if hit:
        return hit.id

    for edge_type in prefer_edge_types:
        typed = [
            ref
            for ref in water.find_entities(entity_type=edge_type, district=district)
            if not ref.metadata.get("is_backup")
        ]
        if typed:
            typed.sort(key=lambda r: -float(r.metadata.get("base_flow_ls") or 0.0))
            return typed[0].id

    fallback = [
        ref for ref in water.find_entities(entity_type="pipe", district=district) if not ref.metadata.get("is_backup")
    ]
    return fallback[0].id if fallback else None


def _resolve_traffic_road(
    traffic: Any,
    *,
    district: str | None,
    name_hints: Sequence[str],
) -> str | None:
    hit = _first_match_by_hints(traffic, entity_type="road", district=district, name_hints=name_hints)
    if hit:
        return hit.id
    roads = traffic.find_entities(entity_type="road", district=district)
    if roads:
        return roads[0].id
    if district:
        citywide = traffic.find_entities(entity_type="road")
        if citywide:
            return citywide[0].id
    return None


def _resolve_health_hospital(
    health: Any,
    *,
    district: str | None,
    name_hints: Sequence[str],
) -> str | None:
    hit = _first_match_by_hints(health, entity_type="hospital", district=district, name_hints=name_hints)
    if hit:
        return hit.id
    hosps = health.find_entities(entity_type="hospital", district=district)
    if hosps:
        return hosps[0].id
    if district:
        citywide = health.find_entities(entity_type="hospital")
        if citywide:
            return citywide[0].id
    return None


def synthesize_default_steps(spec: CascadePresetSpec) -> tuple[CascadeActionStep, ...]:
    """Synthesize sensible multi-domain steps when a future city preset omits explicit `steps`."""
    focus = spec.district_focus if spec.district_focus not in ("", "all") else None
    domains = set(spec.domains_involved)
    is_water_primary = bool(spec.domains_involved) and spec.domains_involved[0] == "water"
    steps: list[CascadeActionStep] = []

    if "energy" in domains:
        steps.append(CascadeActionStep(action="energy_peak_load", value=1.22, auto_load_transfer=False))
        steps.append(CascadeActionStep(action="energy_fault", district=focus, entity_type="main_substation"))
    if "water" in domains:
        steps.append(CascadeActionStep(action="water_valve", district=focus, ratio=0.25 if is_water_primary else 0.15))
        if is_water_primary:
            steps.append(CascadeActionStep(action="water_burst", district=focus))
    if "traffic" in domains:
        steps.append(CascadeActionStep(action="traffic_demand", value=1.20))
        steps.append(CascadeActionStep(action="traffic_incident", district=focus, incident_type="closure", capacity_factor=0.0))
    if "health" in domains:
        steps.append(CascadeActionStep(action="health_surge", district=focus, value=55))
        if spec.camera.get("lng") is not None and spec.camera.get("lat") is not None:
            steps.append(
                CascadeActionStep(
                    action="health_isochrone",
                    district=focus,
                    lng=float(spec.camera["lng"]),
                    lat=float(spec.camera["lat"]),
                    origin_name=f"{spec.short_title} 112 Noktası",
                )
            )
    if "education" in domains:
        steps.append(CascadeActionStep(action="education_rush_hour", mode="morning_dropoff"))
    return tuple(steps)


class PresetExecutor:
    """Executes declarative `CascadePresetSpec` steps via narrow `EntityQueryPort` & domain methods."""

    def __init__(self, *, water: Any, traffic: Any, energy: Any, health: Any, education: Any) -> None:
        self._water = water
        self._traffic = traffic
        self._energy = energy
        self._health = health
        self._education = education

    def execute_preset(
        self,
        city_slug: str,
        spec: CascadePresetSpec,
        reset_meta: dict[str, Any],
    ) -> dict[str, Any]:
        """Run all declarative steps for `spec` and return structured mutation records for DB sync."""
        applied: dict[str, Any] = {
            "preset_id": spec.id,
            "city": city_slug,
            "reset": reset_meta,
            "energy_faulted_nodes": [],
            "water_valves": [],
            "water_burst_edges": [],
            "traffic_incidents": [],
            "health_surges": [],
            "health_isochrone": None,
            "education_rush_mode": "normal",
            "education_placed": [],
        }
        steps = spec.steps or synthesize_default_steps(spec)
        for step in steps:
            self._apply_step(step, applied)
        return applied

    def _apply_step(self, step: CascadeActionStep, applied: dict[str, Any]) -> None:
        action = step.action
        if action == "energy_peak_load" and self._energy.is_initialized:
            mult = float(step.value if step.value is not None else 1.20)
            self._energy.set_peak_load(mult, auto_load_transfer=step.auto_load_transfer)
        elif action == "energy_fault" and self._energy.is_initialized:
            nid = _resolve_energy_node(
                self._energy,
                district=step.district,
                name_hints=step.name_hints,
                entity_type=step.entity_type or "main_substation",
            )
            if nid:
                self._energy.set_node_fault(nid, step.faulted)
                if step.faulted:
                    applied["energy_faulted_nodes"].append(nid)
        elif action == "water_valve" and self._water.is_initialized:
            vid = _resolve_water_valve(
                self._water, district=step.district, name_hints=step.name_hints, prefer_main=step.prefer_main
            )
            if vid:
                target_ratio = step.ratio if step.ratio is not None else float(step.value or 0.0)
                ratio = self._water.set_valve_open_ratio(vid, target_ratio)
                applied["water_valves"].append((vid, ratio))
        elif action == "water_burst" and self._water.is_initialized:
            eid = _resolve_water_pipe(
                self._water,
                district=step.district,
                name_hints=step.name_hints,
                prefer_edge_types=step.prefer_edge_types,
            )
            if eid:
                self._water.set_burst_edge(eid, step.active)
                if step.active:
                    applied["water_burst_edges"].append(eid)
        elif action == "traffic_demand" and self._traffic.is_initialized:
            self._traffic.set_demand_multiplier(float(step.value if step.value is not None else 1.20))
        elif action == "traffic_incident" and self._traffic.is_initialized:
            rid = _resolve_traffic_road(self._traffic, district=step.district, name_hints=step.name_hints)
            if rid:
                inc = self._traffic.set_incident(rid, step.incident_type or "closure", step.capacity_factor)
                if inc:
                    applied["traffic_incidents"].append((rid, inc["incident_type"], inc["capacity_factor"]))
        elif action == "health_surge" and self._health.is_initialized:
            hid = _resolve_health_hospital(self._health, district=step.district, name_hints=step.name_hints)
            if hid:
                added = self._health.set_surge(hid, int(step.value if step.value is not None else 55))
                applied["health_surges"].append((hid, added))
        elif action == "health_isochrone" and self._health.is_initialized:
            if step.lng is not None and step.lat is not None:
                applied["health_isochrone"] = self._health.set_isochrone_origin(
                    lng=step.lng, lat=step.lat, origin_name=step.origin_name, district_slug=step.district
                )
        elif action == "education_rush_hour" and self._education.is_initialized:
            target_mode = step.mode or (str(step.value) if step.value else "morning_dropoff")
            applied["education_rush_mode"] = self._education.set_rush_hour(target_mode)
        elif action == "education_place" and self._education.is_initialized:
            if step.lng is not None and step.lat is not None:
                placed = self._education.place_facility(
                    lng=step.lng,
                    lat=step.lat,
                    facility_type=step.facility_type or "primary_school",
                    name=step.name,
                    capacity=step.capacity,
                )
                applied["education_placed"].append(placed["id"])

"""Thin city-agnostic Cross-Module Cascade Orchestrator facade (SRP / OCP / DIP).

Delegates preset execution to `PresetExecutor` (`EntityQueryPort`), risk scoring to
`risk_scorer`, 3D link generation to `link_builder`, and timeline/hotspots to
`timeline_hotspots` — zero hardcoded city presets or direct graph poking.
"""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime
from typing import Any

from app.cities.base import CityPack
from app.cities.registry import DEFAULT_CITY_SLUG, city_registry
from app.core.city_pool import CityEnginePool
from app.core.redis_ws import get_redis
from app.core.simulation.cache import StateCacheMixin
from app.modules.cascade.link_builder import build_cascade_links
from app.modules.cascade.preset_executor import PresetExecutor
from app.modules.cascade.risk_scorer import compute_cascade_risk_and_totals
from app.modules.cascade.schemas import CascadePresetSpec
from app.modules.cascade.timeline_hotspots import build_hotspots, build_timeline
from app.modules.education.engine import education_engines
from app.modules.energy.engine import energy_engines
from app.modules.health.engine import health_engines
from app.modules.traffic.engine import traffic_engines
from app.modules.water.engine import water_engines

logger = logging.getLogger(__name__)


class CascadeSimulationEngine(StateCacheMixin):
    """Per-city cross-domain crisis orchestrator reading declarative presets from `CityPack`."""

    def __init__(self, city_slug: str = DEFAULT_CITY_SLUG) -> None:
        self.city_slug: str = city_registry.normalize_slug(city_slug)
        self.redis_key: str = f"city:{self.city_slug}:cascade:sim:state"
        self.active_preset_id: str | None = None
        self.active_preset_started_at: str | None = None

    @property
    def _water(self) -> Any:
        return water_engines.get(self.city_slug)

    @property
    def _traffic(self) -> Any:
        return traffic_engines.get(self.city_slug)

    @property
    def _energy(self) -> Any:
        return energy_engines.get(self.city_slug)

    @property
    def _health(self) -> Any:
        return health_engines.get(self.city_slug)

    @property
    def _education(self) -> Any:
        return education_engines.get(self.city_slug)

    def _city_pack(self) -> CityPack | None:
        try:
            return city_registry.get(self.city_slug)
        except Exception:
            return None

    def _preset_specs(self) -> list[CascadePresetSpec]:
        pack = self._city_pack()
        if pack is None or not pack.cascade_presets:
            return []
        return [CascadePresetSpec.from_dict(p) for p in pack.cascade_presets]

    def get_presets(self) -> list[dict[str, Any]]:
        """Return public client-facing cascade presets for this city."""
        return [spec.to_public_dict() for spec in self._preset_specs()]

    def presets_by_id(self) -> dict[str, dict[str, Any]]:
        return {p["id"]: p for p in self.get_presets()}

    def specs_by_id(self) -> dict[str, CascadePresetSpec]:
        return {spec.id: spec for spec in self._preset_specs()}

    def _dep_signature(self) -> tuple[int, ...]:
        return (
            self._water.state_version,
            self._traffic.state_version,
            self._energy.state_version,
            self._health.state_version,
            self._education.state_version,
        )

    async def load_redis_state(self) -> None:
        try:
            raw = await get_redis().get(self.redis_key)
            if not raw:
                return
            data = json.loads(raw)
            pid = data.get("active_preset_id")
            if isinstance(pid, str) and pid in self.specs_by_id():
                self.active_preset_id = pid
                self.active_preset_started_at = data.get("started_at")
                self.bump_state_version()
        except Exception as exc:
            logger.debug("Cascade[%s] Redis load skipped: %s", self.city_slug, exc)

    async def sync_state_to_redis(self) -> None:
        payload = {
            "city": self.city_slug,
            "active_preset_id": self.active_preset_id,
            "started_at": self.active_preset_started_at,
        }
        try:
            await get_redis().set(self.redis_key, json.dumps(payload))
        except Exception as exc:
            logger.warning("Cascade[%s] Redis sync failed: %s", self.city_slug, exc)

    def reset_all_engines(self) -> dict[str, Any]:
        """Reset all 5 domain simulation engines for this city cleanly."""
        self.active_preset_id = None
        self.active_preset_started_at = None

        cleared_valves: list[str] = []
        cleared_bursts: list[str] = []
        if self._water.is_initialized:
            cleared_valves, cleared_bursts = self._water.reset_state("all")

        cleared_traffic: list[str] = []
        if self._traffic.is_initialized:
            cleared_traffic = self._traffic.reset_state("all")

        cleared_energy: list[str] = []
        if self._energy.is_initialized:
            cleared_energy = self._energy.reset_state("all")

        if self._health.is_initialized:
            self._health.reset_state("all")
        if self._education.is_initialized:
            self._education.reset_state("all")

        self.bump_state_version()
        return {
            "cleared_water_valves": cleared_valves,
            "cleared_water_bursts": cleared_bursts,
            "cleared_traffic_edges": cleared_traffic,
            "cleared_energy_nodes": cleared_energy,
        }

    def apply_preset(self, preset_id: str) -> dict[str, Any]:
        """Reset all engines and execute the declarative preset via `PresetExecutor`."""
        spec = self.specs_by_id().get(preset_id)
        if spec is None:
            raise ValueError(f"Unknown cascade preset_id '{preset_id}' for city '{self.city_slug}'")

        reset_meta = self.reset_all_engines()
        executor = PresetExecutor(
            water=self._water,
            traffic=self._traffic,
            energy=self._energy,
            health=self._health,
            education=self._education,
        )
        applied = executor.execute_preset(self.city_slug, spec, reset_meta)
        self.active_preset_id = spec.id
        self.active_preset_started_at = datetime.now(UTC).isoformat()
        self.bump_state_version()
        return applied

    def _safe_domain_states(self) -> dict[str, dict[str, Any]]:
        return {
            "water": self._water.compute_state("all") if self._water.is_initialized else {},
            "traffic": self._traffic.compute_state("all") if self._traffic.is_initialized else {},
            "energy": self._energy.compute_state("all") if self._energy.is_initialized else {},
            "health": self._health.compute_state("all") if self._health.is_initialized else {},
            "education": self._education.compute_state("all") if self._education.is_initialized else {},
        }

    def compute_status(self) -> dict[str, Any]:
        """Return memoized unified 5-domain crisis risk, 3D links, timeline, hotspots & totals."""
        return self.get_or_compute_full_state(
            dep_versions=self._dep_signature(),
            compute_fn=self._compute_status_uncached,
        )

    def _compute_status_uncached(self) -> dict[str, Any]:
        pack = self._city_pack()
        states = self._safe_domain_states()
        active_spec = self.specs_by_id().get(self.active_preset_id) if self.active_preset_id else None
        active_preset_out: dict[str, Any] | None = None
        if active_spec is not None:
            active_preset_out = {
                **active_spec.to_public_dict(),
                "started_at": self.active_preset_started_at,
            }

        scored = compute_cascade_risk_and_totals(states, pack, active_preset=active_preset_out)
        water_facs = list((states.get("water") or {}).get("affected_facilities") or ())
        energy_facs = list((states.get("energy") or {}).get("affected_facilities") or ())
        energy_nhs = list((states.get("energy") or {}).get("affected_neighborhoods") or ())

        links = build_cascade_links(
            signals=scored["signals"],
            water_aff_facilities=water_facs,
            energy_aff_facilities=energy_facs,
            city_pack=pack,
        )
        timeline = build_timeline(
            domain_impacts=scored["domain_impacts"],
            signals=scored["signals"],
            active_spec=active_spec,
            city_pack=pack,
        )
        hotspots = build_hotspots(
            signals=scored["signals"],
            energy_aff_nhs=energy_nhs,
            water_aff_facilities=water_facs,
            energy_aff_facilities=energy_facs,
            city_pack=pack,
        )
        return {
            "city": self.city_slug,
            "active_preset": active_preset_out,
            "overall_risk_score": scored["overall_risk_score"],
            "risk_level": scored["risk_level"],
            "domain_impacts": scored["domain_impacts"],
            "cascade_links": links,
            "timeline": timeline,
            "affected_hotspots": hotspots,
            "totals": scored["totals"],
            "domain_summaries": scored["domain_summaries"],
            "timestamp": datetime.now(UTC).isoformat(),
        }


cascade_engines: CityEnginePool[CascadeSimulationEngine] = CityEnginePool(
    lambda slug: CascadeSimulationEngine(slug)
)
cascade_engine = cascade_engines.get(DEFAULT_CITY_SLUG)

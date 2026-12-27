"""Per-city simulation runtime container, asyncio.Lock concurrency guard, and registry."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.cities.registry import DEFAULT_CITY_SLUG, city_registry
from app.core.simulation.protocols import TrafficSpeedContext

if TYPE_CHECKING:
    from app.modules.education.engine import EducationSimulationEngine
    from app.modules.energy.engine import EnergySimulationEngine
    from app.modules.health.engine import HealthSimulationEngine
    from app.modules.traffic.engine import TrafficSimulationEngine
    from app.modules.water.engine import WaterSimulationEngine

logger = logging.getLogger(__name__)

_FALLBACK_SPEED_CONTEXT = TrafficSpeedContext(0.94, 46.0, 32.8, 34.9)


def normalize_district_filter(engine: Any, raw: str | None) -> str:
    """Clamp an optional district query/body value to `engine.valid_districts` or `'all'`."""
    val = (raw or "all").strip().lower()
    valid = getattr(engine, "valid_districts", ("all",))
    return val if val in valid else "all"


def resolve_district_label(
    city_slug: str,
    district_slug: str,
    engine: Any | None = None,
    *,
    fallback: str | None = None,
    all_label: str | None = None,
) -> str:
    """Resolve a human-readable Turkish district display label without hardcoded city maps."""
    d_slug = (district_slug or "all").strip().lower()
    pack = city_registry.get(city_slug)
    if d_slug == "all":
        return all_label or f"{pack.name} Geneli"

    if engine is not None:
        district_names = getattr(engine, "district_names", None)
        if isinstance(district_names, dict) and d_slug in district_names:
            return str(district_names[d_slug])
        districts = getattr(engine, "districts", None)
        if isinstance(districts, dict) and d_slug in districts:
            entry = districts[d_slug]
            if isinstance(entry, dict) and entry.get("name"):
                return str(entry["name"])

    for pilot in pack.pilots:
        if pilot.slug == d_slug:
            return pilot.name
    return fallback or d_slug.title()


class _RuntimeTrafficSpeedPort:
    """Direct in-runtime `TrafficSpeedPort` linking Health to sibling Traffic & Education."""

    def __init__(self, traffic: TrafficSimulationEngine, education: EducationSimulationEngine) -> None:
        self._traffic = traffic
        self._education = education

    def get_speed_context(self, district: str = "all") -> TrafficSpeedContext:
        if not self._traffic.is_initialized:
            return _FALLBACK_SPEED_CONTEXT
        return self._traffic.get_speed_context(district)

    def get_state_version(self) -> int:
        t_ver = self._traffic.get_state_version() if self._traffic.is_initialized else 0
        e_ver = self._education.get_state_version() if self._education.is_initialized else 0
        return t_ver * 1_000_000 + e_ver


class CityRuntime:
    """Isolated per-city simulation bundle guarded by a dedicated `asyncio.Lock`."""

    def __init__(
        self,
        city_slug: str,
        *,
        water: WaterSimulationEngine,
        traffic: TrafficSimulationEngine,
        energy: EnergySimulationEngine,
        health: HealthSimulationEngine,
        education: EducationSimulationEngine,
        lock: asyncio.Lock | None = None,
    ) -> None:
        self.city_slug = city_slug
        self.lock = lock if lock is not None else asyncio.Lock()
        self.water = water
        self.traffic = traffic
        self.energy = energy
        self.health = health
        self.education = education

    def wire_domain_ports(self) -> None:
        """Bind cross-domain read ports (`Education -> Traffic -> Health`) directly in memory."""
        if callable(getattr(self.traffic, "set_education_rush_port", None)):
            self.traffic.set_education_rush_port(self.education)

        speed_port = _RuntimeTrafficSpeedPort(self.traffic, self.education)
        setter = getattr(self.health, "set_traffic_speed_port", None)
        if callable(setter):
            setter(speed_port)
        else:
            self.health._traffic_speed_port = speed_port
            if callable(getattr(self.health, "bump_state_version", None)):
                self.health.bump_state_version()

    @property
    def ordered_engines(self) -> tuple[Any, ...]:
        """Domain engines ordered by dependency (`Education -> Traffic -> Health`)."""
        return (self.water, self.energy, self.education, self.traffic, self.health)

    @property
    def is_initialized(self) -> bool:
        return all(bool(getattr(eng, "is_initialized", False)) for eng in self.ordered_engines)

    def normalize_district(self, engine: Any, raw: str | None) -> str:
        return normalize_district_filter(engine, raw)

    def district_label(
        self, engine: Any, district_slug: str, *, fallback: str | None = None, all_label: str | None = None
    ) -> str:
        return resolve_district_label(
            self.city_slug, district_slug, engine, fallback=fallback, all_label=all_label
        )

    async def initialize(self, session: AsyncSession, force: bool = False) -> None:
        """Initialize all 5 domain engines for this city in dependency order."""
        for engine in self.ordered_engines:
            if force or not engine.is_initialized:
                await engine.initialize(session, force=force)


def _build_runtime_from_pools(city_slug: str) -> CityRuntime:
    """Build `CityRuntime` reusing exact shared engine pool instances (zero split-brain)."""
    from app.modules.education.engine import education_engines
    from app.modules.energy.engine import energy_engines
    from app.modules.health.engine import health_engines
    from app.modules.traffic.engine import traffic_engines
    from app.modules.water.engine import water_engines

    runtime = CityRuntime(
        city_slug,
        water=water_engines.get(city_slug),
        traffic=traffic_engines.get(city_slug),
        energy=energy_engines.get(city_slug),
        health=health_engines.get(city_slug),
        education=education_engines.get(city_slug),
    )
    runtime.wire_domain_ports()
    return runtime


class SimulationRegistry:
    """Application-level registry managing isolated `CityRuntime` instances per city slug."""

    def __init__(self, *, runtime_factory: Callable[[str], CityRuntime] | None = None) -> None:
        self._factory = runtime_factory or _build_runtime_from_pools
        self._runtimes: dict[str, CityRuntime] = {}

    def get(self, city_slug: str | None = None) -> CityRuntime:
        slug = city_registry.normalize_slug(city_slug or DEFAULT_CITY_SLUG)
        runtime = self._runtimes.get(slug)
        if runtime is None:
            runtime = self._factory(slug)
            self._runtimes[slug] = runtime
        return runtime

    def all_runtimes(self) -> dict[str, CityRuntime]:
        return dict(self._runtimes)

    async def ensure_initialized(self, city_slug: str | None, session: AsyncSession) -> CityRuntime:
        """Return an initialized `CityRuntime` for `city_slug`, lazy-warming if needed."""
        runtime = self.get(city_slug)
        if not runtime.is_initialized:
            await runtime.initialize(session, force=False)
        return runtime

    async def initialize_all(self, session: AsyncSession, force: bool = False) -> None:
        """Initialize all registered cities' runtimes in dependency order plus cascade state."""
        from app.modules.cascade.engine import cascade_engines

        slugs = city_registry.slugs()
        for slug in slugs:
            await self.get(slug).initialize(session, force=force)
        await cascade_engines.initialize_all(session, force=force)
        logger.info("SimulationRegistry initialized %d city runtimes (%s).", len(slugs), ", ".join(slugs))


sim_registry = SimulationRegistry()

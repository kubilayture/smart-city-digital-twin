"""Generic per-city simulation engine pool.

Guarantees complete runtime & Redis state isolation between provinces/cities:
simulating a valve closure, roadwork, or blackout in one city NEVER mutates
or leaks into any other registered city.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Generic, TypeVar

from sqlalchemy.ext.asyncio import AsyncSession

from app.cities.registry import DEFAULT_CITY_SLUG, city_registry

T = TypeVar("T")


class CityEnginePool(Generic[T]):
    """Manages one isolated engine instance per registered `city_slug`."""

    def __init__(self, factory: Callable[[str], T]) -> None:
        self._factory = factory
        self._instances: dict[str, T] = {}

    def get(self, city_slug: str | None = None) -> T:
        slug = city_registry.normalize_slug(city_slug or DEFAULT_CITY_SLUG)
        inst = self._instances.get(slug)
        if inst is None:
            inst = self._factory(slug)
            self._instances[slug] = inst
        return inst

    async def initialize_all(self, session: AsyncSession, force: bool = False) -> None:
        for slug in city_registry.slugs():
            inst = self.get(slug)
            init_fn = getattr(inst, "initialize", None)
            if callable(init_fn):
                await init_fn(session, force=force)
            else:
                load_fn = getattr(inst, "load_redis_state", None)
                if callable(load_fn):
                    await load_fn()

    def all_instances(self) -> dict[str, T]:
        return dict(self._instances)

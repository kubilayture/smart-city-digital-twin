"""Version-keyed full-state and per-district simulation state caches."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any


class VersionedDistrictCache:
    """Instance-scoped per-district memoization cache keyed by a composite version tuple.

    Whenever `version_key` changes, all cached district views are cleared in O(1) so
    no stale district projection can ever be served. Safe against class-level mutation
    because every cache instance owns its own private dictionary.
    """

    def __init__(self) -> None:
        self._version_key: tuple[int, ...] | None = None
        self._entries: dict[str, dict[str, Any]] = {}

    @property
    def version_key(self) -> tuple[int, ...] | None:
        return self._version_key

    @property
    def size(self) -> int:
        return len(self._entries)

    def clear(self) -> None:
        """Drop all cached district entries and reset version tracking."""
        self._entries.clear()
        self._version_key = None

    def get(self, district: str, version_key: tuple[int, ...]) -> dict[str, Any] | None:
        """Return cached payload for `district` if `version_key` matches, else `None`."""
        if self._version_key != version_key:
            return None
        return self._entries.get(district)

    def set(
        self,
        district: str,
        version_key: tuple[int, ...],
        value: dict[str, Any],
    ) -> dict[str, Any]:
        """Store `value` under `district`, auto-clearing stale entries if `version_key` changed."""
        if self._version_key != version_key:
            self._entries.clear()
            self._version_key = version_key
        self._entries[district] = value
        return value

    def get_or_compute(
        self,
        district: str,
        version_key: tuple[int, ...],
        compute_fn: Callable[[], dict[str, Any]],
    ) -> dict[str, Any]:
        """Return O(1) cached district view or compute & memoize it for `version_key`."""
        cached = self.get(district, version_key)
        if cached is not None:
            return cached
        return self.set(district, version_key, compute_fn())


class StateCacheMixin:
    """Dirty-flag / dependency-version cache mixin for domain simulation engines.

    Safe to mix into engine classes even without calling `super().__init__()`:
    all class-level defaults are strictly immutable (`int` / `None`), and any
    per-district `VersionedDistrictCache` is lazily created per instance.
    """

    _state_version: int = 0
    _cached_dep_key: tuple[int, ...] | None = None
    _cached_full_state: dict[str, Any] | None = None
    _district_cache: VersionedDistrictCache | None = None

    @property
    def state_version(self) -> int:
        """Current monotonically increasing state version for this engine."""
        return self._state_version

    def _ensure_district_cache(self) -> VersionedDistrictCache:
        cache = self.__dict__.get("_district_cache")
        if cache is None:
            cache = VersionedDistrictCache()
            self._district_cache = cache
        return cache

    def bump_state_version(self) -> int:
        """Increment state version and invalidate both full-state and district caches."""
        self._state_version = int(self._state_version) + 1
        self._cached_full_state = None
        self._cached_dep_key = None
        cache = self.__dict__.get("_district_cache")
        if cache is not None:
            cache.clear()
        return self._state_version

    def get_or_compute_full_state(
        self,
        dep_versions: tuple[int, ...] = (),
        compute_fn: Callable[[], dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """Return O(1) memoized full state when `(self._state_version, *dep_versions)` matches."""
        if compute_fn is None:
            raise ValueError("compute_fn must be provided")
        dep_key = (int(self._state_version), *(int(v) for v in dep_versions))
        if self._cached_full_state is not None and self._cached_dep_key == dep_key:
            return self._cached_full_state

        computed = compute_fn()
        self._cached_full_state = computed
        self._cached_dep_key = dep_key
        return computed

    def get_or_compute_district_state(
        self,
        district: str,
        dep_versions: tuple[int, ...] = (),
        compute_fn: Callable[[], dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """Return O(1) memoized per-district state using an instance-scoped `VersionedDistrictCache`."""
        if compute_fn is None:
            raise ValueError("compute_fn must be provided")
        dep_key = (int(self._state_version), *(int(v) for v in dep_versions))
        return self._ensure_district_cache().get_or_compute(district, dep_key, compute_fn)

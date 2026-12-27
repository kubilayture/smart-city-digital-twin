"""Offline unit tests verifying symmetric CityPacks, manifests, geography policies, MVT SQL & hygiene."""

from __future__ import annotations

import math
from pathlib import Path

from app.cities.registry import city_registry

BACKEND_ROOT = Path(__file__).resolve().parents[2]
CITIES_DIR = BACKEND_ROOT / "app" / "cities"
DATABASE_PY = BACKEND_ROOT / "app" / "core" / "database.py"
MVT_SQL = BACKEND_ROOT / "app" / "core" / "db" / "mvt_functions.sql"

FORBIDDEN_DUPLICATE_DEFS = (
    "def _haversine_km(",
    "def _clamp_inside(",
    "def _curved_line(",
    "def _primary_polygon(",
    "def _partition_voronoi(",
    "def _partition_district_voronoi(",
    "def _norm(",
)


def test_symmetric_city_packs_have_complete_domain_and_frontend_metadata() -> None:
    city_registry.discover()
    slugs = city_registry.slugs()
    assert slugs[0] == "istanbul"
    assert "ankara" in slugs

    for slug in ("istanbul", "ankara"):
        pack = city_registry.get(slug)
        assert pack.kpi_profile is not None
        assert pack.geography_policy is not None
        assert len(pack.pilots) >= 2
        assert len(pack.dams) >= 5
        assert len(pack.transit_lines) >= 4
        assert len(pack.generation_mix) >= 5
        assert len(pack.cascade_presets) >= 2
        assert len(pack.landmarks) >= 10
        assert isinstance(pack.demo_presets, dict)
        assert len(pack.demo_presets.get("health_incidents") or []) >= 3
        assert len(pack.demo_presets.get("education_deficits") or []) >= 3
        assert float(pack.demo_presets.get("energy_base_mw") or 0) > 1000.0
        assert pack.seed_fn is not None

        # Verify generation mix sums cleanly to ~100%
        share_sum = sum(float(item["share_pct"]) for item in pack.generation_mix)
        assert abs(share_sum - 100.0) < 0.01

        # Verify landmark dicts have required 3D coordinates & heights
        for lm in pack.landmarks:
            assert {"name", "lng", "lat", "height", "radius"}.issubset(lm.keys())
            assert lm["height"] > 0

        # Verify cascade presets carry declarative camera & domains
        for preset in pack.cascade_presets:
            assert {"id", "name", "short_title", "description", "severity", "district_focus", "camera", "domains_involved"}.issubset(
                preset.keys()
            )


def test_city_manifests_expose_landmarks_and_demo_presets() -> None:
    city_registry.discover()
    manifests = city_registry.list_manifests()
    by_slug = {m["slug"]: m for m in manifests}

    assert {"istanbul", "ankara"}.issubset(by_slug.keys())
    for slug in ("istanbul", "ankara"):
        m = by_slug[slug]
        assert {
            "slug",
            "name",
            "plate_code",
            "region",
            "population",
            "camera",
            "bbox",
            "branding",
            "pilots",
            "pilot_slugs",
            "open_data",
            "landmarks",
            "demo_presets",
            "weather_coords",
            "enabled",
        }.issubset(m.keys())
        assert isinstance(m["landmarks"], list) and len(m["landmarks"]) >= 10
        assert isinstance(m["demo_presets"], dict)
        assert "health_incidents" in m["demo_presets"]
        assert "education_deficits" in m["demo_presets"]
        assert "energy_base_mw" in m["demo_presets"]


def test_istanbul_and_ankara_geography_policies_are_isolated() -> None:
    city_registry.discover()
    ist_geo = city_registry.get("istanbul").geography_policy
    ank_geo = city_registry.get("ankara").geography_policy

    # Istanbul side classification & Bosphorus/Marmara directional attenuation
    assert ist_geo.classify_side(29.05, 40.98, "kadikoy") == "asia"
    assert ist_geo.classify_side(29.01, 41.05, "besiktas") == "europe"
    assert ist_geo.classify_side(29.06, 40.99, None) == "asia"
    assert ist_geo.classify_side(28.95, 41.01, None) == "europe"

    # Southward into Marmara Sea from Kadıköy coast must be attenuated relative to northward inland
    south_factor = ist_geo.directional_anisotropy(29.04, 40.97, "asia", -math.pi / 2.0, 10)
    north_factor = ist_geo.directional_anisotropy(29.04, 40.97, "asia", math.pi / 2.0, 10)
    assert south_factor < north_factor

    # Ankara has no strait crossing or Marmara attenuation
    assert ank_geo.crosses_strait("merkez", "guney") is False
    assert ank_geo.classify_side(32.85, 39.92, "cankaya") == "merkez"
    ank_factor = ank_geo.directional_anisotropy(32.85, 39.92, "merkez", -math.pi / 2.0, 10)
    assert 0.56 <= ank_factor <= 1.22


def test_mvt_functions_sql_extracted_and_database_py_compact() -> None:
    assert MVT_SQL.exists()
    sql = MVT_SQL.read_text(encoding="utf-8")
    assert "CREATE OR REPLACE FUNCTION public.mvt_districts(" in sql
    assert "CREATE OR REPLACE FUNCTION public.mvt_neighborhoods(" in sql

    db_lines = DATABASE_PY.read_text(encoding="utf-8").splitlines()
    assert len(db_lines) < 170
    assert "mvt_functions.sql" in "\n".join(db_lines)
    assert "CREATE OR REPLACE FUNCTION public.mvt_districts" not in "\n".join(db_lines)


def test_city_logic_files_line_limits_and_zero_duplicate_helpers() -> None:
    logic_files = [
        p
        for p in sorted(CITIES_DIR.rglob("*.py"))
        if "data" not in p.parts and p.name != "data.py"
    ]
    assert len(logic_files) >= 12

    for path in logic_files:
        src = path.read_text(encoding="utf-8")
        line_count = len(src.splitlines())
        if "seeders" in path.parts:
            assert line_count <= 280, f"{path} exceeded 280 lines ({line_count})"
        else:
            assert line_count <= 320, f"{path} exceeded 320 lines ({line_count})"
        for forbidden in FORBIDDEN_DUPLICATE_DEFS:
            assert forbidden not in src, f"Duplicate helper {forbidden!r} found in {path}"


def test_istanbul_seeders_scope_queries_by_city_slug() -> None:
    seeders_dir = CITIES_DIR / "istanbul" / "seeders"
    for path in sorted(seeders_dir.glob("*_seeder.py")):
        src = path.read_text(encoding="utf-8")
        assert "CITY_SLUG" in src, f"{path.name} missing CITY_SLUG"
        assert "city_slug == CITY_SLUG" in src or "city_slug=CITY_SLUG" in src


def test_backward_compatible_module_seed_shims_import_cleanly() -> None:
    from app.modules.education.seed import ISTANBUL_EDUCATION_FACILITIES, seed_education_network
    from app.modules.energy.seed import (
        ISTANBUL_GENERATION_MIX,
        PILOT_ENERGY_EDGE_TYPES,
        PILOT_ENERGY_NODE_TYPES,
        seed_energy_network,
    )
    from app.modules.health.seed import ISTANBUL_HEALTH_FACILITIES, seed_health_network
    from app.modules.traffic.seed import (
        ISTANBUL_TRANSIT_LINES,
        PILOT_TRAFFIC_EDGE_TYPES,
        PILOT_TRAFFIC_NODE_TYPES,
        seed_traffic_network,
    )
    from app.modules.water.seed import ISTANBUL_DAMS, seed_water_network

    assert len(ISTANBUL_DAMS) == 7
    assert len(ISTANBUL_TRANSIT_LINES) == 12
    assert len(ISTANBUL_GENERATION_MIX) == 5
    assert len(ISTANBUL_HEALTH_FACILITIES) == 22
    assert len(ISTANBUL_EDUCATION_FACILITIES) == 31
    assert PILOT_TRAFFIC_NODE_TYPES and PILOT_TRAFFIC_EDGE_TYPES
    assert PILOT_ENERGY_NODE_TYPES and PILOT_ENERGY_EDGE_TYPES
    assert all(
        callable(fn)
        for fn in (
            seed_water_network,
            seed_traffic_network,
            seed_energy_network,
            seed_health_network,
            seed_education_network,
        )
    )

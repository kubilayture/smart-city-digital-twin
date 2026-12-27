"""Unified idempotent Istanbul health & education facility seeder with single utility-linking pass."""

from __future__ import annotations

import logging
from typing import Any

from geoalchemy2.shape import from_shape
from shapely.geometry import Point
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.cities.istanbul.data.districts_catalog import CITY_SLUG
from app.cities.istanbul.data.education_catalog import (
    ISTANBUL_EDUCATION_FACILITIES,
    ISTANBUL_EXTENDED_EDUCATION_FACILITIES,
)
from app.cities.istanbul.data.energy_pilots import FACILITY_TRANSFORMER_MAP
from app.cities.istanbul.data.health_catalog import (
    ISTANBUL_EXTENDED_HEALTH_FACILITIES,
    ISTANBUL_HEALTH_FACILITIES,
)
from app.cities.istanbul.data.water_pilots import PILOT_FACILITY_WATER_MAP
from app.cities.seeding_helpers import link_unlinked_facilities_to_utility
from app.core.models import District, Facility
from app.core.text import normalize_tr

logger = logging.getLogger(__name__)


def _health_props(spec: dict[str, Any]) -> tuple[int, int, dict[str, Any]]:
    cap = int(spec["bed_capacity"])
    occ = int(round(cap * float(spec["base_er_occupancy_pct"]) / 100.0))
    props = {
        "short_name": spec["short_name"],
        "bed_capacity": cap,
        "er_beds": int(spec["er_beds"]),
        "icu_beds": int(spec["icu_beds"]),
        "base_er_occupancy_pct": float(spec["base_er_occupancy_pct"]),
        "base_icu_occupancy_pct": float(spec["base_icu_occupancy_pct"]),
        "ambulances_available": int(spec["ambulances_available"]),
        "trauma_level": int(spec["trauma_level"]),
        "neighborhood": spec["neighborhood"],
        "district_slug": spec["district_slug"],
        "side": spec["side"],
        "is_pilot_district": bool(spec.get("is_pilot_district", False)),
    }
    return cap, occ, props


def _education_props(spec: dict[str, Any]) -> tuple[int, int, dict[str, Any]]:
    cap = int(spec["student_capacity"])
    occ = int(spec["enrolled_students"])
    props = {
        "short_name": spec["short_name"],
        "facility_type": spec["facility_type"],
        "district_slug": spec["district_slug"],
        "neighborhood": spec["neighborhood"],
        "side": spec["side"],
        "student_capacity": cap,
        "enrolled_students": occ,
        "classrooms": int(spec["classrooms"]),
        "shuttle_buses": int(spec["shuttle_buses"]),
        "is_pilot_district": bool(spec.get("is_pilot_district", False)),
    }
    return cap, occ, props


async def _upsert_pilot_facilities(
    session: AsyncSession,
    domain: str,
    specs: list[dict[str, Any]],
    districts_by_slug: dict[str, District],
    existing_by_norm: dict[str, Facility],
) -> tuple[int, int]:
    """Create or enrich canonical pilot/referral facilities for `domain`."""
    created = enriched = 0
    builder = _health_props if domain == "health" else _education_props

    for spec in specs:
        d_slug = str(spec["district_slug"])
        district = districts_by_slug.get(d_slug)
        cap, occ, props = builder(spec)

        match = existing_by_norm.get(normalize_tr(spec["name"]))
        if match is None:
            for alias in spec.get("aliases", ()):
                match = existing_by_norm.get(normalize_tr(alias))
                if match is not None:
                    break

        if match is not None:
            merged = dict(match.properties or {})
            merged.update(props)
            match.properties = merged
            if match.district_id is None and district is not None:
                match.district_id = district.id
            if domain == "education":
                match.capacity = cap
                match.current_occupancy = occ
                match.facility_type = spec["facility_type"]
            else:
                if match.capacity <= 0:
                    match.capacity = cap
                if match.current_occupancy <= 0:
                    match.current_occupancy = occ
            enriched += 1
        else:
            fac = Facility(
                city_slug=CITY_SLUG,
                domain=domain,
                facility_type=spec["facility_type"],
                name=spec["name"],
                district_id=district.id if district else None,
                capacity=cap,
                current_occupancy=occ,
                water_node_id=None,
                energy_node_id=None,
                properties=props,
                geom=from_shape(Point(float(spec["lng"]), float(spec["lat"])), srid=4326),
            )
            session.add(fac)
            existing_by_norm[normalize_tr(spec["name"])] = fac
            created += 1

    return created, enriched


def _insert_extended_facilities(
    session: AsyncSession,
    domain: str,
    specs: list[dict[str, Any]],
    districts_by_slug: dict[str, District],
    existing_by_norm: dict[str, Facility],
    covered_districts: set[str],
) -> int:
    """Insert missing non-pilot district facilities and supplemental flagship landmarks."""
    created = 0
    builder = _health_props if domain == "health" else _education_props

    for spec in specs:
        d_slug = str(spec["district_slug"])
        norm_name = normalize_tr(spec["name"])
        if norm_name in existing_by_norm:
            continue
        if not spec.get("supplemental", False) and d_slug in covered_districts:
            continue

        district = districts_by_slug.get(d_slug)
        cap, occ, props = builder(spec)
        fac = Facility(
            city_slug=CITY_SLUG,
            domain=domain,
            facility_type=spec["facility_type"],
            name=spec["name"],
            district_id=district.id if district else None,
            capacity=cap,
            current_occupancy=occ,
            water_node_id=None,
            energy_node_id=None,
            properties=props,
            geom=from_shape(Point(float(spec["lng"]), float(spec["lat"])), srid=4326),
        )
        session.add(fac)
        existing_by_norm[norm_name] = fac
        created += 1

    return created


async def seed_istanbul_facilities(session: AsyncSession) -> dict[str, int]:
    """Idempotently seed all 39-district Istanbul health & education facilities and link utilities ONCE."""
    districts = (
        await session.scalars(select(District).where(District.city_slug == CITY_SLUG))
    ).all()
    if not districts:
        return {"health_created": 0, "education_created": 0, "water_linked": 0, "energy_linked": 0}

    districts_by_slug = {str(d.slug): d for d in districts}
    slug_by_id = {int(d.id): str(d.slug) for d in districts}

    existing_rows = (
        await session.scalars(
            select(Facility).where(
                Facility.city_slug == CITY_SLUG,
                Facility.domain.in_(["health", "education"]),
            )
        )
    ).all()

    by_norm: dict[str, dict[str, Facility]] = {"health": {}, "education": {}}
    for fac in existing_rows:
        by_norm.setdefault(str(fac.domain), {})[normalize_tr(fac.name)] = fac

    h_pilot_c, _ = await _upsert_pilot_facilities(
        session, "health", ISTANBUL_HEALTH_FACILITIES, districts_by_slug, by_norm["health"]
    )
    e_pilot_c, _ = await _upsert_pilot_facilities(
        session, "education", ISTANBUL_EDUCATION_FACILITIES, districts_by_slug, by_norm["education"]
    )

    covered_health = {
        str((f.properties or {}).get("district_slug") or slug_by_id.get(f.district_id or -1, ""))
        for f in by_norm["health"].values()
    }
    covered_edu = {
        str((f.properties or {}).get("district_slug") or slug_by_id.get(f.district_id or -1, ""))
        for f in by_norm["education"].values()
    }

    h_ext_c = _insert_extended_facilities(
        session, "health", ISTANBUL_EXTENDED_HEALTH_FACILITIES, districts_by_slug, by_norm["health"], covered_health
    )
    e_ext_c = _insert_extended_facilities(
        session, "education", ISTANBUL_EXTENDED_EDUCATION_FACILITIES, districts_by_slug, by_norm["education"], covered_edu
    )
    await session.flush()

    # Single unified cross-domain water & energy utility linking pass
    water_linked = await link_unlinked_facilities_to_utility(
        session,
        CITY_SLUG,
        "water",
        ("junction", "zone_valve", "pump_station", "main_valve"),
        "water_node_id",
        explicit_name_map=PILOT_FACILITY_WATER_MAP,
        overwrite_explicit=True,
    )
    energy_linked = await link_unlinked_facilities_to_utility(
        session,
        CITY_SLUG,
        "energy",
        ("transformer", "main_substation"),
        "energy_node_id",
        explicit_name_map=FACILITY_TRANSFORMER_MAP,
        overwrite_explicit=True,
    )

    await session.commit()
    stats = {
        "health_created": h_pilot_c + h_ext_c,
        "education_created": e_pilot_c + e_ext_c,
        "water_linked": water_linked,
        "energy_linked": energy_linked,
    }
    logger.info("Istanbul facilities seeded & linked: %s", stats)
    return stats

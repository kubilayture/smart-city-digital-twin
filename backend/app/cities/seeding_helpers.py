"""Reusable city-scoped seeding helpers shared by all CityPack seeders."""

from __future__ import annotations

import json
import logging
import math
import random
from collections.abc import Sequence
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from shapely.geometry import shape
from shapely.geometry.base import BaseGeometry
from shapely.validation import make_valid
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.cities.base import CityKpiProfile
from app.core.models import Alert, District, Facility, InfraNode, TelemetryTS
from app.core.spatial.geo_math import haversine_km

logger = logging.getLogger(__name__)


def load_adm2_fallback_geoms(geojson_path: Path) -> dict[str, BaseGeometry]:
    """Load real ADM2 district polygons from a city's bundled `districts.geojson`."""
    if not geojson_path.exists():
        return {}
    try:
        raw = json.loads(geojson_path.read_text(encoding="utf-8"))
        return {
            str((feat.get("properties") or {}).get("slug") or "").strip().lower(): make_valid(
                shape(feat["geometry"])
            )
            for feat in (raw.get("features") or [])
            if (feat.get("properties") or {}).get("slug") and feat.get("geometry")
        }
    except Exception as exc:
        logger.debug("Could not read ADM2 GeoJSON fallback from %s: %s", geojson_path, exc)
        return {}


async def load_city_district_geoms(
    session: AsyncSession,
    city_slug: str,
    geojson_path: Path | None = None,
) -> tuple[dict[str, Any], dict[int, str], dict[str, BaseGeometry]]:
    """Load all PostGIS districts and resolved valid ADM2 geometries for one city."""
    d_rows = (
        await session.execute(
            select(
                District.id,
                District.slug,
                District.name,
                District.side,
                District.population,
                District.center_lng,
                District.center_lat,
                District.geom_lod2.is_not(None).label("has_lod2"),
                func.ST_AsGeoJSON(func.coalesce(District.geom_lod2, District.geom)).label("geojson"),
            )
            .where(District.city_slug == city_slug)
            .order_by(District.slug.asc())
        )
    ).all()

    districts_by_slug: dict[str, Any] = {}
    slug_by_id: dict[int, str] = {}
    geoms_by_slug: dict[str, BaseGeometry] = {}
    adm2_fallback: dict[str, BaseGeometry] | None = None

    for row in d_rows:
        slug = str(row.slug).strip().lower()
        districts_by_slug[slug] = row
        slug_by_id[int(row.id)] = slug
        if row.has_lod2:
            geoms_by_slug[slug] = make_valid(shape(json.loads(row.geojson)))
        else:
            if adm2_fallback is None:
                adm2_fallback = load_adm2_fallback_geoms(geojson_path) if geojson_path else {}
            geoms_by_slug[slug] = adm2_fallback.get(slug) or make_valid(shape(json.loads(row.geojson)))

    return districts_by_slug, slug_by_id, geoms_by_slug


async def link_unlinked_facilities_to_utility(
    session: AsyncSession,
    city_slug: str,
    domain: str,
    node_types: Sequence[str],
    link_key: str,
    *,
    facility_domains: Sequence[str] = ("health", "education"),
    explicit_name_map: dict[str, str] | None = None,
    overwrite_explicit: bool = False,
) -> int:
    """Bind facilities of `city_slug` to their nearest same-district utility node."""
    if link_key not in ("water_node_id", "energy_node_id"):
        raise ValueError(f"Unsupported facility link column: {link_key!r}")

    link_col = getattr(Facility, link_key)
    stmt = select(Facility, func.ST_X(Facility.geom).label("lng"), func.ST_Y(Facility.geom).label("lat")).where(
        Facility.city_slug == city_slug,
        Facility.domain.in_(list(facility_domains)),
    )
    if not (overwrite_explicit and explicit_name_map):
        stmt = stmt.where(link_col.is_(None))
    fac_rows = (await session.execute(stmt)).all()
    if not fac_rows:
        return 0

    d_rows = (await session.execute(select(District.id, District.slug).where(District.city_slug == city_slug))).all()
    slug_by_id = {int(r.id): str(r.slug).strip().lower() for r in d_rows}

    node_rows = (
        await session.execute(
            select(
                InfraNode.id, InfraNode.node_type, InfraNode.district_id, InfraNode.properties,
                func.ST_X(InfraNode.geom).label("lng"), func.ST_Y(InfraNode.geom).label("lat"),
            ).where(
                InfraNode.city_slug == city_slug,
                InfraNode.domain == domain,
                InfraNode.node_type.in_(list(node_types)),
            )
        )
    ).all()
    if not node_rows:
        return 0

    type_rank = {nt: idx for idx, nt in enumerate(node_types)}
    nodes_by_code: dict[str, Any] = {}
    nodes_by_district: dict[str, list[tuple[Any, int, list[str], float, float]]] = {}
    all_nodes: list[tuple[Any, int, list[str], float, float]] = []

    for r in node_rows:
        props = r.properties or {}
        if props.get("code"):
            nodes_by_code[str(props["code"])] = r.id
        d_slug = str(props.get("district_slug") or slug_by_id.get(r.district_id or -1, ""))
        served = [str(s) for s in (props.get("served_neighborhoods") or [props.get("neighborhood")]) if s]
        entry = (r.id, type_rank.get(str(r.node_type), 99), served, float(r.lng), float(r.lat))
        all_nodes.append(entry)
        if d_slug:
            nodes_by_district.setdefault(d_slug, []).append(entry)

    linked = 0
    for fac, lng, lat in fac_rows:
        current_val = getattr(fac, link_key)
        mapped_code = explicit_name_map.get(fac.name) if explicit_name_map else None
        if mapped_code and mapped_code in nodes_by_code:
            target_id = nodes_by_code[mapped_code]
            if current_val != target_id and (current_val is None or overwrite_explicit):
                setattr(fac, link_key, target_id)
                linked += 1
            continue
        if current_val is not None:
            continue

        props = fac.properties or {}
        d_slug = str(props.get("district_slug") or slug_by_id.get(fac.district_id or -1, ""))
        fac_nh = str(props.get("neighborhood") or "")
        pool = nodes_by_district.get(d_slug) or all_nodes
        if not pool:
            continue

        best = min(
            pool,
            key=lambda c: (0 if (fac_nh and fac_nh in c[2]) else 1, c[1], haversine_km((float(lng), float(lat)), (c[3], c[4]))),
        )
        setattr(fac, link_key, best[0])
        linked += 1

    if linked > 0:
        await session.flush()
    return linked


async def seed_baseline_telemetry_24h(
    session: AsyncSession,
    city_slug: str,
    kpi_profile: CityKpiProfile,
    *,
    utc_offset_hours: int = 3,
    seed: int = 20250529,
) -> int:
    """Idempotently seed 24 hours of realistic hourly telemetry for one city."""
    existing = await session.scalar(
        select(func.count(TelemetryTS.time)).where(TelemetryTS.entity_id == city_slug)
    )
    if existing and int(existing) > 0:
        return 0

    rng = random.Random(seed)
    now = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    rows: list[TelemetryTS] = []

    for h in range(24, -1, -1):
        ts = now - timedelta(hours=h)
        lh = (ts.hour + utc_offset_hours) % 24
        am = math.exp(-((lh - 8.5) ** 2) / 6.0)
        pm = math.exp(-((lh - 18.5) ** 2) / 7.5)
        day = math.sin(max(0.0, (lh - 6.0) / 16.0) * math.pi) if 6 <= lh <= 22 else 0.05

        dam = round(max(10.0, min(100.0, kpi_profile.default_dam_pct + 0.35 - (24 - h) * 0.015 + rng.uniform(-0.08, 0.08))), 2)
        flow = round(max(1.0, kpi_profile.default_flow_m3s * (0.86 + 0.25 * day + 0.07 * pm) + rng.uniform(-0.4, 0.4)), 2)
        traf = round(min(94.0, max(14.0, kpi_profile.default_traffic_idx * (0.35 + 0.72 * am + 0.84 * pm + 0.22 * day) + rng.uniform(-2.2, 2.2))), 1)
        spd = round(max(16.0, 68.0 - traf * 0.52 + rng.uniform(-1.5, 1.5)), 1)
        mw = round(max(100.0, kpi_profile.default_mw * (0.72 + 0.28 * day + 0.09 * pm) + rng.uniform(-kpi_profile.default_mw * 0.01, kpi_profile.default_mw * 0.01)), 1)
        er = round(min(92.0, max(48.0, (kpi_profile.default_er_pct - 10.0) + 12.0 * day + 7.5 * pm + rng.uniform(-1.6, 1.6))), 1)
        edu = round(min(99.5, max(91.0, (kpi_profile.default_edu_pct - 0.4) + 1.2 * day + rng.uniform(-0.3, 0.3))), 2)

        for domain, metric, val in (
            ("water", "dam_fill_pct", dam),
            ("water", "supply_flow_m3s", flow),
            ("traffic", "congestion_index", traf),
            ("traffic", "avg_speed_kmh", spd),
            ("energy", "grid_load_mw", mw),
            ("health", "er_occupancy_pct", er),
            ("education", "school_active_pct", edu),
        ):
            rows.append(TelemetryTS(time=ts, domain=domain, entity_id=city_slug, metric=metric, value=val))

    session.add_all(rows)
    return len(rows)


async def seed_initial_alerts(
    session: AsyncSession,
    city_slug: str,
    alerts_spec: Sequence[dict[str, Any]],
) -> int:
    """Idempotently seed initial operational alerts scoped to `city_slug`."""
    existing = await session.scalar(
        select(func.count(Alert.id)).where(Alert.city_slug == city_slug)
    )
    if existing and int(existing) > 0:
        return 0

    now = datetime.now(timezone.utc)
    session.add_all(
        [
            Alert(
                city_slug=city_slug,
                severity=str(spec["severity"]),
                domain=str(spec["domain"]),
                title=str(spec["title"]),
                message=str(spec["message"]),
                district=str(spec["district"]),
                affected_summary=dict(spec.get("affected_summary") or {}),
                acknowledged=False,
                created_at=now - timedelta(minutes=int(spec.get("minutes_ago", 15))),
            )
            for spec in alerts_spec
        ]
    )
    return len(alerts_spec)

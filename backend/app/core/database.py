"""Async SQLAlchemy engine, session factory, and database initialization."""

from __future__ import annotations

import logging
from collections.abc import AsyncGenerator

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import settings
from app.core.models import Base

logger = logging.getLogger(__name__)

engine = create_async_engine(
    settings.async_database_url,
    echo=False,
    pool_pre_ping=True,
    pool_size=10,
    max_overflow=20,
)

AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency yielding an async SQLAlchemy session."""
    async with AsyncSessionLocal() as session:
        yield session


async def init_db() -> None:
    """Ensure extensions, ORM tables, multi-city columns, and TimescaleDB hypertable exist."""
    async with engine.begin() as conn:
        await conn.execute(text("CREATE EXTENSION IF NOT EXISTS timescaledb CASCADE;"))
        await conn.execute(text("CREATE EXTENSION IF NOT EXISTS postgis;"))
        await conn.execute(text('CREATE EXTENSION IF NOT EXISTS "uuid-ossp";'))
        await conn.run_sync(Base.metadata.create_all)

        # Idempotent multi-city schema migration for pre-existing Docker volumes
        for tbl in (
            "districts",
            "neighborhoods",
            "infra_nodes",
            "infra_edges",
            "facilities",
            "scenarios",
            "alerts",
        ):
            await conn.execute(
                text(
                    f"ALTER TABLE {tbl} ADD COLUMN IF NOT EXISTS "
                    "city_slug VARCHAR(64) NOT NULL DEFAULT 'istanbul';"
                )
            )
            await conn.execute(
                text(
                    f"CREATE INDEX IF NOT EXISTS idx_{tbl}_city_slug ON {tbl} (city_slug);"
                )
            )

        # Upgrade districts unique constraint from global (slug) to scoped (city_slug, slug)
        await conn.execute(
            text("ALTER TABLE districts DROP CONSTRAINT IF EXISTS districts_slug_key;")
        )
        await conn.execute(
            text(
                "CREATE UNIQUE INDEX IF NOT EXISTS uq_districts_city_slug "
                "ON districts (city_slug, slug);"
            )
        )
        await conn.execute(
            text(
                "ALTER TABLE districts ALTER COLUMN side TYPE VARCHAR(32);"
            )
        )
        await conn.execute(
            text(
                "ALTER TABLE districts ALTER COLUMN geom TYPE geometry(Geometry, 4326) USING geom;"
            )
        )
        await conn.execute(
            text(
                "ALTER TABLE neighborhoods ALTER COLUMN geom TYPE geometry(Geometry, 4326) USING geom;"
            )
        )

        # Idempotent 3-tier PostGIS LOD geometry columns + GIST spatial indexes
        for tbl in ("districts", "neighborhoods"):
            for lod_col in ("geom_lod0", "geom_lod1", "geom_lod2"):
                await conn.execute(
                    text(
                        f"ALTER TABLE {tbl} ADD COLUMN IF NOT EXISTS "
                        f"{lod_col} geometry(Geometry, 4326);"
                    )
                )
                await conn.execute(
                    text(
                        f"CREATE INDEX IF NOT EXISTS idx_{tbl}_{lod_col} "
                        f"ON {tbl} USING GIST ({lod_col});"
                    )
                )

        await conn.execute(
            text(
                "SELECT create_hypertable('telemetry_ts', 'time', if_not_exists => TRUE);"
            )
        )
        await conn.execute(
            text(
                "CREATE INDEX IF NOT EXISTS idx_telemetry_entity_domain_time "
                "ON telemetry_ts (entity_id, domain, time DESC);"
            )
        )

        # Idempotent LOD-aware PostGIS MVT tile functions for Martin
        await conn.exec_driver_sql(
            """
            CREATE OR REPLACE FUNCTION public.mvt_districts(
                z integer,
                x integer,
                y integer,
                query_params json
            )
            RETURNS bytea
            LANGUAGE plpgsql
            STABLE
            PARALLEL SAFE
            AS $$
            DECLARE
                v_city text := COALESCE(NULLIF(query_params->>'city', ''), 'istanbul');
                v_bounds geometry := ST_TileEnvelope(z, x, y);
                v_bounds_4326 geometry := ST_Expand(ST_Transform(v_bounds, 4326), 0.005);
                v_mvt bytea;
            BEGIN
                WITH selected AS (
                    SELECT
                        d.id,
                        d.slug,
                        d.name,
                        d.is_pilot,
                        d.population,
                        d.city_slug,
                        CASE
                            WHEN z < 11 THEN COALESCE(d.geom_lod0, d.geom)
                            WHEN z < 13 THEN COALESCE(d.geom_lod1, d.geom)
                            ELSE COALESCE(d.geom_lod2, d.geom)
                        END AS g
                    FROM public.districts d
                    WHERE d.city_slug = v_city
                      AND d.geom && v_bounds_4326
                ),
                mvtgeom AS (
                    SELECT
                        s.id,
                        s.slug,
                        s.name,
                        s.is_pilot,
                        s.population,
                        s.city_slug,
                        ST_AsMVTGeom(
                            ST_Transform(s.g, 3857),
                            v_bounds,
                            4096,
                            64,
                            true
                        ) AS geom
                    FROM selected s
                    WHERE s.g IS NOT NULL
                      AND NOT ST_IsEmpty(s.g)
                )
                SELECT COALESCE(ST_AsMVT(mvtgeom, 'mvt_districts', 4096, 'geom'), ''::bytea)
                INTO v_mvt
                FROM mvtgeom
                WHERE geom IS NOT NULL;

                RETURN v_mvt;
            END;
            $$;
            """
        )

        await conn.exec_driver_sql(
            """
            CREATE OR REPLACE FUNCTION public.mvt_neighborhoods(
                z integer,
                x integer,
                y integer,
                query_params json
            )
            RETURNS bytea
            LANGUAGE plpgsql
            STABLE
            PARALLEL SAFE
            AS $$
            DECLARE
                v_city text;
                v_district_slug text;
                v_bounds geometry;
                v_bounds_4326 geometry;
                v_mvt bytea;
            BEGIN
                IF z < 12 THEN
                    RETURN ''::bytea;
                END IF;

                v_city := COALESCE(NULLIF(query_params->>'city', ''), 'istanbul');
                v_district_slug := COALESCE(
                    NULLIF(query_params->>'district_slug', ''),
                    NULLIF(query_params->>'district', '')
                );
                v_bounds := ST_TileEnvelope(z, x, y);
                v_bounds_4326 := ST_Expand(ST_Transform(v_bounds, 4326), 0.003);

                WITH selected AS (
                    SELECT
                        n.id,
                        n.name,
                        n.district_id,
                        d.slug AS district_slug,
                        n.is_pilot,
                        n.population,
                        n.city_slug,
                        COALESCE(n.geom_lod2, n.geom) AS g
                    FROM public.neighborhoods n
                    JOIN public.districts d ON d.id = n.district_id
                    WHERE n.city_slug = v_city
                      AND (v_district_slug IS NULL OR d.slug = v_district_slug)
                      AND n.geom && v_bounds_4326
                ),
                mvtgeom AS (
                    SELECT
                        s.id,
                        s.name,
                        s.district_id,
                        s.district_slug,
                        s.is_pilot,
                        s.population,
                        s.city_slug,
                        ST_AsMVTGeom(
                            ST_Transform(s.g, 3857),
                            v_bounds,
                            4096,
                            64,
                            true
                        ) AS geom
                    FROM selected s
                    WHERE s.g IS NOT NULL
                      AND NOT ST_IsEmpty(s.g)
                )
                SELECT COALESCE(ST_AsMVT(mvtgeom, 'mvt_neighborhoods', 4096, 'geom'), ''::bytea)
                INTO v_mvt
                FROM mvtgeom
                WHERE geom IS NOT NULL;

                RETURN v_mvt;
            END;
            $$;
            """
        )
    logger.info(
        "Database schema, 3-tier LOD columns, MVT functions, and TimescaleDB indexes verified."
    )

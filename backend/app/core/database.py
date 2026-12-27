"""Async SQLAlchemy engine, session factory, and database initialization."""

from __future__ import annotations

import logging
from collections.abc import AsyncGenerator
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import settings
from app.core.models import Base

logger = logging.getLogger(__name__)

MVT_FUNCTIONS_SQL_PATH = Path(__file__).resolve().parent / "db" / "mvt_functions.sql"

MULTI_CITY_TABLES: tuple[str, ...] = (
    "districts",
    "neighborhoods",
    "infra_nodes",
    "infra_edges",
    "facilities",
    "scenarios",
    "alerts",
)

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


def _split_plpgsql_statements(sql_text: str) -> list[str]:
    """Split a SQL file containing `$$;`-terminated PL/pgSQL statements for asyncpg."""
    parts = sql_text.split("$$;")
    return [f"{chunk.strip()}\n$$;" for chunk in parts[:-1] if chunk.strip()]


async def init_db() -> None:
    """Ensure extensions, ORM tables, multi-city columns, MVT functions, and TimescaleDB hypertable exist."""
    mvt_statements = _split_plpgsql_statements(MVT_FUNCTIONS_SQL_PATH.read_text(encoding="utf-8"))

    async with engine.begin() as conn:
        await conn.execute(text("CREATE EXTENSION IF NOT EXISTS timescaledb CASCADE;"))
        await conn.execute(text("CREATE EXTENSION IF NOT EXISTS postgis;"))
        await conn.execute(text('CREATE EXTENSION IF NOT EXISTS "uuid-ossp";'))
        await conn.run_sync(Base.metadata.create_all)

        # Idempotent multi-city schema migration for pre-existing Docker volumes
        for tbl in MULTI_CITY_TABLES:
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
            text("ALTER TABLE districts ALTER COLUMN side TYPE VARCHAR(32);")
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
            text("SELECT create_hypertable('telemetry_ts', 'time', if_not_exists => TRUE);")
        )
        await conn.execute(
            text(
                "CREATE INDEX IF NOT EXISTS idx_telemetry_entity_domain_time "
                "ON telemetry_ts (entity_id, domain, time DESC);"
            )
        )

        # Idempotent LOD-aware PostGIS MVT tile functions for Martin
        for stmt in mvt_statements:
            await conn.exec_driver_sql(stmt)

    logger.info(
        "Database schema, 3-tier LOD columns, MVT functions, and TimescaleDB indexes verified."
    )

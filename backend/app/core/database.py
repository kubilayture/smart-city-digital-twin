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
                "SELECT create_hypertable('telemetry_ts', 'time', if_not_exists => TRUE);"
            )
        )
    logger.info("Database schema, multi-city indexes, and TimescaleDB hypertable verified.")

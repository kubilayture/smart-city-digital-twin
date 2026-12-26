"""SQLAlchemy + GeoAlchemy2 ORM models for Istanbul Digital Twin."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from geoalchemy2 import Geometry
from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    """Declarative base for all ORM models."""


class City(Base):
    """Registered city plugin / province pack metadata."""

    __tablename__ = "cities"

    slug: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    plate_code: Mapped[str] = mapped_column(String(8), nullable=False, default="00")
    region: Mapped[str] = mapped_column(String(64), nullable=False, default="Türkiye")
    population: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    center_lng: Mapped[float] = mapped_column(Float, nullable=False)
    center_lat: Mapped[float] = mapped_column(Float, nullable=False)
    default_zoom: Mapped[float] = mapped_column(Float, nullable=False, default=10.6)
    default_pitch: Mapped[float] = mapped_column(Float, nullable=False, default=48.0)
    default_bearing: Mapped[float] = mapped_column(Float, nullable=False, default=-12.0)
    bbox: Mapped[list[float]] = mapped_column(JSONB, nullable=False, default=list)
    branding: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    pilot_districts: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, nullable=False, default=list
    )
    open_data_config: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict
    )
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class District(Base):
    __tablename__ = "districts"
    __table_args__ = (
        UniqueConstraint("city_slug", "slug", name="uq_districts_city_slug"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    city_slug: Mapped[str] = mapped_column(
        String(64), nullable=False, default="istanbul", index=True
    )
    slug: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    side: Mapped[str] = mapped_column(String(32), nullable=False)
    population: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    area_km2: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    is_pilot: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    center_lng: Mapped[float] = mapped_column(Float, nullable=False)
    center_lat: Mapped[float] = mapped_column(Float, nullable=False)
    metrics: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict
    )
    geom: Mapped[Any] = mapped_column(
        Geometry(geometry_type="GEOMETRY", srid=4326, spatial_index=True),
        nullable=False,
    )
    geom_lod0: Mapped[Any | None] = mapped_column(
        Geometry(geometry_type="GEOMETRY", srid=4326, spatial_index=True),
        nullable=True,
    )
    geom_lod1: Mapped[Any | None] = mapped_column(
        Geometry(geometry_type="GEOMETRY", srid=4326, spatial_index=True),
        nullable=True,
    )
    geom_lod2: Mapped[Any | None] = mapped_column(
        Geometry(geometry_type="GEOMETRY", srid=4326, spatial_index=True),
        nullable=True,
    )

    neighborhoods: Mapped[list["Neighborhood"]] = relationship(
        back_populates="district", cascade="all, delete-orphan"
    )


class Neighborhood(Base):
    __tablename__ = "neighborhoods"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    city_slug: Mapped[str] = mapped_column(
        String(64), nullable=False, default="istanbul", index=True
    )
    district_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("districts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    population: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_pilot: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    center_lng: Mapped[float] = mapped_column(Float, nullable=False)
    center_lat: Mapped[float] = mapped_column(Float, nullable=False)
    metrics: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict
    )
    geom: Mapped[Any] = mapped_column(
        Geometry(geometry_type="GEOMETRY", srid=4326, spatial_index=True),
        nullable=False,
    )
    geom_lod0: Mapped[Any | None] = mapped_column(
        Geometry(geometry_type="GEOMETRY", srid=4326, spatial_index=True),
        nullable=True,
    )
    geom_lod1: Mapped[Any | None] = mapped_column(
        Geometry(geometry_type="GEOMETRY", srid=4326, spatial_index=True),
        nullable=True,
    )
    geom_lod2: Mapped[Any | None] = mapped_column(
        Geometry(geometry_type="GEOMETRY", srid=4326, spatial_index=True),
        nullable=True,
    )

    district: Mapped["District"] = relationship(back_populates="neighborhoods")


class InfraNode(Base):
    __tablename__ = "infra_nodes"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    city_slug: Mapped[str] = mapped_column(
        String(64), nullable=False, default="istanbul", index=True
    )
    domain: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    node_type: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    district_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("districts.id", ondelete="SET NULL"), nullable=True
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="operational")
    properties: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict
    )
    geom: Mapped[Any] = mapped_column(
        Geometry(geometry_type="POINT", srid=4326, spatial_index=True),
        nullable=False,
    )


class InfraEdge(Base):
    __tablename__ = "infra_edges"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    city_slug: Mapped[str] = mapped_column(
        String(64), nullable=False, default="istanbul", index=True
    )
    domain: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    edge_type: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    source_node_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("infra_nodes.id", ondelete="SET NULL"), nullable=True
    )
    target_node_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("infra_nodes.id", ondelete="SET NULL"), nullable=True
    )
    capacity: Mapped[float] = mapped_column(Float, nullable=False, default=100.0)
    current_load: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="operational")
    properties: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict
    )
    geom: Mapped[Any] = mapped_column(
        Geometry(geometry_type="LINESTRING", srid=4326, spatial_index=True),
        nullable=False,
    )


class Facility(Base):
    __tablename__ = "facilities"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    city_slug: Mapped[str] = mapped_column(
        String(64), nullable=False, default="istanbul", index=True
    )
    domain: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    facility_type: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    district_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("districts.id", ondelete="SET NULL"), nullable=True
    )
    capacity: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    current_occupancy: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    water_node_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("infra_nodes.id", ondelete="SET NULL"), nullable=True
    )
    energy_node_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("infra_nodes.id", ondelete="SET NULL"), nullable=True
    )
    properties: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict
    )
    geom: Mapped[Any] = mapped_column(
        Geometry(geometry_type="POINT", srid=4326, spatial_index=True),
        nullable=False,
    )


class TelemetryTS(Base):
    __tablename__ = "telemetry_ts"

    time: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), primary_key=True, nullable=False
    )
    domain: Mapped[str] = mapped_column(String(32), primary_key=True, nullable=False)
    entity_id: Mapped[str] = mapped_column(String(128), primary_key=True, nullable=False)
    metric: Mapped[str] = mapped_column(String(64), primary_key=True, nullable=False)
    value: Mapped[float] = mapped_column(Float, nullable=False)


class Scenario(Base):
    __tablename__ = "scenarios"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    city_slug: Mapped[str] = mapped_column(
        String(64), nullable=False, default="istanbul", index=True
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    domain: Mapped[str] = mapped_column(String(32), nullable=False, default="multi")
    actions: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, nullable=False, default=list
    )
    result_summary: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
    )


class Alert(Base):
    __tablename__ = "alerts"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    city_slug: Mapped[str] = mapped_column(
        String(64), nullable=False, default="istanbul", index=True
    )
    severity: Mapped[str] = mapped_column(String(16), nullable=False, default="info")
    domain: Mapped[str] = mapped_column(String(32), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    district: Mapped[str] = mapped_column(
        String(128), nullable=False, default="İstanbul Geneli"
    )
    affected_summary: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict
    )
    acknowledged: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
    )

-- Istanbul Digital Twin & Smart Municipality Platform
-- PostgreSQL + TimescaleDB + PostGIS initialization

CREATE EXTENSION IF NOT EXISTS timescaledb CASCADE;
CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- Pre-create spatial tables so Martin discovers vector tile sources on first boot
CREATE TABLE IF NOT EXISTS districts (
    id SERIAL PRIMARY KEY,
    slug VARCHAR(64) NOT NULL UNIQUE,
    name VARCHAR(128) NOT NULL,
    side VARCHAR(16) NOT NULL,
    population INTEGER NOT NULL DEFAULT 0,
    area_km2 DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    is_pilot BOOLEAN NOT NULL DEFAULT FALSE,
    center_lng DOUBLE PRECISION NOT NULL,
    center_lat DOUBLE PRECISION NOT NULL,
    metrics JSONB NOT NULL DEFAULT '{}'::jsonb,
    geom geometry(POLYGON, 4326) NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_districts_geom ON districts USING GIST (geom);
CREATE INDEX IF NOT EXISTS idx_districts_slug ON districts (slug);

CREATE TABLE IF NOT EXISTS neighborhoods (
    id SERIAL PRIMARY KEY,
    district_id INTEGER NOT NULL REFERENCES districts(id) ON DELETE CASCADE,
    name VARCHAR(128) NOT NULL,
    population INTEGER NOT NULL DEFAULT 0,
    is_pilot BOOLEAN NOT NULL DEFAULT FALSE,
    center_lng DOUBLE PRECISION NOT NULL,
    center_lat DOUBLE PRECISION NOT NULL,
    metrics JSONB NOT NULL DEFAULT '{}'::jsonb,
    geom geometry(POLYGON, 4326) NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_neighborhoods_geom ON neighborhoods USING GIST (geom);
CREATE INDEX IF NOT EXISTS idx_neighborhoods_district_id ON neighborhoods (district_id);

CREATE TABLE IF NOT EXISTS infra_nodes (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    domain VARCHAR(32) NOT NULL,
    node_type VARCHAR(64) NOT NULL,
    name VARCHAR(160) NOT NULL,
    district_id INTEGER REFERENCES districts(id) ON DELETE SET NULL,
    status VARCHAR(32) NOT NULL DEFAULT 'operational',
    properties JSONB NOT NULL DEFAULT '{}'::jsonb,
    geom geometry(POINT, 4326) NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_infra_nodes_geom ON infra_nodes USING GIST (geom);
CREATE INDEX IF NOT EXISTS idx_infra_nodes_domain ON infra_nodes (domain);

CREATE TABLE IF NOT EXISTS infra_edges (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    domain VARCHAR(32) NOT NULL,
    edge_type VARCHAR(64) NOT NULL,
    name VARCHAR(160) NOT NULL,
    source_node_id UUID REFERENCES infra_nodes(id) ON DELETE SET NULL,
    target_node_id UUID REFERENCES infra_nodes(id) ON DELETE SET NULL,
    capacity DOUBLE PRECISION NOT NULL DEFAULT 100.0,
    current_load DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    status VARCHAR(32) NOT NULL DEFAULT 'operational',
    properties JSONB NOT NULL DEFAULT '{}'::jsonb,
    geom geometry(LINESTRING, 4326) NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_infra_edges_geom ON infra_edges USING GIST (geom);
CREATE INDEX IF NOT EXISTS idx_infra_edges_domain ON infra_edges (domain);

CREATE TABLE IF NOT EXISTS facilities (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    domain VARCHAR(32) NOT NULL,
    facility_type VARCHAR(64) NOT NULL,
    name VARCHAR(160) NOT NULL,
    district_id INTEGER REFERENCES districts(id) ON DELETE SET NULL,
    capacity INTEGER NOT NULL DEFAULT 0,
    current_occupancy INTEGER NOT NULL DEFAULT 0,
    water_node_id UUID REFERENCES infra_nodes(id) ON DELETE SET NULL,
    energy_node_id UUID REFERENCES infra_nodes(id) ON DELETE SET NULL,
    properties JSONB NOT NULL DEFAULT '{}'::jsonb,
    geom geometry(POINT, 4326) NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_facilities_geom ON facilities USING GIST (geom);
CREATE INDEX IF NOT EXISTS idx_facilities_domain ON facilities (domain);

CREATE TABLE IF NOT EXISTS telemetry_ts (
    time TIMESTAMPTZ NOT NULL,
    domain VARCHAR(32) NOT NULL,
    entity_id VARCHAR(128) NOT NULL,
    metric VARCHAR(64) NOT NULL,
    value DOUBLE PRECISION NOT NULL,
    PRIMARY KEY (time, domain, entity_id, metric)
);

SELECT create_hypertable('telemetry_ts', 'time', if_not_exists => TRUE);

CREATE INDEX IF NOT EXISTS idx_telemetry_domain_time ON telemetry_ts (domain, time DESC);

CREATE TABLE IF NOT EXISTS scenarios (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    name VARCHAR(160) NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    domain VARCHAR(32) NOT NULL DEFAULT 'multi',
    actions JSONB NOT NULL DEFAULT '[]'::jsonb,
    result_summary JSONB NOT NULL DEFAULT '{}'::jsonb,
    is_active BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS alerts (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    severity VARCHAR(16) NOT NULL DEFAULT 'info',
    domain VARCHAR(32) NOT NULL,
    title VARCHAR(200) NOT NULL,
    message TEXT NOT NULL,
    district VARCHAR(128) NOT NULL DEFAULT 'İstanbul Geneli',
    affected_summary JSONB NOT NULL DEFAULT '{}'::jsonb,
    acknowledged BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_alerts_ack_created ON alerts (acknowledged, created_at DESC);

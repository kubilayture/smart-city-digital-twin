<div align="center">

# Smart City Digital Twin — Modular Multi-City Command Center

**`smart-city-digital-twin`** · *A Dockerized 3D Geospatial Digital Twin & Infrastructure Simulation Platform with Plug-and-Play City-Pack Isolation*

[![Docker Compose](https://img.shields.io/badge/Docker-7%20Containers-2496ED?logo=docker&logoColor=white)](docker-compose.yml)
[![Multi-City Core](https://img.shields.io/badge/Architecture-Modular%20City--Pack-06b6d4)](docs/ADD_NEW_CITY.md)
[![FastAPI](https://img.shields.io/badge/Backend-FastAPI%20%2B%20NetworkX-009688?logo=fastapi&logoColor=white)](backend/app/main.py)
[![React 19](https://img.shields.io/badge/Frontend-React%2019%20%2B%20Deck.gl%20%2B%20R3F-61DAFB?logo=react&logoColor=black)](frontend/package.json)
[![PostGIS + TimescaleDB](https://img.shields.io/badge/GIS%20%26%20TSDB-PostGIS%20%2B%20TimescaleDB-336791?logo=postgresql&logoColor=white)](docs/ARCHITECTURE.md)
[![License: MIT](https://img.shields.io/badge/License-MIT-emerald.svg)](LICENSE)

*Built for municipal operations and urban engineering: When a main water transmission valve is shut off, which neighborhoods, streets, hospitals, and schools lose pressure? When roadwork closes an arterial corridor, which three alternate streets absorb the diverted traffic and lock up? When a 154 kV substation trips, how much load transfers across backup feeders and how does the failure cascade across all five urban domains?*

*The platform is engineered as a **city-agnostic plugin core**, not a single-city demo. It ships out of the box with two fully isolated city packs — **Istanbul (34, 39 districts)** and **Ankara (06, 25 districts)** — and new cities can be added without modifying core code.*

<br />

<img src="docs/screenshots/01-overview-istanbul-3d.png" alt="Smart City Digital Twin 3D Overview" width="100%" />

</div>

---

## Modular Multi-City (`City-Pack`) Architecture

City data, boundaries, topologies, and simulation states are strictly decoupled from the core platform:

- **Auto-Discovery Registry:** On startup, `backend/app/cities/*/pack.py` modules are discovered automatically, registering each city's camera presets, pilot districts, real administrative boundary polygons (`districts.geojson`), infrastructure networks, and crisis presets.
- **Full Per-City Isolation (`CityEnginePool`):** Every registered city runs its own isolated `Water`, `Traffic`, `Energy`, `Health`, `Education`, and `Cascade` engine instances, scoped Redis state keys (`twin:sim:{city}:{domain}:state`), and city-tagged WebSocket and TimescaleDB streams. Running a crisis simulation in one city has zero effect on any other city.
- **Included City Packs:**
  - **Istanbul (`34`):** 39 real ADM2 administrative district polygons, 3 pilot districts (Kadikoy, Besiktas, Fatih), ISKI/BEDAS/AYEDAS/IBB Open Data integration, and 4 multi-domain crisis drills.
  - **Ankara (`06`):** 25 real ADM2 administrative district polygons, 2 pilot districts (Cankaya, Yenimahalle), ASKI/Baskent EDAS/EGO networks, and 2 capital-city crisis drills.
- **Adding a New City:** Follow the 4-step plugin guide in [docs/ADD_NEW_CITY.md](docs/ADD_NEW_CITY.md) to register a new province or city without touching core code.

---

## Key Capabilities

- **Full-Screen 3D Geospatial Twin:** `MapLibre GL JS` + `Deck.gl` (interleaved WebGL) + `OpenFreeMap` 3D buildings, **64 real ADM2 district boundary polygons** (`geoBoundaries-TUR-ADM2`), and live **Martin PostGIS MVT** vector tiles.
- **Five Live Infrastructure Simulation Engines + Cross-Module Cascade Orchestrator:**
  - **Water Network:** Directed hydraulic DAG pressure solver, valve throttling/closure (`0%–100%`), upstream-pressure-coupled pipe burst physics, 3D dam reservoir cylinder, affected neighborhood/street/hospital/school reporting, and 14-day **Open-Meteo Watershed Hydrology**.
  - **Traffic & Mobility:** FHWA BPR volume-delay model (`alpha = 0.15`, `beta = 4.0`), roadwork/accident/closure incidents, `k = 3` shortest-path diversion routing, animated 3D vehicle flow particles, rail transit corridors, and school-shuttle demand coupling.
  - **Energy Grid:** 154 kV / 34.5 kV feeder tree, substation fault simulation, automatic backup tie load transfer with cable thermal capacity and `0.92` power-factor constraints, plus hospital emergency generator fallback.
  - **Health & Emergency (112):** Live traffic-coupled 5/10/15-minute ambulance response isochrones (accounting for 1.2 min turnout time), ER patient surge simulation, and automatic overflow patient diversion above 96% occupancy.
  - **Education & Campus:** Interactive map placement for new primary schools, high schools, or libraries, 800 m / 2.2x catchment rings, overcrowding relief calculations for nearby schools, and morning/afternoon school shuttle rush-hour zones.
  - **Cross-Module Crisis & What-If Comparison:** Coordinated 5-domain disaster drills, 5-axis risk radar, 3D cascade arcs, scenario save/replay (`POST /api/v1/scenarios/{id}/apply`), and side-by-side What-If comparison.
- **Zero-Cost Real-Time Open Data Feeds (Automatic for Every City):** Live **Open-Meteo** weather and energy-load coupling, **Open-Meteo Air Quality** (`EAQI`, `PM2.5`, `PM10`, `NO2`, `O3`), **Open-Meteo 14-Day Watershed Precipitation & Evapotranspiration**, **EMSC Seismic Portal** regional earthquake events, and CKAN Open Data portal discovery.
- **4D Time-Machine:** 24-hour historical playback scrubber (`1x` / `2x`) powered by `TimescaleDB`, displaying hourly 5-domain KPI snapshots and animating 3D district columns through time.
- **AI Command Copilot (Zero API Cost):** Deterministic natural-language command parser that dynamically inspects the active city's valves, roads, substations, hospitals, and crisis presets to execute live simulations and export downloadable Markdown executive briefings.

---

## Screenshots & Live Scenarios

### Multi-City Switching (`Ankara 06`) & AI Command Copilot
Switching cities in the top HUD flies the 3D camera to Ankara's real ADM2 district boundaries, isolates all telemetry to `ASKI` / capital-city scale, and lets the AI Command Copilot generate a structured briefing from live Open-Meteo, EMSC, and 5-module engine states:

<img src="docs/screenshots/05-multicity-ankara-copilot.png" alt="Multi-City Ankara and AI Command Copilot" width="100%" />

### Water Network — Main Valve Closure & Real-Time Impact Analysis
Closing a main transmission valve (`1200 mm`) to `0%` (`0.00 bar`) immediately computes downstream pressure loss across **87,870 residents**, 3 neighborhoods, 5 streets, **1 hospital, and 3 schools**, highlighting affected zones on the 3D map:

<img src="docs/screenshots/02-water-valve-simulation.png" alt="Water Valve Closure Simulation" width="100%" />

### Traffic & Mobility — Roadwork & 3-Path Alternate Route Diversion
Triggering roadwork on an arterial drops segment speed to `4 km/h` (`+26.1 min` delay), reroutes **1,870 vehicles/hour** across parallel corridors, and flags newly gridlocked connectors in real time:

<img src="docs/screenshots/03-traffic-diversion-3d.png" alt="Traffic Roadwork and Alternate Route Diversion" width="100%" />

### Cross-Module Crisis Engine — 154 kV Substation Cascade
A 154 kV substation failure propagates across energy, water pumping pressure, traffic signalization, 112 ambulance response, and nearby schools, rendered with 3D cascade arcs and a step-by-step impact timeline:

<img src="docs/screenshots/04-crisis-cascade-3d.png" alt="Cross-Module Crisis 3D Cascade" width="100%" />

---

## Quick Start (Docker Compose)

The entire stack — PostgreSQL/PostGIS/TimescaleDB, Redis, Martin MVT, FastAPI backend, multi-city telemetry worker, React frontend, and Nginx — runs via Docker Compose:

```bash
# 1. Clone the repository
git clone https://github.com/kubilayture/smart-city-digital-twin.git
cd smart-city-digital-twin

# 2. Create environment configuration
cp .env.example .env

# 3. Build and start all 7 containers
docker compose up -d --build
```

On first boot, all registered `City-Pack` datasets and real ADM2 PostGIS district polygons are seeded automatically:

| Service | URL | Description |
|---|---|---|
| **Web Command Center** | `http://localhost:3000` | Main 3D application, WebSocket stream, and MVT proxy via Nginx |
| **FastAPI OpenAPI / Swagger** | `http://localhost:8000/docs` | Interactive REST API documentation |
| **Martin PostGIS MVT** | `http://localhost:3001/catalog` | Live PostGIS vector tile catalog |

---

## Tech Stack

| Layer | Technologies |
|---|---|
| **3D Map & Visualization** | MapLibre GL JS 5, Deck.gl 9 (`GeoJsonLayer`, `ColumnLayer`, `TripsLayer`, `ArcLayer`, `MVTLayer`), React Three Fiber, Apache ECharts 5, TanStack Table 8 |
| **Frontend** | React 19, TypeScript 5, Vite 6, Tailwind CSS v4, Zustand, TanStack Query |
| **Backend & Simulation** | Python 3.12, FastAPI (SOLID bounded-context routers & services), SQLAlchemy 2 (Async), GeoAlchemy2, NetworkX, Shapely, HTTPX |
| **Database & Real-Time** | PostgreSQL 16 + PostGIS + TimescaleDB (`timescaledb-ha:pg16-all`), Redis 7 (Pub/Sub & Cache), Martin MVT Tile Server, Nginx |
| **Open Data Sources** | OpenFreeMap, geoBoundaries TUR ADM2, Open-Meteo (Weather, Air Quality, 14-Day Hydrology), EMSC Seismic Portal, CKAN Open Data Portals |

---

## Automated Tests

Run the backend API contract, physics validation, ADM2 polygon, and cross-city isolation test suite:

```bash
docker compose exec -T backend python3 -m unittest -v tests/test_contracts.py
```

Verify frontend TypeScript compilation and production bundle build:

```bash
cd frontend && npm ci && npm run build
```

---

## Documentation

- [System Architecture & Data Transparency Matrix](docs/ARCHITECTURE.md) — 7-container topology, multi-city isolation design, simulation models, and real vs. hybrid data inventory
- [Adding a New City (`CityPack`) Guide](docs/ADD_NEW_CITY.md) — 4-step developer guide for plugging in a new city without modifying core code
- [REST & WebSocket API Reference](docs/API.md) — Complete `/api/v1` endpoint and WebSocket event specification
- [Contributing Guide](CONTRIBUTING.md) — Local development workflow and PR checklist
- [License](LICENSE) — MIT License

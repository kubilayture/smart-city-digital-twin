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

*The platform is engineered as a **city-agnostic SOLID modular monolith**, not a single-city demo. It ships out of the box with two fully isolated city packs — **Istanbul (34, 39 districts)** and **Ankara (06, 25 districts)** — and new cities can be added without modifying core backend or frontend code.*

<br />

<img src="docs/screenshots/01-overview-istanbul-3d.png" alt="Smart City Digital Twin 3D Overview" width="100%" />

</div>

---

## Modular Multi-City (`City-Pack`) & SOLID Architecture

City data, boundaries, skyline landmarks, presets, topologies, and simulation states are strictly decoupled from the core platform:

- **Auto-Discovery Registry:** On startup, `backend/app/cities/*/pack.py` modules are discovered automatically, registering each city's camera presets, `CityKpiProfile`, `CityGeographyPolicy`, pilot districts, 3D skyline `landmarks`, interactive `demo_presets`, real administrative boundary polygons (`districts.geojson`), infrastructure networks, and crisis presets.
- **Full Per-City Isolation (`SimulationRegistry` & `CityEnginePool`):** Every registered city runs its own isolated `Water`, `Traffic`, `Energy`, `Health`, `Education`, and `Cascade` engine instances guarded by per-city `asyncio.Lock` concurrency controls, scoped Redis state keys (`twin:sim:{city}:{domain}:state`), and city-subscribed WebSocket and TimescaleDB streams. Running a crisis simulation in one city has zero effect on any other city.
- **SOLID Bounded-Context Backend:** Simulation physics, state persistence, request orchestration, and HTTP routing are separated into small single-responsibility modules (`app/modules/{domain}/engine/`, `service.py`, thin `router.py`), enforced by automated `ruff` and `pytest` architectural gates (`backend/tests/unit/test_architecture_gates.py`).
- **Modular Code-Split Frontend:** Driven by a declarative `MODULE_REGISTRY` (`frontend/src/modules/registry.ts`), sliced Zustand store (`store/slices/`) with automatic city-switch reset callbacks, reusable Deck.gl layer primitives (`map/deckPrimitives.ts`), shared Analytics UI kit (`EntityDataTable`, `ScenarioActionRow`, `DemandPresetSliderCard`), and lazy-loaded per-module `*MapBridge`, `*AnalyticsPanel`, `*ControlPopover`, and `*BottomBar` bundles (`~83 kB` gzipped main entry).
- **Included City Packs:**
  - **Istanbul (`34`):** All **39 real ADM2 administrative district polygons** with complete 39-district coverage across infrastructure networks and 3D buildings, 3 pilot districts (Kadikoy, Besiktas, Fatih), 38 skyline landmarks, ISKI/BEDAS/AYEDAS/IBB Open Data integration, and 4 multi-domain crisis drills.
  - **Ankara (`06`):** All **25 real ADM2 administrative district polygons**, 2 pilot districts (Cankaya, Yenimahalle), 12 skyline landmarks, ASKI/Baskent EDAS/EGO networks, dynamic `Su (ASKI)` branding, and capital-city crisis drills.
- **Adding a New City:** Follow the 4-step plugin guide in [docs/ADD_NEW_CITY.md](docs/ADD_NEW_CITY.md) to register a new province or city without touching core code.

---

## Key Capabilities

- **60 FPS 3D Geospatial Engine with Real 3D DEM Topography, Fused Real 3D Building Heights, Choropleth Shading, Zoom LOD & Native MSAA Boundaries:** `MapLibre GL JS` + `Deck.gl` (interleaved WebGL) + free AWS Terrarium 3D DEM terrain relief & theme-synced hillshade (`3B Arazi` toggle with native MapLibre terrain-draped impact zones and Deck.gl slope-conforming paths/trips/columns across coastal hills and ~900–1,050m inland plateaus) + citywide **TUM GlobalBuildingAtlas LoD1** fused with **Overture Maps 2026** explicit height/floor tags (`3 m – 380 m`, with oversized sloped structures pre-sliced into 32 m terrain-conforming segments) served as local **PMTiles** via **Martin** (automatic OSM fallback) with dynamic atmosphere lighting (`Night` / `Sunset` / `Day`), **64 real ADM2 district boundary polygons** (`geoBoundaries-TUR-ADM2`) with perceptual choropleth metric shading, game-style **Zoom LOD (`LOD 0 / 1 / 2`)** with `bbox` spatial culling, live **Martin PostGIS MVT** tiles, and a real-time `FPS / LOD` telemetry HUD (`Ctrl+Shift+P`).
- **Eleven Live Municipal Simulation Modes Across Five Core Engines + Cross-Module Cascade:**
  - **Water Network + Drought "Day-Zero" Projection:** Directed hydraulic DAG pressure solver, valve throttling/closure (`0%–100%`), pipe burst physics, 3D dam cylinder, 14-day **Open-Meteo Watershed Hydrology**, plus a **30–365 Day Drought Mass-Balance Simulator** with 4 municipal conservation policy switches (NRW leak reduction, night PRV, irrigation ban, tiered tariff) computing days gained and water saved (`hm³`).
  - **Traffic & Mobility + Rail/BRT Disruption Modal Shift:** FHWA BPR volume-delay model (`alpha = 0.15`, `beta = 4.0`), roadwork/accident/closure incidents, `k = 3` shortest-path diversion routing, animated 3D vehicle particles, plus **Metro / Metrobus / Marmaray / Rail Disruption** calculating passenger spillover, modal shift vehicle injection into parallel surface arterials, and required replacement shuttle buses.
  - **Energy Grid + Urban Heat Island (UHI) & Solar PV / Green Corridor:** 154 kV / 34.5 kV feeder tree, substation fault simulation, automatic backup tie load transfer with thermal and `0.92` power-factor constraints, hospital generator fallback, plus interactive map placement of **Urban Parks**, **Cool Roofs**, and **Public Rooftop Solar PV** coupling live `-MW` grid relief, cooling (`-°C`), and annual `CO2` savings.
  - **Health & Emergency (112):** Live traffic-coupled 5/10/15-minute ambulance response isochrones (1.2 min turnout time), ER patient surge simulation, and automatic overflow patient diversion above 96% occupancy.
  - **Education & Campus:** Interactive map placement for new primary schools, high schools, or libraries, 800 m / 2.2x catchment rings, overcrowding relief calculations, and morning/afternoon school shuttle rush-hour zones.
  - **Cross-Module Crisis, Earthquake (GMPE), Urban Flash Flood (SCS-CN) & Budget ROI Optimizer:** Coordinated 5-domain disaster drills, **Earthquake GMPE/PGA/MMI + Debris + AFAD Assembly Area Capacity** simulator with 4-domain auto-coupling, **SCS-CN Urban Flash Flood & Underpass Inundation** simulator with live Open-Meteo rainfall import, **Inverse Municipal Budget ROI Optimizer** ranking capital investments by protected population and risk drop, plus scenario save/replay and What-If comparison.
- **Zero-Cost Real-Time Open Data Feeds & Automated Threshold Alerts:** Live **Open-Meteo** weather, **Air Quality (`EAQI`)**, **14-Day Watershed Hydrology**, **EMSC Seismic Portal** regional earthquakes, and CKAN Open Data discovery — continuously monitored by `RealEventAlertWatcher` with Redis cooldown deduplication to emit **`[REAL DATA]`** vs **`[SIMULATION]`** alerts with clickable map focus.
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

# 3. (Optional) Build real satellite-measured 3D building PMTiles (GlobalBuildingAtlas LoD1, CC BY-NC 4.0)
#    Requires: brew install duckdb tippecanoe (stores compact PMTiles locally with zero DB bloat)
python3 scripts/build_city_buildings_tiles.py --cities istanbul ankara

# 4. Build and start all 7 containers
docker compose up -d --build
```

On first boot, all registered `City-Pack` datasets and real ADM2 PostGIS district polygons are seeded automatically:

| Service | URL | Description |
|---|---|---|
| **Web Command Center** | `http://localhost:3000` | Main 3D application, city-scoped WebSocket stream, and MVT proxy via Nginx |
| **FastAPI OpenAPI / Swagger** | `http://localhost:8000/docs` | Interactive REST API documentation |
| **Martin PostGIS MVT** | `http://localhost:3001/catalog` | Live PostGIS vector tile catalog |

---

## Tech Stack

| Layer | Technologies |
|---|---|
| **3D Map & Visualization** | MapLibre GL JS 5 (Native MSAA Boundaries + 3D Buildings), Deck.gl 9 (`ColumnLayer`, `PathLayer`, `TripsLayer`, `ArcLayer`, `ScatterplotLayer`, `MVTLayer`), React Three Fiber, Apache ECharts 5, TanStack Table 8 |
| **Frontend** | React 19, TypeScript 5, Vite 6 (Lazy Module Splitting), Tailwind CSS v4, Zustand (Sliced Store), TanStack Query |
| **Backend & Simulation** | Python 3.12, FastAPI (SOLID Bounded-Context Routers, Services & Engines), SQLAlchemy 2 (Async), GeoAlchemy2, NetworkX, Shapely, HTTPX, Ruff, Pytest |
| **Database & Real-Time** | PostgreSQL 16 + PostGIS + TimescaleDB (`timescaledb-ha:pg16-all`), Redis 7 (Pub/Sub & Scoped Sim State), Martin MVT Tile Server, Nginx |
| **Open Data Sources** | GlobalBuildingAtlas LoD1 (TUM, CC BY-NC 4.0), Overture Maps Buildings, AWS Terrarium DEM, OpenFreeMap, geoBoundaries TUR ADM2, Open-Meteo (Weather, Air Quality, 14-Day Hydrology), EMSC Seismic Portal, CKAN Open Data Portals |

---

## Automated Tests & Architecture Gates

Run the full backend lint, unit/physics/SOLID architecture gates, API contract, and characterization test suites:

```bash
# Static lint checks (Ruff)
docker compose exec -T backend ruff check app tests

# Unit tests + solver physics + SOLID architecture gates (81 tests)
docker compose exec -T backend pytest -q tests/unit

# API contract, ADM2 polygon & cross-city isolation tests (9 tests)
docker compose exec -T backend python3 -m unittest -v tests/test_contracts.py

# Simulation characterization regression suite (10 tests)
docker compose exec -T backend pytest -q tests/test_characterization.py
```

Verify frontend TypeScript compilation and lazy-split production bundle build:

```bash
cd frontend && npm ci && npm run build
```

---

## Documentation

- [System Architecture & Data Transparency Matrix](docs/ARCHITECTURE.md) — 7-container topology, SOLID backend/frontend modular design, Zoom LOD & MSAA rendering, simulation models, and real vs. hybrid data inventory
- [Adding a New City (`CityPack`) Guide](docs/ADD_NEW_CITY.md) — 4-step developer guide for plugging in a new city with landmarks and presets without modifying core code
- [REST & WebSocket API Reference](docs/API.md) — Complete `/api/v1` endpoint, spatial LOD query parameter, and city-scoped WebSocket specification
- [Contributing Guide](CONTRIBUTING.md) — Local development workflow, SOLID architecture rules, and PR checklist
- [License](LICENSE) — MIT License

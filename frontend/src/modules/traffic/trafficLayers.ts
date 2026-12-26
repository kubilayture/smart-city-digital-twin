import { PathLayer, ScatterplotLayer, TextLayer } from '@deck.gl/layers';
import { TripsLayer } from '@deck.gl/geo-layers';
import type { Layer, PickingInfo } from '@deck.gl/core';
import type { ViewportLod } from '../../lib/viewportLod';
import type {
  ActiveTrafficIncident,
  DiversionRoute,
  GridlockedStreet,
  TrafficEdge,
  TrafficHoverTarget,
  TrafficNetworkResponse,
  TransitLine,
} from './types';
import {
  hexToRgb,
  INCIDENT_BADGE_TAG_TR,
  isIncidentEdge,
  TRAFFIC_STATUS_META,
} from './utils';

export const TRAFFIC_LOOP_LENGTH = 120;

export interface TrafficVehicleTripDatum {
  id: string;
  path: [number, number, number][];
  timestamps: number[];
  color: [number, number, number];
  width: number;
}

export interface TrafficDiversionTripDatum {
  id: string;
  path: [number, number, number][];
  timestamps: number[];
  color: [number, number, number];
  width: number;
}

interface TrafficDynamicCacheEntry {
  incidentEdges: TrafficEdge[];
  incidents: ActiveTrafficIncident[];
  gridlocked: GridlockedStreet[];
}

const trafficDynamicCache = new WeakMap<TrafficNetworkResponse, TrafficDynamicCacheEntry>();

function getTrafficDynamicCached(network: TrafficNetworkResponse): TrafficDynamicCacheEntry {
  let entry = trafficDynamicCache.get(network);
  if (!entry) {
    entry = {
      incidentEdges: (network.edges ?? []).filter((e) => isIncidentEdge(e)),
      incidents: network.active_incidents ?? [],
      gridlocked: network.gridlocked_streets ?? [],
    };
    trafficDynamicCache.set(network, entry);
  }
  return entry;
}

function getRoadElevation(edge: TrafficEdge): number {
  switch (edge.road_class) {
    case 'highway':
      return 12;
    case 'arterial':
      return 10;
    case 'collector':
      return 8;
    default:
      return 6.5;
  }
}

function getRoadWidthMeters(edge: TrafficEdge): number {
  switch (edge.road_class) {
    case 'highway':
      return 16;
    case 'arterial':
      return 11.5;
    case 'collector':
      return 8;
    default:
      return 5.5;
  }
}

function getRoadClassPriority(edge: TrafficEdge): number {
  const cls =
    edge.road_class === 'highway'
      ? 40000
      : edge.road_class === 'arterial'
        ? 30000
        : edge.road_class === 'collector'
          ? 20000
          : 10000;
  return cls + (edge.current_flow_vph || 0);
}

function getVehicleTripColor(edge: TrafficEdge): [number, number, number] {
  switch (edge.status) {
    case 'free':
      return [167, 243, 208];
    case 'moderate':
      return [254, 240, 138];
    case 'congested':
      return [253, 186, 116];
    case 'gridlock':
      return [252, 165, 165];
    case 'roadwork':
    case 'accident':
      return [253, 164, 175];
    default:
      return [224, 249, 255];
  }
}

function buildPolylineCumDist(path: [number, number, number][]): {
  cumDist: number[];
  totalDist: number;
} {
  const cumDist: number[] = [0];
  let totalDist = 0;
  for (let i = 1; i < path.length; i += 1) {
    const dx = path[i][0] - path[i - 1][0];
    const dy = path[i][1] - path[i - 1][1];
    totalDist += Math.hypot(dx, dy);
    cumDist.push(totalDist);
  }
  return { cumDist, totalDist };
}

/**
 * Precomputes smooth GPU TripsLayer trajectories for live vehicles.
 * Capped by viewport LOD (`80 / 450 / 1200`), prioritizing highways and primary arterials.
 */
export function buildTrafficVehicleTrips(
  edges: TrafficEdge[],
  lod: ViewportLod = 2,
): TrafficVehicleTripDatum[] {
  const maxTrips = lod === 0 ? 80 : lod === 1 ? 450 : 1200;
  const trips: TrafficVehicleTripDatum[] = [];

  const sortedEdges =
    lod < 2
      ? [...edges].sort((a, b) => getRoadClassPriority(b) - getRoadClassPriority(a))
      : edges;

  for (const edge of sortedEdges) {
    if (trips.length >= maxTrips) break;

    if (
      edge.status === 'closed' ||
      edge.incident_type === 'closure' ||
      edge.current_flow_vph <= 0 ||
      edge.current_speed_kmh <= 0.5 ||
      !Array.isArray(edge.coordinates) ||
      edge.coordinates.length < 2
    ) {
      continue;
    }

    const z = getRoadElevation(edge) + 2.2;
    const forwardPath: [number, number, number][] = edge.coordinates.map(
      ([lng, lat]) => [lng, lat, z],
    );
    const { cumDist, totalDist } = buildPolylineCumDist(forwardPath);
    if (totalDist <= 0) continue;

    const speedClamped = Math.max(4, Math.min(95, edge.current_speed_kmh));
    const duration = Math.max(14, Math.min(92, Math.round(1080 / speedClamped)));

    const pulsesPerCycle =
      lod === 0
        ? 2
        : lod === 1
          ? edge.road_class === 'highway'
            ? 3
            : 2
          : edge.road_class === 'highway'
            ? 4
            : edge.road_class === 'arterial'
              ? 3
              : 2;

    const spacing = TRAFFIC_LOOP_LENGTH / pulsesPerCycle;
    const color = getVehicleTripColor(edge);
    const width = Math.max(3.4, getRoadWidthMeters(edge) * 0.52);

    for (let startT = -duration; startT < TRAFFIC_LOOP_LENGTH; startT += spacing) {
      if (trips.length >= maxTrips) break;
      const timestamps = cumDist.map((d) => startT + (d / totalDist) * duration);
      trips.push({
        id: `${edge.id}-f-${startT.toFixed(1)}`,
        path: forwardPath,
        timestamps,
        color,
        width,
      });
    }

    // Reverse lane vehicles at LOD >= 1 (at LOD 0 prioritize broader highway coverage)
    const emitReverse =
      edge.lanes >= 2 && (lod === 2 || (lod === 1 && edge.road_class === 'highway'));
    if (emitReverse && trips.length < maxTrips) {
      const reversePath = [...forwardPath].reverse();
      const rev = buildPolylineCumDist(reversePath);
      const halfOffset = spacing * 0.5;
      for (
        let startT = -duration + halfOffset;
        startT < TRAFFIC_LOOP_LENGTH;
        startT += spacing
      ) {
        if (trips.length >= maxTrips) break;
        const timestamps = rev.cumDist.map(
          (d) => startT + (d / rev.totalDist) * duration,
        );
        trips.push({
          id: `${edge.id}-r-${startT.toFixed(1)}`,
          path: reversePath,
          timestamps,
          color,
          width: width * 0.9,
        });
      }
    }
  }

  return trips;
}

/**
 * Precomputes bright electric-cyan & neon-violet animated diversion trails
 * flowing around blocked streets onto alternative side streets.
 */
export function buildTrafficDiversionTrips(
  routes: DiversionRoute[],
  lod: ViewportLod = 2,
): TrafficDiversionTripDatum[] {
  const maxTrips = lod === 0 ? 60 : lod === 1 ? 220 : 480;
  const trips: TrafficDiversionTripDatum[] = [];

  for (const route of routes) {
    if (trips.length >= maxTrips) break;
    if (!Array.isArray(route.coordinates) || route.coordinates.length < 2) {
      continue;
    }

    const z = 18.5;
    const path: [number, number, number][] = route.coordinates.map(([lng, lat]) => [
      lng,
      lat,
      z,
    ]);
    const { cumDist, totalDist } = buildPolylineCumDist(path);
    if (totalDist <= 0) continue;

    const isPrimary = route.route_rank === 1;
    const color: [number, number, number] = isPrimary
      ? [125, 211, 252]
      : [216, 180, 254];
    const duration = isPrimary ? 34 : 44;
    const spacing = lod === 0 ? 45 : 30;
    const width = isPrimary ? 9.5 : 7.5;

    for (let startT = -duration; startT < TRAFFIC_LOOP_LENGTH; startT += spacing) {
      if (trips.length >= maxTrips) break;
      const timestamps = cumDist.map((d) => startT + (d / totalDist) * duration);
      trips.push({
        id: `div-${route.incident_edge_id}-r${route.route_rank}-${startT.toFixed(1)}`,
        path,
        timestamps,
        color,
        width,
      });
    }
  }

  return trips;
}

export interface TrafficLayerCallbacks {
  onHover: (target: TrafficHoverTarget | null, info: PickingInfo) => void;
  onSelectEdge: (edge: TrafficEdge) => void;
  onSelectIncident: (incident: ActiveTrafficIncident) => void;
  onSelectGridlocked: (street: GridlockedStreet) => void;
}

export interface TrafficStaticLayerParams {
  network?: TrafficNetworkResponse;
  selectedEdgeId: string | null;
  showTransitLines: boolean;
  showDiversions: boolean;
  lod?: ViewportLod;
  callbacks: TrafficLayerCallbacks;
}

export interface TrafficStaticLayerBundle {
  transitLayers: Layer[];
  roadLayers: Layer[];
  diversionLayers: Layer[];
  overLayers: Layer[];
}

/**
 * Builds stable GPU layers for Traffic mode (rebuilt only when network data,
 * LOD, toggles, or road selection changes — never inside the 60 FPS loop).
 */
export function buildTrafficStaticLayers({
  network,
  selectedEdgeId,
  showTransitLines,
  showDiversions,
  lod = 2,
  callbacks,
}: TrafficStaticLayerParams): TrafficStaticLayerBundle {
  const transitLayers: Layer[] = [];
  const roadLayers: Layer[] = [];
  const diversionLayers: Layer[] = [];
  const overLayers: Layer[] = [];

  const transitLines = network?.transit_lines ?? [];
  const edges = network?.edges ?? [];
  const diversionRoutes = network?.diversion_routes ?? [];
  const incidents = network?.active_incidents ?? [];
  const gridlocked = network?.gridlocked_streets ?? [];

  // 1. Istanbul Rail & Transit Lines (Metro / Metrobüs / Marmaray / T1 / Ferry)
  if (showTransitLines && transitLines.length > 0) {
    transitLayers.push(
      new PathLayer<TransitLine>({
        id: 'traffic-transit-glow',
        data: transitLines,
        pickable: false,
        capRounded: true,
        jointRounded: true,
        widthUnits: 'meters',
        widthMinPixels: 4.5,
        widthMaxPixels: 14,
        getPath: (line) =>
          line.coordinates.map(([lng, lat]): [number, number, number] => [lng, lat, 3.5]),
        getWidth: (line) => (line.mode === 'marmaray' || line.mode === 'metrobus' ? 22 : 16),
        getColor: (line) => {
          const [r, g, b] = hexToRgb(line.color, [56, 189, 248]);
          return [r, g, b, 62];
        },
      }),
    );

    transitLayers.push(
      new PathLayer<TransitLine>({
        id: 'traffic-transit-lines',
        data: transitLines,
        pickable: true,
        capRounded: true,
        jointRounded: true,
        widthUnits: 'meters',
        widthMinPixels: 2.2,
        widthMaxPixels: 6.5,
        getPath: (line) =>
          line.coordinates.map(([lng, lat]): [number, number, number] => [lng, lat, 4.4]),
        getWidth: (line) => (line.mode === 'marmaray' || line.mode === 'metrobus' ? 10 : 7.5),
        getColor: (line) => {
          const [r, g, b] = hexToRgb(line.color, [56, 189, 248]);
          return [r, g, b, 220];
        },
        onHover: (info: PickingInfo<TransitLine>) => {
          callbacks.onHover(
            info.object ? { kind: 'transit-line', line: info.object } : null,
            info,
          );
        },
      }),
    );
  }

  // 2. Interactive Road Network — Outer Glow + Clickable Core
  if (edges.length > 0) {
    roadLayers.push(
      new PathLayer<TrafficEdge>({
        id: 'traffic-roads-glow',
        data: edges,
        pickable: false,
        capRounded: true,
        jointRounded: true,
        widthUnits: 'meters',
        widthMinPixels: 5,
        widthMaxPixels: 24,
        getPath: (e) => {
          const z = getRoadElevation(e);
          return e.coordinates.map(([lng, lat]): [number, number, number] => [lng, lat, z]);
        },
        getWidth: (e) => {
          const base = getRoadWidthMeters(e) * 2.35;
          return e.id === selectedEdgeId ? base * 1.45 : base;
        },
        getColor: (e) => {
          if (e.id === selectedEdgeId) return [254, 243, 199, 175];
          const [r, g, b] = TRAFFIC_STATUS_META[e.status]?.rgb ?? [16, 185, 129];
          const alpha =
            e.status === 'gridlock' || isIncidentEdge(e)
              ? 125
              : e.status === 'congested'
                ? 95
                : 62;
          return [r, g, b, alpha];
        },
        updateTriggers: {
          getWidth: [selectedEdgeId],
          getColor: [selectedEdgeId],
        },
      }),
    );

    roadLayers.push(
      new PathLayer<TrafficEdge>({
        id: 'traffic-roads-core',
        data: edges,
        pickable: true,
        capRounded: true,
        jointRounded: true,
        widthUnits: 'meters',
        widthMinPixels: 2.5,
        widthMaxPixels: 11,
        getPath: (e) => {
          const z = getRoadElevation(e) + 0.9;
          return e.coordinates.map(([lng, lat]): [number, number, number] => [lng, lat, z]);
        },
        getWidth: (e) => {
          const base = getRoadWidthMeters(e);
          return e.id === selectedEdgeId ? base * 1.38 : base;
        },
        getColor: (e) => {
          if (e.id === selectedEdgeId) return [255, 251, 235, 255];
          const [r, g, b] = TRAFFIC_STATUS_META[e.status]?.rgb ?? [16, 185, 129];
          return [r, g, b, 242];
        },
        updateTriggers: {
          getWidth: [selectedEdgeId],
          getColor: [selectedEdgeId],
        },
        onHover: (info: PickingInfo<TrafficEdge>) => {
          callbacks.onHover(
            info.object ? { kind: 'traffic-road', edge: info.object } : null,
            info,
          );
        },
        onClick: (info: PickingInfo<TrafficEdge>) => {
          if (info.object) {
            callbacks.onSelectEdge(info.object);
          }
        },
      }),
    );
  }

  // 3. Glowing Alternative Diversion Corridors
  if (showDiversions && diversionRoutes.length > 0) {
    diversionLayers.push(
      new PathLayer<DiversionRoute>({
        id: 'traffic-diversion-corridors-glow',
        data: diversionRoutes,
        pickable: false,
        capRounded: true,
        jointRounded: true,
        widthUnits: 'meters',
        widthMinPixels: 7,
        widthMaxPixels: 26,
        getPath: (r) =>
          r.coordinates.map(([lng, lat]): [number, number, number] => [lng, lat, 15.5]),
        getWidth: (r) => (r.route_rank === 1 ? 26 : 20),
        getColor: (r) =>
          r.route_rank === 1 ? [56, 189, 248, 92] : [168, 85, 247, 82],
      }),
    );

    diversionLayers.push(
      new PathLayer<DiversionRoute>({
        id: 'traffic-diversion-corridors-core',
        data: diversionRoutes,
        pickable: false,
        capRounded: true,
        jointRounded: true,
        widthUnits: 'meters',
        widthMinPixels: 2.5,
        widthMaxPixels: 9,
        getPath: (r) =>
          r.coordinates.map(([lng, lat]): [number, number, number] => [lng, lat, 16.5]),
        getWidth: (r) => (r.route_rank === 1 ? 10 : 7.5),
        getColor: (r) =>
          r.route_rank === 1 ? [56, 189, 248, 225] : [168, 85, 247, 215],
      }),
    );
  }

  // 4. Incident Beacons (Core + LOD-capped Callouts)
  if (incidents.length > 0) {
    overLayers.push(
      new ScatterplotLayer<ActiveTrafficIncident>({
        id: 'traffic-incidents-core',
        data: incidents,
        pickable: true,
        stroked: true,
        filled: true,
        radiusUnits: 'meters',
        radiusMinPixels: 7,
        radiusMaxPixels: 16,
        lineWidthMinPixels: 2,
        getPosition: (inc) => [inc.lng, inc.lat, 24],
        getRadius: 30,
        getFillColor: (inc) =>
          inc.incident_type === 'closure'
            ? [239, 68, 68, 255]
            : inc.incident_type === 'roadwork'
              ? [245, 158, 11, 255]
              : [244, 63, 94, 255],
        getLineColor: [255, 255, 255, 250],
        onHover: (info: PickingInfo<ActiveTrafficIncident>) => {
          callbacks.onHover(
            info.object ? { kind: 'traffic-incident', incident: info.object } : null,
            info,
          );
        },
        onClick: (info: PickingInfo<ActiveTrafficIncident>) => {
          if (info.object) {
            callbacks.onSelectIncident(info.object);
          }
        },
      }),
    );

    const labeledIncidents =
      lod === 0 ? incidents.slice(0, 15) : lod === 1 ? incidents.slice(0, 35) : incidents;

    overLayers.push(
      new TextLayer<ActiveTrafficIncident>({
        id: 'traffic-incidents-labels',
        data: labeledIncidents,
        pickable: false,
        getPosition: (inc) => [inc.lng, inc.lat, 44],
        getText: (inc) =>
          `[${INCIDENT_BADGE_TAG_TR[inc.incident_type] ?? 'OLAY'}] ${inc.road_name}`,
        getSize: 11.5,
        sizeUnits: 'pixels',
        getPixelOffset: [0, -20],
        getColor: [255, 228, 230, 255],
        outlineColor: [30, 4, 14, 245],
        outlineWidth: 3.5,
        fontFamily: 'Inter, sans-serif',
        fontWeight: 700,
        billboard: true,
        characterSet: 'auto',
      }),
    );
  }

  // 5. Gridlocked Streets Beacons (Core + LOD-capped Callouts)
  if (gridlocked.length > 0) {
    overLayers.push(
      new ScatterplotLayer<GridlockedStreet>({
        id: 'traffic-gridlock-core',
        data: gridlocked,
        pickable: true,
        stroked: true,
        filled: true,
        radiusUnits: 'meters',
        radiusMinPixels: 5.5,
        radiusMaxPixels: 13,
        lineWidthMinPixels: 1.8,
        getPosition: (st) => [st.lng, st.lat, 22],
        getRadius: 24,
        getFillColor: [239, 68, 68, 245],
        getLineColor: [254, 202, 202, 245],
        onHover: (info: PickingInfo<GridlockedStreet>) => {
          callbacks.onHover(
            info.object ? { kind: 'traffic-gridlock', street: info.object } : null,
            info,
          );
        },
        onClick: (info: PickingInfo<GridlockedStreet>) => {
          if (info.object) {
            callbacks.onSelectGridlocked(info.object);
          }
        },
      }),
    );

    const gridlockCap = lod === 0 ? 8 : lod === 1 ? 14 : 20;
    const labeledGridlock = [...gridlocked]
      .sort((a, b) => (b.vc_ratio || 0) - (a.vc_ratio || 0))
      .slice(0, gridlockCap);

    overLayers.push(
      new TextLayer<GridlockedStreet>({
        id: 'traffic-gridlock-labels',
        data: labeledGridlock,
        pickable: false,
        getPosition: (st) => [st.lng, st.lat, 38],
        getText: (st) => `[KİLİTLENDİ] ${st.road_name}`,
        getSize: 10.5,
        sizeUnits: 'pixels',
        getPixelOffset: [0, -16],
        getColor: [254, 202, 202, 250],
        outlineColor: [24, 4, 8, 245],
        outlineWidth: 3.2,
        fontFamily: 'Inter, sans-serif',
        fontWeight: 700,
        billboard: true,
        characterSet: 'auto',
      }),
    );
  }

  return { transitLayers, roadLayers, diversionLayers, overLayers };
}

export interface TrafficDynamicLayerParams {
  network?: TrafficNetworkResponse;
  vehicleTrips: TrafficVehicleTripDatum[];
  diversionTrips: TrafficDiversionTripDatum[];
  showVehicleFlow: boolean;
  showDiversions: boolean;
  currentTime: number; // 0..TRAFFIC_LOOP_LENGTH
  pulse: number; // 0..1 sine wave
  lod?: ViewportLod;
}

export interface TrafficDynamicLayerBundle {
  incidentRoadPulseLayer: Layer | null;
  vehicleTripsLayer: Layer | null;
  diversionTripsLayer: Layer | null;
  incidentBeaconPulseLayer: Layer | null;
  gridlockBeaconPulseLayer: Layer | null;
}

/**
 * Zero-allocation per-frame layers updated smoothly at 60 FPS inside rAF.
 * Uses WeakMap-cached arrays and GPU shader uniforms (`widthScale`, `radiusScale`, `opacity`).
 */
export function buildTrafficDynamicLayers({
  network,
  vehicleTrips,
  diversionTrips,
  showVehicleFlow,
  showDiversions,
  currentTime,
  pulse,
}: TrafficDynamicLayerParams): TrafficDynamicLayerBundle {
  let incidentRoadPulseLayer: Layer | null = null;
  let vehicleTripsLayer: Layer | null = null;
  let diversionTripsLayer: Layer | null = null;
  let incidentBeaconPulseLayer: Layer | null = null;
  let gridlockBeaconPulseLayer: Layer | null = null;

  const cached = network ? getTrafficDynamicCached(network) : null;

  // 1. Pulsing Magenta-Rose Halo on Active Incident Roads (GPU uniform widthScale + opacity)
  const incidentEdges = cached?.incidentEdges;
  if (incidentEdges && incidentEdges.length > 0) {
    incidentRoadPulseLayer = new PathLayer<TrafficEdge>({
      id: 'traffic-incident-road-pulse',
      data: incidentEdges,
      pickable: false,
      capRounded: true,
      jointRounded: true,
      widthUnits: 'meters',
      widthMinPixels: 8,
      widthMaxPixels: 30,
      widthScale: 0.88 + pulse * 0.82,
      opacity: 0.42 + pulse * 0.58,
      getPath: (e) => {
        const z = getRoadElevation(e) + 1.4;
        return e.coordinates.map(([lng, lat]): [number, number, number] => [lng, lat, z]);
      },
      getWidth: (e) => getRoadWidthMeters(e) * 2.6,
      getColor: [244, 63, 94, 225],
    });
  }

  // 2. Live Vehicle Flow Particles (TripsLayer)
  if (showVehicleFlow && vehicleTrips.length > 0) {
    vehicleTripsLayer = new TripsLayer<TrafficVehicleTripDatum>({
      id: 'traffic-vehicle-trips',
      data: vehicleTrips,
      pickable: false,
      getPath: (d) => d.path,
      getTimestamps: (d) => d.timestamps,
      getColor: (d) => d.color,
      getWidth: (d) => d.width,
      widthUnits: 'meters',
      widthMinPixels: 2.2,
      widthMaxPixels: 6.8,
      capRounded: true,
      jointRounded: true,
      fadeTrail: true,
      trailLength: 8.5,
      currentTime,
    });
  }

  // 3. Glowing Animated Diversion Flow Trails (TripsLayer)
  if (showDiversions && diversionTrips.length > 0) {
    diversionTripsLayer = new TripsLayer<TrafficDiversionTripDatum>({
      id: 'traffic-diversion-trips',
      data: diversionTrips,
      pickable: false,
      getPath: (d) => d.path,
      getTimestamps: (d) => d.timestamps,
      getColor: (d) => d.color,
      getWidth: (d) => d.width,
      widthUnits: 'meters',
      widthMinPixels: 3.5,
      widthMaxPixels: 10,
      capRounded: true,
      jointRounded: true,
      fadeTrail: true,
      trailLength: 14,
      currentTime,
    });
  }

  // 4. Pulsing Beacon Rings at Active Incidents (GPU uniform radiusScale + opacity)
  const incidents = cached?.incidents;
  if (incidents && incidents.length > 0) {
    incidentBeaconPulseLayer = new ScatterplotLayer<ActiveTrafficIncident>({
      id: 'traffic-incidents-pulse',
      data: incidents,
      pickable: false,
      stroked: true,
      filled: true,
      radiusUnits: 'meters',
      radiusMinPixels: 12,
      radiusMaxPixels: 42,
      lineWidthMinPixels: 2,
      radiusScale: 0.68 + pulse * 1.0,
      opacity: 0.28 + (1 - pulse) * 0.72,
      getPosition: (inc) => [inc.lng, inc.lat, 23],
      getRadius: 68,
      getFillColor: [244, 63, 94, 95],
      getLineColor: [253, 164, 175, 240],
    });
  }

  // 5. Pulsing Beacon Rings on Newly Gridlocked Streets (GPU uniform radiusScale + opacity)
  const gridlocked = cached?.gridlocked;
  if (gridlocked && gridlocked.length > 0) {
    gridlockBeaconPulseLayer = new ScatterplotLayer<GridlockedStreet>({
      id: 'traffic-gridlock-pulse',
      data: gridlocked,
      pickable: false,
      stroked: true,
      filled: true,
      radiusUnits: 'meters',
      radiusMinPixels: 9,
      radiusMaxPixels: 30,
      lineWidthMinPixels: 1.8,
      radiusScale: 0.68 + pulse * 0.96,
      opacity: 0.28 + (1 - pulse) * 0.72,
      getPosition: (st) => [st.lng, st.lat, 21],
      getRadius: 50,
      getFillColor: [239, 68, 68, 82],
      getLineColor: [252, 165, 165, 225],
    });
  }

  return {
    incidentRoadPulseLayer,
    vehicleTripsLayer,
    diversionTripsLayer,
    incidentBeaconPulseLayer,
    gridlockBeaconPulseLayer,
  };
}

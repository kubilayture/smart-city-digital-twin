import { ScatterplotLayer } from '@deck.gl/layers';
import type { Layer, PickingInfo } from '@deck.gl/core';
import type { ViewportLod } from '../../lib/viewportLod';
import {
  buildPolylineCumDist,
  createBillboardLabelLayer,
  createGlowPathPair,
  createPulsingBeaconLayer,
  createPulsingPathLayer,
  createTripsLayer,
  createWeakCache,
  DEFAULT_LOOP_LENGTH,
  LOD_TRIP_CAPS,
  sanitizeCoords,
} from '../../map/deckPrimitives';
import type {
  ActiveTrafficIncident,
  DiversionRoute,
  GridlockedStreet,
  TrafficEdge,
  TrafficHoverTarget,
  TrafficNetworkResponse,
  TransitLine,
} from './types';
import { hexToRgb, INCIDENT_BADGE_TAG_TR, isIncidentEdge, TRAFFIC_STATUS_META } from './utils';

export const TRAFFIC_LOOP_LENGTH = DEFAULT_LOOP_LENGTH;

export interface TrafficVehicleTripDatum {
  id: string;
  path: [number, number, number][];
  timestamps: number[];
  color: [number, number, number];
  width: number;
}

export type TrafficDiversionTripDatum = TrafficVehicleTripDatum;

const getTrafficDynamicCached = createWeakCache((network: TrafficNetworkResponse) => ({
  incidentEdges: (network.edges ?? []).filter((e) => isIncidentEdge(e)),
  incidents: network.active_incidents ?? [],
  gridlocked: network.gridlocked_streets ?? [],
}));

const ROAD_ELEV: Record<string, number> = { highway: 12, arterial: 10, collector: 8 };
const ROAD_WIDTH: Record<string, number> = { highway: 16, arterial: 11.5, collector: 8 };
const getRoadElevation = (e: TrafficEdge) => ROAD_ELEV[e.road_class] ?? 6.5;
const getRoadWidthMeters = (e: TrafficEdge) => ROAD_WIDTH[e.road_class] ?? 5.5;

function getVehicleTripColor(e: TrafficEdge): [number, number, number] {
  switch (e.status) {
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

export function buildTrafficVehicleTrips(
  edges: TrafficEdge[],
  lod: ViewportLod = 2,
): TrafficVehicleTripDatum[] {
  const maxTrips = LOD_TRIP_CAPS[lod];
  const trips: TrafficVehicleTripDatum[] = [];
  const prio = (e: TrafficEdge) =>
    (e.road_class === 'highway'
      ? 40000
      : e.road_class === 'arterial'
        ? 30000
        : e.road_class === 'collector'
          ? 20000
          : 10000) + (e.current_flow_vph || 0);

  const sorted = lod < 2 ? [...edges].sort((a, b) => prio(b) - prio(a)) : edges;

  for (const edge of sorted) {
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
    const forwardPath: [number, number, number][] = edge.coordinates.map(([lng, lat]) => [
      lng,
      lat,
      z,
    ]);
    const { cumDist, totalDist } = buildPolylineCumDist(forwardPath);
    if (totalDist <= 0) continue;

    const duration = Math.max(
      14,
      Math.min(92, Math.round(1080 / Math.max(4, Math.min(95, edge.current_speed_kmh)))),
    );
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

    for (let startT = -duration; startT < TRAFFIC_LOOP_LENGTH && trips.length < maxTrips; startT += spacing) {
      trips.push({
        id: `${edge.id}-f-${startT.toFixed(1)}`,
        path: forwardPath,
        timestamps: cumDist.map((d) => startT + (d / totalDist) * duration),
        color,
        width,
      });
    }

    if (
      edge.lanes >= 2 &&
      (lod === 2 || (lod === 1 && edge.road_class === 'highway')) &&
      trips.length < maxTrips
    ) {
      const reversePath = [...forwardPath].reverse();
      const rev = buildPolylineCumDist(reversePath);
      for (
        let startT = -duration + spacing * 0.5;
        startT < TRAFFIC_LOOP_LENGTH && trips.length < maxTrips;
        startT += spacing
      ) {
        trips.push({
          id: `${edge.id}-r-${startT.toFixed(1)}`,
          path: reversePath,
          timestamps: rev.cumDist.map((d) => startT + (d / rev.totalDist) * duration),
          color,
          width: width * 0.9,
        });
      }
    }
  }
  return trips;
}

export function buildTrafficDiversionTrips(
  routes: DiversionRoute[],
  lod: ViewportLod = 2,
): TrafficDiversionTripDatum[] {
  const maxTrips = lod === 0 ? 60 : lod === 1 ? 220 : 480;
  const trips: TrafficDiversionTripDatum[] = [];

  for (const route of routes) {
    if (trips.length >= maxTrips) break;
    if (!Array.isArray(route.coordinates) || route.coordinates.length < 2) continue;

    const path: [number, number, number][] = route.coordinates.map(([lng, lat]) => [lng, lat, 18.5]);
    const { cumDist, totalDist } = buildPolylineCumDist(path);
    if (totalDist <= 0) continue;

    const isPrimary = route.route_rank === 1;
    const color: [number, number, number] = isPrimary ? [125, 211, 252] : [216, 180, 254];
    const duration = isPrimary ? 34 : 44;
    const spacing = lod === 0 ? 45 : 30;

    for (let startT = -duration; startT < TRAFFIC_LOOP_LENGTH && trips.length < maxTrips; startT += spacing) {
      trips.push({
        id: `div-${route.incident_edge_id}-r${route.route_rank}-${startT.toFixed(1)}`,
        path,
        timestamps: cumDist.map((d) => startT + (d / totalDist) * duration),
        color,
        width: isPrimary ? 9.5 : 7.5,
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

  const validTransitLines = transitLines.filter(
    (line) => sanitizeCoords(line.coordinates).length >= 2,
  );
  if (showTransitLines && validTransitLines.length > 0) {
    transitLayers.push(
      ...createGlowPathPair<TransitLine>({
        glowId: 'traffic-transit-glow',
        coreId: 'traffic-transit-lines',
        data: validTransitLines,
        glowMinPx: 4.5,
        glowMaxPx: 14,
        coreMinPx: 2.2,
        coreMaxPx: 6.5,
        getGlowPath: (line) =>
          sanitizeCoords(line.coordinates).map(
            ([lng, lat]): [number, number, number] => [lng, lat, 3.5],
          ),
        getCorePath: (line) =>
          sanitizeCoords(line.coordinates).map(
            ([lng, lat]): [number, number, number] => [lng, lat, 4.4],
          ),
        getGlowWidth: (line) => (line.mode === 'marmaray' || line.mode === 'metrobus' ? 22 : 16),
        getCoreWidth: (line) => (line.mode === 'marmaray' || line.mode === 'metrobus' ? 10 : 7.5),
        getGlowColor: (line) => [...hexToRgb(line.color, [56, 189, 248]), 62],
        getCoreColor: (line) => [...hexToRgb(line.color, [56, 189, 248]), 220],
        onHover: (info: PickingInfo<TransitLine>) =>
          callbacks.onHover(info.object ? { kind: 'transit-line', line: info.object } : null, info),
      }),
    );
  }

  if (edges.length > 0) {
    roadLayers.push(
      ...createGlowPathPair<TrafficEdge>({
        glowId: 'traffic-roads-glow',
        coreId: 'traffic-roads-core',
        data: edges,
        getGlowPath: (e) => {
          const z = getRoadElevation(e);
          return e.coordinates.map(([lng, lat]) => [lng, lat, z]);
        },
        getCorePath: (e) => {
          const z = getRoadElevation(e) + 0.9;
          return e.coordinates.map(([lng, lat]) => [lng, lat, z]);
        },
        getGlowWidth: (e) => getRoadWidthMeters(e) * 2.35 * (e.id === selectedEdgeId ? 1.45 : 1),
        getCoreWidth: (e) => getRoadWidthMeters(e) * (e.id === selectedEdgeId ? 1.38 : 1),
        getGlowColor: (e) => {
          if (e.id === selectedEdgeId) return [254, 243, 199, 175];
          const [r, g, b] = TRAFFIC_STATUS_META[e.status]?.rgb ?? [16, 185, 129];
          const alpha =
            e.status === 'gridlock' || isIncidentEdge(e) ? 125 : e.status === 'congested' ? 95 : 62;
          return [r, g, b, alpha];
        },
        getCoreColor: (e) => {
          if (e.id === selectedEdgeId) return [255, 251, 235, 255];
          const [r, g, b] = TRAFFIC_STATUS_META[e.status]?.rgb ?? [16, 185, 129];
          return [r, g, b, 242];
        },
        updateTriggers: { getWidth: [selectedEdgeId], getColor: [selectedEdgeId] },
        onHover: (info: PickingInfo<TrafficEdge>) =>
          callbacks.onHover(info.object ? { kind: 'traffic-road', edge: info.object } : null, info),
        onClick: (info: PickingInfo<TrafficEdge>) => {
          if (info.object) callbacks.onSelectEdge(info.object);
        },
      }),
    );
  }

  if (showDiversions && diversionRoutes.length > 0) {
    diversionLayers.push(
      ...createGlowPathPair<DiversionRoute>({
        glowId: 'traffic-diversion-corridors-glow',
        coreId: 'traffic-diversion-corridors-core',
        data: diversionRoutes,
        corePickable: false,
        glowMinPx: 7,
        glowMaxPx: 26,
        coreMaxPx: 9,
        getGlowPath: (r) => r.coordinates.map(([lng, lat]) => [lng, lat, 15.5]),
        getCorePath: (r) => r.coordinates.map(([lng, lat]) => [lng, lat, 16.5]),
        getGlowWidth: (r) => (r.route_rank === 1 ? 26 : 20),
        getCoreWidth: (r) => (r.route_rank === 1 ? 10 : 7.5),
        getGlowColor: (r) => (r.route_rank === 1 ? [56, 189, 248, 92] : [168, 85, 247, 82]),
        getCoreColor: (r) => (r.route_rank === 1 ? [56, 189, 248, 225] : [168, 85, 247, 215]),
      }),
    );
  }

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
        onHover: (info: PickingInfo<ActiveTrafficIncident>) =>
          callbacks.onHover(
            info.object ? { kind: 'traffic-incident', incident: info.object } : null,
            info,
          ),
        onClick: (info: PickingInfo<ActiveTrafficIncident>) => {
          if (info.object) callbacks.onSelectIncident(info.object);
        },
      }),
      createBillboardLabelLayer<ActiveTrafficIncident>({
        id: 'traffic-incidents-labels',
        data: lod === 0 ? incidents.slice(0, 15) : lod === 1 ? incidents.slice(0, 35) : incidents,
        size: 11.5,
        pixelOffset: [0, -20],
        getPosition: (inc) => [inc.lng, inc.lat, 44],
        getText: (inc) => `[${INCIDENT_BADGE_TAG_TR[inc.incident_type] ?? 'OLAY'}] ${inc.road_name}`,
        getColor: [255, 228, 230, 255],
        outlineColor: [30, 4, 14, 245],
      }),
    );
  }

  if (gridlocked.length > 0) {
    const cap = lod === 0 ? 8 : lod === 1 ? 14 : 20;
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
        onHover: (info: PickingInfo<GridlockedStreet>) =>
          callbacks.onHover(
            info.object ? { kind: 'traffic-gridlock', street: info.object } : null,
            info,
          ),
        onClick: (info: PickingInfo<GridlockedStreet>) => {
          if (info.object) callbacks.onSelectGridlocked(info.object);
        },
      }),
      createBillboardLabelLayer<GridlockedStreet>({
        id: 'traffic-gridlock-labels',
        data: [...gridlocked].sort((a, b) => (b.vc_ratio || 0) - (a.vc_ratio || 0)).slice(0, cap),
        size: 10.5,
        outlineWidth: 3.2,
        getPosition: (st) => [st.lng, st.lat, 38],
        getText: (st) => `[KİLİTLENDİ] ${st.road_name}`,
        getColor: [254, 202, 202, 250],
        outlineColor: [24, 4, 8, 245],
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
  currentTime: number;
  pulse: number;
  lod?: ViewportLod;
}

export interface TrafficDynamicLayerBundle {
  incidentRoadPulseLayer: Layer | null;
  vehicleTripsLayer: Layer | null;
  diversionTripsLayer: Layer | null;
  incidentBeaconPulseLayer: Layer | null;
  gridlockBeaconPulseLayer: Layer | null;
}

export function buildTrafficDynamicLayers({
  network,
  vehicleTrips,
  diversionTrips,
  showVehicleFlow,
  showDiversions,
  currentTime,
  pulse,
}: TrafficDynamicLayerParams): TrafficDynamicLayerBundle {
  const cached = network ? getTrafficDynamicCached(network) : null;

  return {
    incidentRoadPulseLayer:
      cached && cached.incidentEdges.length > 0
        ? createPulsingPathLayer<TrafficEdge>({
            id: 'traffic-incident-road-pulse',
            data: cached.incidentEdges,
            pulse,
            widthMaxPixels: 30,
            getPath: (e) => {
              const z = getRoadElevation(e) + 1.4;
              return e.coordinates.map(([lng, lat]) => [lng, lat, z]);
            },
            getWidth: (e) => getRoadWidthMeters(e) * 2.6,
            getColor: [244, 63, 94, 225],
          })
        : null,
    vehicleTripsLayer:
      showVehicleFlow && vehicleTrips.length > 0
        ? createTripsLayer<TrafficVehicleTripDatum>({
            id: 'traffic-vehicle-trips',
            data: vehicleTrips,
            currentTime,
            trailLength: 8.5,
            widthMinPixels: 2.2,
            widthMaxPixels: 6.8,
            getColor: (d) => d.color,
          })
        : null,
    diversionTripsLayer:
      showDiversions && diversionTrips.length > 0
        ? createTripsLayer<TrafficDiversionTripDatum>({
            id: 'traffic-diversion-trips',
            data: diversionTrips,
            currentTime,
            trailLength: 14,
            widthMinPixels: 3.5,
            widthMaxPixels: 10,
            getColor: (d) => d.color,
          })
        : null,
    incidentBeaconPulseLayer:
      cached && cached.incidents.length > 0
        ? createPulsingBeaconLayer<ActiveTrafficIncident>({
            id: 'traffic-incidents-pulse',
            data: cached.incidents,
            pulse,
            radiusMinPixels: 12,
            radiusMaxPixels: 42,
            radiusScaleRange: [0.68, 1.0],
            getPosition: (inc) => [inc.lng, inc.lat, 23],
            getRadius: 68,
            getFillColor: [244, 63, 94, 95],
            getLineColor: [253, 164, 175, 240],
          })
        : null,
    gridlockBeaconPulseLayer:
      cached && cached.gridlocked.length > 0
        ? createPulsingBeaconLayer<GridlockedStreet>({
            id: 'traffic-gridlock-pulse',
            data: cached.gridlocked,
            pulse,
            radiusMinPixels: 9,
            radiusMaxPixels: 30,
            lineWidthMinPixels: 1.8,
            radiusScaleRange: [0.68, 0.96],
            getPosition: (st) => [st.lng, st.lat, 21],
            getRadius: 50,
            getFillColor: [239, 68, 68, 82],
            getLineColor: [252, 165, 165, 225],
          })
        : null,
  };
}

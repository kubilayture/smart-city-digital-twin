import { ColumnLayer, ScatterplotLayer } from '@deck.gl/layers';
import type { Layer, PickingInfo } from '@deck.gl/core';
import type { Feature, Geometry } from 'geojson';
import type { ViewportLod } from '../../lib/viewportLod';
import {
  buildPolylineCumDist,
  createBillboardLabelLayer,
  createGlowPathPair,
  createPulsingBeaconLayer,
  createPulsingGeoJsonWaveLayer,
  createPulsingPathLayer,
  createTripsLayer,
  createWeakCache,
  DEFAULT_LOOP_LENGTH,
  LOD_TRIP_CAPS,
  selectLodLabeledItems,
} from '../../map/deckPrimitives';
import type {
  AffectedFacility,
  DamItem,
  WaterEdge,
  WaterHoverTarget,
  WaterNetworkResponse,
  WaterNode,
} from './types';
import { EDGE_STATUS_META, getDamFillColorRgb, getFacilityLabelTr } from './utils';

export const WATER_LOOP_LENGTH = DEFAULT_LOOP_LENGTH;

export interface WaterTripDatum {
  id: string;
  path: [number, number, number][];
  timestamps: number[];
  isLowPressure: boolean;
  width: number;
}

const getWaterDynamicCached = createWeakCache((network: WaterNetworkResponse) => ({
  burstEdges: (network.edges ?? []).filter((e) => e.status === 'burst'),
  facilities: network.affected_facilities ?? [],
}));

const getEdgeElevation = (e: WaterEdge) =>
  e.edge_type === 'transmission' ? 12 : e.edge_type === 'distribution' ? 9 : 6;

const getEdgeWidthMeters = (e: WaterEdge) =>
  e.diameter_mm >= 700 || e.edge_type === 'transmission'
    ? 15
    : e.diameter_mm >= 300 || e.edge_type === 'distribution'
      ? 10
      : 6.5;

const getDamMaxHeight = (d: DamItem) =>
  1200 + Math.min(4600, Math.sqrt(Math.max(10, d.capacity_mcm)) * 220);

export function buildWaterTripData(edges: WaterEdge[], lod: ViewportLod = 2): WaterTripDatum[] {
  const maxTrips = LOD_TRIP_CAPS[lod];
  const trips: WaterTripDatum[] = [];
  const edgePriority = (e: WaterEdge) =>
    (e.edge_type === 'transmission' ? 3000 : e.edge_type === 'distribution' ? 1500 : 500) +
    (e.diameter_mm || 0);

  const sorted = lod < 2 ? [...edges].sort((a, b) => edgePriority(b) - edgePriority(a)) : edges;
  const offsets = lod === 0 ? [0, 60] : lod === 1 ? [-40, 0, 40] : [-40, 0, 40, 80];

  for (const edge of sorted) {
    if (trips.length >= maxTrips) break;
    if (
      (edge.status !== 'normal' && edge.status !== 'low_pressure') ||
      edge.flow_ls <= 0 ||
      !Array.isArray(edge.coordinates) ||
      edge.coordinates.length < 2
    ) {
      continue;
    }

    const z = getEdgeElevation(edge) + 2.5;
    const path: [number, number, number][] = edge.coordinates.map(([lng, lat]) => [lng, lat, z]);
    const { cumDist, totalDist } = buildPolylineCumDist(path);
    if (totalDist <= 0) continue;

    const isLowPressure = edge.status === 'low_pressure';
    const duration = isLowPressure ? 48 : 26;
    const width = Math.max(4, getEdgeWidthMeters(edge) * 0.72);

    for (let k = 0; k < offsets.length && trips.length < maxTrips; k += 1) {
      const startT = offsets[k];
      trips.push({
        id: `${edge.id}-p${k}`,
        path,
        timestamps: cumDist.map((d) => startT + (d / totalDist) * duration),
        isLowPressure,
        width,
      });
    }
  }
  return trips;
}

export interface WaterLayerCallbacks {
  onHover: (target: WaterHoverTarget | null, info: PickingInfo) => void;
  onSelectValve: (node: WaterNode) => void;
  onSelectEdge: (edge: WaterEdge) => void;
  onSelectDam: (dam: DamItem) => void;
}

export interface WaterStaticLayerParams {
  dams: DamItem[];
  network?: WaterNetworkResponse;
  selectedValveId: string | null;
  selectedEdgeId: string | null;
  selectedDamId: string | null;
  lod?: ViewportLod;
  callbacks: WaterLayerCallbacks;
}

export interface WaterStaticLayerBundle {
  underLayers: Layer[];
  pipeLayers: Layer[];
  overLayers: Layer[];
}

export function buildWaterStaticLayers({
  dams,
  network,
  selectedValveId,
  selectedEdgeId,
  selectedDamId,
  lod = 2,
  callbacks,
}: WaterStaticLayerParams): WaterStaticLayerBundle {
  const underLayers: Layer[] = [];
  const pipeLayers: Layer[] = [];
  const overLayers: Layer[] = [];

  if (dams.length > 0) {
    underLayers.push(
      new ColumnLayer<DamItem>({
        id: 'water-dams-shell',
        data: dams,
        diskResolution: 24,
        radius: 680,
        extruded: true,
        stroked: true,
        filled: true,
        pickable: false,
        elevationScale: 1,
        getPosition: (d) => [d.lng, d.lat],
        getElevation: getDamMaxHeight,
        getFillColor: [125, 211, 252, 26],
        getLineColor: [56, 189, 248, 120],
        lineWidthMinPixels: 1,
      }),
      new ColumnLayer<DamItem>({
        id: 'water-dams-3d',
        data: dams,
        diskResolution: 24,
        radius: 560,
        extruded: true,
        pickable: true,
        elevationScale: 1,
        material: { ambient: 0.5, diffuse: 0.8, shininess: 80, specularColor: [207, 250, 254] },
        getPosition: (d) => [d.lng, d.lat],
        getElevation: (d) =>
          Math.max(320, (Math.max(0, Math.min(100, d.fill_pct)) / 100) * getDamMaxHeight(d)),
        getFillColor: (d) => {
          const [r, g, b] = getDamFillColorRgb(d.fill_pct);
          return d.id === selectedDamId ? [125, 211, 252, 245] : [r, g, b, 210];
        },
        updateTriggers: { getFillColor: [selectedDamId] },
        transitions: { getElevation: 600 },
        onHover: (info: PickingInfo<DamItem>) =>
          callbacks.onHover(info.object ? { kind: 'dam', dam: info.object } : null, info),
        onClick: (info: PickingInfo<DamItem>) => {
          if (info.object) callbacks.onSelectDam(info.object);
        },
      }),
    );

    overLayers.push(
      createBillboardLabelLayer<DamItem>({
        id: 'water-dam-labels',
        data: dams,
        size: 12,
        pixelOffset: [0, 0],
        getPosition: (d) => [d.lng, d.lat, getDamMaxHeight(d) + 380],
        getText: (d) => `${d.name}\n%${d.fill_pct.toFixed(1)}`,
        getColor: (d) => {
          const [r, g, b] = getDamFillColorRgb(d.fill_pct);
          return [Math.min(255, r + 90), Math.min(255, g + 60), Math.min(255, b + 40), 245];
        },
        outlineColor: [3, 9, 20, 240],
      }),
    );
  }

  const edges = network?.edges ?? [];
  const nodes = network?.nodes ?? [];
  const facilities = network?.affected_facilities ?? [];

  if (edges.length > 0) {
    pipeLayers.push(
      ...createGlowPathPair<WaterEdge>({
        glowId: 'water-pipes-glow',
        coreId: 'water-pipes-core',
        data: edges,
        glowMaxPx: 22,
        coreMaxPx: 10,
        getGlowPath: (e) => {
          const z = getEdgeElevation(e);
          return e.coordinates.map(([lng, lat]) => [lng, lat, z]);
        },
        getCorePath: (e) => {
          const z = getEdgeElevation(e) + 0.8;
          return e.coordinates.map(([lng, lat]) => [lng, lat, z]);
        },
        getGlowWidth: (e) => getEdgeWidthMeters(e) * 2.5 * (e.id === selectedEdgeId ? 1.45 : 1),
        getCoreWidth: (e) => getEdgeWidthMeters(e) * (e.id === selectedEdgeId ? 1.35 : 1),
        getGlowColor: (e) => {
          if (e.id === selectedEdgeId) return [224, 242, 254, 150];
          const [r, g, b] = EDGE_STATUS_META[e.status]?.rgb ?? [6, 182, 212];
          return [r, g, b, e.status === 'normal' ? 68 : 115];
        },
        getCoreColor: (e) => {
          if (e.id === selectedEdgeId) return [240, 249, 255, 255];
          const [r, g, b] = EDGE_STATUS_META[e.status]?.rgb ?? [6, 182, 212];
          return [r, g, b, 240];
        },
        updateTriggers: { getWidth: [selectedEdgeId], getColor: [selectedEdgeId] },
        onHover: (info: PickingInfo<WaterEdge>) =>
          callbacks.onHover(info.object ? { kind: 'pipe', edge: info.object } : null, info),
        onClick: (info: PickingInfo<WaterEdge>) => {
          if (info.object) callbacks.onSelectEdge(info.object);
        },
      }),
    );
  }

  if (nodes.length > 0) {
    const prominentNodes = nodes.filter((n) => n.node_type !== 'junction');
    overLayers.push(
      new ScatterplotLayer<WaterNode>({
        id: 'water-valves-ring',
        data: prominentNodes,
        pickable: false,
        stroked: true,
        filled: true,
        radiusUnits: 'meters',
        radiusMinPixels: 8,
        radiusMaxPixels: 24,
        lineWidthMinPixels: 2,
        getPosition: (n) => [n.lng, n.lat, 15],
        getRadius: (n) =>
          n.id === selectedValveId
            ? 68
            : n.node_type === 'reservoir' || n.node_type === 'pump'
              ? 56
              : n.node_type === 'main_valve'
                ? 48
                : 36,
        getFillColor: (n) =>
          n.id === selectedValveId
            ? [56, 189, 248, 80]
            : n.status === 'closed' || n.status === 'no_water'
              ? [239, 68, 68, 70]
              : n.status === 'throttled' || n.status === 'low_pressure'
                ? [245, 158, 11, 65]
                : n.node_type === 'reservoir' || n.node_type === 'pump'
                  ? [45, 212, 191, 60]
                  : [6, 182, 212, 48],
        getLineColor: (n) =>
          n.id === selectedValveId
            ? [240, 249, 255, 255]
            : n.status === 'closed' || n.status === 'no_water'
              ? [248, 113, 113, 245]
              : n.status === 'throttled' || n.status === 'low_pressure'
                ? [251, 191, 36, 245]
                : n.node_type === 'reservoir' || n.node_type === 'pump'
                  ? [45, 212, 191, 230]
                  : n.node_type === 'main_valve'
                    ? [34, 211, 238, 240]
                    : [103, 232, 249, 210],
        updateTriggers: {
          getRadius: [selectedValveId],
          getFillColor: [selectedValveId],
          getLineColor: [selectedValveId],
        },
      }),
      new ScatterplotLayer<WaterNode>({
        id: 'water-valves-core',
        data: nodes,
        pickable: true,
        stroked: true,
        filled: true,
        radiusUnits: 'meters',
        radiusMinPixels: 3,
        radiusMaxPixels: 13,
        lineWidthMinPixels: 1.5,
        getPosition: (n) => [n.lng, n.lat, 16.5],
        getRadius: (n) =>
          n.node_type === 'junction'
            ? 12
            : n.id === selectedValveId
              ? 32
              : n.node_type === 'reservoir' || n.node_type === 'pump'
                ? 30
                : n.node_type === 'main_valve'
                  ? 26
                  : 20,
        getFillColor: (n) => {
          if (n.node_type === 'junction') {
            return n.status === 'no_water'
              ? [239, 68, 68, 190]
              : n.status === 'low_pressure'
                ? [245, 158, 11, 190]
                : [56, 189, 248, 140];
          }
          if (n.status === 'closed' || n.status === 'no_water') return [239, 68, 68, 250];
          if (n.status === 'throttled' || n.status === 'low_pressure') return [245, 158, 11, 250];
          if (n.node_type === 'reservoir' || n.node_type === 'pump') return [20, 184, 166, 250];
          return n.node_type === 'main_valve' ? [6, 182, 212, 255] : [103, 232, 249, 245];
        },
        getLineColor: (n) => (n.id === selectedValveId ? [255, 255, 255, 255] : [4, 12, 26, 240]),
        updateTriggers: {
          getRadius: [selectedValveId],
          getFillColor: [selectedValveId],
          getLineColor: [selectedValveId],
        },
        onHover: (info: PickingInfo<WaterNode>) =>
          callbacks.onHover(info.object ? { kind: 'valve', node: info.object } : null, info),
        onClick: (info: PickingInfo<WaterNode>) => {
          if (info.object) callbacks.onSelectValve(info.object);
        },
      }),
    );

    const labeledNodes = selectLodLabeledItems(
      prominentNodes,
      lod,
      (n) =>
        n.status === 'closed' ||
        n.status === 'throttled' ||
        n.status === 'no_water' ||
        n.id === selectedValveId,
      (n) =>
        n.node_type === 'main_valve' || n.node_type === 'reservoir' || n.node_type === 'pump',
      (n) => (n.status === 'closed' ? 2 : 1),
      { lod0: 18, lod1: 55 },
    );

    if (labeledNodes.length > 0) {
      overLayers.push(
        createBillboardLabelLayer<WaterNode>({
          id: 'water-valve-labels',
          data: labeledNodes,
          fontWeight: 600,
          outlineWidth: 3,
          getPosition: (n) => [n.lng, n.lat, 32],
          getText: (n) =>
            n.status === 'closed'
              ? `${n.name} [KAPALI]`
              : n.status === 'throttled'
                ? `${n.name} [%${Math.round(n.open_ratio * 100)}]`
                : n.name,
          getColor: (n) =>
            n.status === 'closed' || n.status === 'no_water'
              ? [254, 202, 202, 250]
              : n.status === 'throttled' || n.status === 'low_pressure'
                ? [254, 240, 138, 250]
                : n.id === selectedValveId
                  ? [255, 255, 255, 255]
                  : [207, 250, 254, 235],
          outlineColor: [3, 9, 20, 240],
        }),
      );
    }
  }

  if (facilities.length > 0) {
    overLayers.push(
      new ScatterplotLayer<AffectedFacility>({
        id: 'water-affected-facilities-core',
        data: facilities,
        pickable: true,
        stroked: true,
        filled: true,
        radiusUnits: 'meters',
        radiusMinPixels: 6,
        radiusMaxPixels: 14,
        lineWidthMinPixels: 2,
        getPosition: (f) => [f.lng, f.lat, 24],
        getRadius: 26,
        getFillColor: (f) =>
          f.impact_level === 'no_water' ? [239, 68, 68, 255] : [245, 158, 11, 255],
        getLineColor: [255, 255, 255, 245],
        onHover: (info: PickingInfo<AffectedFacility>) =>
          callbacks.onHover(info.object ? { kind: 'facility', facility: info.object } : null, info),
      }),
      createBillboardLabelLayer<AffectedFacility>({
        id: 'water-affected-facilities-labels',
        data:
          lod === 0
            ? [...facilities]
                .sort(
                  (a, b) =>
                    Number(b.impact_level === 'no_water') - Number(a.impact_level === 'no_water'),
                )
                .slice(0, 12)
            : lod === 1
              ? facilities.slice(0, 30)
              : facilities,
        pixelOffset: [0, -18],
        getPosition: (f) => [f.lng, f.lat, 42],
        getText: (f) => `[${getFacilityLabelTr(f.facility_type, f.domain).toUpperCase()}] ${f.name}`,
        getColor: (f) =>
          f.impact_level === 'no_water' ? [254, 202, 202, 255] : [254, 243, 199, 255],
        outlineColor: [18, 4, 8, 245],
      }),
    );
  }

  return { underLayers, pipeLayers, overLayers };
}

export interface WaterDynamicLayerParams {
  network?: WaterNetworkResponse;
  tripData: WaterTripDatum[];
  showFlowAnimation: boolean;
  currentTime: number;
  pulse: number;
  lod?: ViewportLod;
}

export interface WaterDynamicLayerBundle {
  affectedNeighborhoodLayer: Layer | null;
  burstPulseLayer: Layer | null;
  tripsLayer: Layer | null;
  facilityPulseLayer: Layer | null;
}

export function buildWaterDynamicLayers({
  network,
  tripData,
  showFlowAnimation,
  currentTime,
  pulse,
}: WaterDynamicLayerParams): WaterDynamicLayerBundle {
  const cached = network ? getWaterDynamicCached(network) : null;
  const geojson = network?.affected_neighborhood_geojson;

  return {
    affectedNeighborhoodLayer:
      geojson && Array.isArray(geojson.features) && geojson.features.length > 0
        ? createPulsingGeoJsonWaveLayer({
            id: 'water-affected-neighborhoods',
            data: geojson,
            pulse,
            getElevation: (f: Feature<Geometry, Record<string, unknown>>) =>
              String(f.properties?.impact_level ?? 'low_pressure') === 'no_water' ? 28 : 15,
            getFillColor: (f: Feature<Geometry, Record<string, unknown>>) =>
              String(f.properties?.impact_level ?? 'low_pressure') === 'no_water'
                ? [239, 68, 68, 112]
                : [245, 158, 11, 90],
            getLineColor: (f: Feature<Geometry, Record<string, unknown>>) =>
              String(f.properties?.impact_level ?? 'low_pressure') === 'no_water'
                ? [252, 165, 165, 245]
                : [253, 224, 71, 240],
          })
        : null,
    burstPulseLayer:
      cached && cached.burstEdges.length > 0
        ? createPulsingPathLayer<WaterEdge>({
            id: 'water-pipes-burst-pulse',
            data: cached.burstEdges,
            pulse,
            getPath: (e) => {
              const z = getEdgeElevation(e) + 1.4;
              return e.coordinates.map(([lng, lat]) => [lng, lat, z]);
            },
            getWidth: (e) => getEdgeWidthMeters(e) * 2.8,
            getColor: [244, 63, 94, 220],
          })
        : null,
    tripsLayer:
      showFlowAnimation && tripData.length > 0
        ? createTripsLayer<WaterTripDatum>({
            id: 'water-flow-trips',
            data: tripData,
            currentTime,
            trailLength: 13,
            widthMaxPixels: 7.5,
            getColor: (d) => (d.isLowPressure ? [254, 240, 138] : [224, 249, 255]),
          })
        : null,
    facilityPulseLayer:
      cached && cached.facilities.length > 0
        ? createPulsingBeaconLayer<AffectedFacility>({
            id: 'water-affected-facilities-pulse',
            data: cached.facilities,
            pulse,
            radiusMinPixels: 10,
            radiusMaxPixels: 34,
            radiusScaleRange: [0.72, 0.96],
            opacityRange: [0.3, 0.7],
            getPosition: (f) => [f.lng, f.lat, 23],
            getRadius: 56,
            getFillColor: (f) =>
              f.impact_level === 'no_water' ? [239, 68, 68, 92] : [245, 158, 11, 82],
            getLineColor: (f) =>
              f.impact_level === 'no_water' ? [252, 165, 165, 235] : [253, 224, 71, 225],
          })
        : null,
  };
}

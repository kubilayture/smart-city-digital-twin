import {
  ColumnLayer,
  GeoJsonLayer,
  PathLayer,
  ScatterplotLayer,
  TextLayer,
} from '@deck.gl/layers';
import { TripsLayer } from '@deck.gl/geo-layers';
import type { Layer, PickingInfo } from '@deck.gl/core';
import type { Feature, Geometry } from 'geojson';
import type {
  AffectedFacility,
  DamItem,
  WaterEdge,
  WaterHoverTarget,
  WaterNetworkResponse,
  WaterNode,
} from './types';
import {
  EDGE_STATUS_META,
  getDamFillColorRgb,
  getFacilityLabelTr,
} from './utils';

export const WATER_LOOP_LENGTH = 120;

export interface WaterTripDatum {
  id: string;
  path: [number, number, number][];
  timestamps: number[];
  isLowPressure: boolean;
  width: number;
}

function getEdgeElevation(edge: WaterEdge): number {
  if (edge.edge_type === 'transmission') return 12;
  if (edge.edge_type === 'distribution') return 9;
  return 6;
}

function getEdgeWidthMeters(edge: WaterEdge): number {
  if (edge.diameter_mm >= 700 || edge.edge_type === 'transmission') return 15;
  if (edge.diameter_mm >= 300 || edge.edge_type === 'distribution') return 10;
  return 6.5;
}

/**
 * Precompute staggered glowing droplet trajectories for all flowing pipes.
 * Normal pipes stream rapidly in bright cyan-white; low_pressure pipes stream
 * visibly slower in warm amber-white; no_water / burst pipes emit zero trips.
 */
export function buildWaterTripData(edges: WaterEdge[]): WaterTripDatum[] {
  const trips: WaterTripDatum[] = [];

  for (const edge of edges) {
    if (
      (edge.status !== 'normal' && edge.status !== 'low_pressure') ||
      edge.flow_ls <= 0 ||
      !Array.isArray(edge.coordinates) ||
      edge.coordinates.length < 2
    ) {
      continue;
    }

    const z = getEdgeElevation(edge) + 2.5;
    const path: [number, number, number][] = edge.coordinates.map(([lng, lat]) => [
      lng,
      lat,
      z,
    ]);

    // Compute cumulative Euclidean distances along polyline
    const cumDist: number[] = [0];
    let totalDist = 0;
    for (let i = 1; i < path.length; i += 1) {
      const dx = path[i][0] - path[i - 1][0];
      const dy = path[i][1] - path[i - 1][1];
      totalDist += Math.hypot(dx, dy);
      cumDist.push(totalDist);
    }
    if (totalDist <= 0) continue;

    const isLowPressure = edge.status === 'low_pressure';
    const duration = isLowPressure ? 48 : 26;
    const spacing = 40; // 3 pulses per 120-unit cycle
    const width = Math.max(4, getEdgeWidthMeters(edge) * 0.72);

    // Stagger start times (including -spacing for seamless wrap at t=0)
    const offsets = [-spacing, 0, spacing, spacing * 2];
    for (let k = 0; k < offsets.length; k += 1) {
      const startT = offsets[k];
      const timestamps = cumDist.map((d) => startT + (d / totalDist) * duration);
      trips.push({
        id: `${edge.id}-p${k}`,
        path,
        timestamps,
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
  callbacks: WaterLayerCallbacks;
}

export interface WaterStaticLayerBundle {
  underLayers: Layer[];
  pipeLayers: Layer[];
  overLayers: Layer[];
}

/**
 * Builds stable GPU layers that only rebuild when data or selection changes
 * (never rebuilt inside the 60 FPS animation loop).
 */
export function buildWaterStaticLayers({
  dams,
  network,
  selectedValveId,
  selectedEdgeId,
  selectedDamId,
  callbacks,
}: WaterStaticLayerParams): WaterStaticLayerBundle {
  const underLayers: Layer[] = [];
  const pipeLayers: Layer[] = [];
  const overLayers: Layer[] = [];

  // 1. 7 Real Istanbul Dams — 3D Translucent Shell + Glowing Fill Water Columns + Labels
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
        getElevation: (d) => 1200 + Math.min(4600, Math.sqrt(Math.max(10, d.capacity_mcm)) * 220),
        getFillColor: [125, 211, 252, 26],
        getLineColor: [56, 189, 248, 120],
        lineWidthMinPixels: 1,
      }),
    );

    underLayers.push(
      new ColumnLayer<DamItem>({
        id: 'water-dams-3d',
        data: dams,
        diskResolution: 24,
        radius: 560,
        extruded: true,
        pickable: true,
        elevationScale: 1,
        material: {
          ambient: 0.5,
          diffuse: 0.8,
          shininess: 80,
          specularColor: [207, 250, 254],
        },
        getPosition: (d) => [d.lng, d.lat],
        getElevation: (d) => {
          const maxH = 1200 + Math.min(4600, Math.sqrt(Math.max(10, d.capacity_mcm)) * 220);
          return Math.max(320, (Math.max(0, Math.min(100, d.fill_pct)) / 100) * maxH);
        },
        getFillColor: (d) => {
          const [r, g, b] = getDamFillColorRgb(d.fill_pct);
          const isSelected = d.id === selectedDamId;
          return isSelected ? [125, 211, 252, 245] : [r, g, b, 210];
        },
        updateTriggers: {
          getFillColor: [selectedDamId],
        },
        transitions: {
          getElevation: 600,
        },
        onHover: (info: PickingInfo<DamItem>) => {
          callbacks.onHover(
            info.object ? { kind: 'dam', dam: info.object } : null,
            info,
          );
        },
        onClick: (info: PickingInfo<DamItem>) => {
          if (info.object) {
            callbacks.onSelectDam(info.object);
          }
        },
      }),
    );

    overLayers.push(
      new TextLayer<DamItem>({
        id: 'water-dam-labels',
        data: dams,
        pickable: false,
        getPosition: (d) => {
          const maxH = 1200 + Math.min(4600, Math.sqrt(Math.max(10, d.capacity_mcm)) * 220);
          return [d.lng, d.lat, maxH + 380];
        },
        getText: (d) => `${d.name}\n%${d.fill_pct.toFixed(1)}`,
        getSize: 12,
        sizeUnits: 'pixels',
        getColor: (d) => {
          const [r, g, b] = getDamFillColorRgb(d.fill_pct);
          return [Math.min(255, r + 90), Math.min(255, g + 60), Math.min(255, b + 40), 245];
        },
        outlineColor: [3, 9, 20, 240],
        outlineWidth: 3.5,
        fontFamily: 'Inter, sans-serif',
        fontWeight: 700,
        billboard: true,
        characterSet: 'auto',
      }),
    );
  }

  const edges = network?.edges ?? [];
  const nodes = network?.nodes ?? [];
  const facilities = network?.affected_facilities ?? [];

  // 2. Water Pipes — Glowing Outer Halo + Crisp Clickable Inner Pipe Core
  if (edges.length > 0) {
    pipeLayers.push(
      new PathLayer<WaterEdge>({
        id: 'water-pipes-glow',
        data: edges,
        pickable: false,
        capRounded: true,
        jointRounded: true,
        widthUnits: 'meters',
        widthMinPixels: 5,
        widthMaxPixels: 22,
        getPath: (e) => {
          const z = getEdgeElevation(e);
          return e.coordinates.map(([lng, lat]): [number, number, number] => [lng, lat, z]);
        },
        getWidth: (e) => {
          const base = getEdgeWidthMeters(e) * 2.5;
          return e.id === selectedEdgeId ? base * 1.45 : base;
        },
        getColor: (e) => {
          const [r, g, b] = EDGE_STATUS_META[e.status]?.rgb ?? [6, 182, 212];
          if (e.id === selectedEdgeId) return [224, 242, 254, 150];
          return [r, g, b, e.status === 'normal' ? 68 : 115];
        },
        updateTriggers: {
          getWidth: [selectedEdgeId],
          getColor: [selectedEdgeId],
        },
      }),
    );

    pipeLayers.push(
      new PathLayer<WaterEdge>({
        id: 'water-pipes-core',
        data: edges,
        pickable: true,
        capRounded: true,
        jointRounded: true,
        widthUnits: 'meters',
        widthMinPixels: 2.5,
        widthMaxPixels: 10,
        getPath: (e) => {
          const z = getEdgeElevation(e) + 0.8;
          return e.coordinates.map(([lng, lat]): [number, number, number] => [lng, lat, z]);
        },
        getWidth: (e) => {
          const base = getEdgeWidthMeters(e);
          return e.id === selectedEdgeId ? base * 1.35 : base;
        },
        getColor: (e) => {
          if (e.id === selectedEdgeId) return [240, 249, 255, 255];
          const [r, g, b] = EDGE_STATUS_META[e.status]?.rgb ?? [6, 182, 212];
          return [r, g, b, 240];
        },
        updateTriggers: {
          getWidth: [selectedEdgeId],
          getColor: [selectedEdgeId],
        },
        onHover: (info: PickingInfo<WaterEdge>) => {
          callbacks.onHover(
            info.object ? { kind: 'pipe', edge: info.object } : null,
            info,
          );
        },
        onClick: (info: PickingInfo<WaterEdge>) => {
          if (info.object) {
            callbacks.onSelectEdge(info.object);
          }
        },
      }),
    );
  }

  // 3. Interactive 3D Valve & Hydraulic Nodes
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
        getRadius: (n) => {
          const isSelected = n.id === selectedValveId;
          if (isSelected) return 68;
          if (n.node_type === 'reservoir' || n.node_type === 'pump') return 56;
          if (n.node_type === 'main_valve') return 48;
          return 36;
        },
        getFillColor: (n) => {
          if (n.id === selectedValveId) return [56, 189, 248, 80];
          if (n.status === 'closed' || n.status === 'no_water') return [239, 68, 68, 70];
          if (n.status === 'throttled' || n.status === 'low_pressure') return [245, 158, 11, 65];
          if (n.node_type === 'reservoir' || n.node_type === 'pump') return [45, 212, 191, 60];
          return [6, 182, 212, 48];
        },
        getLineColor: (n) => {
          if (n.id === selectedValveId) return [240, 249, 255, 255];
          if (n.status === 'closed' || n.status === 'no_water') return [248, 113, 113, 245];
          if (n.status === 'throttled' || n.status === 'low_pressure') return [251, 191, 36, 245];
          if (n.node_type === 'reservoir' || n.node_type === 'pump') return [45, 212, 191, 230];
          if (n.node_type === 'main_valve') return [34, 211, 238, 240];
          return [103, 232, 249, 210];
        },
        updateTriggers: {
          getRadius: [selectedValveId],
          getFillColor: [selectedValveId],
          getLineColor: [selectedValveId],
        },
      }),
    );

    overLayers.push(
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
        getRadius: (n) => {
          if (n.node_type === 'junction') return 12;
          if (n.id === selectedValveId) return 32;
          if (n.node_type === 'reservoir' || n.node_type === 'pump') return 30;
          if (n.node_type === 'main_valve') return 26;
          return 20;
        },
        getFillColor: (n) => {
          if (n.node_type === 'junction') {
            if (n.status === 'no_water') return [239, 68, 68, 190];
            if (n.status === 'low_pressure') return [245, 158, 11, 190];
            return [56, 189, 248, 140];
          }
          if (n.status === 'closed' || n.status === 'no_water') return [239, 68, 68, 250];
          if (n.status === 'throttled' || n.status === 'low_pressure') return [245, 158, 11, 250];
          if (n.node_type === 'reservoir' || n.node_type === 'pump') return [20, 184, 166, 250];
          if (n.node_type === 'main_valve') return [6, 182, 212, 255];
          return [103, 232, 249, 245];
        },
        getLineColor: (n) =>
          n.id === selectedValveId ? [255, 255, 255, 255] : [4, 12, 26, 240],
        updateTriggers: {
          getRadius: [selectedValveId],
          getFillColor: [selectedValveId],
          getLineColor: [selectedValveId],
        },
        onHover: (info: PickingInfo<WaterNode>) => {
          callbacks.onHover(
            info.object ? { kind: 'valve', node: info.object } : null,
            info,
          );
        },
        onClick: (info: PickingInfo<WaterNode>) => {
          if (info.object) {
            callbacks.onSelectValve(info.object);
          }
        },
      }),
    );

    // Readable labels for main valves, reservoirs, pumps, selected, or modified valves
    const labeledNodes = prominentNodes.filter(
      (n) =>
        n.node_type === 'main_valve' ||
        n.node_type === 'reservoir' ||
        n.node_type === 'pump' ||
        n.status === 'closed' ||
        n.status === 'throttled' ||
        n.id === selectedValveId,
    );

    overLayers.push(
      new TextLayer<WaterNode>({
        id: 'water-valve-labels',
        data: labeledNodes,
        pickable: false,
        getPosition: (n) => [n.lng, n.lat, 32],
        getText: (n) => {
          if (n.status === 'closed') return `${n.name} [KAPALI]`;
          if (n.status === 'throttled') {
            return `${n.name} [%${Math.round(n.open_ratio * 100)}]`;
          }
          return n.name;
        },
        getSize: 11,
        sizeUnits: 'pixels',
        getPixelOffset: [0, -16],
        getColor: (n) => {
          if (n.status === 'closed' || n.status === 'no_water') return [254, 202, 202, 250];
          if (n.status === 'throttled' || n.status === 'low_pressure') return [254, 240, 138, 250];
          if (n.id === selectedValveId) return [255, 255, 255, 255];
          return [207, 250, 254, 235];
        },
        outlineColor: [3, 9, 20, 240],
        outlineWidth: 3,
        fontFamily: 'Inter, sans-serif',
        fontWeight: 600,
        billboard: true,
        characterSet: 'auto',
      }),
    );
  }

  // 4. Affected Critical Facilities (Core Beacon + Labels)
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
        onHover: (info: PickingInfo<AffectedFacility>) => {
          callbacks.onHover(
            info.object ? { kind: 'facility', facility: info.object } : null,
            info,
          );
        },
      }),
    );

    overLayers.push(
      new TextLayer<AffectedFacility>({
        id: 'water-affected-facilities-labels',
        data: facilities,
        pickable: false,
        getPosition: (f) => [f.lng, f.lat, 42],
        getText: (f) => `[${getFacilityLabelTr(f.facility_type, f.domain).toUpperCase()}] ${f.name}`,
        getSize: 11,
        sizeUnits: 'pixels',
        getPixelOffset: [0, -18],
        getColor: (f) =>
          f.impact_level === 'no_water' ? [254, 202, 202, 255] : [254, 243, 199, 255],
        outlineColor: [18, 4, 8, 245],
        outlineWidth: 3.5,
        fontFamily: 'Inter, sans-serif',
        fontWeight: 700,
        billboard: true,
        characterSet: 'auto',
      }),
    );
  }

  return { underLayers, pipeLayers, overLayers };
}

export interface WaterDynamicLayerParams {
  network?: WaterNetworkResponse;
  tripData: WaterTripDatum[];
  showFlowAnimation: boolean;
  currentTime: number; // 0..WATER_LOOP_LENGTH
  pulse: number; // 0..1 sine wave
}

export interface WaterDynamicLayerBundle {
  affectedNeighborhoodLayer: Layer | null;
  burstPulseLayer: Layer | null;
  tripsLayer: Layer | null;
  facilityPulseLayer: Layer | null;
}

/**
 * Lightweight per-frame layers updated smoothly at 60 FPS inside rAF
 * without triggering React re-renders.
 */
export function buildWaterDynamicLayers({
  network,
  tripData,
  showFlowAnimation,
  currentTime,
  pulse,
}: WaterDynamicLayerParams): WaterDynamicLayerBundle {
  let affectedNeighborhoodLayer: Layer | null = null;
  let burstPulseLayer: Layer | null = null;
  let tripsLayer: Layer | null = null;
  let facilityPulseLayer: Layer | null = null;

  // 1. Pulsing Affected Neighborhood Impact Wave Overlay
  const geojson = network?.affected_neighborhood_geojson;
  if (geojson && Array.isArray(geojson.features) && geojson.features.length > 0) {
    affectedNeighborhoodLayer = new GeoJsonLayer({
      id: 'water-affected-neighborhoods',
      data: geojson,
      pickable: false,
      stroked: true,
      filled: true,
      extruded: true,
      wireframe: false,
      lineWidthMinPixels: 2,
      lineWidthMaxPixels: 4,
      getElevation: (f: Feature<Geometry, Record<string, unknown>>) => {
        const lvl = String(f.properties?.impact_level ?? 'low_pressure');
        return lvl === 'no_water' ? 24 + pulse * 10 : 12 + pulse * 6;
      },
      getFillColor: (f: Feature<Geometry, Record<string, unknown>>) => {
        const lvl = String(f.properties?.impact_level ?? 'low_pressure');
        if (lvl === 'no_water') {
          return [239, 68, 68, Math.round(58 + pulse * 58)];
        }
        return [245, 158, 11, Math.round(44 + pulse * 48)];
      },
      getLineColor: (f: Feature<Geometry, Record<string, unknown>>) => {
        const lvl = String(f.properties?.impact_level ?? 'low_pressure');
        if (lvl === 'no_water') {
          return [252, 165, 165, Math.round(190 + pulse * 65)];
        }
        return [253, 224, 71, Math.round(180 + pulse * 70)];
      },
      updateTriggers: {
        getElevation: [pulse],
        getFillColor: [pulse],
        getLineColor: [pulse],
      },
    });
  }

  // 2. Pulsing Magenta-Red Halo on Burst Pipes
  const burstEdges = network?.edges?.filter((e) => e.status === 'burst') ?? [];
  if (burstEdges.length > 0) {
    burstPulseLayer = new PathLayer<WaterEdge>({
      id: 'water-pipes-burst-pulse',
      data: burstEdges,
      pickable: false,
      capRounded: true,
      jointRounded: true,
      widthUnits: 'meters',
      widthMinPixels: 8,
      widthMaxPixels: 28,
      getPath: (e) => {
        const z = getEdgeElevation(e) + 1.4;
        return e.coordinates.map(([lng, lat]): [number, number, number] => [lng, lat, z]);
      },
      getWidth: (e) => getEdgeWidthMeters(e) * (2.6 + pulse * 1.9),
      getColor: [244, 63, 94, Math.round(95 + pulse * 140)],
      updateTriggers: {
        getWidth: [pulse],
        getColor: [pulse],
      },
    });
  }

  // 3. Live Flowing Water Particles (TripsLayer)
  if (showFlowAnimation && tripData.length > 0) {
    tripsLayer = new TripsLayer<WaterTripDatum>({
      id: 'water-flow-trips',
      data: tripData,
      pickable: false,
      getPath: (d) => d.path,
      getTimestamps: (d) => d.timestamps,
      getColor: (d) => (d.isLowPressure ? [254, 240, 138] : [224, 249, 255]),
      getWidth: (d) => d.width,
      widthUnits: 'meters',
      widthMinPixels: 2.5,
      widthMaxPixels: 7.5,
      capRounded: true,
      jointRounded: true,
      fadeTrail: true,
      trailLength: 13,
      currentTime,
    });
  }

  // 4. Pulsing Beacon Rings on Affected Hospitals & Schools
  const facilities = network?.affected_facilities ?? [];
  if (facilities.length > 0) {
    facilityPulseLayer = new ScatterplotLayer<AffectedFacility>({
      id: 'water-affected-facilities-pulse',
      data: facilities,
      pickable: false,
      stroked: true,
      filled: true,
      radiusUnits: 'meters',
      radiusMinPixels: 10,
      radiusMaxPixels: 34,
      lineWidthMinPixels: 2,
      getPosition: (f) => [f.lng, f.lat, 23],
      getRadius: 42 + pulse * 52,
      getFillColor: (f) =>
        f.impact_level === 'no_water'
          ? [239, 68, 68, Math.round(90 * (1 - pulse * 0.7))]
          : [245, 158, 11, Math.round(80 * (1 - pulse * 0.7))],
      getLineColor: (f) =>
        f.impact_level === 'no_water'
          ? [252, 165, 165, Math.round(230 * (1 - pulse * 0.5))]
          : [253, 224, 71, Math.round(220 * (1 - pulse * 0.5))],
      updateTriggers: {
        getRadius: [pulse],
        getFillColor: [pulse],
        getLineColor: [pulse],
      },
    });
  }

  return {
    affectedNeighborhoodLayer,
    burstPulseLayer,
    tripsLayer,
    facilityPulseLayer,
  };
}

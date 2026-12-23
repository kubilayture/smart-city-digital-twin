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
  AffectedEnergyFacility,
  EnergyEdge,
  EnergyHoverTarget,
  EnergyNetworkResponse,
  EnergyNode,
  LoadTransferItem,
} from './types';
import {
  ENERGY_NODE_STATUS_META,
  getEnergyFacilityLabelTr,
  isFiniteCoord,
} from './utils';

export const ENERGY_LOOP_LENGTH = 120;

export interface EnergyTripDatum {
  id: string;
  path: [number, number, number][];
  timestamps: number[];
  color: [number, number, number];
  width: number;
}

function getEdgeElevation(edge: EnergyEdge): number {
  if (edge.edge_type === 'hv_line') return 22;
  if (edge.edge_type === 'backup_tie') return 16;
  return 11;
}

function getEdgeWidthMeters(edge: EnergyEdge): number {
  if (edge.edge_type === 'hv_line') return 15;
  if (edge.edge_type === 'backup_tie') {
    return edge.status === 'backup_transfer' ? 12 : 6;
  }
  return 9.5;
}

function getEdgeColorRgb(edge: EnergyEdge): [number, number, number] {
  if (edge.status === 'de_energized') return [220, 38, 38]; // dark crimson
  if (edge.status === 'overload') return [245, 158, 11]; // amber-orange
  if (edge.status === 'backup_transfer') return [34, 211, 238]; // electric cyan
  if (edge.status === 'standby') return [100, 116, 139]; // subtle slate
  if (edge.edge_type === 'hv_line') return [168, 85, 247]; // bright violet (#a855f7)
  if (edge.edge_type === 'backup_tie') return [56, 189, 248];
  return [192, 132, 252]; // electric indigo/purple (#c084fc)
}

function getNodeTowerElevation(node: EnergyNode): number {
  const load = Math.max(0, Number.isFinite(node.current_load_mw) ? node.current_load_mw : 0);
  if (node.node_type === 'main_substation') {
    const base = node.status === 'fault' || node.status === 'blackout' ? 110 : 185;
    return base + Math.min(440, load * 2.15);
  }
  const base = node.status === 'fault' || node.status === 'blackout' ? 65 : 95;
  return base + Math.min(260, load * 4.4);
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

function sanitizeCoords(coords?: [number, number][]): [number, number][] {
  if (!Array.isArray(coords)) return [];
  return coords.filter((pt) => Array.isArray(pt) && isFiniteCoord(pt[0], pt[1]));
}

/**
 * Precomputes smooth 60 FPS GPU electric current pulses along energized
 * HV lines, MV feeders, and active cyan backup-transfer arcs.
 * De-energized & standby lines emit zero current pulses.
 */
export function buildEnergyPowerTrips(
  edges: EnergyEdge[],
  loadTransfers: LoadTransferItem[],
  showBackupTies: boolean,
): EnergyTripDatum[] {
  const trips: EnergyTripDatum[] = [];

  for (const edge of edges) {
    if (edge.status === 'de_energized' || edge.status === 'standby') {
      continue;
    }
    if (edge.edge_type === 'backup_tie' && !showBackupTies) {
      continue;
    }
    const clean = sanitizeCoords(edge.coordinates);
    if (clean.length < 2) continue;

    const z = getEdgeElevation(edge) + 2.5;
    const path: [number, number, number][] = clean.map(([lng, lat]) => [lng, lat, z]);
    const { cumDist, totalDist } = buildPolylineCumDist(path);
    if (totalDist <= 0) continue;

    const isTransfer = edge.status === 'backup_transfer';
    const isOverload = edge.status === 'overload';
    const isHv = edge.edge_type === 'hv_line';

    const color: [number, number, number] = isTransfer
      ? [103, 232, 249] // electric cyan current
      : isOverload
        ? [253, 186, 116] // hot amber-orange surge
        : isHv
          ? [233, 213, 255] // brilliant violet-white HV pulse
          : [216, 180, 254]; // electric lavender MV pulse

    const duration = isTransfer ? 20 : isOverload ? 18 : isHv ? 24 : 30;
    const pulsesPerCycle = isTransfer ? 4 : isHv ? 4 : 3;
    const spacing = ENERGY_LOOP_LENGTH / pulsesPerCycle;
    const width = Math.max(4, getEdgeWidthMeters(edge) * 0.65);

    for (let startT = -duration; startT < ENERGY_LOOP_LENGTH; startT += spacing) {
      const timestamps = cumDist.map((d) => startT + (d / totalDist) * duration);
      trips.push({
        id: `${edge.id}-p-${startT.toFixed(1)}`,
        path,
        timestamps,
        color,
        width,
      });
    }
  }

  // Dedicated high-intensity cyan transfer pulses for explicit load_transfers
  if (showBackupTies && Array.isArray(loadTransfers)) {
    for (let i = 0; i < loadTransfers.length; i += 1) {
      const tr = loadTransfers[i];
      const clean = sanitizeCoords(tr.coordinates);
      if (clean.length < 2) continue;
      const path: [number, number, number][] = clean.map(([lng, lat]) => [lng, lat, 26]);
      const { cumDist, totalDist } = buildPolylineCumDist(path);
      if (totalDist <= 0) continue;

      const duration = 22;
      const spacing = 24;
      for (let startT = -duration; startT < ENERGY_LOOP_LENGTH; startT += spacing) {
        const timestamps = cumDist.map((d) => startT + (d / totalDist) * duration);
        trips.push({
          id: `tr-${tr.from_node_id}-${tr.to_node_id}-${i}-${startT.toFixed(1)}`,
          path,
          timestamps,
          color: [165, 243, 252],
          width: 10.5,
        });
      }
    }
  }

  return trips;
}

export interface EnergyLayerCallbacks {
  onHover: (target: EnergyHoverTarget | null, info: PickingInfo) => void;
  onSelectNode: (node: EnergyNode) => void;
}

export interface EnergyStaticLayerParams {
  network?: EnergyNetworkResponse;
  selectedNodeId: string | null;
  showBackupTies: boolean;
  callbacks: EnergyLayerCallbacks;
}

export interface EnergyStaticLayerBundle {
  lineLayers: Layer[];
  towerLayers: Layer[];
  overLayers: Layer[];
}

/**
 * Builds stable GPU layers for Energy mode (rebuilt only when network data,
 * toggles, or substation selection changes — never inside the 60 FPS loop).
 */
export function buildEnergyStaticLayers({
  network,
  selectedNodeId,
  showBackupTies,
  callbacks,
}: EnergyStaticLayerParams): EnergyStaticLayerBundle {
  const lineLayers: Layer[] = [];
  const towerLayers: Layer[] = [];
  const overLayers: Layer[] = [];

  const allEdges = (network?.edges ?? []).filter(
    (e) => sanitizeCoords(e.coordinates).length >= 2,
  );
  const visibleEdges = showBackupTies
    ? allEdges
    : allEdges.filter((e) => e.edge_type !== 'backup_tie');

  const nodes = (network?.nodes ?? []).filter((n) => isFiniteCoord(n.lng, n.lat));
  const loadTransfers = (network?.load_transfers ?? []).filter(
    (t) => sanitizeCoords(t.coordinates).length >= 2,
  );
  const facilities = (network?.affected_facilities ?? []).filter((f) =>
    isFiniteCoord(f.lng, f.lat),
  );

  // 1. Power Feeder Lines — Glowing Outer Halo + Crisp Core
  if (visibleEdges.length > 0) {
    lineLayers.push(
      new PathLayer<EnergyEdge>({
        id: 'energy-lines-glow',
        data: visibleEdges,
        pickable: false,
        capRounded: true,
        jointRounded: true,
        widthUnits: 'meters',
        widthMinPixels: 4.5,
        widthMaxPixels: 24,
        getPath: (e) => {
          const z = getEdgeElevation(e);
          return sanitizeCoords(e.coordinates).map(
            ([lng, lat]): [number, number, number] => [lng, lat, z],
          );
        },
        getWidth: (e) => {
          const base = getEdgeWidthMeters(e);
          if (e.status === 'standby') return base * 1.6;
          if (e.status === 'backup_transfer') return base * 2.8;
          return base * 2.35;
        },
        getColor: (e) => {
          const [r, g, b] = getEdgeColorRgb(e);
          if (e.status === 'standby') return [r, g, b, 34];
          if (e.status === 'backup_transfer') return [r, g, b, 135];
          if (e.status === 'overload' || e.status === 'de_energized') {
            return [r, g, b, 120];
          }
          return [r, g, b, e.edge_type === 'hv_line' ? 92 : 68];
        },
      }),
    );

    lineLayers.push(
      new PathLayer<EnergyEdge>({
        id: 'energy-lines-core',
        data: visibleEdges,
        pickable: true,
        capRounded: true,
        jointRounded: true,
        widthUnits: 'meters',
        widthMinPixels: 2,
        widthMaxPixels: 11,
        getPath: (e) => {
          const z = getEdgeElevation(e) + 0.9;
          return sanitizeCoords(e.coordinates).map(
            ([lng, lat]): [number, number, number] => [lng, lat, z],
          );
        },
        getWidth: (e) => getEdgeWidthMeters(e),
        getColor: (e) => {
          const [r, g, b] = getEdgeColorRgb(e);
          if (e.status === 'standby') return [r, g, b, 128];
          if (e.status === 'de_energized') return [r, g, b, 225];
          return [r, g, b, 245];
        },
        onHover: (info: PickingInfo<EnergyEdge>) => {
          callbacks.onHover(
            info.object ? { kind: 'energy-edge', edge: info.object } : null,
            info,
          );
        },
      }),
    );
  }

  // 2. Active Backup Load Transfer Corridors (Electric Cyan Guide Arcs)
  if (showBackupTies && loadTransfers.length > 0) {
    lineLayers.push(
      new PathLayer<LoadTransferItem>({
        id: 'energy-transfers-core',
        data: loadTransfers,
        pickable: true,
        capRounded: true,
        jointRounded: true,
        widthUnits: 'meters',
        widthMinPixels: 3,
        widthMaxPixels: 11,
        getPath: (t) =>
          sanitizeCoords(t.coordinates).map(([lng, lat]): [number, number, number] => [
            lng,
            lat,
            24,
          ]),
        getWidth: 11,
        getColor: [34, 211, 238, 235],
        onHover: (info: PickingInfo<LoadTransferItem>) => {
          callbacks.onHover(
            info.object ? { kind: 'energy-transfer', transfer: info.object } : null,
            info,
          );
        },
      }),
    );
  }

  // 3. 3D Extruded Hexagonal Substation & Transformer Load Towers
  if (nodes.length > 0) {
    const substations = nodes.filter((n) => n.node_type === 'main_substation');
    const transformers = nodes.filter((n) => n.node_type !== 'main_substation');

    if (substations.length > 0) {
      towerLayers.push(
        new ColumnLayer<EnergyNode>({
          id: 'energy-nodes-3d',
          data: substations,
          diskResolution: 6,
          radius: 82,
          extruded: true,
          stroked: true,
          filled: true,
          pickable: true,
          elevationScale: 1,
          material: {
            ambient: 0.5,
            diffuse: 0.8,
            shininess: 80,
            specularColor: [243, 232, 255],
          },
          getPosition: (n) => [n.lng, n.lat],
          getElevation: (n) => getNodeTowerElevation(n),
          getFillColor: (n) => {
            if (n.id === selectedNodeId) return [243, 232, 255, 250];
            const [r, g, b] = ENERGY_NODE_STATUS_META[n.status]?.rgb ?? [168, 85, 247];
            return [r, g, b, 230];
          },
          getLineColor: (n) => {
            if (n.id === selectedNodeId) return [255, 255, 255, 255];
            if (n.status === 'fault' || n.status === 'blackout') return [254, 202, 202, 245];
            if (n.status === 'overload') return [254, 240, 138, 245];
            if (n.status === 'backup_powered') return [165, 243, 252, 245];
            return [233, 213, 255, 220];
          },
          lineWidthMinPixels: 1.8,
          updateTriggers: {
            getFillColor: [selectedNodeId],
            getLineColor: [selectedNodeId],
          },
          transitions: {
            getElevation: 550,
            getFillColor: 350,
          },
          onHover: (info: PickingInfo<EnergyNode>) => {
            callbacks.onHover(
              info.object ? { kind: 'energy-node', node: info.object } : null,
              info,
            );
          },
          onClick: (info: PickingInfo<EnergyNode>) => {
            if (info.object) {
              callbacks.onSelectNode(info.object);
            }
          },
        }),
      );
    }

    if (transformers.length > 0) {
      towerLayers.push(
        new ColumnLayer<EnergyNode>({
          id: 'energy-transformers-3d',
          data: transformers,
          diskResolution: 6,
          radius: 46,
          extruded: true,
          stroked: true,
          filled: true,
          pickable: true,
          elevationScale: 1,
          material: {
            ambient: 0.48,
            diffuse: 0.78,
            shininess: 70,
            specularColor: [233, 213, 255],
          },
          getPosition: (n) => [n.lng, n.lat],
          getElevation: (n) => getNodeTowerElevation(n),
          getFillColor: (n) => {
            if (n.id === selectedNodeId) return [243, 232, 255, 245];
            const [r, g, b] = ENERGY_NODE_STATUS_META[n.status]?.rgb ?? [192, 132, 252];
            return [r, g, b, 218];
          },
          getLineColor: (n) => {
            if (n.id === selectedNodeId) return [255, 255, 255, 255];
            if (n.status === 'fault' || n.status === 'blackout') return [254, 202, 202, 240];
            if (n.status === 'overload') return [254, 240, 138, 240];
            if (n.status === 'backup_powered') return [165, 243, 252, 240];
            return [216, 180, 254, 195];
          },
          lineWidthMinPixels: 1.4,
          updateTriggers: {
            getFillColor: [selectedNodeId],
            getLineColor: [selectedNodeId],
          },
          transitions: {
            getElevation: 550,
            getFillColor: 350,
          },
          onHover: (info: PickingInfo<EnergyNode>) => {
            callbacks.onHover(
              info.object ? { kind: 'energy-node', node: info.object } : null,
              info,
            );
          },
          onClick: (info: PickingInfo<EnergyNode>) => {
            if (info.object) {
              callbacks.onSelectNode(info.object);
            }
          },
        }),
      );
    }

    // Glowing base footprint pads under every substation / transformer
    overLayers.push(
      new ScatterplotLayer<EnergyNode>({
        id: 'energy-nodes-base',
        data: nodes,
        pickable: true,
        stroked: true,
        filled: true,
        radiusUnits: 'meters',
        radiusMinPixels: 6,
        radiusMaxPixels: 22,
        lineWidthMinPixels: 2,
        getPosition: (n) => [n.lng, n.lat, 20],
        getRadius: (n) => {
          if (n.id === selectedNodeId) return n.node_type === 'main_substation' ? 128 : 82;
          return n.node_type === 'main_substation' ? 108 : 64;
        },
        getFillColor: (n) => {
          if (n.id === selectedNodeId) return [216, 180, 254, 92];
          const [r, g, b] = ENERGY_NODE_STATUS_META[n.status]?.rgb ?? [168, 85, 247];
          return [r, g, b, 52];
        },
        getLineColor: (n) => {
          if (n.id === selectedNodeId) return [255, 255, 255, 255];
          const [r, g, b] = ENERGY_NODE_STATUS_META[n.status]?.rgb ?? [168, 85, 247];
          return [r, g, b, 230];
        },
        updateTriggers: {
          getRadius: [selectedNodeId],
          getFillColor: [selectedNodeId],
          getLineColor: [selectedNodeId],
        },
        onHover: (info: PickingInfo<EnergyNode>) => {
          callbacks.onHover(
            info.object ? { kind: 'energy-node', node: info.object } : null,
            info,
          );
        },
        onClick: (info: PickingInfo<EnergyNode>) => {
          if (info.object) {
            callbacks.onSelectNode(info.object);
          }
        },
      }),
    );

    // Floating labels on 154 kV substations, non-normal transformers, and selected node
    const labeledNodes = nodes.filter(
      (n) =>
        n.node_type === 'main_substation' ||
        n.status !== 'normal' ||
        n.id === selectedNodeId,
    );

    overLayers.push(
      new TextLayer<EnergyNode>({
        id: 'energy-nodes-labels',
        data: labeledNodes,
        pickable: false,
        getPosition: (n) => [n.lng, n.lat, getNodeTowerElevation(n) + 46],
        getText: (n) => {
          const kv = `${n.voltage_kv}kV`;
          if (n.status === 'fault') return `[ARIZA] ${n.name}`;
          if (n.status === 'blackout') return `[KESİNTİ] ${n.name}`;
          if (n.status === 'overload') {
            return `[AŞIRI YÜK %${Math.round(n.utilization_pct)}] ${n.name}`;
          }
          if (n.status === 'backup_powered') return `[YEDEK FİDER] ${n.name}`;
          return `${n.name} (${kv})`;
        },
        getSize: 11,
        sizeUnits: 'pixels',
        getPixelOffset: [0, -14],
        getColor: (n) => {
          if (n.status === 'fault' || n.status === 'blackout') return [254, 202, 202, 255];
          if (n.status === 'overload') return [254, 240, 138, 255];
          if (n.status === 'backup_powered') return [165, 243, 252, 255];
          if (n.id === selectedNodeId) return [255, 255, 255, 255];
          return [233, 213, 255, 240];
        },
        outlineColor: [10, 6, 24, 245],
        outlineWidth: 3.5,
        fontFamily: 'Inter, sans-serif',
        fontWeight: 700,
        billboard: true,
        characterSet: 'auto',
      }),
    );
  }

  // 4. Affected Critical Facilities (Hospitals with [JENERATÖR] & Schools)
  if (facilities.length > 0) {
    overLayers.push(
      new ScatterplotLayer<AffectedEnergyFacility>({
        id: 'energy-affected-facilities-core',
        data: facilities,
        pickable: true,
        stroked: true,
        filled: true,
        radiusUnits: 'meters',
        radiusMinPixels: 6.5,
        radiusMaxPixels: 15,
        lineWidthMinPixels: 2,
        getPosition: (f) => [f.lng, f.lat, 32],
        getRadius: 28,
        getFillColor: (f) => {
          if (f.generator_active) return [16, 185, 129, 255]; // emerald generator active
          if (f.impact_level === 'blackout' || f.impact_level === 'fault') {
            return [239, 68, 68, 255];
          }
          if (f.impact_level === 'backup_powered') return [34, 211, 238, 255];
          return [245, 158, 11, 255];
        },
        getLineColor: [255, 255, 255, 248],
        onHover: (info: PickingInfo<AffectedEnergyFacility>) => {
          callbacks.onHover(
            info.object ? { kind: 'energy-facility', facility: info.object } : null,
            info,
          );
        },
      }),
    );

    overLayers.push(
      new TextLayer<AffectedEnergyFacility>({
        id: 'energy-affected-facilities-labels',
        data: facilities,
        pickable: false,
        getPosition: (f) => [f.lng, f.lat, 52],
        getText: (f) => {
          const tag = f.generator_active
            ? 'JENERATÖR'
            : getEnergyFacilityLabelTr(f.facility_type, f.domain).toUpperCase();
          return `[${tag}] ${f.name}`;
        },
        getSize: 11,
        sizeUnits: 'pixels',
        getPixelOffset: [0, -18],
        getColor: (f) => {
          if (f.generator_active) return [167, 243, 208, 255];
          if (f.impact_level === 'blackout' || f.impact_level === 'fault') {
            return [254, 202, 202, 255];
          }
          if (f.impact_level === 'backup_powered') return [165, 243, 252, 255];
          return [254, 243, 199, 255];
        },
        outlineColor: [14, 4, 16, 245],
        outlineWidth: 3.5,
        fontFamily: 'Inter, sans-serif',
        fontWeight: 700,
        billboard: true,
        characterSet: 'auto',
      }),
    );
  }

  return { lineLayers, towerLayers, overLayers };
}

export interface EnergyDynamicLayerParams {
  network?: EnergyNetworkResponse;
  powerTrips: EnergyTripDatum[];
  showPowerFlow: boolean;
  currentTime: number; // 0..ENERGY_LOOP_LENGTH
  pulse: number; // 0..1 sine wave
}

export interface EnergyDynamicLayerBundle {
  affectedNeighborhoodLayer: Layer | null;
  overloadPulseLayer: Layer | null;
  powerTripsLayer: Layer | null;
  nodeFaultPulseLayer: Layer | null;
  facilityPulseLayer: Layer | null;
}

/**
 * Lightweight per-frame GPU layers updated at 60 FPS inside rAF
 * with zero React re-renders.
 */
export function buildEnergyDynamicLayers({
  network,
  powerTrips,
  showPowerFlow,
  currentTime,
  pulse,
}: EnergyDynamicLayerParams): EnergyDynamicLayerBundle {
  let affectedNeighborhoodLayer: Layer | null = null;
  let overloadPulseLayer: Layer | null = null;
  let powerTripsLayer: Layer | null = null;
  let nodeFaultPulseLayer: Layer | null = null;
  let facilityPulseLayer: Layer | null = null;

  // 1. Pulsing Blackout / Overload / Backup-Powered Neighborhood Impact Polygons
  const geojson = network?.affected_neighborhood_geojson;
  if (geojson && Array.isArray(geojson.features) && geojson.features.length > 0) {
    affectedNeighborhoodLayer = new GeoJsonLayer({
      id: 'energy-affected-neighborhoods',
      data: geojson,
      pickable: false,
      stroked: true,
      filled: true,
      extruded: true,
      wireframe: false,
      lineWidthMinPixels: 2,
      lineWidthMaxPixels: 4,
      getElevation: (f: Feature<Geometry, Record<string, unknown>>) => {
        const lvl = String(f.properties?.impact_level ?? 'overload');
        if (lvl === 'blackout') return 26 + pulse * 12;
        if (lvl === 'overload') return 16 + pulse * 8;
        return 10 + pulse * 5;
      },
      getFillColor: (f: Feature<Geometry, Record<string, unknown>>) => {
        const lvl = String(f.properties?.impact_level ?? 'overload');
        if (lvl === 'blackout') {
          return [185, 28, 28, Math.round(78 + pulse * 62)]; // pulsing dark-red blackout
        }
        if (lvl === 'backup_powered') {
          return [34, 211, 238, Math.round(36 + pulse * 36)]; // cyan-tinted backup
        }
        return [245, 158, 11, Math.round(48 + pulse * 48)]; // amber overload
      },
      getLineColor: (f: Feature<Geometry, Record<string, unknown>>) => {
        const lvl = String(f.properties?.impact_level ?? 'overload');
        if (lvl === 'blackout') {
          return [252, 165, 165, Math.round(195 + pulse * 60)];
        }
        if (lvl === 'backup_powered') {
          return [103, 232, 249, Math.round(170 + pulse * 70)];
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

  // 2. Pulsing Halo on Overloaded & De-Energized Lines
  const stressedEdges = (network?.edges ?? []).filter(
    (e) =>
      (e.status === 'overload' || e.status === 'de_energized') &&
      sanitizeCoords(e.coordinates).length >= 2,
  );
  if (stressedEdges.length > 0) {
    overloadPulseLayer = new PathLayer<EnergyEdge>({
      id: 'energy-overload-pulse',
      data: stressedEdges,
      pickable: false,
      capRounded: true,
      jointRounded: true,
      widthUnits: 'meters',
      widthMinPixels: 7,
      widthMaxPixels: 28,
      getPath: (e) => {
        const z = getEdgeElevation(e) + 1.4;
        return sanitizeCoords(e.coordinates).map(
          ([lng, lat]): [number, number, number] => [lng, lat, z],
        );
      },
      getWidth: (e) => getEdgeWidthMeters(e) * (2.2 + pulse * 1.7),
      getColor: (e) =>
        e.status === 'de_energized'
          ? [239, 68, 68, Math.round(75 + pulse * 125)]
          : [245, 158, 11, Math.round(95 + pulse * 135)],
      updateTriggers: {
        getWidth: [pulse],
        getColor: [pulse],
      },
    });
  }

  // 3. Live Electric Current Pulses (TripsLayer)
  if (showPowerFlow && powerTrips.length > 0) {
    powerTripsLayer = new TripsLayer<EnergyTripDatum>({
      id: 'energy-power-trips',
      data: powerTrips,
      pickable: false,
      getPath: (d) => d.path,
      getTimestamps: (d) => d.timestamps,
      getColor: (d) => d.color,
      getWidth: (d) => d.width,
      widthUnits: 'meters',
      widthMinPixels: 2.5,
      widthMaxPixels: 8.5,
      capRounded: true,
      jointRounded: true,
      fadeTrail: true,
      trailLength: 12,
      currentTime,
    });
  }

  // 4. Pulsing Rings Around Faulted / Blackout / Overloaded Substations
  const stressedNodes = (network?.nodes ?? []).filter(
    (n) =>
      isFiniteCoord(n.lng, n.lat) &&
      (n.status === 'fault' || n.status === 'blackout' || n.status === 'overload'),
  );
  if (stressedNodes.length > 0) {
    nodeFaultPulseLayer = new ScatterplotLayer<EnergyNode>({
      id: 'energy-nodes-fault-pulse',
      data: stressedNodes,
      pickable: false,
      stroked: true,
      filled: true,
      radiusUnits: 'meters',
      radiusMinPixels: 14,
      radiusMaxPixels: 54,
      lineWidthMinPixels: 2.2,
      getPosition: (n) => [n.lng, n.lat, 24],
      getRadius: (n) => {
        const base = n.node_type === 'main_substation' ? 115 : 72;
        return base + pulse * 95;
      },
      getFillColor: (n) =>
        n.status === 'overload'
          ? [245, 158, 11, Math.round(85 * (1 - pulse * 0.72))]
          : [239, 68, 68, Math.round(105 * (1 - pulse * 0.72))],
      getLineColor: (n) =>
        n.status === 'overload'
          ? [253, 224, 71, Math.round(235 * (1 - pulse * 0.55))]
          : [252, 165, 165, Math.round(245 * (1 - pulse * 0.55))],
      updateTriggers: {
        getRadius: [pulse],
        getFillColor: [pulse],
        getLineColor: [pulse],
      },
    });
  }

  // 5. Pulsing Beacon Rings on Affected Hospitals & Schools
  const facilities = (network?.affected_facilities ?? []).filter((f) =>
    isFiniteCoord(f.lng, f.lat),
  );
  if (facilities.length > 0) {
    facilityPulseLayer = new ScatterplotLayer<AffectedEnergyFacility>({
      id: 'energy-affected-facilities-pulse',
      data: facilities,
      pickable: false,
      stroked: true,
      filled: true,
      radiusUnits: 'meters',
      radiusMinPixels: 10,
      radiusMaxPixels: 38,
      lineWidthMinPixels: 2,
      getPosition: (f) => [f.lng, f.lat, 30],
      getRadius: 42 + pulse * 58,
      getFillColor: (f) => {
        if (f.generator_active) {
          return [16, 185, 129, Math.round(85 * (1 - pulse * 0.7))];
        }
        if (f.impact_level === 'blackout' || f.impact_level === 'fault') {
          return [239, 68, 68, Math.round(95 * (1 - pulse * 0.7))];
        }
        return [245, 158, 11, Math.round(80 * (1 - pulse * 0.7))];
      },
      getLineColor: (f) => {
        if (f.generator_active) {
          return [110, 231, 183, Math.round(235 * (1 - pulse * 0.5))];
        }
        if (f.impact_level === 'blackout' || f.impact_level === 'fault') {
          return [252, 165, 165, Math.round(235 * (1 - pulse * 0.5))];
        }
        return [253, 224, 71, Math.round(220 * (1 - pulse * 0.5))];
      },
      updateTriggers: {
        getRadius: [pulse],
        getFillColor: [pulse],
        getLineColor: [pulse],
      },
    });
  }

  return {
    affectedNeighborhoodLayer,
    overloadPulseLayer,
    powerTripsLayer,
    nodeFaultPulseLayer,
    facilityPulseLayer,
  };
}

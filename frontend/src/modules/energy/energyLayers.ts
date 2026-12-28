import { PathLayer, ScatterplotLayer } from '@deck.gl/layers';
import type { Layer, PickingInfo } from '@deck.gl/core';
import type { Feature, Geometry } from 'geojson';
import type { ViewportLod } from '../../lib/viewportLod';
import {
  buildPolylineCumDist,
  create3DColumnLayer,
  createBillboardLabelLayer,
  createGlowPathPair,
  createPulsingBeaconLayer,
  createPulsingGeoJsonWaveLayer,
  createPulsingPathLayer,
  createTripsLayer,
  createWeakCache,
  DEFAULT_LOOP_LENGTH,
  LOD_TRIP_CAPS,
  sanitizeCoords,
  selectLodLabeledItems,
} from '../../map/deckPrimitives';
import type {
  AffectedEnergyFacility,
  EnergyEdge,
  EnergyHoverTarget,
  EnergyNetworkResponse,
  EnergyNode,
  LoadTransferItem,
} from './types';
import { ENERGY_NODE_STATUS_META, getEnergyFacilityLabelTr, isFiniteCoord } from './utils';

export const ENERGY_LOOP_LENGTH = DEFAULT_LOOP_LENGTH;

export interface EnergyTripDatum {
  id: string;
  path: [number, number, number][];
  timestamps: number[];
  color: [number, number, number];
  width: number;
}

const getEdgeElevation = (e: EnergyEdge) =>
  e.edge_type === 'hv_line' ? 22 : e.edge_type === 'backup_tie' ? 16 : 11;

const getEdgeWidthMeters = (e: EnergyEdge) =>
  e.edge_type === 'hv_line'
    ? 15
    : e.edge_type === 'backup_tie'
      ? e.status === 'backup_transfer'
        ? 12
        : 6
      : 9.5;

function getEdgeColorRgb(e: EnergyEdge): [number, number, number] {
  if (e.status === 'de_energized') return [220, 38, 38];
  if (e.status === 'overload') return [245, 158, 11];
  if (e.status === 'backup_transfer') return [34, 211, 238];
  if (e.status === 'standby') return [100, 116, 139];
  if (e.edge_type === 'hv_line') return [168, 85, 247];
  if (e.edge_type === 'backup_tie') return [56, 189, 248];
  return [192, 132, 252];
}

function getNodeTowerElevation(n: EnergyNode): number {
  const load = Math.max(0, Number.isFinite(n.current_load_mw) ? n.current_load_mw : 0);
  const down = n.status === 'fault' || n.status === 'blackout';
  return n.node_type === 'main_substation'
    ? (down ? 110 : 185) + Math.min(440, load * 2.15)
    : (down ? 65 : 95) + Math.min(260, load * 4.4);
}

const getEnergyDynamicCached = createWeakCache((network: EnergyNetworkResponse) => {
  const stressedEdges: (EnergyEdge & { _path3d: [number, number, number][] })[] = [];
  for (const e of network.edges ?? []) {
    if (e.status !== 'overload' && e.status !== 'de_energized') continue;
    const clean = sanitizeCoords(e.coordinates);
    if (clean.length < 2) continue;
    const z = getEdgeElevation(e) + 1.4;
    stressedEdges.push({ ...e, _path3d: clean.map(([lng, lat]) => [lng, lat, z]) });
  }
  return {
    stressedEdges,
    stressedNodes: (network.nodes ?? []).filter(
      (n) =>
        isFiniteCoord(n.lng, n.lat) &&
        (n.status === 'fault' || n.status === 'blackout' || n.status === 'overload'),
    ),
    facilities: (network.affected_facilities ?? []).filter((f) => isFiniteCoord(f.lng, f.lat)),
  };
});

export function buildEnergyPowerTrips(
  edges: EnergyEdge[],
  loadTransfers: LoadTransferItem[],
  showBackupTies: boolean,
  lod: ViewportLod = 2,
): EnergyTripDatum[] {
  const maxTrips = LOD_TRIP_CAPS[lod];
  const trips: EnergyTripDatum[] = [];

  if (showBackupTies && Array.isArray(loadTransfers)) {
    for (let i = 0; i < loadTransfers.length && trips.length < maxTrips; i += 1) {
      const tr = loadTransfers[i];
      const clean = sanitizeCoords(tr.coordinates);
      if (clean.length < 2) continue;
      const path: [number, number, number][] = clean.map(([lng, lat]) => [lng, lat, 26]);
      const { cumDist, totalDist } = buildPolylineCumDist(path);
      if (totalDist <= 0) continue;
      const spacing = lod === 0 ? 40 : 24;
      for (let startT = -22; startT < ENERGY_LOOP_LENGTH && trips.length < maxTrips; startT += spacing) {
        trips.push({
          id: `tr-${tr.from_node_id}-${tr.to_node_id}-${i}-${startT.toFixed(1)}`,
          path,
          timestamps: cumDist.map((d) => startT + (d / totalDist) * 22),
          color: [165, 243, 252],
          width: 10.5,
        });
      }
    }
  }

  const prio = (e: EnergyEdge) =>
    e.status === 'backup_transfer'
      ? 4000
      : e.status === 'overload'
        ? 3000
        : (e.edge_type === 'hv_line' ? 2000 : 1000) + (e.current_load_mw || 0);
  const sorted = lod < 2 ? [...edges].sort((a, b) => prio(b) - prio(a)) : edges;

  for (const edge of sorted) {
    if (trips.length >= maxTrips) break;
    if (edge.status === 'de_energized' || edge.status === 'standby') continue;
    if (edge.edge_type === 'backup_tie' && !showBackupTies) continue;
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
      ? [103, 232, 249]
      : isOverload
        ? [253, 186, 116]
        : isHv
          ? [233, 213, 255]
          : [216, 180, 254];
    const duration = isTransfer ? 20 : isOverload ? 18 : isHv ? 24 : 30;
    const pulses =
      lod === 0 ? 2 : lod === 1 ? (isHv || isTransfer ? 3 : 2) : isTransfer || isHv ? 4 : 3;
    const spacing = ENERGY_LOOP_LENGTH / pulses;
    const width = Math.max(4, getEdgeWidthMeters(edge) * 0.65);

    for (let startT = -duration; startT < ENERGY_LOOP_LENGTH && trips.length < maxTrips; startT += spacing) {
      trips.push({
        id: `${edge.id}-p-${startT.toFixed(1)}`,
        path,
        timestamps: cumDist.map((d) => startT + (d / totalDist) * duration),
        color,
        width,
      });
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
  lod?: ViewportLod;
  callbacks: EnergyLayerCallbacks;
}

export interface EnergyStaticLayerBundle {
  lineLayers: Layer[];
  towerLayers: Layer[];
  overLayers: Layer[];
}

export function buildEnergyStaticLayers({
  network,
  selectedNodeId,
  showBackupTies,
  lod = 2,
  callbacks,
}: EnergyStaticLayerParams): EnergyStaticLayerBundle {
  const lineLayers: Layer[] = [];
  const towerLayers: Layer[] = [];
  const overLayers: Layer[] = [];

  const allEdges = (network?.edges ?? []).filter((e) => sanitizeCoords(e.coordinates).length >= 2);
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

  if (visibleEdges.length > 0) {
    lineLayers.push(
      ...createGlowPathPair<EnergyEdge>({
        glowId: 'energy-lines-glow',
        coreId: 'energy-lines-core',
        data: visibleEdges,
        glowMinPx: 4.5,
        coreMinPx: 2,
        getGlowPath: (e) => {
          const z = getEdgeElevation(e);
          return sanitizeCoords(e.coordinates).map(([lng, lat]) => [lng, lat, z]);
        },
        getCorePath: (e) => {
          const z = getEdgeElevation(e) + 0.9;
          return sanitizeCoords(e.coordinates).map(([lng, lat]) => [lng, lat, z]);
        },
        getGlowWidth: (e) =>
          getEdgeWidthMeters(e) *
          (e.status === 'standby' ? 1.6 : e.status === 'backup_transfer' ? 2.8 : 2.35),
        getCoreWidth: getEdgeWidthMeters,
        getGlowColor: (e) => {
          const [r, g, b] = getEdgeColorRgb(e);
          if (e.status === 'standby') return [r, g, b, 34];
          if (e.status === 'backup_transfer') return [r, g, b, 135];
          if (e.status === 'overload' || e.status === 'de_energized') return [r, g, b, 120];
          return [r, g, b, e.edge_type === 'hv_line' ? 92 : 68];
        },
        getCoreColor: (e) => {
          const [r, g, b] = getEdgeColorRgb(e);
          return [r, g, b, e.status === 'standby' ? 128 : e.status === 'de_energized' ? 225 : 245];
        },
        onHover: (info: PickingInfo<EnergyEdge>) =>
          callbacks.onHover(info.object ? { kind: 'energy-edge', edge: info.object } : null, info),
      }),
    );
  }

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
          sanitizeCoords(t.coordinates).map(
            ([lng, lat]): [number, number, number] => [lng, lat, 24],
          ),
        getWidth: 11,
        getColor: [34, 211, 238, 235],
        onHover: (info: PickingInfo<LoadTransferItem>) =>
          callbacks.onHover(
            info.object ? { kind: 'energy-transfer', transfer: info.object } : null,
            info,
          ),
      }),
    );
  }

  if (nodes.length > 0) {
    const buildTowerLayer = (id: string, data: EnergyNode[], radius: number, linePx: number) =>
      create3DColumnLayer<EnergyNode>({
        id,
        data,
        radius,
        lineWidthMinPixels: linePx,
        specularColor: [243, 232, 255],
        getPosition: (n) => [n.lng, n.lat],
        getElevation: getNodeTowerElevation,
        getFillColor: (n) => {
          if (n.id === selectedNodeId) return [243, 232, 255, 250];
          const [r, g, b] = ENERGY_NODE_STATUS_META[n.status]?.rgb ?? [168, 85, 247];
          return [r, g, b, radius > 60 ? 230 : 218];
        },
        getLineColor: (n) =>
          n.id === selectedNodeId
            ? [255, 255, 255, 255]
            : n.status === 'fault' || n.status === 'blackout'
              ? [254, 202, 202, 245]
              : n.status === 'overload'
                ? [254, 240, 138, 245]
                : n.status === 'backup_powered'
                  ? [165, 243, 252, 245]
                  : [233, 213, 255, 210],
        updateTriggers: { getFillColor: [selectedNodeId], getLineColor: [selectedNodeId] },
        onHover: (info: PickingInfo<EnergyNode>) =>
          callbacks.onHover(info.object ? { kind: 'energy-node', node: info.object } : null, info),
        onClick: (info: PickingInfo<EnergyNode>) => {
          if (info.object) callbacks.onSelectNode(info.object);
        },
      });

    const substations = nodes.filter((n) => n.node_type === 'main_substation');
    const transformers = nodes.filter((n) => n.node_type !== 'main_substation');
    if (substations.length > 0) towerLayers.push(buildTowerLayer('energy-nodes-3d', substations, 82, 1.8));
    if (transformers.length > 0) towerLayers.push(buildTowerLayer('energy-transformers-3d', transformers, 46, 1.4));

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
        getRadius: (n) =>
          n.id === selectedNodeId
            ? n.node_type === 'main_substation'
              ? 128
              : 82
            : n.node_type === 'main_substation'
              ? 108
              : 64,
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
        onHover: (info: PickingInfo<EnergyNode>) =>
          callbacks.onHover(info.object ? { kind: 'energy-node', node: info.object } : null, info),
        onClick: (info: PickingInfo<EnergyNode>) => {
          if (info.object) callbacks.onSelectNode(info.object);
        },
      }),
    );

    const labeledNodes = selectLodLabeledItems(
      nodes,
      lod,
      (n) => n.status !== 'normal' || n.id === selectedNodeId,
      (n) => n.node_type === 'main_substation',
      (n) => n.current_load_mw || 0,
      { lod0: 20, lod1: 50 },
    );

    if (labeledNodes.length > 0) {
      overLayers.push(
        createBillboardLabelLayer<EnergyNode>({
          id: 'energy-nodes-labels',
          data: labeledNodes,
          pixelOffset: [0, -14],
          getPosition: (n) => [n.lng, n.lat, getNodeTowerElevation(n) + 46],
          getText: (n) => {
            if (n.status === 'fault') return `[ARIZA] ${n.name}`;
            if (n.status === 'blackout') return `[KESİNTİ] ${n.name}`;
            if (n.status === 'overload') return `[AŞIRI YÜK %${Math.round(n.utilization_pct)}] ${n.name}`;
            if (n.status === 'backup_powered') return `[YEDEK FİDER] ${n.name}`;
            return `${n.name} (${n.voltage_kv}kV)`;
          },
          getColor: (n) =>
            n.status === 'fault' || n.status === 'blackout'
              ? [254, 202, 202, 255]
              : n.status === 'overload'
                ? [254, 240, 138, 255]
                : n.status === 'backup_powered'
                  ? [165, 243, 252, 255]
                  : n.id === selectedNodeId
                    ? [255, 255, 255, 255]
                    : [233, 213, 255, 240],
          outlineColor: [10, 6, 24, 245],
        }),
      );
    }
  }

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
        getFillColor: (f) =>
          f.generator_active
            ? [16, 185, 129, 255]
            : f.impact_level === 'blackout' || f.impact_level === 'fault'
              ? [239, 68, 68, 255]
              : f.impact_level === 'backup_powered'
                ? [34, 211, 238, 255]
                : [245, 158, 11, 255],
        getLineColor: [255, 255, 255, 248],
        onHover: (info: PickingInfo<AffectedEnergyFacility>) =>
          callbacks.onHover(
            info.object ? { kind: 'energy-facility', facility: info.object } : null,
            info,
          ),
      }),
      createBillboardLabelLayer<AffectedEnergyFacility>({
        id: 'energy-affected-facilities-labels',
        data: lod === 0 ? facilities.slice(0, 12) : lod === 1 ? facilities.slice(0, 30) : facilities,
        pixelOffset: [0, -18],
        getPosition: (f) => [f.lng, f.lat, 52],
        getText: (f) =>
          `[${f.generator_active ? 'JENERATÖR' : getEnergyFacilityLabelTr(f.facility_type, f.domain).toUpperCase()}] ${f.name}`,
        getColor: (f) =>
          f.generator_active
            ? [167, 243, 208, 255]
            : f.impact_level === 'blackout' || f.impact_level === 'fault'
              ? [254, 202, 202, 255]
              : f.impact_level === 'backup_powered'
                ? [165, 243, 252, 255]
                : [254, 243, 199, 255],
        outlineColor: [14, 4, 16, 245],
      }),
    );
  }

  return { lineLayers, towerLayers, overLayers };
}

export interface EnergyDynamicLayerParams {
  network?: EnergyNetworkResponse;
  powerTrips: EnergyTripDatum[];
  showPowerFlow: boolean;
  currentTime: number;
  pulse: number;
  lod?: ViewportLod;
}

export interface EnergyDynamicLayerBundle {
  affectedNeighborhoodLayer: Layer | null;
  overloadPulseLayer: Layer | null;
  powerTripsLayer: Layer | null;
  nodeFaultPulseLayer: Layer | null;
  facilityPulseLayer: Layer | null;
}

export function buildEnergyDynamicLayers({
  network,
  powerTrips,
  showPowerFlow,
  currentTime,
  pulse,
}: EnergyDynamicLayerParams): EnergyDynamicLayerBundle {
  const cached = network ? getEnergyDynamicCached(network) : null;
  const geojson = network?.affected_neighborhood_geojson;

  return {
    affectedNeighborhoodLayer:
      geojson && Array.isArray(geojson.features) && geojson.features.length > 0
        ? createPulsingGeoJsonWaveLayer({
            id: 'energy-affected-neighborhoods',
            data: geojson,
            pulse,
            getElevation: (f: Feature<Geometry, Record<string, unknown>>) => {
              const lvl = String(f.properties?.impact_level ?? 'overload');
              return lvl === 'blackout' ? 30 : lvl === 'overload' ? 20 : 12;
            },
            getFillColor: (f: Feature<Geometry, Record<string, unknown>>) => {
              const lvl = String(f.properties?.impact_level ?? 'overload');
              return lvl === 'blackout'
                ? [185, 28, 28, 130]
                : lvl === 'backup_powered'
                  ? [34, 211, 238, 68]
                  : [245, 158, 11, 92];
            },
            getLineColor: (f: Feature<Geometry, Record<string, unknown>>) => {
              const lvl = String(f.properties?.impact_level ?? 'overload');
              return lvl === 'blackout'
                ? [252, 165, 165, 245]
                : lvl === 'backup_powered'
                  ? [103, 232, 249, 235]
                  : [253, 224, 71, 240];
            },
          })
        : null,
    overloadPulseLayer:
      cached && cached.stressedEdges.length > 0
        ? createPulsingPathLayer({
            id: 'energy-overload-pulse',
            data: cached.stressedEdges,
            pulse,
            widthMinPixels: 7,
            widthScaleRange: [0.88, 0.78],
            getPath: (e) => e._path3d,
            getWidth: (e) => getEdgeWidthMeters(e) * 2.5,
            getColor: (e) => (e.status === 'de_energized' ? [239, 68, 68, 210] : [245, 158, 11, 220]),
          })
        : null,
    powerTripsLayer:
      showPowerFlow && powerTrips.length > 0
        ? createTripsLayer<EnergyTripDatum>({
            id: 'energy-power-trips',
            data: powerTrips,
            currentTime,
            trailLength: 12,
            getColor: (d) => d.color,
          })
        : null,
    nodeFaultPulseLayer:
      cached && cached.stressedNodes.length > 0
        ? createPulsingBeaconLayer<EnergyNode>({
            id: 'energy-nodes-fault-pulse',
            data: cached.stressedNodes,
            pulse,
            radiusMinPixels: 14,
            radiusMaxPixels: 54,
            lineWidthMinPixels: 2.2,
            radiusScaleRange: [0.72, 0.92],
            getPosition: (n) => [n.lng, n.lat, 24],
            getRadius: (n) => (n.node_type === 'main_substation' ? 145 : 95),
            getFillColor: (n) => (n.status === 'overload' ? [245, 158, 11, 88] : [239, 68, 68, 108]),
            getLineColor: (n) =>
              n.status === 'overload' ? [253, 224, 71, 238] : [252, 165, 165, 245],
          })
        : null,
    facilityPulseLayer:
      cached && cached.facilities.length > 0
        ? createPulsingBeaconLayer<AffectedEnergyFacility>({
            id: 'energy-affected-facilities-pulse',
            data: cached.facilities,
            pulse,
            radiusMinPixels: 10,
            radiusMaxPixels: 38,
            opacityRange: [0.3, 0.7],
            getPosition: (f) => [f.lng, f.lat, 30],
            getRadius: 62,
            getFillColor: (f) =>
              f.generator_active
                ? [16, 185, 129, 88]
                : f.impact_level === 'blackout' || f.impact_level === 'fault'
                  ? [239, 68, 68, 98]
                  : [245, 158, 11, 84],
            getLineColor: (f) =>
              f.generator_active
                ? [110, 231, 183, 235]
                : f.impact_level === 'blackout' || f.impact_level === 'fault'
                  ? [252, 165, 165, 238]
                  : [253, 224, 71, 225],
          })
        : null,
  };
}

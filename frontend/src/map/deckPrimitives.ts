import {
  ColumnLayer,
  GeoJsonLayer,
  PathLayer,
  ScatterplotLayer,
  TextLayer,
} from '@deck.gl/layers';
import { TripsLayer } from '@deck.gl/geo-layers';
import type { Color, Layer, PickingInfo } from '@deck.gl/core';
import type { Feature, FeatureCollection, Geometry } from 'geojson';
import { isFiniteCoord } from '../lib/geoUtils';
import type { ViewportLod } from '../lib/viewportLod';

export const DEFAULT_LOOP_LENGTH = 120;

export const LOD_TRIP_CAPS: Record<ViewportLod, number> = {
  0: 80,
  1: 450,
  2: 1200,
};

export const FLAT_GROUND_LAYER_PROPS = {
  ...({ beforeId: 'buildings-3d' } as object),
  parameters: {
    depthWriteEnabled: false,
    depthCompare: 'always' as const,
  },
  pickable: false,
  stroked: true,
  filled: true,
  extruded: false,
  lineBillboard: true,
  lineJointRounded: true,
  lineCapRounded: true,
  lineMiterLimit: 2,
};

export function createWeakCache<TKey extends object, TVal>(
  builder: (key: TKey) => TVal,
): (key: TKey) => TVal {
  const cache = new WeakMap<TKey, TVal>();
  return (key: TKey) => {
    let entry = cache.get(key);
    if (!entry) {
      entry = builder(key);
      cache.set(key, entry);
    }
    return entry;
  };
}

export function sanitizeCoords(coords?: [number, number][]): [number, number][] {
  if (!Array.isArray(coords)) return [];
  return coords.filter((pt) => Array.isArray(pt) && isFiniteCoord(pt[0], pt[1]));
}

export function buildPolylineCumDist(path: [number, number, number][]): {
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

export function selectLodLabeledItems<T>(
  items: T[],
  lod: ViewportLod,
  isCritical: (item: T) => boolean,
  isSecondary: (item: T) => boolean,
  scoreFn: (item: T) => number,
  caps: { lod0: number; lod1: number } = { lod0: 20, lod1: 50 },
): T[] {
  if (lod === 0) {
    return items
      .filter(isCritical)
      .sort((a, b) => scoreFn(b) - scoreFn(a))
      .slice(0, caps.lod0);
  }
  if (lod === 1) {
    return items
      .filter((item) => isCritical(item) || isSecondary(item))
      .sort((a, b) => {
        const diff = Number(isCritical(b)) - Number(isCritical(a));
        return diff !== 0 ? diff : scoreFn(b) - scoreFn(a);
      })
      .slice(0, caps.lod1);
  }
  return items.filter((item) => isCritical(item) || isSecondary(item));
}

export function createGlowPathPair<T>(opts: {
  glowId: string;
  coreId: string;
  data: T[];
  getGlowPath: (d: T) => [number, number, number][];
  getCorePath: (d: T) => [number, number, number][];
  getGlowWidth: (d: T) => number;
  getCoreWidth: (d: T) => number;
  getGlowColor: (d: T) => Color;
  getCoreColor: (d: T) => Color;
  glowMinPx?: number;
  glowMaxPx?: number;
  coreMinPx?: number;
  coreMaxPx?: number;
  corePickable?: boolean;
  updateTriggers?: Record<string, unknown[]>;
  onHover?: (info: PickingInfo<T>) => void;
  onClick?: (info: PickingInfo<T>) => void;
}): [Layer, Layer] {
  const glowLayer = new PathLayer<T>({
    id: opts.glowId,
    data: opts.data,
    pickable: false,
    capRounded: true,
    jointRounded: true,
    widthUnits: 'meters',
    widthMinPixels: opts.glowMinPx ?? 5,
    widthMaxPixels: opts.glowMaxPx ?? 24,
    getPath: opts.getGlowPath,
    getWidth: opts.getGlowWidth,
    getColor: opts.getGlowColor,
    ...(opts.updateTriggers ? { updateTriggers: opts.updateTriggers } : {}),
  });

  const coreLayer = new PathLayer<T>({
    id: opts.coreId,
    data: opts.data,
    pickable: opts.corePickable ?? true,
    capRounded: true,
    jointRounded: true,
    widthUnits: 'meters',
    widthMinPixels: opts.coreMinPx ?? 2.5,
    widthMaxPixels: opts.coreMaxPx ?? 11,
    getPath: opts.getCorePath,
    getWidth: opts.getCoreWidth,
    getColor: opts.getCoreColor,
    ...(opts.updateTriggers ? { updateTriggers: opts.updateTriggers } : {}),
    ...(opts.onHover ? { onHover: opts.onHover } : {}),
    ...(opts.onClick ? { onClick: opts.onClick } : {}),
  });

  return [glowLayer, coreLayer];
}

export function createPulsingPathLayer<T>(opts: {
  id: string;
  data: T[];
  pulse: number;
  getPath: (d: T) => [number, number, number][];
  getWidth: (d: T) => number;
  getColor: Color | ((d: T) => Color);
  widthMinPixels?: number;
  widthMaxPixels?: number;
  widthScaleRange?: [number, number];
}): Layer {
  const [baseScale, deltaScale] = opts.widthScaleRange ?? [0.88, 0.82];
  return new PathLayer<T>({
    id: opts.id,
    data: opts.data,
    pickable: false,
    capRounded: true,
    jointRounded: true,
    widthUnits: 'meters',
    widthMinPixels: opts.widthMinPixels ?? 8,
    widthMaxPixels: opts.widthMaxPixels ?? 28,
    widthScale: baseScale + opts.pulse * deltaScale,
    opacity: 0.42 + opts.pulse * 0.58,
    getPath: opts.getPath,
    getWidth: opts.getWidth,
    getColor: opts.getColor,
  });
}

export function createPulsingBeaconLayer<T>(opts: {
  id: string;
  data: T[];
  pulse: number;
  getPosition: (d: T) => [number, number, number];
  getRadius: number | ((d: T) => number);
  getFillColor: Color | ((d: T) => Color);
  getLineColor: Color | ((d: T) => Color);
  radiusMinPixels?: number;
  radiusMaxPixels?: number;
  lineWidthMinPixels?: number;
  radiusScaleRange?: [number, number];
  opacityRange?: [number, number];
  pickable?: boolean;
  updateTriggers?: Record<string, unknown[]>;
  onHover?: (info: PickingInfo<T>) => void;
}): Layer {
  const [baseScale, deltaScale] = opts.radiusScaleRange ?? [0.7, 0.96];
  const [minOpacity, deltaOpacity] = opts.opacityRange ?? [0.28, 0.72];
  return new ScatterplotLayer<T>({
    id: opts.id,
    data: opts.data,
    pickable: opts.pickable ?? false,
    stroked: true,
    filled: true,
    radiusUnits: 'meters',
    radiusMinPixels: opts.radiusMinPixels ?? 10,
    radiusMaxPixels: opts.radiusMaxPixels ?? 48,
    lineWidthMinPixels: opts.lineWidthMinPixels ?? 2,
    radiusScale: baseScale + opts.pulse * deltaScale,
    opacity: minOpacity + (1 - opts.pulse) * deltaOpacity,
    getPosition: opts.getPosition,
    getRadius: opts.getRadius,
    getFillColor: opts.getFillColor,
    getLineColor: opts.getLineColor,
    ...(opts.updateTriggers ? { updateTriggers: opts.updateTriggers } : {}),
    ...(opts.onHover ? { onHover: opts.onHover } : {}),
  });
}

export function createPulsingGeoJsonWaveLayer(opts: {
  id: string;
  data: FeatureCollection;
  pulse: number;
  getElevation: (f: Feature<Geometry, Record<string, unknown>>) => number;
  getFillColor: (f: Feature<Geometry, Record<string, unknown>>) => Color;
  getLineColor: (f: Feature<Geometry, Record<string, unknown>>) => Color;
}): Layer {
  return new GeoJsonLayer({
    id: opts.id,
    data: opts.data,
    pickable: false,
    stroked: true,
    filled: true,
    extruded: true,
    wireframe: false,
    lineJointRounded: true,
    lineCapRounded: true,
    lineMiterLimit: 2,
    lineWidthMinPixels: 2,
    lineWidthMaxPixels: 4,
    elevationScale: 0.8 + opts.pulse * 0.48,
    opacity: 0.58 + opts.pulse * 0.42,
    getElevation: opts.getElevation,
    getFillColor: opts.getFillColor,
    getLineColor: opts.getLineColor,
  });
}

export function createBillboardLabelLayer<T>(opts: {
  id: string;
  data: T[];
  getPosition: (d: T) => [number, number, number];
  getText: (d: T) => string;
  getColor: Color | ((d: T) => Color);
  outlineColor: Color;
  size?: number;
  outlineWidth?: number;
  pixelOffset?: [number, number];
  fontWeight?: number;
}): Layer {
  return new TextLayer<T>({
    id: opts.id,
    data: opts.data,
    pickable: false,
    getPosition: opts.getPosition,
    getText: opts.getText,
    getSize: opts.size ?? 11,
    sizeUnits: 'pixels',
    getPixelOffset: opts.pixelOffset ?? [0, -16],
    getColor: opts.getColor,
    outlineColor: opts.outlineColor,
    outlineWidth: opts.outlineWidth ?? 3.5,
    fontFamily: 'Inter, sans-serif',
    fontWeight: opts.fontWeight ?? 700,
    billboard: true,
    characterSet: 'auto',
  });
}

export function create3DColumnLayer<T>(opts: {
  id: string;
  data: T[];
  radius: number;
  diskResolution?: number;
  specularColor?: [number, number, number];
  lineWidthMinPixels?: number;
  getPosition: (d: T) => [number, number];
  getElevation: (d: T) => number;
  getFillColor: Color | ((d: T) => Color);
  getLineColor: Color | ((d: T) => Color);
  updateTriggers?: Record<string, unknown[]>;
  elevationTransitionMs?: number;
  onHover?: (info: PickingInfo<T>) => void;
  onClick?: (info: PickingInfo<T>) => void;
}): Layer {
  return new ColumnLayer<T>({
    id: opts.id,
    data: opts.data,
    diskResolution: opts.diskResolution ?? 6,
    radius: opts.radius,
    extruded: true,
    stroked: true,
    filled: true,
    pickable: true,
    elevationScale: 1,
    material: {
      ambient: 0.5,
      diffuse: 0.82,
      shininess: 78,
      specularColor: opts.specularColor ?? [224, 242, 254],
    },
    getPosition: opts.getPosition,
    getElevation: opts.getElevation,
    getFillColor: opts.getFillColor,
    getLineColor: opts.getLineColor,
    lineWidthMinPixels: opts.lineWidthMinPixels ?? 1.6,
    ...(opts.updateTriggers ? { updateTriggers: opts.updateTriggers } : {}),
    transitions: {
      getElevation: opts.elevationTransitionMs ?? 550,
      getFillColor: 350,
    },
    ...(opts.onHover ? { onHover: opts.onHover } : {}),
    ...(opts.onClick ? { onClick: opts.onClick } : {}),
  });
}

export function createTripsLayer<
  T extends { path: [number, number, number][]; timestamps: number[]; width: number },
>(opts: {
  id: string;
  data: T[];
  currentTime: number;
  trailLength: number;
  getColor: (d: T) => [number, number, number];
  widthMinPixels?: number;
  widthMaxPixels?: number;
}): Layer {
  return new TripsLayer<T>({
    id: opts.id,
    data: opts.data,
    pickable: false,
    getPath: (d) => d.path,
    getTimestamps: (d) => d.timestamps,
    getColor: opts.getColor,
    getWidth: (d) => d.width,
    widthUnits: 'meters',
    widthMinPixels: opts.widthMinPixels ?? 2.5,
    widthMaxPixels: opts.widthMaxPixels ?? 8.5,
    capRounded: true,
    jointRounded: true,
    fadeTrail: true,
    trailLength: opts.trailLength,
    currentTime: opts.currentTime,
  });
}

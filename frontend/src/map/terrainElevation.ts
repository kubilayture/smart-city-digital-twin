import type maplibregl from 'maplibre-gl';
import type { Layer } from '@deck.gl/core';
import { isDrapedScatterplotLayer, syncNativeDrapedLayers } from './terrainDrapeManager';

/**
 * Maximum ground distance in degrees (~75 m at 40°N) before subdividing a PathLayer or
 * TripsLayer segment so pipes, roads, transit lines, and animated flow particles drape
 * smoothly over steep hills, valleys, and ridges without ever dipping underground.
 */
const MAX_TERRAIN_SEGMENT_DEG = 0.0007;
const MAX_SUBDIVISIONS_PER_SEGMENT = 32;
const METERS_PER_DEG_LAT = 111320;

interface ElevationSampler {
  sample: (lng: number, lat: number) => number;
  sampleSlopeRange: (lng: number, lat: number, radiusM: number) => { minZ: number; maxZ: number };
}

/**
 * Creates a quantized (~20m cell) elevation lookup cache backed by MapLibre's decoded DEM tiles.
 * MapLibre `queryTerrainElevation([lng, lat])` already includes the active terrain exaggeration.
 */
export function createElevationSampler(map: maplibregl.Map): ElevationSampler {
  const cache = new Map<string, number>();
  const centerElevFallback = (() => {
    try {
      const c = map.getCenter();
      const q = map.queryTerrainElevation([c.lng, c.lat]);
      if (typeof q === 'number' && Number.isFinite(q) && q > 0) return q;
      const te = (map as unknown as { transform?: { elevation?: number } }).transform?.elevation;
      return typeof te === 'number' && Number.isFinite(te) && te > 0 ? te : 0;
    } catch {
      return 0;
    }
  })();

  const sample = (lng: number, lat: number): number => {
    if (!Number.isFinite(lng) || !Number.isFinite(lat)) return centerElevFallback;
    const key = `${Math.round(lng * 5000)}:${Math.round(lat * 5000)}`;
    const hit = cache.get(key);
    if (hit !== undefined) return hit;

    try {
      const raw = map.queryTerrainElevation([lng, lat]);
      if (typeof raw === 'number' && Number.isFinite(raw)) {
        // If an outer DEM tile on an elevated inland plateau (e.g. Ankara ~900m) is still decoding
        // and transiently returns 0, fall back to plateau elevation without permanently caching 0.
        if (raw === 0 && centerElevFallback > 50) {
          return centerElevFallback;
        }
        const elev = Math.max(0, raw);
        cache.set(key, elev);
        return elev;
      }
    } catch {
      // Fall through without caching
    }
    return centerElevFallback;
  };

  const sampleSlopeRange = (
    lng: number,
    lat: number,
    radiusM: number,
  ): { minZ: number; maxZ: number } => {
    const c = sample(lng, lat);
    const safeR = Math.max(20, Math.min(1200, radiusM));
    const dLat = safeR / METERS_PER_DEG_LAT;
    const dLng = dLat / Math.max(0.2, Math.cos((lat * Math.PI) / 180));
    const n = sample(lng, lat + dLat);
    const s = sample(lng, lat - dLat);
    const e = sample(lng + dLng, lat);
    const w = sample(lng - dLng, lat);
    return {
      minZ: Math.min(c, n, s, e, w),
      maxZ: Math.max(c, n, s, e, w),
    };
  };

  return { sample, sampleSlopeRange };
}

function liftPoint(
  pt: readonly number[] | undefined,
  sampler: ElevationSampler,
  minClearanceM: number,
): [number, number, number] {
  if (!Array.isArray(pt) || pt.length < 2) return [0, 0, minClearanceM];
  const lng = Number(pt[0]);
  const lat = Number(pt[1]);
  const origZ = pt.length >= 3 && Number.isFinite(pt[2]) ? Number(pt[2]) : 0;
  const groundZ = sampler.sample(lng, lat);
  return [lng, lat, groundZ + Math.max(minClearanceM, origZ)];
}

/**
 * Subdivides and drapes a polyline over the 3D terrain mesh (for PathLayer).
 */
export function drapePathOverTerrain(
  path: readonly (readonly number[])[] | undefined,
  sampler: ElevationSampler,
  minClearanceM = 12,
): [number, number, number][] {
  if (!Array.isArray(path) || path.length === 0) return [];
  const out: [number, number, number][] = [];

  for (let i = 0; i < path.length; i += 1) {
    const curr = path[i];
    if (!Array.isArray(curr) || curr.length < 2) continue;
    const lng0 = Number(curr[0]);
    const lat0 = Number(curr[1]);
    const z0 = curr.length >= 3 && Number.isFinite(curr[2]) ? Number(curr[2]) : 0;

    if (i === 0) {
      out.push([lng0, lat0, sampler.sample(lng0, lat0) + Math.max(minClearanceM, z0)]);
      continue;
    }

    const prev = path[i - 1];
    if (!Array.isArray(prev) || prev.length < 2) {
      out.push([lng0, lat0, sampler.sample(lng0, lat0) + Math.max(minClearanceM, z0)]);
      continue;
    }

    const pLng = Number(prev[0]);
    const pLat = Number(prev[1]);
    const pZ = prev.length >= 3 && Number.isFinite(prev[2]) ? Number(prev[2]) : 0;
    const dist = Math.hypot(lng0 - pLng, lat0 - pLat);
    const steps = Math.min(
      MAX_SUBDIVISIONS_PER_SEGMENT,
      Math.max(1, Math.ceil(dist / MAX_TERRAIN_SEGMENT_DEG)),
    );

    for (let s = 1; s <= steps; s += 1) {
      const t = s / steps;
      const lng = pLng + (lng0 - pLng) * t;
      const lat = pLat + (lat0 - pLat) * t;
      const interpZ = pZ + (z0 - pZ) * t;
      out.push([lng, lat, sampler.sample(lng, lat) + Math.max(minClearanceM, interpZ)]);
    }
  }

  return out;
}

interface TripLike {
  path: readonly (readonly number[])[];
  timestamps: readonly number[];
  [key: string]: unknown;
}

/**
 * Subdivides BOTH `path` AND `timestamps` in lockstep over the 3D terrain mesh so animated
 * water, traffic, and power particles follow the exact terrain crest without cutting underground.
 */
function drapeTripItemOverTerrain(
  item: TripLike,
  sampler: ElevationSampler,
  minClearanceM = 15,
): TripLike {
  const path = item.path;
  const timestamps = item.timestamps;
  if (!Array.isArray(path) || !Array.isArray(timestamps) || path.length !== timestamps.length) {
    return item;
  }

  const outPath: [number, number, number][] = [];
  const outTs: number[] = [];

  for (let i = 0; i < path.length; i += 1) {
    const curr = path[i];
    const tCurr = Number(timestamps[i]);
    if (!Array.isArray(curr) || curr.length < 2) continue;
    const lng0 = Number(curr[0]);
    const lat0 = Number(curr[1]);
    const z0 = curr.length >= 3 && Number.isFinite(curr[2]) ? Number(curr[2]) : 0;

    if (i === 0) {
      outPath.push([lng0, lat0, sampler.sample(lng0, lat0) + Math.max(minClearanceM, z0)]);
      outTs.push(tCurr);
      continue;
    }

    const prev = path[i - 1];
    const tPrev = Number(timestamps[i - 1]);
    const pLng = Number(prev[0]);
    const pLat = Number(prev[1]);
    const pZ = prev.length >= 3 && Number.isFinite(prev[2]) ? Number(prev[2]) : 0;
    const dist = Math.hypot(lng0 - pLng, lat0 - pLat);
    const steps = Math.min(
      MAX_SUBDIVISIONS_PER_SEGMENT,
      Math.max(1, Math.ceil(dist / MAX_TERRAIN_SEGMENT_DEG)),
    );

    for (let s = 1; s <= steps; s += 1) {
      const frac = s / steps;
      const lng = pLng + (lng0 - pLng) * frac;
      const lat = pLat + (lat0 - pLat) * frac;
      const interpZ = pZ + (z0 - pZ) * frac;
      outPath.push([lng, lat, sampler.sample(lng, lat) + Math.max(minClearanceM, interpZ)]);
      outTs.push(tPrev + (tCurr - tPrev) * frac);
    }
  }

  return { ...item, path: outPath, timestamps: outTs };
}

// Memoize draped trip arrays per (rawData, terrainRevision) so 60 FPS loops allocate zero per frame
const drapedTripsCache = new WeakMap<object, { revision: number; lifted: unknown }>();

function getCachedDrapedTrips(
  data: unknown,
  sampler: ElevationSampler,
  revision: number,
  clearanceM: number,
): unknown {
  if (!Array.isArray(data) || data.length === 0) return data;
  const hit = drapedTripsCache.get(data);
  if (hit && hit.revision === revision) {
    return hit.lifted;
  }
  const lifted = (data as TripLike[]).map((item) =>
    drapeTripItemOverTerrain(item, sampler, clearanceM),
  );
  drapedTripsCache.set(data, { revision, lifted });
  return lifted;
}

/**
 * Merges a stable primitive elevation trigger token (`t:<rev>` or `flat`) into `updateTriggers`
 * so Deck.gl skips redundant GPU rebuilds during 60 FPS animation while ALWAYS flushing buffers
 * cleanly when toggling 3D Terrain ON <-> OFF.
 */
function mergeElevationTrigger(
  existing: Record<string, unknown> | undefined,
  key: string,
  token: string,
): Record<string, unknown> {
  const prev = existing?.[key];
  const nextVal =
    prev === undefined
      ? token
      : Array.isArray(prev)
        ? [...prev, token]
        : [prev, token];
  return {
    ...(existing ?? {}),
    [key]: nextVal,
  };
}

let cachedSamplerMap: maplibregl.Map | null = null;
let cachedSamplerRev = -1;
let cachedSampler: ElevationSampler | null = null;

function getSharedSampler(map: maplibregl.Map, revision: number): ElevationSampler {
  if (cachedSamplerMap === map && cachedSamplerRev === revision && cachedSampler) {
    return cachedSampler;
  }
  cachedSamplerMap = map;
  cachedSamplerRev = revision;
  cachedSampler = createElevationSampler(map);
  return cachedSampler;
}

function cloneLayerWithProps(layer: Layer, overrides: Record<string, unknown>): Layer {
  return layer.clone(overrides as Parameters<Layer['clone']>[0]);
}

/**
 * Two-Tier 3D Terrain Conformance Engine (OCP: zero domain-module changes required):
 *
 * 1. Native MapLibre Terrain Draping (`syncNativeDrapedLayers`):
 *    Routes ALL ground impact polygons (GeoJsonLayer) and wide ground circles/waves/pulses
 *    (ScatterplotLayer) to MapLibre's native fill/line terrain drape layers so they hug every
 *    hill, valley, and ridge when `3B Arazi` is ON and lie 100% flat when OFF — NEVER buried.
 * 2. 3D Deck.gl Elevation Conformance:
 *    - `PathLayer` & `TripsLayer`: fine 75m terrain subdivision (with lockstep timestamp interpolation)
 *      + billboarded ribbons so paths/vehicles never clip ridges.
 *    - `ColumnLayer`: slope-anchored rim sampling (roots bottom at downhill minZ so cylinders never
 *      float, and extends top above uphill maxZ so short columns never sink underground).
 *    - Point `ScatterplotLayer`: billboarded markers lifted cleanly above terrain surface.
 *    - `ArcLayer` & `TextLayer`: terrain-lifted anchors + ridge-safe label depth rendering.
 */
export function liftLayersForTerrain(
  layers: Layer[],
  map: maplibregl.Map | null,
  terrainEnabled: boolean,
  terrainRevision: number,
): Layer[] {
  // Always route ground impact zones & wide circles through MapLibre's native drape engine
  // (works seamlessly both with 3D Terrain ON = conforms to DEM mesh, and OFF = crisp flat at z=0).
  const deckLayers = syncNativeDrapedLayers(map, layers);
  if (deckLayers.length === 0) return deckLayers;

  const activeTerrain = Boolean(terrainEnabled && map && map.getTerrain());
  const triggerToken = activeTerrain ? `t:${terrainRevision}` : 'flat';
  const sampler = activeTerrain && map ? getSharedSampler(map, terrainRevision) : null;

  return deckLayers.map((layer) => {
    const layerName =
      (layer.constructor as { layerName?: string } | undefined)?.layerName ?? '';
    const props = layer.props as Record<string, unknown>;
    const prevTriggers = props.updateTriggers as Record<string, unknown> | undefined;

    if (layerName === 'TripsLayer') {
      if (!sampler) {
        return cloneLayerWithProps(layer, {
          updateTriggers: mergeElevationTrigger(prevTriggers, 'getPath', triggerToken),
        });
      }
      const drapedData = getCachedDrapedTrips(props.data, sampler, terrainRevision, 15);
      return cloneLayerWithProps(layer, {
        data: drapedData,
        getPath: (d: TripLike) => d.path,
        getTimestamps: (d: TripLike) => d.timestamps,
        updateTriggers: mergeElevationTrigger(prevTriggers, 'getPath', triggerToken),
      });
    }

    if (layerName === 'PathLayer') {
      const origGetPath = props.getPath as
        | ((d: unknown, info?: unknown) => readonly (readonly number[])[])
        | undefined;
      if (typeof origGetPath !== 'function') return layer;
      return cloneLayerWithProps(layer, {
        billboard: Boolean(sampler),
        ...(sampler
          ? {
              getPath: (d: unknown, info?: unknown) =>
                drapePathOverTerrain(origGetPath(d, info), sampler, 12),
            }
          : {}),
        updateTriggers: mergeElevationTrigger(prevTriggers, 'getPath', triggerToken),
      });
    }

    if (layerName === 'ColumnLayer') {
      const origGetPosition = props.getPosition as
        | ((d: unknown, info?: unknown) => readonly number[])
        | undefined;
      const origGetElevation = props.getElevation as
        | number
        | ((d: unknown, info?: unknown) => number)
        | undefined;
      if (typeof origGetPosition !== 'function') return layer;
      const radiusM = typeof props.radius === 'number' ? props.radius : 80;
      const t1 = mergeElevationTrigger(prevTriggers, 'getPosition', triggerToken);
      const t2 = mergeElevationTrigger(t1, 'getElevation', triggerToken);
      return cloneLayerWithProps(layer, {
        ...(sampler
          ? {
              getPosition: (d: unknown, info?: unknown) => {
                const pt = origGetPosition(d, info);
                if (!Array.isArray(pt) || pt.length < 2) return [0, 0, 0];
                const lng = Number(pt[0]);
                const lat = Number(pt[1]);
                const { minZ } = sampler.sampleSlopeRange(lng, lat, radiusM);
                // Anchor base slightly below downhill slope so wide cylinders never float
                return [lng, lat, Math.max(0, minZ - 6)];
              },
              getElevation: (d: unknown, info?: unknown) => {
                const baseH =
                  typeof origGetElevation === 'function'
                    ? origGetElevation(d, info)
                    : Number(origGetElevation ?? 100);
                const pt = origGetPosition(d, info);
                if (!Array.isArray(pt) || pt.length < 2) return baseH;
                const { minZ, maxZ } = sampler.sampleSlopeRange(
                  Number(pt[0]),
                  Number(pt[1]),
                  radiusM,
                );
                // Preserve exact visible height above the highest uphill rim point
                return baseH + (maxZ - Math.max(0, minZ - 6));
              },
            }
          : {}),
        updateTriggers: t2,
      });
    }

    if (layerName === 'ScatterplotLayer') {
      const origGetPosition = props.getPosition as
        | ((d: unknown, info?: unknown) => readonly number[])
        | undefined;
      if (typeof origGetPosition !== 'function') return layer;
      const isPickingProxy = isDrapedScatterplotLayer(layer.id);
      return cloneLayerWithProps(layer, {
        // Point markers billboard cleanly on 3D slopes; draped-circle picking proxies stay ground-aligned
        billboard: Boolean(sampler) && !isPickingProxy,
        ...(sampler
          ? {
              getPosition: (d: unknown, info?: unknown) =>
                liftPoint(origGetPosition(d, info), sampler, isPickingProxy ? 12 : 16),
            }
          : {}),
        updateTriggers: mergeElevationTrigger(prevTriggers, 'getPosition', triggerToken),
      });
    }

    if (layerName === 'TextLayer') {
      const origGetPosition = props.getPosition as
        | ((d: unknown, info?: unknown) => readonly number[])
        | undefined;
      if (typeof origGetPosition !== 'function') return layer;
      const prevParams = (props.parameters as Record<string, unknown> | undefined) ?? {};
      return cloneLayerWithProps(layer, {
        ...(sampler
          ? {
              getPosition: (d: unknown, info?: unknown) =>
                liftPoint(origGetPosition(d, info), sampler, 36),
              parameters: {
                ...prevParams,
                depthWriteEnabled: false,
                depthCompare: 'always' as const,
              },
            }
          : {}),
        updateTriggers: mergeElevationTrigger(prevTriggers, 'getPosition', triggerToken),
      });
    }

    if (layerName === 'ArcLayer') {
      const origSource = props.getSourcePosition as
        | ((d: unknown, info?: unknown) => readonly number[])
        | undefined;
      const origTarget = props.getTargetPosition as
        | ((d: unknown, info?: unknown) => readonly number[])
        | undefined;
      if (typeof origSource !== 'function' || typeof origTarget !== 'function') return layer;
      const t1 = mergeElevationTrigger(prevTriggers, 'getSourcePosition', triggerToken);
      const t2 = mergeElevationTrigger(t1, 'getTargetPosition', triggerToken);
      return cloneLayerWithProps(layer, {
        ...(sampler
          ? {
              getSourcePosition: (d: unknown, info?: unknown) =>
                liftPoint(origSource(d, info), sampler, 24),
              getTargetPosition: (d: unknown, info?: unknown) =>
                liftPoint(origTarget(d, info), sampler, 24),
            }
          : {}),
        updateTriggers: t2,
      });
    }

    return layer;
  });
}

import type maplibregl from 'maplibre-gl';
import type { Layer } from '@deck.gl/core';
import type { Feature, FeatureCollection, Geometry, Position } from 'geojson';

/**
 * Maximum ground distance in degrees (~180 m at 40°N) before subdividing a PathLayer segment
 * so long straight pipes, arterials, and transit lines drape smoothly over hills & ridges.
 */
const MAX_TERRAIN_SEGMENT_DEG = 0.0018;
const MAX_SUBDIVISIONS_PER_SEGMENT = 16;

interface ElevationSampler {
  sample: (lng: number, lat: number) => number;
}

/**
 * Creates a quantized (~35m cell) elevation lookup cache backed by MapLibre's decoded DEM tiles.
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

  return {
    sample(lng: number, lat: number): number {
      if (!Number.isFinite(lng) || !Number.isFinite(lat)) return centerElevFallback;
      const key = `${Math.round(lng * 2500)}:${Math.round(lat * 2500)}`;
      const hit = cache.get(key);
      if (hit !== undefined) return hit;

      try {
        const raw = map.queryTerrainElevation([lng, lat]);
        if (typeof raw === 'number' && Number.isFinite(raw)) {
          // If an outer DEM tile on an elevated inland plateau (e.g. Ankara ~900m) is still decoding
          // and transiently returns 0, fall back to the plateau elevation without permanently caching 0.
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
    },
  };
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
  minClearanceM = 5,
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

/**
 * Lifts each vertex of a TripsLayer path in-place (preserving exact length to match `timestamps`).
 */
function liftTripsPath(
  path: readonly (readonly number[])[] | undefined,
  sampler: ElevationSampler,
  minClearanceM = 7,
): [number, number, number][] {
  if (!Array.isArray(path) || path.length === 0) return [];
  return path.map((pt) => liftPoint(pt, sampler, minClearanceM));
}

function liftGeoPosition(pos: Position, sampler: ElevationSampler, clearanceM: number): Position {
  if (!Array.isArray(pos) || pos.length < 2) return pos;
  const lng = Number(pos[0]);
  const lat = Number(pos[1]);
  const origZ = pos.length >= 3 && Number.isFinite(pos[2]) ? Number(pos[2]) : 0;
  return [lng, lat, sampler.sample(lng, lat) + Math.max(clearanceM, origZ)];
}

function liftGeoGeometry(
  geom: Geometry | null | undefined,
  sampler: ElevationSampler,
  clearanceM: number,
): Geometry | null | undefined {
  if (!geom) return geom;
  switch (geom.type) {
    case 'Point':
      return { ...geom, coordinates: liftGeoPosition(geom.coordinates, sampler, clearanceM) };
    case 'MultiPoint':
    case 'LineString':
      return {
        ...geom,
        coordinates: geom.coordinates.map((c) => liftGeoPosition(c, sampler, clearanceM)),
      };
    case 'MultiLineString':
    case 'Polygon':
      return {
        ...geom,
        coordinates: geom.coordinates.map((ring) =>
          ring.map((c) => liftGeoPosition(c, sampler, clearanceM)),
        ),
      };
    case 'MultiPolygon':
      return {
        ...geom,
        coordinates: geom.coordinates.map((poly) =>
          poly.map((ring) => ring.map((c) => liftGeoPosition(c, sampler, clearanceM))),
        ),
      };
    case 'GeometryCollection':
      return {
        ...geom,
        geometries: geom.geometries.map(
          (g) => liftGeoGeometry(g, sampler, clearanceM) ?? g,
        ),
      };
    default:
      return geom;
  }
}

function liftGeoJsonData(
  data: unknown,
  sampler: ElevationSampler,
  clearanceM: number,
): unknown {
  if (!data || typeof data !== 'object') return data;
  const obj = data as { type?: string };
  if (obj.type === 'FeatureCollection') {
    const fc = data as FeatureCollection;
    return {
      ...fc,
      features: fc.features.map((f) => ({
        ...f,
        geometry: liftGeoGeometry(f.geometry, sampler, clearanceM) ?? f.geometry,
      })),
    };
  }
  if (obj.type === 'Feature') {
    const f = data as Feature;
    return {
      ...f,
      geometry: liftGeoGeometry(f.geometry, sampler, clearanceM) ?? f.geometry,
    };
  }
  return data;
}

// Memoize lifted GeoJSON objects per (rawData, terrainRevision) so 60 FPS loops never re-allocate
const liftedGeoJsonCache = new WeakMap<object, { revision: number; lifted: unknown }>();

function getCachedLiftedGeoJson(
  data: unknown,
  sampler: ElevationSampler,
  revision: number,
  clearanceM: number,
): unknown {
  if (!data || typeof data !== 'object') return data;
  const hit = liftedGeoJsonCache.get(data as object);
  if (hit && hit.revision === revision) {
    return hit.lifted;
  }
  const lifted = liftGeoJsonData(data, sampler, clearanceM);
  liftedGeoJsonCache.set(data as object, { revision, lifted });
  return lifted;
}

/**
 * Merges a stable primitive elevation trigger token (`t:<rev>` or `flat`) into `updateTriggers`
 * so Deck.gl:
 *  - skips redundant GPU buffer rebuilds on every 60 FPS animation frame (same primitive token),
 *  - ALWAYS invalidates and rebuilds vertex buffers when toggling 3D Terrain ON <-> OFF (preventing
 *    stale elevated coordinates from floating in mid-air after disabling terrain!).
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

// Reuse sampler per (map, revision) across animation frames so 60 FPS loops stay O(1)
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
 * Centrally drapes/lifts all Deck.gl layers across every domain module onto MapLibre's 3D terrain
 * surface (OCP: zero changes needed in domain layer builders).
 *
 * When terrain is toggled OFF, stamps `'flat'` into the matching `updateTriggers` key so Deck.gl
 * immediately flushes elevated GPU vertex buffers back to `z = 0` without floating artifacts.
 */
export function liftLayersForTerrain(
  layers: Layer[],
  map: maplibregl.Map | null,
  terrainEnabled: boolean,
  terrainRevision: number,
): Layer[] {
  if (layers.length === 0) return layers;

  const activeTerrain = Boolean(terrainEnabled && map && map.getTerrain());
  const triggerToken = activeTerrain ? `t:${terrainRevision}` : 'flat';
  const sampler = activeTerrain && map ? getSharedSampler(map, terrainRevision) : null;

  return layers.map((layer) => {
    const layerName =
      (layer.constructor as { layerName?: string } | undefined)?.layerName ?? '';
    const props = layer.props as Record<string, unknown>;
    const prevTriggers = props.updateTriggers as Record<string, unknown> | undefined;

    if (layerName === 'TripsLayer') {
      const origGetPath = props.getPath as
        | ((d: unknown, info?: unknown) => readonly (readonly number[])[])
        | undefined;
      if (typeof origGetPath !== 'function') return layer;
      return cloneLayerWithProps(layer, {
        ...(sampler
          ? { getPath: (d: unknown, info?: unknown) => liftTripsPath(origGetPath(d, info), sampler, 8) }
          : {}),
        updateTriggers: mergeElevationTrigger(prevTriggers, 'getPath', triggerToken),
      });
    }

    if (layerName === 'PathLayer') {
      const origGetPath = props.getPath as
        | ((d: unknown, info?: unknown) => readonly (readonly number[])[])
        | undefined;
      if (typeof origGetPath !== 'function') return layer;
      return cloneLayerWithProps(layer, {
        ...(sampler
          ? {
              getPath: (d: unknown, info?: unknown) =>
                drapePathOverTerrain(origGetPath(d, info), sampler, 6),
            }
          : {}),
        updateTriggers: mergeElevationTrigger(prevTriggers, 'getPath', triggerToken),
      });
    }

    if (layerName === 'ColumnLayer') {
      const origGetPosition = props.getPosition as
        | ((d: unknown, info?: unknown) => readonly number[])
        | undefined;
      if (typeof origGetPosition !== 'function') return layer;
      return cloneLayerWithProps(layer, {
        ...(sampler
          ? {
              getPosition: (d: unknown, info?: unknown) =>
                liftPoint(origGetPosition(d, info), sampler, 0),
            }
          : {}),
        updateTriggers: mergeElevationTrigger(prevTriggers, 'getPosition', triggerToken),
      });
    }

    if (layerName === 'ScatterplotLayer') {
      const origGetPosition = props.getPosition as
        | ((d: unknown, info?: unknown) => readonly number[])
        | undefined;
      if (typeof origGetPosition !== 'function') return layer;
      const prevParams = (props.parameters as Record<string, unknown> | undefined) ?? {};
      const isFlatRing = props.stroked === true && !props.pickable;
      return cloneLayerWithProps(layer, {
        ...(sampler
          ? {
              getPosition: (d: unknown, info?: unknown) =>
                liftPoint(origGetPosition(d, info), sampler, isFlatRing ? 10 : 6),
              ...(isFlatRing
                ? {
                    parameters: {
                      ...prevParams,
                      depthWriteEnabled: false,
                      depthCompare: 'always' as const,
                    },
                  }
                : {}),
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
      return cloneLayerWithProps(layer, {
        ...(sampler
          ? {
              getPosition: (d: unknown, info?: unknown) =>
                liftPoint(origGetPosition(d, info), sampler, 28),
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
                liftPoint(origSource(d, info), sampler, 10),
              getTargetPosition: (d: unknown, info?: unknown) =>
                liftPoint(origTarget(d, info), sampler, 10),
            }
          : {}),
        updateTriggers: t2,
      });
    }

    if (layerName === 'GeoJsonLayer' && sampler) {
      const liftedData = getCachedLiftedGeoJson(props.data, sampler, terrainRevision, 8);
      if (liftedData === props.data) return layer;
      return cloneLayerWithProps(layer, {
        data: liftedData,
      });
    }

    return layer;
  });
}

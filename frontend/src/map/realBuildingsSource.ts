import type maplibregl from 'maplibre-gl';

export const REAL_BUILDINGS_SOURCE_ID = 'city-buildings-real';
export const REAL_BUILDINGS_SOURCE_LAYER = 'buildings';

interface MartinTileJson {
  minzoom?: number;
  maxzoom?: number;
  bounds?: [number, number, number, number];
  vector_layers?: Array<{ id?: string }>;
}

/**
 * Probes Martin for the locally built GlobalBuildingAtlas LoD1 PMTiles archive
 * (`city_buildings.pmtiles` mounted at `/tiles/city_buildings`) and registers it
 * as a native MapLibre vector source with explicit origin-relative tile URLs.
 *
 * Returns true if real satellite-derived 3D building heights are available,
 * or false to gracefully fall back to OpenFreeMap OSM buildings.
 */
export async function probeAndRegisterRealBuildingsSource(
  map: maplibregl.Map,
  signal?: AbortSignal,
): Promise<boolean> {
  if (map.getSource(REAL_BUILDINGS_SOURCE_ID)) return true;

  try {
    const res = await fetch('/tiles/city_buildings', { signal });
    if (!res.ok) return false;
    const tilejson = (await res.json()) as MartinTileJson;
    const hasBuildingsLayer = Array.isArray(tilejson.vector_layers)
      ? tilejson.vector_layers.some((l) => l.id === REAL_BUILDINGS_SOURCE_LAYER)
      : true;
    if (!hasBuildingsLayer) return false;

    if (!map.getSource(REAL_BUILDINGS_SOURCE_ID)) {
      const origin = window.location.origin;
      map.addSource(REAL_BUILDINGS_SOURCE_ID, {
        type: 'vector',
        tiles: [`${origin}/tiles/city_buildings/{z}/{x}/{y}`],
        minzoom: typeof tilejson.minzoom === 'number' ? tilejson.minzoom : 12,
        maxzoom: typeof tilejson.maxzoom === 'number' ? tilejson.maxzoom : 14,
        ...(Array.isArray(tilejson.bounds) && tilejson.bounds.length === 4
          ? { bounds: tilejson.bounds }
          : {}),
        attribution: 'GlobalBuildingAtlas (TUM) · CC BY-NC 4.0',
      });
    }
    return true;
  } catch {
    return false;
  }
}

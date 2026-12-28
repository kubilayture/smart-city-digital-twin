import type maplibregl from 'maplibre-gl';
import type { Layer } from '@deck.gl/core';
import type { Geometry, Position } from 'geojson';
import type { ViewportBbox } from '../lib/viewportLod';

export function getGeometryCentroid(geometry?: Geometry | null): [number, number] | null {
  if (!geometry) return null;
  let coords: Position[] = [];
  if (geometry.type === 'Polygon') {
    coords = geometry.coordinates[0] ?? [];
  } else if (geometry.type === 'MultiPolygon') {
    let largest: Position[] = [];
    for (const poly of geometry.coordinates) {
      if (poly[0] && poly[0].length > largest.length) {
        largest = poly[0];
      }
    }
    coords = largest;
  } else if (geometry.type === 'Point') {
    return [geometry.coordinates[0], geometry.coordinates[1]];
  }
  if (coords.length === 0) return null;
  let sumLng = 0;
  let sumLat = 0;
  for (const pt of coords) {
    sumLng += pt[0];
    sumLat += pt[1];
  }
  return [sumLng / coords.length, sumLat / coords.length];
}

export function getMapBoundsTuple(map: maplibregl.Map): ViewportBbox {
  const b = map.getBounds();
  return [b.getWest(), b.getSouth(), b.getEast(), b.getNorth()];
}

export function countRenderedEntities(layers: Layer[]): number {
  let total = 0;
  for (let i = 0; i < layers.length; i += 1) {
    const data = (layers[i].props as { data?: unknown })?.data;
    if (Array.isArray(data)) {
      total += data.length;
    } else if (
      data &&
      typeof data === 'object' &&
      Array.isArray((data as { features?: unknown[] }).features)
    ) {
      total += (data as { features: unknown[] }).features.length;
    }
  }
  return total;
}

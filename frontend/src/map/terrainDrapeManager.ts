import type maplibregl from 'maplibre-gl';
import type { Color, Layer } from '@deck.gl/core';
import type { Feature, FeatureCollection, Geometry } from 'geojson';

const POLY_SOURCE_ID = 'twin-draped-impact-polygons';
const POLY_FILL_LAYER_ID = 'twin-draped-impact-polygons-fill';
const POLY_LINE_LAYER_ID = 'twin-draped-impact-polygons-line';

const CIRCLE_SOURCE_ID = 'twin-draped-impact-circles';
const CIRCLE_FILL_LAYER_ID = 'twin-draped-impact-circles-fill';
const CIRCLE_LINE_LAYER_ID = 'twin-draped-impact-circles-line';

const EMPTY_FC: FeatureCollection = { type: 'FeatureCollection', features: [] };

const EARTH_RADIUS_M = 6378137;
const CIRCLE_SEGMENTS = 36;

/**
 * Layer IDs whose Deck.gl visual disc/ring spans wide ground area or pulses on the terrain.
 * These are converted into geodesic polygons and rendered by MapLibre's native 3D terrain drape
 * engine so they conform 100% to hills, valleys, and ridges (when 3B Arazi is ON) and sit
 * crisp & flat at z = 0 (when 3B Arazi is OFF).
 */
const DRAPED_SCATTERPLOT_IDS = new Set([
  // Earthquake, Flood, Budget ROI, Crisis
  'eq-epicenter-waves',
  'eq-mmi-discs',
  'flood-closed-pulses',
  'roi-selected-pulses',
  'crisis-hotspots-wave',
  // Energy Climate UHI & Interventions
  'energy-uhi-heat-zones',
  'energy-climate-iv-pulses',
  // Education catchment & shuttle rush-hour zones
  'education-coverage-rings',
  'education-shuttle-zones',
  // Live EMSC seismic epicenter rings
  'live-seismic-epicenters',
  // Pulsing ground rings around valves, substations, hospitals, schools, incidents
  'water-valves-ring',
  'water-affected-facilities-pulse',
  'energy-nodes-fault-pulse',
  'energy-affected-facilities-pulse',
  'health-isochrone-origin-pulse',
  'health-diverting-pulse',
  'education-placed-pulse',
  'education-overloaded-pulse',
  'traffic-incidents-pulse',
  'traffic-gridlock-pulse',
]);

function rgbaToCss(color: unknown, fallback: string, opacityScale = 1): string {
  if (!Array.isArray(color) || color.length < 3) return fallback;
  const r = Math.max(0, Math.min(255, Math.round(Number(color[0]) || 0)));
  const g = Math.max(0, Math.min(255, Math.round(Number(color[1]) || 0)));
  const b = Math.max(0, Math.min(255, Math.round(Number(color[2]) || 0)));
  const rawA = color.length >= 4 && Number.isFinite(Number(color[3])) ? Number(color[3]) / 255 : 1;
  const a = Math.max(0, Math.min(1, rawA * opacityScale));
  return `rgba(${r}, ${g}, ${b}, ${a.toFixed(3)})`;
}

function evalColorProp(
  accessor: unknown,
  item: unknown,
  fallback: string,
  opacityScale = 1,
): string {
  if (typeof accessor === 'function') {
    try {
      return rgbaToCss((accessor as (d: unknown) => Color)(item), fallback, opacityScale);
    } catch {
      return fallback;
    }
  }
  return rgbaToCss(accessor, fallback, opacityScale);
}

function evalNumberProp(accessor: unknown, item: unknown, fallback: number): number {
  if (typeof accessor === 'function') {
    try {
      const val = Number((accessor as (d: unknown) => number)(item));
      return Number.isFinite(val) ? val : fallback;
    } catch {
      return fallback;
    }
  }
  const val = Number(accessor);
  return Number.isFinite(val) ? val : fallback;
}

function geodesicCircleRing(lng: number, lat: number, radiusM: number): [number, number][] {
  const safeR = Math.max(15, Math.min(45000, radiusM));
  const latRad = (lat * Math.PI) / 180;
  const dLat = (safeR / EARTH_RADIUS_M) * (180 / Math.PI);
  const cosLat = Math.max(0.1, Math.cos(latRad));
  const dLng = dLat / cosLat;

  const ring: [number, number][] = [];
  for (let i = 0; i <= CIRCLE_SEGMENTS; i += 1) {
    const angle = (i / CIRCLE_SEGMENTS) * Math.PI * 2;
    ring.push([
      Number((lng + Math.cos(angle) * dLng).toFixed(6)),
      Number((lat + Math.sin(angle) * dLat).toFixed(6)),
    ]);
  }
  return ring;
}

function stripZCoords(geom: Geometry | null | undefined): Geometry | null {
  if (!geom) return null;
  const stripPos = (p: number[]): [number, number] => [Number(p[0]), Number(p[1])];
  switch (geom.type) {
    case 'Point':
      return { type: 'Point', coordinates: stripPos(geom.coordinates) };
    case 'MultiPoint':
    case 'LineString':
      return { ...geom, coordinates: geom.coordinates.map(stripPos) };
    case 'MultiLineString':
    case 'Polygon':
      return { ...geom, coordinates: geom.coordinates.map((ring) => ring.map(stripPos)) };
    case 'MultiPolygon':
      return {
        ...geom,
        coordinates: geom.coordinates.map((poly) => poly.map((ring) => ring.map(stripPos))),
      };
    case 'GeometryCollection':
      return {
        type: 'GeometryCollection',
        geometries: geom.geometries
          .map((g) => stripZCoords(g))
          .filter((g): g is Geometry => g !== null),
      };
    default:
      return null;
  }
}

export function ensureTerrainDrapeLayers(map: maplibregl.Map): void {
  const beforeAnchor = map.getLayer('buildings-3d')
    ? 'buildings-3d'
    : map.getLayer('buildings-3d-body')
      ? 'buildings-3d-body'
      : map.getLayer('place-neighbourhood')
        ? 'place-neighbourhood'
        : undefined;

  if (!map.getSource(POLY_SOURCE_ID)) {
    map.addSource(POLY_SOURCE_ID, { type: 'geojson', data: EMPTY_FC });
  }
  if (!map.getSource(CIRCLE_SOURCE_ID)) {
    map.addSource(CIRCLE_SOURCE_ID, { type: 'geojson', data: EMPTY_FC });
  }

  if (!map.getLayer(POLY_FILL_LAYER_ID)) {
    map.addLayer(
      {
        id: POLY_FILL_LAYER_ID,
        type: 'fill',
        source: POLY_SOURCE_ID,
        paint: {
          'fill-color': ['coalesce', ['get', '_fillColor'], 'rgba(239, 68, 68, 0.35)'],
          'fill-opacity': 1,
          'fill-antialias': true,
        },
      },
      beforeAnchor,
    );
  }

  if (!map.getLayer(POLY_LINE_LAYER_ID)) {
    map.addLayer(
      {
        id: POLY_LINE_LAYER_ID,
        type: 'line',
        source: POLY_SOURCE_ID,
        layout: { 'line-join': 'round', 'line-cap': 'round' },
        paint: {
          'line-color': ['coalesce', ['get', '_lineColor'], 'rgba(252, 165, 165, 0.9)'],
          'line-width': ['coalesce', ['get', '_lineWidth'], 2.4],
          'line-opacity': 1,
        },
      },
      beforeAnchor,
    );
  }

  if (!map.getLayer(CIRCLE_FILL_LAYER_ID)) {
    map.addLayer(
      {
        id: CIRCLE_FILL_LAYER_ID,
        type: 'fill',
        source: CIRCLE_SOURCE_ID,
        paint: {
          'fill-color': ['coalesce', ['get', '_fillColor'], 'rgba(56, 189, 248, 0.28)'],
          'fill-opacity': 1,
          'fill-antialias': true,
        },
      },
      beforeAnchor,
    );
  }

  if (!map.getLayer(CIRCLE_LINE_LAYER_ID)) {
    map.addLayer(
      {
        id: CIRCLE_LINE_LAYER_ID,
        type: 'line',
        source: CIRCLE_SOURCE_ID,
        layout: { 'line-join': 'round', 'line-cap': 'round' },
        paint: {
          'line-color': ['coalesce', ['get', '_lineColor'], 'rgba(125, 211, 252, 0.85)'],
          'line-width': ['coalesce', ['get', '_lineWidth'], 2.2],
          'line-opacity': 1,
        },
      },
      beforeAnchor,
    );
  }
}

export function clearTerrainDrapeLayers(map: maplibregl.Map | null): void {
  if (!map) return;
  const polySrc = map.getSource(POLY_SOURCE_ID) as maplibregl.GeoJSONSource | undefined;
  const circleSrc = map.getSource(CIRCLE_SOURCE_ID) as maplibregl.GeoJSONSource | undefined;
  polySrc?.setData(EMPTY_FC);
  circleSrc?.setData(EMPTY_FC);
  const state = drapeSyncCache.get(map);
  if (state) {
    state.polySig = '';
    state.circleSig = '';
    state.lastPolyOpacity = -1;
    state.lastCircleOpacity = -1;
  }
}

let nextObjId = 1;
const objIdMap = new WeakMap<object, number>();

function getObjId(val: unknown): number {
  if (!val || typeof val !== 'object') return 0;
  let id = objIdMap.get(val);
  if (id === undefined) {
    id = nextObjId++;
    objIdMap.set(val, id);
  }
  return id;
}

interface DrapeSyncState {
  polySig: string;
  circleSig: string;
  lastPolyOpacity: number;
  lastCircleOpacity: number;
  lastPolyOpacityTs: number;
  lastCircleOpacityTs: number;
}

const drapeSyncCache = new WeakMap<maplibregl.Map, DrapeSyncState>();

function getSyncState(map: maplibregl.Map): DrapeSyncState {
  let state = drapeSyncCache.get(map);
  if (!state) {
    state = {
      polySig: '',
      circleSig: '',
      lastPolyOpacity: -1,
      lastCircleOpacity: -1,
      lastPolyOpacityTs: 0,
      lastCircleOpacityTs: 0,
    };
    drapeSyncCache.set(map, state);
  }
  return state;
}

export function isDrapedScatterplotLayer(layerId: string): boolean {
  return DRAPED_SCATTERPLOT_IDS.has(layerId);
}

/**
 * Extracts all ground impact polygon layers (GeoJsonLayer) and wide ground circle/wave layers
 * (ScatterplotLayer in DRAPED_SCATTERPLOT_IDS) from the Deck.gl layer list and syncs them into
 * MapLibre's native terrain-draped `fill` + `line` sources.
 *
 * - Non-pickable draped layers are removed from Deck.gl (zero double-drawing, zero underground clipping).
 * - Pickable draped layers (e.g. `education-shuttle-zones`, `live-seismic-epicenters`) keep an
 *   invisible (`alpha = 1`) depth-bypassing Deck.gl hit-target so hover/click tooltips stay 100% functional
 *   while the visible graphics drape with sub-pixel accuracy over hills and valleys.
 */
export function syncNativeDrapedLayers(map: maplibregl.Map | null, layers: Layer[]): Layer[] {
  if (!map) return layers;
  ensureTerrainDrapeLayers(map);

  const polyLayers: Layer[] = [];
  const circleLayers: Layer[] = [];
  const remainingDeckLayers: Layer[] = [];

  for (const layer of layers) {
    const layerName = (layer.constructor as { layerName?: string } | undefined)?.layerName ?? '';
    const props = layer.props as Record<string, unknown>;

    if (layerName === 'GeoJsonLayer') {
      polyLayers.push(layer);
      continue;
    }

    if (layerName === 'ScatterplotLayer' && isDrapedScatterplotLayer(layer.id)) {
      circleLayers.push(layer);
      if (props.pickable) {
        // Keep an invisible Deck.gl picking proxy so hover/click tooltips remain intact
        remainingDeckLayers.push(
          layer.clone({
            getFillColor: [0, 0, 0, 1],
            getLineColor: [0, 0, 0, 0],
            stroked: false,
            parameters: {
              ...((props.parameters as Record<string, unknown> | undefined) ?? {}),
              depthWriteEnabled: false,
              depthCompare: 'always' as const,
            },
          } as Parameters<Layer['clone']>[0]),
        );
      }
      continue;
    }

    remainingDeckLayers.push(layer);
  }

  const sync = getSyncState(map);
  const now = performance.now();

  // --- 1. Sync ground impact polygons (GeoJsonLayer) ---
  // Exact O(1) signature via object identity + feature count; opacity modulates at 60 FPS via paint uniform
  let polyOpacity = 1;
  const polySigParts: string[] = [];
  for (const layer of polyLayers) {
    const props = layer.props as Record<string, unknown>;
    const data = props.data as FeatureCollection | undefined;
    const feats = Array.isArray(data?.features) ? data.features : [];
    polySigParts.push(`${layer.id}:${getObjId(data)}:${feats.length}`);
    if (typeof props.opacity === 'number' && Number.isFinite(props.opacity)) {
      polyOpacity = Math.min(polyOpacity, Math.max(0.45, Math.min(1, props.opacity)));
    }
  }
  const nextPolySig = polySigParts.join('|');

  if (nextPolySig !== sync.polySig) {
    sync.polySig = nextPolySig;
    const features: Feature[] = [];
    for (const layer of polyLayers) {
      const props = layer.props as Record<string, unknown>;
      const data = props.data as FeatureCollection | undefined;
      if (!data || !Array.isArray(data.features)) continue;
      const lineWidth = Math.max(1.5, Math.min(4, Number(props.lineWidthMinPixels ?? 2.2)));
      for (const feat of data.features) {
        const cleanGeom = stripZCoords(feat.geometry);
        if (!cleanGeom) continue;
        // Boost alpha slightly for draped ground fills (since extruded 3D side walls are now flat terrain-draped)
        const fillColor = evalColorProp(props.getFillColor, feat, 'rgba(239, 68, 68, 0.42)', 1.15);
        const lineColor = evalColorProp(props.getLineColor, feat, 'rgba(252, 165, 165, 0.92)', 1);
        features.push({
          type: 'Feature',
          geometry: cleanGeom,
          properties: {
            _fillColor: fillColor,
            _lineColor: lineColor,
            _lineWidth: lineWidth,
          },
        });
      }
    }
    const polySrc = map.getSource(POLY_SOURCE_ID) as maplibregl.GeoJSONSource | undefined;
    polySrc?.setData({ type: 'FeatureCollection', features });
  }

  // Gentle quantized GPU-only pulse modulation on draped polygon fills (avoids terrain drape thrashing)
  const quantizedPolyOp = Math.round(polyOpacity * 12) / 12;
  if (
    polyLayers.length > 0 &&
    map.getLayer(POLY_FILL_LAYER_ID) &&
    quantizedPolyOp !== sync.lastPolyOpacity &&
    now - sync.lastPolyOpacityTs >= 90
  ) {
    sync.lastPolyOpacity = quantizedPolyOp;
    sync.lastPolyOpacityTs = now;
    map.setPaintProperty(POLY_FILL_LAYER_ID, 'fill-opacity', quantizedPolyOp);
  }

  // --- 2. Sync ground impact circles, waves & pulses (geodesic terrain-draped polygons) ---
  // Rebuild GeoJSON ONLY when underlying data/triggers change (0 Worker re-tilings/sec at 60 FPS);
  // breathing pulse animation runs purely via quantized GPU paint opacity.
  const circleSigParts: string[] = [];
  let pulseCircleOpacity = 1;
  let hasPulseCircle = false;
  for (const layer of circleLayers) {
    const props = layer.props as Record<string, unknown>;
    const data = Array.isArray(props.data) ? props.data : [];
    const op = typeof props.opacity === 'number' && Number.isFinite(props.opacity) ? props.opacity : 1;
    if (op < 0.99) {
      hasPulseCircle = true;
      pulseCircleOpacity = Math.min(pulseCircleOpacity, Math.max(0.55, op));
    }
    const triggers = props.updateTriggers ? JSON.stringify(props.updateTriggers) : '';
    circleSigParts.push(`${layer.id}:${getObjId(props.data)}:${data.length}:${triggers}`);
  }
  const nextCircleSig = circleSigParts.join('|');

  if (nextCircleSig !== sync.circleSig) {
    sync.circleSig = nextCircleSig;
    const features: Feature[] = [];

    for (const layer of circleLayers) {
      const props = layer.props as Record<string, unknown>;
      const data = Array.isArray(props.data) ? props.data : [];
      if (data.length === 0) continue;

      const getPos = props.getPosition as ((d: unknown) => readonly number[]) | undefined;
      if (typeof getPos !== 'function') continue;

      const lineWidth = Math.max(1.5, Math.min(3.5, Number(props.lineWidthMinPixels ?? 2)));

      for (const item of data) {
        const pos = getPos(item);
        if (!Array.isArray(pos) || pos.length < 2) continue;
        const lng = Number(pos[0]);
        const lat = Number(pos[1]);
        if (!Number.isFinite(lng) || !Number.isFinite(lat)) continue;

        const radiusM = evalNumberProp(props.getRadius, item, 120);
        if (!Number.isFinite(radiusM) || radiusM <= 0) continue;

        const fillColor = evalColorProp(props.getFillColor, item, 'rgba(56, 189, 248, 0.25)', 1);
        const lineColor = evalColorProp(props.getLineColor, item, 'rgba(125, 211, 252, 0.85)', 1);

        features.push({
          type: 'Feature',
          geometry: {
            type: 'Polygon',
            coordinates: [geodesicCircleRing(lng, lat, radiusM)],
          },
          properties: {
            _fillColor: fillColor,
            _lineColor: lineColor,
            _lineWidth: lineWidth,
          },
        });
      }
    }

    const circleSrc = map.getSource(CIRCLE_SOURCE_ID) as maplibregl.GeoJSONSource | undefined;
    circleSrc?.setData({ type: 'FeatureCollection', features });
  }

  const targetCircleOp = hasPulseCircle ? Math.round(pulseCircleOpacity * 10) / 10 : 1;
  if (
    circleLayers.length > 0 &&
    map.getLayer(CIRCLE_FILL_LAYER_ID) &&
    targetCircleOp !== sync.lastCircleOpacity &&
    now - sync.lastCircleOpacityTs >= 90
  ) {
    sync.lastCircleOpacity = targetCircleOp;
    sync.lastCircleOpacityTs = now;
    map.setPaintProperty(CIRCLE_FILL_LAYER_ID, 'fill-opacity', targetCircleOp);
    if (map.getLayer(CIRCLE_LINE_LAYER_ID)) {
      map.setPaintProperty(CIRCLE_LINE_LAYER_ID, 'line-opacity', Math.min(1, targetCircleOp + 0.15));
    }
  }

  return remainingDeckLayers;
}

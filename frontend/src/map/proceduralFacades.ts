import type maplibregl from 'maplibre-gl';
import type { MapThemeMode } from '../store/slices/mapSlice';

export const ARCHITECTURAL_BUILDING_LAYER_IDS = [
  'buildings-3d-body',
  'buildings-3d-roofs',
] as const;

interface ThemePalette {
  bg: string;
  water: string;
  waterOutline: string;
  landUrban: string;
  landWood: string;
  park: string;
  roadMinor: string;
  roadSecondary: string;
  roadPrimary: string;
  roadMotorway: string;
  light: { anchor: 'viewport'; color: string; intensity: number; position: [number, number, number] };
  /** Height-graded shaded architectural wall colors: [0m, 22m, 60m, 150m+] */
  wallStops: [string, string, string, string];
  /** Height-graded crisp solid architectural roof cap colors: [0m, 22m, 60m, 150m+] */
  roofStops: [string, string, string, string];
}

const THEME_PALETTES: Record<MapThemeMode, ThemePalette> = {
  night: {
    bg: '#060c16',
    water: '#071b30',
    waterOutline: '#153b64',
    landUrban: '#0c1524',
    landWood: '#0a1824',
    park: '#0a1f28',
    roadMinor: '#1b314d',
    roadSecondary: '#24456b',
    roadPrimary: '#2f5d8c',
    roadMotorway: '#3b7cb3',
    light: { anchor: 'viewport', color: '#d6ecff', intensity: 0.72, position: [1.35, 215, 44] },
    wallStops: ['#122033', '#1c324f', '#284975', '#3c70ab'],
    roofStops: ['#1b2d45', '#253f61', '#355c8c', '#4d87c7'],
  },
  sunset: {
    bg: '#120f1c',
    water: '#10223b',
    waterOutline: '#3c527a',
    landUrban: '#1a1626',
    landWood: '#162129',
    park: '#16282a',
    roadMinor: '#322b44',
    roadSecondary: '#473c5c',
    roadPrimary: '#634f73',
    roadMotorway: '#8f6270',
    light: { anchor: 'viewport', color: '#fdba74', intensity: 0.86, position: [1.5, 250, 24] },
    wallStops: ['#2b2336', '#3d3047', '#55415e', '#755978'],
    roofStops: ['#3b3047', '#51415e', '#6c5478', '#8d6c8f'],
  },
  day: {
    bg: '#162536',
    water: '#0d3f63',
    waterOutline: '#2272a3',
    landUrban: '#233547',
    landWood: '#1b3d38',
    park: '#1a4a40',
    roadMinor: '#38516b',
    roadSecondary: '#496a8a',
    roadPrimary: '#5e84a8',
    roadMotorway: '#75a2c9',
    light: { anchor: 'viewport', color: '#ffffff', intensity: 0.92, position: [1.3, 185, 58] },
    wallStops: ['#677d94', '#7f97b0', '#9ab2c9', '#b8cde0'],
    roofStops: ['#91a7bc', '#abc0d4', '#c7d7e6', '#e0ebf5'],
  },
};

/**
 * Configures clean, flat-shaded architectural 3D building extrusions (Apple Maps / Mapbox Standard style):
 * - Zero procedural window patterns or fake tiled grids
 * - Smooth height-graded wall color with vertical ambient-occlusion gradient (`buildings-3d-body`)
 * - Crisp solid architectural roof slab (`buildings-3d-roofs`) for clear rooftop & street-canyon readability
 * - Dynamic Night / Sunset / Day directional lighting & base-map atmosphere synchronization
 */
export function ensureProceduralBuildingLayers(
  map: maplibregl.Map,
  theme: MapThemeMode,
  visible: boolean,
): void {
  if (!map.getSource('openmaptiles')) return;

  const pal = THEME_PALETTES[theme];
  const anchorBefore = map.getLayer('place-neighbourhood') ? 'place-neighbourhood' : undefined;

  const heightExpr: maplibregl.ExpressionSpecification = [
    'coalesce',
    ['get', 'render_height'],
    ['get', 'height'],
    14,
  ];
  const baseExpr: maplibregl.ExpressionSpecification = [
    'coalesce',
    ['get', 'render_min_height'],
    ['get', 'min_height'],
    0,
  ];

  // Top-level zoom interpolation satisfies MapLibre spec validation and keeps body & roof cap
  // cleanly separated with zero Z-fighting across all zoom levels.
  const bodyHeightExpr: maplibregl.ExpressionSpecification = [
    'interpolate',
    ['linear'],
    ['zoom'],
    12.95,
    0,
    13.25,
    ['max', baseExpr, ['-', heightExpr, 0.65]],
  ];
  const roofBaseExpr: maplibregl.ExpressionSpecification = [
    'interpolate',
    ['linear'],
    ['zoom'],
    12.95,
    0,
    13.25,
    ['max', baseExpr, ['-', heightExpr, 0.58]],
  ];
  const roofHeightExpr: maplibregl.ExpressionSpecification = [
    'interpolate',
    ['linear'],
    ['zoom'],
    12.95,
    0,
    13.25,
    ['+', heightExpr, 0.16],
  ];

  const wallColorExpr: maplibregl.ExpressionSpecification = [
    'interpolate',
    ['linear'],
    heightExpr,
    0,
    pal.wallStops[0],
    22,
    pal.wallStops[1],
    60,
    pal.wallStops[2],
    150,
    pal.wallStops[3],
  ];

  const roofColorExpr: maplibregl.ExpressionSpecification = [
    'interpolate',
    ['linear'],
    heightExpr,
    0,
    pal.roofStops[0],
    22,
    pal.roofStops[1],
    60,
    pal.roofStops[2],
    150,
    pal.roofStops[3],
  ];

  // Keep original `buildings-3d` hidden as a stable z-order anchor for Deck.gl overlays
  if (map.getLayer('buildings-3d')) {
    map.setLayoutProperty('buildings-3d', 'visibility', 'none');
  }

  // Clean up any legacy patterned layers if present during hot-reload
  for (const legacyId of ['buildings-3d-low', 'buildings-3d-mid', 'buildings-3d-high']) {
    if (map.getLayer(legacyId)) {
      map.removeLayer(legacyId);
    }
  }

  // 1. Shaded architectural building body (vertical AO gradient + directional lighting)
  if (!map.getLayer('buildings-3d-body')) {
    map.addLayer(
      {
        id: 'buildings-3d-body',
        type: 'fill-extrusion',
        source: 'openmaptiles',
        'source-layer': 'building',
        minzoom: 12.9,
        filter: ['!=', ['get', 'hide_3d'], true],
        layout: { visibility: visible ? 'visible' : 'none' },
        paint: {
          'fill-extrusion-color': wallColorExpr,
          'fill-extrusion-height': bodyHeightExpr,
          'fill-extrusion-base': baseExpr,
          'fill-extrusion-opacity': 0.96,
          'fill-extrusion-vertical-gradient': true,
        },
      },
      anchorBefore,
    );
  } else {
    map.setPaintProperty('buildings-3d-body', 'fill-extrusion-color', wallColorExpr);
    map.setPaintProperty('buildings-3d-body', 'fill-extrusion-height', bodyHeightExpr);
    map.setLayoutProperty('buildings-3d-body', 'visibility', visible ? 'visible' : 'none');
  }

  // 2. Crisp solid architectural roof cap (defines building footprints & roofline contrast)
  if (!map.getLayer('buildings-3d-roofs')) {
    map.addLayer(
      {
        id: 'buildings-3d-roofs',
        type: 'fill-extrusion',
        source: 'openmaptiles',
        'source-layer': 'building',
        minzoom: 12.9,
        filter: ['!=', ['get', 'hide_3d'], true],
        layout: { visibility: visible ? 'visible' : 'none' },
        paint: {
          'fill-extrusion-color': roofColorExpr,
          'fill-extrusion-height': roofHeightExpr,
          'fill-extrusion-base': roofBaseExpr,
          'fill-extrusion-opacity': 0.98,
          'fill-extrusion-vertical-gradient': false,
        },
      },
      anchorBefore,
    );
  } else {
    map.setPaintProperty('buildings-3d-roofs', 'fill-extrusion-color', roofColorExpr);
    map.setPaintProperty('buildings-3d-roofs', 'fill-extrusion-height', roofHeightExpr);
    map.setPaintProperty('buildings-3d-roofs', 'fill-extrusion-base', roofBaseExpr);
    map.setLayoutProperty('buildings-3d-roofs', 'visibility', visible ? 'visible' : 'none');
  }

  // Sync dynamic atmosphere, streets & base map palette
  try {
    map.setLight(pal.light);
    if (map.getLayer('background')) map.setPaintProperty('background', 'background-color', pal.bg);
    if (map.getLayer('water')) map.setPaintProperty('water', 'fill-color', pal.water);
    if (map.getLayer('water-outline')) map.setPaintProperty('water-outline', 'line-color', pal.waterOutline);
    if (map.getLayer('landuse-urban')) map.setPaintProperty('landuse-urban', 'fill-color', pal.landUrban);
    if (map.getLayer('landcover-wood')) map.setPaintProperty('landcover-wood', 'fill-color', pal.landWood);
    if (map.getLayer('park')) map.setPaintProperty('park', 'fill-color', pal.park);
    if (map.getLayer('roads-minor')) map.setPaintProperty('roads-minor', 'line-color', pal.roadMinor);
    if (map.getLayer('roads-secondary')) map.setPaintProperty('roads-secondary', 'line-color', pal.roadSecondary);
    if (map.getLayer('roads-primary')) map.setPaintProperty('roads-primary', 'line-color', pal.roadPrimary);
    if (map.getLayer('roads-motorway')) map.setPaintProperty('roads-motorway', 'line-color', pal.roadMotorway);
  } catch {
    // Non-fatal if base style is still settling
  }
}

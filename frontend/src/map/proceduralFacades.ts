import type maplibregl from 'maplibre-gl';
import type { MapThemeMode } from '../store/slices/mapSlice';
import {
  REAL_BUILDINGS_SOURCE_ID,
  REAL_BUILDINGS_SOURCE_LAYER,
} from './realBuildingsSource';

export const ARCHITECTURAL_BUILDING_LAYER_IDS = [
  'buildings-3d-body',
  'buildings-3d-roofs',
  'buildings-3d-towers-body',
  'buildings-3d-towers-roofs',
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
  /** Height-graded shaded architectural wall colors: [0m, 10m, 24m, 65m+] */
  wallStops: [string, string, string, string];
  /** Height-graded crisp solid architectural roof cap colors: [0m, 10m, 24m, 65m+] */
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
    light: { anchor: 'viewport', color: '#d6ecff', intensity: 0.76, position: [1.35, 215, 44] },
    wallStops: ['#111e30', '#1c3352', '#2c5180', '#447ec2'],
    roofStops: ['#1b2d45', '#29456b', '#3d69a0', '#5ca0e8'],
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
    light: { anchor: 'viewport', color: '#fdba74', intensity: 0.88, position: [1.5, 250, 24] },
    wallStops: ['#282033', '#3e304a', '#5b4566', '#826187'],
    roofStops: ['#382d45', '#544263', '#755a85', '#9f78a3'],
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
    wallStops: ['#61778e', '#7e97b0', '#9eb6ce', '#c2d6e8'],
    roofStops: ['#8ba2b8', '#acc2d6', '#cce0f0', '#e6f0fa'],
  },
};

function makeColorExpr(
  heightExpr: maplibregl.ExpressionSpecification,
  stops: [string, string, string, string],
): maplibregl.ExpressionSpecification {
  return [
    'interpolate',
    ['linear'],
    heightExpr,
    0,
    stops[0],
    10,
    stops[1],
    24,
    stops[2],
    65,
    stops[3],
  ];
}

function getLayerSource(map: maplibregl.Map, layerId: string): string | null {
  const layer = map.getLayer(layerId) as { source?: string } | undefined;
  return layer?.source ?? null;
}

function removeLayerIfExists(map: maplibregl.Map, layerId: string): void {
  if (map.getLayer(layerId)) {
    map.removeLayer(layerId);
  }
}

/**
 * Configures clean, flat-shaded architectural 3D building extrusions:
 * - Primary mode (when Martin serves `city_buildings.pmtiles` from TUM GlobalBuildingAtlas LoD1):
 *   renders real satellite-measured 3D building heights (`h`) across every city block, plus an
 *   OSM tall-skyscraper precision overlay (`>= 55m`) for iconic towers (Sapphire, Skyland, Atakule, etc.).
 * - Fallback mode (when local PMTiles are not present): renders OpenFreeMap OSM buildings seamlessly.
 * - Height-graded architectural shading calibrated across [0m, 10m, 24m, 65m+] + dynamic Night/Sunset/Day light.
 */
export function ensureProceduralBuildingLayers(
  map: maplibregl.Map,
  theme: MapThemeMode,
  visible: boolean,
  useRealBuildings = false,
): void {
  const hasRealSource = useRealBuildings && Boolean(map.getSource(REAL_BUILDINGS_SOURCE_ID));
  const hasOsmSource = Boolean(map.getSource('openmaptiles'));
  if (!hasRealSource && !hasOsmSource) return;

  const pal = THEME_PALETTES[theme];
  const anchorBefore = map.getLayer('place-neighbourhood') ? 'place-neighbourhood' : undefined;
  const visibility = visible ? 'visible' : 'none';

  // Keep original `buildings-3d` hidden as a stable z-order anchor for Deck.gl overlays
  if (map.getLayer('buildings-3d')) {
    map.setLayoutProperty('buildings-3d', 'visibility', 'none');
  }

  // Clean up any legacy patterned layers if present during hot-reload
  for (const legacyId of ['buildings-3d-low', 'buildings-3d-mid', 'buildings-3d-high']) {
    removeLayerIfExists(map, legacyId);
  }

  const targetSource = hasRealSource ? REAL_BUILDINGS_SOURCE_ID : 'openmaptiles';
  const targetSourceLayer = hasRealSource ? REAL_BUILDINGS_SOURCE_LAYER : 'building';

  // If switching between fallback OpenFreeMap and real GlobalBuildingAtlas PMTiles, recreate layers cleanly
  if (getLayerSource(map, 'buildings-3d-body') && getLayerSource(map, 'buildings-3d-body') !== targetSource) {
    removeLayerIfExists(map, 'buildings-3d-body');
    removeLayerIfExists(map, 'buildings-3d-roofs');
  }

  const primaryHeightExpr: maplibregl.ExpressionSpecification = hasRealSource
    ? ['coalesce', ['get', 'h'], 8]
    : ['coalesce', ['get', 'render_height'], ['get', 'height'], 14];
  const primaryBaseExpr: maplibregl.ExpressionSpecification = hasRealSource
    ? ['literal', 0]
    : ['coalesce', ['get', 'render_min_height'], ['get', 'min_height'], 0];

  const minZoom = hasRealSource ? 12.2 : 12.9;
  const fadeStart = hasRealSource ? 12.3 : 12.95;
  const fadeEnd = hasRealSource ? 12.8 : 13.25;

  const bodyHeightExpr: maplibregl.ExpressionSpecification = [
    'interpolate',
    ['linear'],
    ['zoom'],
    fadeStart,
    0,
    fadeEnd,
    ['max', primaryBaseExpr, ['-', primaryHeightExpr, 0.55]],
  ];
  const roofBaseExpr: maplibregl.ExpressionSpecification = [
    'interpolate',
    ['linear'],
    ['zoom'],
    fadeStart,
    0,
    fadeEnd,
    ['max', primaryBaseExpr, ['-', primaryHeightExpr, 0.48]],
  ];
  const roofHeightExpr: maplibregl.ExpressionSpecification = [
    'interpolate',
    ['linear'],
    ['zoom'],
    fadeStart,
    0,
    fadeEnd,
    ['+', primaryHeightExpr, 0.14],
  ];

  const wallColorExpr = makeColorExpr(primaryHeightExpr, pal.wallStops);
  const roofColorExpr = makeColorExpr(primaryHeightExpr, pal.roofStops);

  const primaryFilter: maplibregl.FilterSpecification | undefined = hasRealSource
    ? undefined
    : ['!=', ['get', 'hide_3d'], true];

  // 1. Shaded architectural building body
  if (!map.getLayer('buildings-3d-body')) {
    map.addLayer(
      {
        id: 'buildings-3d-body',
        type: 'fill-extrusion',
        source: targetSource,
        'source-layer': targetSourceLayer,
        minzoom: minZoom,
        ...(primaryFilter ? { filter: primaryFilter } : {}),
        layout: { visibility },
        paint: {
          'fill-extrusion-color': wallColorExpr,
          'fill-extrusion-height': bodyHeightExpr,
          'fill-extrusion-base': primaryBaseExpr,
          'fill-extrusion-opacity': 0.96,
          'fill-extrusion-vertical-gradient': true,
        },
      },
      anchorBefore,
    );
  } else {
    map.setPaintProperty('buildings-3d-body', 'fill-extrusion-color', wallColorExpr);
    map.setPaintProperty('buildings-3d-body', 'fill-extrusion-height', bodyHeightExpr);
    map.setLayoutProperty('buildings-3d-body', 'visibility', visibility);
  }

  // 2. Crisp solid architectural roof cap
  if (!map.getLayer('buildings-3d-roofs')) {
    map.addLayer(
      {
        id: 'buildings-3d-roofs',
        type: 'fill-extrusion',
        source: targetSource,
        'source-layer': targetSourceLayer,
        minzoom: minZoom,
        ...(primaryFilter ? { filter: primaryFilter } : {}),
        layout: { visibility },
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
    map.setLayoutProperty('buildings-3d-roofs', 'visibility', visibility);
  }

  // 3. OSM Skyscraper Precision Topper (>= 55m towers like Sapphire, Skyland, Metropol, Atakule)
  // Satellite CNN height models cap ultra-tall glass towers around ~90-130m; fuse exact OSM tall towers cleanly.
  if (hasRealSource && hasOsmSource) {
    const osmHeightExpr: maplibregl.ExpressionSpecification = [
      'coalesce',
      ['get', 'render_height'],
      ['get', 'height'],
      60,
    ];
    const osmBaseExpr: maplibregl.ExpressionSpecification = [
      'coalesce',
      ['get', 'render_min_height'],
      ['get', 'min_height'],
      0,
    ];
    const towerFilter: maplibregl.FilterSpecification = [
      'all',
      ['!=', ['get', 'hide_3d'], true],
      ['>=', ['coalesce', ['get', 'render_height'], ['get', 'height'], 0], 55],
    ];
    const towerBodyHeight: maplibregl.ExpressionSpecification = [
      'interpolate',
      ['linear'],
      ['zoom'],
      12.3,
      0,
      12.8,
      ['max', osmBaseExpr, ['-', osmHeightExpr, 0.55]],
    ];
    const towerRoofBase: maplibregl.ExpressionSpecification = [
      'interpolate',
      ['linear'],
      ['zoom'],
      12.3,
      0,
      12.8,
      ['max', osmBaseExpr, ['-', osmHeightExpr, 0.48]],
    ];
    const towerRoofHeight: maplibregl.ExpressionSpecification = [
      'interpolate',
      ['linear'],
      ['zoom'],
      12.3,
      0,
      12.8,
      ['+', osmHeightExpr, 0.16],
    ];
    const towerWallColor = makeColorExpr(osmHeightExpr, pal.wallStops);
    const towerRoofColor = makeColorExpr(osmHeightExpr, pal.roofStops);

    if (!map.getLayer('buildings-3d-towers-body')) {
      map.addLayer(
        {
          id: 'buildings-3d-towers-body',
          type: 'fill-extrusion',
          source: 'openmaptiles',
          'source-layer': 'building',
          minzoom: 12.2,
          filter: towerFilter,
          layout: { visibility },
          paint: {
            'fill-extrusion-color': towerWallColor,
            'fill-extrusion-height': towerBodyHeight,
            'fill-extrusion-base': osmBaseExpr,
            'fill-extrusion-opacity': 0.98,
            'fill-extrusion-vertical-gradient': true,
          },
        },
        anchorBefore,
      );
    } else {
      map.setPaintProperty('buildings-3d-towers-body', 'fill-extrusion-color', towerWallColor);
      map.setLayoutProperty('buildings-3d-towers-body', 'visibility', visibility);
    }

    if (!map.getLayer('buildings-3d-towers-roofs')) {
      map.addLayer(
        {
          id: 'buildings-3d-towers-roofs',
          type: 'fill-extrusion',
          source: 'openmaptiles',
          'source-layer': 'building',
          minzoom: 12.2,
          filter: towerFilter,
          layout: { visibility },
          paint: {
            'fill-extrusion-color': towerRoofColor,
            'fill-extrusion-height': towerRoofHeight,
            'fill-extrusion-base': towerRoofBase,
            'fill-extrusion-opacity': 0.99,
            'fill-extrusion-vertical-gradient': false,
          },
        },
        anchorBefore,
      );
    } else {
      map.setPaintProperty('buildings-3d-towers-roofs', 'fill-extrusion-color', towerRoofColor);
      map.setLayoutProperty('buildings-3d-towers-roofs', 'visibility', visibility);
    }
  } else {
    removeLayerIfExists(map, 'buildings-3d-towers-body');
    removeLayerIfExists(map, 'buildings-3d-towers-roofs');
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

import type maplibregl from 'maplibre-gl';
import type { MapThemeMode } from '../store/slices/mapSlice';

export const TERRAIN_DEM_SOURCE_ID = 'terrain-dem';
export const TERRAIN_HILLSHADE_SOURCE_ID = 'terrain-hillshade-dem';
export const TERRAIN_HILLSHADE_LAYER_ID = 'terrain-hillshade';

/**
 * AWS Open Data Terrarium elevation tiles (SRTM/Copernicus ~30m global DEM, free, zero API key).
 * Two separate raster-dem sources avoid MapLibre tile-buffer contention between 3D mesh & hillshade
 * while reusing the browser HTTP cache with zero extra network requests.
 */
const TERRARIUM_TILE_URLS = [
  'https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png',
];

/** Balanced vertical relief exaggeration so Istanbul ridges (80–537m) & Ankara valleys read clearly. */
export const DEFAULT_TERRAIN_EXAGGERATION = 1.6;

interface HillshadeStyle {
  shadow: string;
  highlight: string;
  accent: string;
  exaggeration: number;
  illuminationDirection: number;
  skyColor: string;
  horizonColor: string;
  fogColor: string;
}

const HILLSHADE_PALETTES: Record<MapThemeMode, HillshadeStyle> = {
  night: {
    shadow: '#02060d',
    highlight: '#4e84b8',
    accent: '#183454',
    exaggeration: 0.62,
    illuminationDirection: 315,
    skyColor: '#050b16',
    horizonColor: '#0e223d',
    fogColor: '#081326',
  },
  sunset: {
    shadow: '#0e0917',
    highlight: '#f59e0b',
    accent: '#593654',
    exaggeration: 0.72,
    illuminationDirection: 255,
    skyColor: '#120d1f',
    horizonColor: '#4c2c3d',
    fogColor: '#1f1629',
  },
  day: {
    shadow: '#0d1b2a',
    highlight: '#e2eef8',
    accent: '#3b5b7a',
    exaggeration: 0.6,
    illuminationDirection: 315,
    skyColor: '#132a42',
    horizonColor: '#2d587d',
    fogColor: '#1e3c59',
  },
};

function ensureDemSources(map: maplibregl.Map): void {
  const demSpec: maplibregl.RasterDEMSourceSpecification = {
    type: 'raster-dem',
    tiles: TERRARIUM_TILE_URLS,
    encoding: 'terrarium',
    tileSize: 256,
    maxzoom: 14,
  };

  if (!map.getSource(TERRAIN_DEM_SOURCE_ID)) {
    map.addSource(TERRAIN_DEM_SOURCE_ID, demSpec);
  }
  if (!map.getSource(TERRAIN_HILLSHADE_SOURCE_ID)) {
    map.addSource(TERRAIN_HILLSHADE_SOURCE_ID, { ...demSpec });
  }
}

/**
 * Enables or disables MapLibre v5 native GPU 3D terrain relief, theme-synchronized hillshade,
 * and subtle atmospheric horizon sky haze.
 */
export function syncMapTerrain(
  map: maplibregl.Map,
  theme: MapThemeMode,
  enabled: boolean,
): void {
  const pal = HILLSHADE_PALETTES[theme];

  if (enabled) {
    ensureDemSources(map);

    // Place hillshade underneath water & roads so seas/Bosphorus stay glassy flat while hills sculpt cleanly
    const beforeId = map.getLayer('water')
      ? 'water'
      : map.getLayer('roads-minor')
        ? 'roads-minor'
        : undefined;

    if (!map.getLayer(TERRAIN_HILLSHADE_LAYER_ID)) {
      map.addLayer(
        {
          id: TERRAIN_HILLSHADE_LAYER_ID,
          type: 'hillshade',
          source: TERRAIN_HILLSHADE_SOURCE_ID,
          layout: { visibility: 'visible' },
          paint: {
            'hillshade-shadow-color': pal.shadow,
            'hillshade-highlight-color': pal.highlight,
            'hillshade-accent-color': pal.accent,
            'hillshade-exaggeration': pal.exaggeration,
            'hillshade-illumination-direction': pal.illuminationDirection,
            'hillshade-illumination-anchor': 'map',
          },
        },
        beforeId,
      );
    } else {
      map.setLayoutProperty(TERRAIN_HILLSHADE_LAYER_ID, 'visibility', 'visible');
      map.setPaintProperty(TERRAIN_HILLSHADE_LAYER_ID, 'hillshade-shadow-color', pal.shadow);
      map.setPaintProperty(TERRAIN_HILLSHADE_LAYER_ID, 'hillshade-highlight-color', pal.highlight);
      map.setPaintProperty(TERRAIN_HILLSHADE_LAYER_ID, 'hillshade-accent-color', pal.accent);
      map.setPaintProperty(TERRAIN_HILLSHADE_LAYER_ID, 'hillshade-exaggeration', pal.exaggeration);
      map.setPaintProperty(
        TERRAIN_HILLSHADE_LAYER_ID,
        'hillshade-illumination-direction',
        pal.illuminationDirection,
      );
    }

    const currentTerrain = map.getTerrain();
    if (
      !currentTerrain ||
      currentTerrain.source !== TERRAIN_DEM_SOURCE_ID ||
      currentTerrain.exaggeration !== DEFAULT_TERRAIN_EXAGGERATION
    ) {
      map.setTerrain({
        source: TERRAIN_DEM_SOURCE_ID,
        exaggeration: DEFAULT_TERRAIN_EXAGGERATION,
      });
    }
  } else {
    if (map.getTerrain()) {
      map.setTerrain(null);
    }
    if (map.getLayer(TERRAIN_HILLSHADE_LAYER_ID)) {
      map.setLayoutProperty(TERRAIN_HILLSHADE_LAYER_ID, 'visibility', 'none');
    }
  }

  // Sync MapLibre v5 atmospheric horizon sky when pitched in 3D terrain mode
  try {
    if (typeof map.setSky === 'function') {
      if (enabled) {
        map.setSky({
          'sky-color': pal.skyColor,
          'horizon-color': pal.horizonColor,
          'fog-color': pal.fogColor,
          'sky-horizon-blend': 0.55,
          'horizon-fog-blend': 0.65,
          'fog-ground-blend': 0.28,
        });
      } else {
        map.setSky({});
      }
    }
  } catch {
    // Non-fatal if style is still initializing
  }
}

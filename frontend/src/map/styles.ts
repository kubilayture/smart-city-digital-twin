import type { StyleSpecification } from 'maplibre-gl';

/**
 * Custom Dark Futuristic Command Center MapLibre Style
 * Powered by OpenFreeMap (OpenMapTiles schema, zero API key required)
 * Includes true 3D extruded buildings (fill-extrusion) from zoom >= 12.5
 */
export const ISTANBUL_DARK_STYLE: StyleSpecification = {
  version: 8,
  name: 'Istanbul Digital Twin Obsidian 3D',
  glyphs: 'https://tiles.openfreemap.org/fonts/{fontstack}/{range}.pbf',
  sources: {
    openmaptiles: {
      type: 'vector',
      url: 'https://tiles.openfreemap.org/planet',
    },
  },
  light: {
    anchor: 'viewport',
    color: '#bae6fd',
    intensity: 0.45,
    position: [1.35, 210, 38],
  },
  layers: [
    {
      id: 'background',
      type: 'background',
      paint: {
        'background-color': '#060b14',
      },
    },
    {
      id: 'landcover-wood',
      type: 'fill',
      source: 'openmaptiles',
      'source-layer': 'landcover',
      filter: ['in', 'class', 'wood', 'grass', 'wetland'],
      paint: {
        'fill-color': '#0a1624',
        'fill-opacity': 0.72,
      },
    },
    {
      id: 'landuse-urban',
      type: 'fill',
      source: 'openmaptiles',
      'source-layer': 'landuse',
      filter: ['in', 'class', 'residential', 'commercial', 'industrial', 'suburb', 'neighbourhood'],
      paint: {
        'fill-color': '#0b1322',
        'fill-opacity': 0.8,
      },
    },
    {
      id: 'park',
      type: 'fill',
      source: 'openmaptiles',
      'source-layer': 'park',
      paint: {
        'fill-color': '#091b26',
        'fill-opacity': 0.68,
      },
    },
    {
      id: 'water',
      type: 'fill',
      source: 'openmaptiles',
      'source-layer': 'water',
      paint: {
        'fill-color': '#081a30',
      },
    },
    {
      id: 'water-outline',
      type: 'line',
      source: 'openmaptiles',
      'source-layer': 'water',
      paint: {
        'line-color': '#13355c',
        'line-width': 0.8,
        'line-opacity': 0.7,
      },
    },
    {
      id: 'waterway',
      type: 'line',
      source: 'openmaptiles',
      'source-layer': 'waterway',
      paint: {
        'line-color': '#0d2a4a',
        'line-width': ['interpolate', ['linear'], ['zoom'], 10, 0.6, 15, 2.2],
      },
    },
    {
      id: 'roads-minor',
      type: 'line',
      source: 'openmaptiles',
      'source-layer': 'transportation',
      minzoom: 12,
      filter: ['in', 'class', 'minor', 'service', 'track'],
      layout: {
        'line-cap': 'round',
        'line-join': 'round',
      },
      paint: {
        'line-color': '#14233b',
        'line-width': ['interpolate', ['linear'], ['zoom'], 12, 0.5, 16, 2.4],
        'line-opacity': 0.65,
      },
    },
    {
      id: 'roads-secondary',
      type: 'line',
      source: 'openmaptiles',
      'source-layer': 'transportation',
      minzoom: 9.5,
      filter: ['in', 'class', 'secondary', 'tertiary'],
      layout: {
        'line-cap': 'round',
        'line-join': 'round',
      },
      paint: {
        'line-color': '#1a3454',
        'line-width': ['interpolate', ['linear'], ['zoom'], 9.5, 0.6, 15, 3.6],
        'line-opacity': 0.8,
      },
    },
    {
      id: 'roads-primary',
      type: 'line',
      source: 'openmaptiles',
      'source-layer': 'transportation',
      minzoom: 8,
      filter: ['in', 'class', 'primary', 'trunk'],
      layout: {
        'line-cap': 'round',
        'line-join': 'round',
      },
      paint: {
        'line-color': '#1f4970',
        'line-width': ['interpolate', ['linear'], ['zoom'], 8, 0.7, 14, 4.4],
        'line-opacity': 0.88,
      },
    },
    {
      id: 'roads-motorway-glow',
      type: 'line',
      source: 'openmaptiles',
      'source-layer': 'transportation',
      filter: ['==', 'class', 'motorway'],
      layout: {
        'line-cap': 'round',
        'line-join': 'round',
      },
      paint: {
        'line-color': '#0ea5e9',
        'line-width': ['interpolate', ['linear'], ['zoom'], 8, 2.5, 14, 9],
        'line-blur': 3,
        'line-opacity': 0.16,
      },
    },
    {
      id: 'roads-motorway',
      type: 'line',
      source: 'openmaptiles',
      'source-layer': 'transportation',
      filter: ['==', 'class', 'motorway'],
      layout: {
        'line-cap': 'round',
        'line-join': 'round',
      },
      paint: {
        'line-color': '#2b6796',
        'line-width': ['interpolate', ['linear'], ['zoom'], 8, 1.1, 14, 4.6],
        'line-opacity': 0.92,
      },
    },
    {
      id: 'transit-rail',
      type: 'line',
      source: 'openmaptiles',
      'source-layer': 'transportation',
      minzoom: 10.5,
      filter: ['==', 'class', 'rail'],
      paint: {
        'line-color': '#38bdf8',
        'line-width': 1.1,
        'line-dasharray': [3, 3],
        'line-opacity': 0.32,
      },
    },
    {
      id: 'boundary-admin',
      type: 'line',
      source: 'openmaptiles',
      'source-layer': 'boundary',
      filter: ['<=', 'admin_level', 6],
      paint: {
        'line-color': '#1e3a5f',
        'line-width': 1,
        'line-dasharray': [4, 2],
        'line-opacity': 0.45,
      },
    },
    {
      id: 'buildings-footprint',
      type: 'fill',
      source: 'openmaptiles',
      'source-layer': 'building',
      minzoom: 12,
      maxzoom: 13,
      paint: {
        'fill-color': '#132238',
        'fill-opacity': 0.5,
      },
    },
    {
      id: 'buildings-3d',
      type: 'fill-extrusion',
      source: 'openmaptiles',
      'source-layer': 'building',
      minzoom: 12.5,
      paint: {
        'fill-extrusion-color': [
          'interpolate',
          ['linear'],
          ['coalesce', ['get', 'render_height'], ['get', 'height'], 14],
          0,
          '#132238',
          24,
          '#1b3456',
          55,
          '#1e3a5f',
          100,
          '#2d5a88',
          180,
          '#3b82c4',
        ],
        'fill-extrusion-height': [
          'interpolate',
          ['linear'],
          ['zoom'],
          12.5,
          0,
          13.2,
          ['coalesce', ['get', 'render_height'], ['get', 'height'], 14],
        ],
        'fill-extrusion-base': [
          'coalesce',
          ['get', 'render_min_height'],
          ['get', 'min_height'],
          0,
        ],
        'fill-extrusion-opacity': 0.88,
        'fill-extrusion-vertical-gradient': true,
      },
    },
    {
      id: 'place-neighbourhood',
      type: 'symbol',
      source: 'openmaptiles',
      'source-layer': 'place',
      minzoom: 12.5,
      filter: ['in', 'class', 'neighbourhood', 'suburb', 'quarter'],
      layout: {
        'text-field': ['coalesce', ['get', 'name:tr'], ['get', 'name']],
        'text-font': ['Noto Sans Regular'],
        'text-size': ['interpolate', ['linear'], ['zoom'], 12.5, 10, 15, 12.5],
        'text-transform': 'uppercase',
        'text-letter-spacing': 0.08,
      },
      paint: {
        'text-color': '#7dd3fc',
        'text-halo-color': '#040812',
        'text-halo-width': 1.4,
        'text-opacity': 0.72,
      },
    },
    {
      id: 'place-city',
      type: 'symbol',
      source: 'openmaptiles',
      'source-layer': 'place',
      maxzoom: 13.5,
      filter: ['in', 'class', 'city', 'town'],
      layout: {
        'text-field': ['coalesce', ['get', 'name:tr'], ['get', 'name']],
        'text-font': ['Noto Sans Bold'],
        'text-size': ['interpolate', ['linear'], ['zoom'], 9, 11, 13, 14],
      },
      paint: {
        'text-color': '#cbd5e1',
        'text-halo-color': '#040812',
        'text-halo-width': 1.8,
        'text-opacity': 0.8,
      },
    },
  ],
};

import type maplibregl from 'maplibre-gl';
import type { MapThemeMode } from '../store/slices/mapSlice';

export const PROCEDURAL_BUILDING_LAYER_IDS = [
  'buildings-3d-low',
  'buildings-3d-mid',
  'buildings-3d-high',
] as const;

type FacadeKind = 'residential' | 'midrise' | 'skyscraper';

interface ThemePalette {
  bg: string;
  water: string;
  waterOutline: string;
  landUrban: string;
  landWood: string;
  park: string;
  roadPrimary: string;
  roadMotorway: string;
  light: { anchor: 'viewport'; color: string; intensity: number; position: [number, number, number] };
  facade: Record<
    FacadeKind,
    { wall: string; slab: string; glassDark: string; litWarm: string; litCool: string; litRatio: number }
  >;
}

const THEME_PALETTES: Record<MapThemeMode, ThemePalette> = {
  night: {
    bg: '#060b14',
    water: '#081a30',
    waterOutline: '#13355c',
    landUrban: '#0b1322',
    landWood: '#0a1624',
    park: '#091b26',
    roadPrimary: '#1f4970',
    roadMotorway: '#2b6796',
    light: { anchor: 'viewport', color: '#bae6fd', intensity: 0.62, position: [1.35, 210, 42] },
    facade: {
      residential: {
        wall: '#1c2f48',
        slab: '#101d30',
        glassDark: '#0b1729',
        litWarm: '#f6cf78',
        litCool: '#7dd3fc',
        litRatio: 0.34,
      },
      midrise: {
        wall: '#213a59',
        slab: '#13243b',
        glassDark: '#0e2038',
        litWarm: '#fde68a',
        litCool: '#38bdf8',
        litRatio: 0.44,
      },
      skyscraper: {
        wall: '#1e426b',
        slab: '#0f2744',
        glassDark: '#0d2642',
        litWarm: '#e0f2fe',
        litCool: '#38bdf8',
        litRatio: 0.56,
      },
    },
  },
  sunset: {
    bg: '#130e1c',
    water: '#10223b',
    waterOutline: '#3b4f78',
    landUrban: '#1d1729',
    landWood: '#15222b',
    park: '#15292c',
    roadPrimary: '#4b5578',
    roadMotorway: '#8a5a6a',
    light: { anchor: 'viewport', color: '#fdba74', intensity: 0.82, position: [1.5, 255, 24] },
    facade: {
      residential: {
        wall: '#4d3b4d',
        slab: '#322536',
        glassDark: '#261d30',
        litWarm: '#fbbf24',
        litCool: '#fed7aa',
        litRatio: 0.4,
      },
      midrise: {
        wall: '#5a4352',
        slab: '#38293a',
        glassDark: '#2b243b',
        litWarm: '#fdba74',
        litCool: '#93c5fd',
        litRatio: 0.46,
      },
      skyscraper: {
        wall: '#444b6e',
        slab: '#28304d',
        glassDark: '#2a3352',
        litWarm: '#fde68a',
        litCool: '#fb923c',
        litRatio: 0.55,
      },
    },
  },
  day: {
    bg: '#142233',
    water: '#0c3b5e',
    waterOutline: '#1d6796',
    landUrban: '#1e2f42',
    landWood: '#173633',
    park: '#15423b',
    roadPrimary: '#3c6282',
    roadMotorway: '#4c82ad',
    light: { anchor: 'viewport', color: '#ffffff', intensity: 0.88, position: [1.3, 180, 58] },
    facade: {
      residential: {
        wall: '#8fa3b8',
        slab: '#64748b',
        glassDark: '#334e68',
        litWarm: '#cbd5e1',
        litCool: '#7dd3fc',
        litRatio: 0.25,
      },
      midrise: {
        wall: '#7b96b0',
        slab: '#475569',
        glassDark: '#27496d',
        litWarm: '#e2e8f0',
        litCool: '#93c5fd',
        litRatio: 0.38,
      },
      skyscraper: {
        wall: '#5a87b3',
        slab: '#335980',
        glassDark: '#1d4973',
        litWarm: '#e0f2fe',
        litCool: '#bae6fd',
        litRatio: 0.52,
      },
    },
  },
};

function seededRand(seed: number): number {
  const x = Math.sin(seed * 127.1 + 311.7) * 43758.5453123;
  return x - Math.floor(x);
}

function synthesizeFacadeImageData(kind: FacadeKind, theme: MapThemeMode): ImageData {
  const size = 128;
  const canvas = document.createElement('canvas');
  canvas.width = size;
  canvas.height = size;
  const ctx = canvas.getContext('2d');
  if (!ctx) return new ImageData(size, size);

  const pal = THEME_PALETTES[theme].facade[kind];
  ctx.fillStyle = pal.wall;
  ctx.fillRect(0, 0, size, size);

  const floors = kind === 'skyscraper' ? 8 : kind === 'midrise' ? 6 : 4;
  const cols = kind === 'skyscraper' ? 8 : kind === 'midrise' ? 6 : 4;
  const floorH = size / floors;
  const colW = size / cols;

  for (let row = 0; row < floors; row += 1) {
    const y = row * floorH;
    // Floor slab spandrel band
    ctx.fillStyle = pal.slab;
    ctx.fillRect(0, y, size, Math.max(2, floorH * 0.22));

    for (let col = 0; col < cols; col += 1) {
      const x = col * colW;
      const padX = kind === 'skyscraper' ? 1.5 : 3;
      const padY = floorH * 0.28;
      const w = colW - padX * 2;
      const h = floorH - padY - 2;

      const r = seededRand((row + 1) * 31 + (col + 1) * 17 + (kind === 'skyscraper' ? 9 : 3));
      const isLit = r < pal.litRatio;
      const isWarm = seededRand(row * 13 + col * 29) > (kind === 'skyscraper' ? 0.65 : 0.35);

      ctx.fillStyle = isLit ? (isWarm ? pal.litWarm : pal.litCool) : pal.glassDark;
      ctx.fillRect(x + padX, y + padY, Math.max(2, w), Math.max(2, h));

      // Subtle reflective glass highlight
      if (isLit) {
        ctx.fillStyle = 'rgba(255,255,255,0.22)';
        ctx.fillRect(x + padX, y + padY, Math.max(1, w * 0.45), Math.max(1, h * 0.35));
      }
    }
  }

  return ctx.getImageData(0, 0, size, size);
}

function registerFacadeImages(map: maplibregl.Map, theme: MapThemeMode): void {
  const kinds: FacadeKind[] = ['residential', 'midrise', 'skyscraper'];
  for (const kind of kinds) {
    const imgId = `facade-${kind}-${theme}`;
    if (!map.hasImage(imgId)) {
      const imgData = synthesizeFacadeImageData(kind, theme);
      map.addImage(imgId, imgData, { pixelRatio: 2 });
    }
  }
}

export function ensureProceduralBuildingLayers(
  map: maplibregl.Map,
  theme: MapThemeMode,
  visible: boolean,
): void {
  if (!map.getSource('openmaptiles')) return;
  registerFacadeImages(map, theme);

  const anchorBefore = map.getLayer('place-neighbourhood') ? 'place-neighbourhood' : undefined;
  const heightExpr: maplibregl.ExpressionSpecification = [
    'coalesce',
    ['get', 'render_height'],
    ['get', 'height'],
    16,
  ];
  const animHeightExpr: maplibregl.ExpressionSpecification = [
    'interpolate',
    ['linear'],
    ['zoom'],
    12.95,
    0,
    13.25,
    heightExpr,
  ];
  const baseExpr: maplibregl.ExpressionSpecification = [
    'coalesce',
    ['get', 'render_min_height'],
    ['get', 'min_height'],
    0,
  ];

  const specs: {
    id: (typeof PROCEDURAL_BUILDING_LAYER_IDS)[number];
    kind: FacadeKind;
    filter: maplibregl.FilterSpecification;
  }[] = [
    {
      id: 'buildings-3d-low',
      kind: 'residential',
      filter: ['all', ['!=', ['get', 'hide_3d'], true], ['<', heightExpr, 20]],
    },
    {
      id: 'buildings-3d-mid',
      kind: 'midrise',
      filter: [
        'all',
        ['!=', ['get', 'hide_3d'], true],
        ['>=', heightExpr, 20],
        ['<', heightExpr, 55],
      ],
    },
    {
      id: 'buildings-3d-high',
      kind: 'skyscraper',
      filter: ['all', ['!=', ['get', 'hide_3d'], true], ['>=', heightExpr, 55]],
    },
  ];

  // Keep original `buildings-3d` hidden as a stable z-order anchor for Deck.gl & native boundaries
  if (map.getLayer('buildings-3d')) {
    map.setLayoutProperty('buildings-3d', 'visibility', 'none');
  }

  for (const spec of specs) {
    const patternId = `facade-${spec.kind}-${theme}`;
    if (!map.getLayer(spec.id)) {
      map.addLayer(
        {
          id: spec.id,
          type: 'fill-extrusion',
          source: 'openmaptiles',
          'source-layer': 'building',
          minzoom: 12.9,
          filter: spec.filter,
          layout: { visibility: visible ? 'visible' : 'none' },
          paint: {
            'fill-extrusion-pattern': patternId,
            'fill-extrusion-height': animHeightExpr,
            'fill-extrusion-base': baseExpr,
            'fill-extrusion-opacity': 0.96,
            'fill-extrusion-vertical-gradient': true,
          },
        },
        anchorBefore,
      );
    } else {
      map.setPaintProperty(spec.id, 'fill-extrusion-pattern', patternId);
      map.setLayoutProperty(spec.id, 'visibility', visible ? 'visible' : 'none');
    }
  }

  // Sync dynamic atmosphere & base map palette
  const pal = THEME_PALETTES[theme];
  try {
    map.setLight(pal.light);
    if (map.getLayer('background')) map.setPaintProperty('background', 'background-color', pal.bg);
    if (map.getLayer('water')) map.setPaintProperty('water', 'fill-color', pal.water);
    if (map.getLayer('water-outline')) map.setPaintProperty('water-outline', 'line-color', pal.waterOutline);
    if (map.getLayer('landuse-urban')) map.setPaintProperty('landuse-urban', 'fill-color', pal.landUrban);
    if (map.getLayer('landcover-wood')) map.setPaintProperty('landcover-wood', 'fill-color', pal.landWood);
    if (map.getLayer('park')) map.setPaintProperty('park', 'fill-color', pal.park);
    if (map.getLayer('roads-primary')) map.setPaintProperty('roads-primary', 'line-color', pal.roadPrimary);
    if (map.getLayer('roads-motorway')) map.setPaintProperty('roads-motorway', 'line-color', pal.roadMotorway);
  } catch {
    // Non-fatal if base style is still settling
  }
}

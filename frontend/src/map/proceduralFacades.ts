import type maplibregl from 'maplibre-gl';
import type { MapThemeMode } from '../store/slices/mapSlice';

export const PROCEDURAL_BUILDING_LAYER_IDS = [
  'buildings-3d-low',
  'buildings-3d-mid',
  'buildings-3d-high',
  'buildings-3d-roofs',
] as const;

type FacadeKind = 'residential' | 'midrise' | 'skyscraper';

interface FacadePalette {
  wall: string;
  slab: string;
  mullion: string;
  glassDark: string;
  glassReflect: string;
  litWarm: string;
  litCool: string;
  litRatio: number;
}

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
  roofStops: [string, string, string, string];
  facade: Record<FacadeKind, FacadePalette>;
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
    light: { anchor: 'viewport', color: '#cfe8ff', intensity: 0.68, position: [1.3, 215, 46] },
    roofStops: ['#162336', '#1e324d', '#284569', '#355e8c'],
    facade: {
      residential: {
        wall: '#152336',
        slab: '#0f1a29',
        mullion: '#1b2c42',
        glassDark: '#0b1524',
        glassReflect: '#162942',
        litWarm: '#9e8253',
        litCool: '#4d769e',
        litRatio: 0.09,
      },
      midrise: {
        wall: '#192b42',
        slab: '#112033',
        mullion: '#223a57',
        glassDark: '#0d1b2e',
        glassReflect: '#1d3857',
        litWarm: '#b39562',
        litCool: '#578eb8',
        litRatio: 0.13,
      },
      skyscraper: {
        wall: '#1b3554',
        slab: '#122640',
        mullion: '#274c73',
        glassDark: '#0e223b',
        glassReflect: '#234a73',
        litWarm: '#c2b086',
        litCool: '#69a8d6',
        litRatio: 0.18,
      },
    },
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
    light: { anchor: 'viewport', color: '#fed7aa', intensity: 0.84, position: [1.5, 250, 26] },
    roofStops: ['#2e2636', '#3d3145', '#504059', '#66526e'],
    facade: {
      residential: {
        wall: '#322938',
        slab: '#241d2b',
        mullion: '#3d3245',
        glassDark: '#1c1726',
        glassReflect: '#45354a',
        litWarm: '#b88a54',
        litCool: '#7c7696',
        litRatio: 0.11,
      },
      midrise: {
        wall: '#3b3042',
        slab: '#2a2233',
        mullion: '#4d3f54',
        glassDark: '#211c30',
        glassReflect: '#574661',
        litWarm: '#c7975e',
        litCool: '#8197b8',
        litRatio: 0.14,
      },
      skyscraper: {
        wall: '#383d59',
        slab: '#262b42',
        mullion: '#4f5578',
        glassDark: '#20263d',
        glassReflect: '#5d668c',
        litWarm: '#d6ac76',
        litCool: '#93b2d4',
        litRatio: 0.18,
      },
    },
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
    light: { anchor: 'viewport', color: '#f8fafc', intensity: 0.9, position: [1.3, 185, 58] },
    roofStops: ['#8fa4b8', '#a7bacd', '#bfcfe0', '#d6e3f0'],
    facade: {
      residential: {
        wall: '#7c91a6',
        slab: '#64798f',
        mullion: '#8ea3b8',
        glassDark: '#364f69',
        glassReflect: '#587896',
        litWarm: '#a6b7c7',
        litCool: '#6c91b3',
        litRatio: 0.08,
      },
      midrise: {
        wall: '#718aa3',
        slab: '#56708a',
        mullion: '#869fb8',
        glassDark: '#2e4c6b',
        glassReflect: '#537da3',
        litWarm: '#b8c8d8',
        litCool: '#7aa4c9',
        litRatio: 0.12,
      },
      skyscraper: {
        wall: '#5d81a3',
        slab: '#436585',
        mullion: '#769bbf',
        glassDark: '#244769',
        glassReflect: '#4f82b0',
        litWarm: '#cce0f0',
        litCool: '#8abbe0',
        litRatio: 0.16,
      },
    },
  },
};

function seededRand(seed: number): number {
  const x = Math.sin(seed * 127.1 + 311.7) * 43758.5453123;
  return x - Math.floor(x);
}

/**
 * Generates a fine, low-contrast architectural side-wall facade texture (256x256 @ 2x)
 * with realistic floor slab spandrels, subtle recessed windows, and restrained interior glow.
 * Note: Roofs are rendered separately by a solid `buildings-3d-roofs` layer so this texture
 * NEVER appears on building rooftops.
 */
function synthesizeFacadeImageData(kind: FacadeKind, theme: MapThemeMode): ImageData {
  const size = 256;
  const canvas = document.createElement('canvas');
  canvas.width = size;
  canvas.height = size;
  const ctx = canvas.getContext('2d');
  if (!ctx) return new ImageData(size, size);

  const pal = THEME_PALETTES[theme].facade[kind];
  ctx.fillStyle = pal.wall;
  ctx.fillRect(0, 0, size, size);

  const floors = kind === 'skyscraper' ? 20 : 16;
  const cols = kind === 'skyscraper' ? 20 : 16;
  const floorH = size / floors;
  const colW = size / cols;
  const kindSalt = kind === 'skyscraper' ? 97 : kind === 'midrise' ? 53 : 19;

  for (let row = 0; row < floors; row += 1) {
    const y = Math.round(row * floorH);
    const hBand = Math.max(2, Math.round(floorH * (kind === 'skyscraper' ? 0.24 : 0.34)));

    // Architectural horizontal floor spandrel / cornice band
    ctx.fillStyle = pal.slab;
    ctx.fillRect(0, y, size, hBand);

    // Subtle cornice highlight line just beneath each slab
    ctx.fillStyle = pal.mullion;
    ctx.fillRect(0, y + hBand, size, 1);

    const winY = y + hBand + 1;
    const winH = Math.max(2, Math.round(floorH - hBand - 2));

    for (let col = 0; col < cols; col += 1) {
      const x = Math.round(col * colW);
      const padX = kind === 'skyscraper' ? 1 : kind === 'midrise' ? 1.5 : 3;
      const winX = Math.round(x + padX);
      const winW = Math.max(2, Math.round(colW - padX * 2));

      const r = seededRand((row + 1) * 43 + (col + 1) * 29 + kindSalt);
      const isLit = r < pal.litRatio;
      const isReflect = !isLit && r < pal.litRatio + 0.24;
      const isWarm = seededRand(row * 17 + col * 37 + kindSalt) > (kind === 'skyscraper' ? 0.68 : 0.38);

      if (isLit) {
        ctx.fillStyle = isWarm ? pal.litWarm : pal.litCool;
      } else if (isReflect) {
        ctx.fillStyle = pal.glassReflect;
      } else {
        ctx.fillStyle = pal.glassDark;
      }
      ctx.fillRect(winX, winY, winW, winH);

      // Subtle vertical mullion highlight for curtain-wall & modern buildings
      if (kind !== 'residential') {
        ctx.fillStyle = pal.mullion;
        ctx.fillRect(x, winY, 1, winH);
      }
    }
  }

  return ctx.getImageData(0, 0, size, size);
}

function registerFacadeImages(map: maplibregl.Map, theme: MapThemeMode): void {
  const kinds: FacadeKind[] = ['residential', 'midrise', 'skyscraper'];
  for (const kind of kinds) {
    const imgId = `arch-facade-v2-${kind}-${theme}`;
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

  // Top-level zoom interpolation keeps MapLibre spec validation 100% happy while cleanly
  // separating the textured wall body from the solid architectural roof slab (zero Z-fighting).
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

  const roofColorExpr: maplibregl.ExpressionSpecification = [
    'interpolate',
    ['linear'],
    heightExpr,
    0,
    pal.roofStops[0],
    22,
    pal.roofStops[1],
    58,
    pal.roofStops[2],
    140,
    pal.roofStops[3],
  ];

  const wallSpecs: {
    id: 'buildings-3d-low' | 'buildings-3d-mid' | 'buildings-3d-high';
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

  // Keep original `buildings-3d` hidden as a stable z-order anchor for Deck.gl overlays
  if (map.getLayer('buildings-3d')) {
    map.setLayoutProperty('buildings-3d', 'visibility', 'none');
  }

  for (const spec of wallSpecs) {
    const patternId = `arch-facade-v2-${spec.kind}-${theme}`;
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
            'fill-extrusion-height': bodyHeightExpr,
            'fill-extrusion-base': baseExpr,
            'fill-extrusion-opacity': 0.96,
            'fill-extrusion-vertical-gradient': true,
          },
        },
        anchorBefore,
      );
    } else {
      map.setPaintProperty(spec.id, 'fill-extrusion-pattern', patternId);
      map.setPaintProperty(spec.id, 'fill-extrusion-height', bodyHeightExpr);
      map.setLayoutProperty(spec.id, 'visibility', visible ? 'visible' : 'none');
    }
  }

  // Dedicated solid architectural roof-cap layer: eliminates patterned windows on flat roofs
  // and defines crisp building footprints, parapets, and street canyons.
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

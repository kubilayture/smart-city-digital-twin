import { ColumnLayer } from '@deck.gl/layers';
import type { Layer } from '@deck.gl/core';
import type { DistrictFeature, SkylineLandmark } from '../types';

interface SkylinePrism {
  id: string;
  position: [number, number];
  height: number;
  radius: number;
  color: [number, number, number, number];
  isLandmark?: boolean;
}

const cachedPrismsByKey = new Map<string, SkylinePrism[]>();

/**
 * Generates deterministic macro 3D urban skyline towers from the active city's
 * manifest landmarks + all district density clusters so 3D massing works identically
 * for Istanbul (39 districts + 38 towers), Ankara (25 districts + 12 landmarks), and
 * any future city pack without hardcoded coordinates in frontend code.
 */
function getOrBuildSkylinePrisms(
  citySlug: string,
  districts: DistrictFeature[],
  landmarks: SkylineLandmark[],
): SkylinePrism[] {
  const cacheKey = `${citySlug}:${districts.length}:${landmarks.length}`;
  const hit = cachedPrismsByKey.get(cacheKey);
  if (hit) return hit;

  const prisms: SkylinePrism[] = [];

  for (let i = 0; i < landmarks.length; i += 1) {
    const lm = landmarks[i];
    if (!Number.isFinite(lm.lng) || !Number.isFinite(lm.lat)) continue;
    // Skip hero/iconic landmarks so generic cyan prisms never bury detailed Three.js 3D models
    if (lm.iconic || lm.landmark || Boolean(lm.archetype)) continue;
    const rawH = lm.height ?? lm.height_m ?? 140;
    const rawR = lm.radius ?? lm.radius_m ?? 48;
    prisms.push({
      id: `lm-${citySlug}-${i}`,
      position: [lm.lng, lm.lat],
      height: rawH * 2.4,
      radius: rawR,
      color: lm.color
        ? [lm.color[0], lm.color[1], lm.color[2], 220]
        : [58, 126, 194, 195],
      isLandmark: false,
    });
  }

  const offsets: [number, number, number][] = [
    [0.0, 0.0, 1.0],
    [0.0055, 0.0028, 0.84],
    [-0.0052, 0.0031, 0.8],
    [0.0038, -0.0042, 0.74],
    [-0.0044, -0.0035, 0.68],
    [0.0085, -0.0012, 0.62],
    [-0.0082, 0.0014, 0.58],
    [0.0018, 0.0064, 0.54],
    [-0.0021, -0.0062, 0.5],
  ];

  for (const feat of districts) {
    const props = feat.properties;
    const center = props?.center;
    if (!Array.isArray(center) || center.length < 2) continue;
    const [cx, cy] = center;
    if (!Number.isFinite(cx) || !Number.isFinite(cy)) continue;

    const pop = Math.max(15_000, Number(props.population || 80_000));
    const area = Math.max(2.0, Number(props.area_km2 || 25.0));
    const density = pop / area;

    const count = density > 10_000 ? 9 : density > 3_500 ? 6 : 4;
    const baseHeight = Math.min(720, Math.max(180, 150 + Math.sqrt(density) * 3.1));
    const spreadScale = Math.min(1.85, Math.max(0.65, Math.sqrt(area) / 6.0));

    let hash = 0;
    for (let i = 0; i < props.slug.length; i += 1) {
      hash = (hash * 31 + props.slug.charCodeAt(i)) % 360;
    }
    const rot = (hash * Math.PI) / 180;
    const cosR = Math.cos(rot);
    const sinR = Math.sin(rot);

    for (let j = 0; j < count; j += 1) {
      const [ox, oy, hMult] = offsets[j];
      const dx = (ox * cosR - oy * sinR) * spreadScale;
      const dy = (ox * sinR + oy * cosR) * spreadScale * 0.76;
      const h = baseHeight * hMult;
      const t = Math.min(1, h / 720);
      prisms.push({
        id: `urban-${props.slug}-${j}`,
        position: [cx + dx, cy + dy],
        height: h,
        radius: j === 0 ? 115 : 90,
        color: [
          Math.round(38 + t * 62),
          Math.round(86 + t * 102),
          Math.round(145 + t * 100),
          210,
        ],
      });
    }
  }

  cachedPrismsByKey.set(cacheKey, prisms);
  return prisms;
}

/**
 * Builds a single GPU-instanced macro 3D skyline layer for LOD 0 / LOD 1 (z < 13.35).
 * Smoothly shrinks & fades out between z=12.4 and z=13.35 as real OSM 3D buildings extrude in.
 */
export function buildMacroSkyline3DLayer(params: {
  citySlug: string;
  districts: DistrictFeature[];
  landmarks?: SkylineLandmark[];
  show3DBuildings: boolean;
  zoom: number;
}): Layer | null {
  const { citySlug, districts, landmarks = [], show3DBuildings, zoom } = params;
  if (!show3DBuildings || districts.length === 0 || zoom >= 13.35) {
    return null;
  }

  const data = getOrBuildSkylinePrisms(citySlug, districts, landmarks);
  if (data.length === 0) return null;

  const opacity = zoom <= 12.4 ? 0.84 : Math.max(0, 0.84 * (1 - (zoom - 12.4) / 0.95));
  const elevationScale =
    zoom <= 11.4 ? 1 : Math.max(0.28, 1 - ((zoom - 11.4) / 1.95) * 0.72);

  return new ColumnLayer<SkylinePrism>({
    id: 'city-macro-skyline-3d',
    data,
    diskResolution: 4,
    angle: 28,
    radius: 108,
    extruded: true,
    pickable: false,
    opacity,
    elevationScale,
    material: {
      ambient: 0.48,
      diffuse: 0.76,
      shininess: 60,
      specularColor: [186, 230, 253],
    },
    getPosition: (d) => d.position,
    getElevation: (d) => d.height,
    getFillColor: (d) => d.color,
  });
}

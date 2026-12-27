import { ColumnLayer } from '@deck.gl/layers';
import type { Layer } from '@deck.gl/core';
import type { DistrictFeature } from '../types';

interface SkylinePrism {
  id: string;
  position: [number, number];
  height: number;
  radius: number;
  color: [number, number, number, number];
  isLandmark?: boolean;
}

/**
 * Real iconic Istanbul skyline towers, bridges & dense urban high-rise clusters
 * rendered at macro/district zooms (LOD 0/1, z < 13.45) before OpenFreeMap's
 * street-level OSM 3D building tiles (`minzoom: 13`) smoothly take over.
 */
const ISTANBUL_LANDMARKS: {
  name: string;
  lng: number;
  lat: number;
  height: number;
  radius?: number;
  landmark?: boolean;
}[] = [
  // Levent & Büyükdere CBD
  { name: 'İstanbul Sapphire', lng: 29.0061, lat: 41.0849, height: 261, radius: 55, landmark: true },
  { name: 'İş Kuleleri', lng: 29.0117, lat: 41.0825, height: 195, radius: 52, landmark: true },
  { name: 'Kanyon / Özdilek', lng: 29.0108, lat: 41.0782, height: 170, radius: 50 },
  { name: 'Zorlu Center', lng: 29.0172, lat: 41.0666, height: 145, radius: 58 },
  // Maslak / Sarıyer CBD
  { name: 'Skyland İstanbul', lng: 28.9882, lat: 41.1066, height: 284, radius: 56, landmark: true },
  { name: 'Spine Tower Maslak', lng: 29.0209, lat: 41.1112, height: 202, radius: 52, landmark: true },
  { name: '42 Maslak', lng: 29.0226, lat: 41.1072, height: 168, radius: 50 },
  { name: 'Maslak 1453', lng: 29.0075, lat: 41.1178, height: 155, radius: 54 },
  // Şişli / Mecidiyeköy / Bomonti
  { name: 'Anthill Residence', lng: 28.9781, lat: 41.0558, height: 210, radius: 52, landmark: true },
  { name: 'Torun Center', lng: 28.9996, lat: 41.0663, height: 165, radius: 52 },
  { name: 'Trump Towers', lng: 28.9927, lat: 41.0681, height: 155, radius: 48 },
  { name: 'Quasar / Fairmont', lng: 29.0018, lat: 41.0674, height: 160, radius: 48 },
  // Ataşehir & İstanbul Finans Merkezi
  { name: 'Metropol İstanbul', lng: 29.1186, lat: 40.9928, height: 301, radius: 58, landmark: true },
  { name: 'İstanbul Finans Merkezi (TCMB)', lng: 29.1088, lat: 40.9977, height: 352, radius: 64, landmark: true },
  { name: 'Varyap Meridian', lng: 29.1021, lat: 40.9945, height: 199, radius: 52, landmark: true },
  { name: 'Palladium / Uphill', lng: 29.1045, lat: 40.9862, height: 155, radius: 48 },
  // Üsküdar / Çamlıca / Kadıköy / Fikirtepe
  { name: 'Çamlıca Kulesi', lng: 29.0655, lat: 41.0161, height: 369, radius: 44, landmark: true },
  { name: 'Fikirtepe Kuleleri', lng: 29.0518, lat: 40.9942, height: 155, radius: 55 },
  { name: 'Emaar Square', lng: 29.0706, lat: 41.0038, height: 165, radius: 52 },
  { name: 'Rönesans Tower Kozyatağı', lng: 29.0982, lat: 40.9746, height: 186, radius: 50, landmark: true },
  // Kartal / Maltepe / Pendik / Ümraniye
  { name: 'Kartal DAP / Ritim Kuleleri', lng: 29.1885, lat: 40.9032, height: 160, radius: 54 },
  { name: 'Maltepe Piazza / Fuaye', lng: 29.1512, lat: 40.9278, height: 145, radius: 52 },
  { name: 'Ümraniye Buyaka / Canpark', lng: 29.1268, lat: 41.0242, height: 148, radius: 52 },
  { name: 'Pendik Marina / Kurtköy', lng: 29.2795, lat: 40.9165, height: 132, radius: 50 },
  // Bakırköy / Zeytinburnu / Beyoğlu / Kağıthane
  { name: 'Galata Kulesi', lng: 28.9741, lat: 41.0256, height: 115, radius: 36, landmark: true },
  { name: 'Büyükyalı / Yedi Mavi Zeytinburnu', lng: 28.8992, lat: 40.9835, height: 142, radius: 52 },
  { name: 'Ataköy Towers Bakırköy', lng: 28.8365, lat: 40.9892, height: 145, radius: 50 },
  { name: 'Vadi İstanbul / Kağıthane', lng: 28.9862, lat: 41.1062, height: 152, radius: 52 },
  // Esenyurt / Beylikdüzü / Başakşehir / Bağcılar / Küçükçekmece / Avcılar
  { name: 'Esenyurt Yüksek Konut Kümeleri', lng: 28.6745, lat: 41.0245, height: 165, radius: 60 },
  { name: 'Beylikdüzü / Tüyap', lng: 28.6388, lat: 41.0082, height: 148, radius: 56 },
  { name: 'Mall of İstanbul / Başakşehir', lng: 28.8075, lat: 41.0631, height: 162, radius: 56 },
  { name: 'Basın Ekspres / Bağcılar Kuleleri', lng: 28.8142, lat: 41.0315, height: 158, radius: 54 },
  { name: 'Tema İstanbul / Küçükçekmece', lng: 28.7862, lat: 41.0398, height: 145, radius: 54 },
  { name: 'Avcılar Pelican / E-5', lng: 28.7165, lat: 40.9965, height: 132, radius: 50 },
  // Arnavutköy İGA & Bridges
  { name: 'İstanbul Havalimanı ATC Kulesi', lng: 28.7519, lat: 41.2608, height: 145, radius: 46, landmark: true },
  { name: '15 Temmuz Köprüsü Pilonu', lng: 29.0341, lat: 41.0457, height: 165, radius: 34, landmark: true },
  { name: 'FSM Köprüsü Pilonu', lng: 29.0616, lat: 41.0913, height: 155, radius: 34, landmark: true },
  { name: 'YSS Köprüsü Pilonu', lng: 29.1116, lat: 41.2028, height: 322, radius: 40, landmark: true },
];

const cachedPrismsByKey = new Map<string, SkylinePrism[]>();

/**
 * Generates deterministic macro 3D urban building clusters across ALL districts of the active city
 * (all 39 Istanbul districts + landmarks, or all 25 Ankara districts, etc.) so 3D urban skyline
 * massing is visible even at macro/regional zoom levels (z < 13.45).
 */
function getOrBuildSkylinePrisms(
  citySlug: string,
  districts: DistrictFeature[],
): SkylinePrism[] {
  const cacheKey = `${citySlug}:${districts.length}`;
  const hit = cachedPrismsByKey.get(cacheKey);
  if (hit) return hit;

  const prisms: SkylinePrism[] = [];

  // 1. Real iconic towers & CBD clusters for Istanbul
  if (citySlug === 'istanbul') {
    for (let i = 0; i < ISTANBUL_LANDMARKS.length; i++) {
      const lm = ISTANBUL_LANDMARKS[i];
      prisms.push({
        id: `lm-${i}`,
        position: [lm.lng, lm.lat],
        height: lm.height * 4.2,
        radius: lm.radius ?? 48,
        color: lm.landmark ? [115, 204, 255, 235] : [64, 138, 206, 215],
        isLandmark: lm.landmark,
      });
    }
  }

  // 2. Deterministic urban density cluster prisms across ALL districts (39 Istanbul / 25 Ankara)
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
    const density = pop / area; // people per km^2

    // More prisms & taller towers for dense urban districts (Esenyurt, Bağcılar, Kadıköy, Şişli, Çankaya...)
    const count = density > 10_000 ? 9 : density > 3_500 ? 6 : 4;
    const baseHeight = Math.min(720, Math.max(180, 150 + Math.sqrt(density) * 3.1));
    const spreadScale = Math.min(1.85, Math.max(0.65, Math.sqrt(area) / 6.0));

    // Deterministic phase from district slug
    let hash = 0;
    for (let i = 0; i < props.slug.length; i++) {
      hash = (hash * 31 + props.slug.charCodeAt(i)) % 360;
    }
    const rot = (hash * Math.PI) / 180;
    const cosR = Math.cos(rot);
    const sinR = Math.sin(rot);

    for (let j = 0; j < count; j++) {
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
 * Smoothly shrinks & fades out between z=12.3 and z=13.35 as real OSM 3D buildings extrude in.
 */
export function buildMacroSkyline3DLayer(params: {
  citySlug: string;
  districts: DistrictFeature[];
  show3DBuildings: boolean;
  zoom: number;
}): Layer | null {
  const { citySlug, districts, show3DBuildings, zoom } = params;
  if (!show3DBuildings || districts.length === 0 || zoom >= 13.35) {
    return null;
  }

  const data = getOrBuildSkylinePrisms(citySlug, districts);
  if (data.length === 0) return null;

  // Smooth cross-fade into real OpenFreeMap 3D buildings (which rise across z=12.95..13.25)
  const opacity =
    zoom <= 12.4
      ? 0.84
      : Math.max(0, 0.84 * (1 - (zoom - 12.4) / 0.95));

  // Scale down elevation smoothly as camera approaches street level so transition is seamless
  const elevationScale =
    zoom <= 11.4
      ? 1
      : Math.max(0.28, 1 - ((zoom - 11.4) / 1.95) * 0.72);

  return new ColumnLayer<SkylinePrism>({
    id: 'city-macro-skyline-3d',
    data,
    diskResolution: 4, // 4-sided rectangular architectural tower prisms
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

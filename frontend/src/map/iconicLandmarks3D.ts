import maplibregl, {
  type CustomLayerInterface,
  type CustomRenderMethodInput,
} from 'maplibre-gl';
import * as THREE from 'three';
import type { SkylineLandmark } from '../types';
import type { MapThemeMode } from '../store/slices/mapSlice';

type MeshArchetype =
  | 'galata'
  | 'bridge'
  | 'bridge_aframe'
  | 'camlica'
  | 'maidens_tower'
  | 'mosque'
  | 'mosque_6'
  | 'anitkabir'
  | 'atakule'
  | 'skyscraper';

function classifyArchetype(lm: SkylineLandmark): MeshArchetype {
  if (lm.archetype) {
    const a = lm.archetype.toLowerCase();
    if (
      a === 'galata' ||
      a === 'bridge' ||
      a === 'bridge_aframe' ||
      a === 'camlica' ||
      a === 'maidens_tower' ||
      a === 'mosque' ||
      a === 'mosque_6' ||
      a === 'anitkabir' ||
      a === 'atakule' ||
      a === 'skyscraper'
    ) {
      return a;
    }
  }
  const n = (lm.name || '').toLowerCase();
  if (n.includes('galata')) return 'galata';
  if (n.includes('yavuz sultan selim') || n.includes('yss')) return 'bridge_aframe';
  if (n.includes('köprü') || n.includes('kopru') || n.includes('bridge')) return 'bridge';
  if (n.includes('çamlıca') || n.includes('camlica') || n.includes('cumhuriyet kulesi')) return 'camlica';
  if (n.includes('kız kulesi') || n.includes('kiz kulesi')) return 'maidens_tower';
  if (n.includes('sultanahmet')) return 'mosque_6';
  if (n.includes('ayasofya') || n.includes('süleymaniye') || n.includes('kocatepe') || n.includes('cami')) {
    return 'mosque';
  }
  if (n.includes('anıtkabir') || n.includes('anitkabir')) return 'anitkabir';
  if (n.includes('atakule')) return 'atakule';
  return 'skyscraper';
}

interface LandmarkMaterials {
  stone: THREE.MeshStandardMaterial;
  stoneTrim: THREE.MeshStandardMaterial;
  domeLead: THREE.MeshStandardMaterial;
  copperRoof: THREE.MeshStandardMaterial;
  glassTower: THREE.MeshStandardMaterial;
  steelBridge: THREE.MeshStandardMaterial;
  deckRoad: THREE.MeshStandardMaterial;
  warmGlow: THREE.MeshStandardMaterial;
  cyanAccent: THREE.MeshStandardMaterial;
}

function createLandmarkMaterials(theme: MapThemeMode): LandmarkMaterials {
  const isNight = theme === 'night';
  const isSunset = theme === 'sunset';
  const glowMult = isNight ? 1.0 : isSunset ? 0.65 : 0.25;

  const common = { side: THREE.DoubleSide };

  return {
    stone: new THREE.MeshStandardMaterial({
      ...common,
      color: theme === 'day' ? 0xe7dec8 : isSunset ? 0xd9c2a3 : 0xc7b699,
      roughness: 0.72,
      metalness: 0.08,
      emissive: isNight ? 0x3d3122 : 0x261d14,
      emissiveIntensity: isNight ? 0.45 : 0.2,
    }),
    stoneTrim: new THREE.MeshStandardMaterial({
      ...common,
      color: theme === 'day' ? 0xcbbba0 : 0x9c8c73,
      roughness: 0.78,
      metalness: 0.1,
      emissive: 0x292016,
      emissiveIntensity: isNight ? 0.35 : 0.12,
    }),
    domeLead: new THREE.MeshStandardMaterial({
      ...common,
      color: theme === 'day' ? 0x64748b : 0x52657a,
      roughness: 0.42,
      metalness: 0.32,
      emissive: 0x1e293b,
      emissiveIntensity: isNight ? 0.38 : 0.15,
    }),
    copperRoof: new THREE.MeshStandardMaterial({
      ...common,
      color: theme === 'day' ? 0x3f5b6b : 0x2f4858,
      roughness: 0.44,
      metalness: 0.3,
      emissive: 0x162b38,
      emissiveIntensity: isNight ? 0.4 : 0.15,
    }),
    glassTower: new THREE.MeshStandardMaterial({
      ...common,
      color: theme === 'day' ? 0x6ba6d6 : 0x4aa3df,
      roughness: 0.26,
      metalness: 0.28,
      emissive: 0x145380,
      emissiveIntensity: isNight ? 0.62 : 0.25,
    }),
    steelBridge: new THREE.MeshStandardMaterial({
      ...common,
      color: theme === 'day' ? 0xe2e8f0 : 0xcbd5e1,
      roughness: 0.38,
      metalness: 0.28,
      emissive: 0x334155,
      emissiveIntensity: isNight ? 0.52 : 0.18,
    }),
    deckRoad: new THREE.MeshStandardMaterial({
      ...common,
      color: 0x1e293b,
      roughness: 0.65,
      metalness: 0.15,
      emissive: 0x0f172a,
      emissiveIntensity: 0.3,
    }),
    warmGlow: new THREE.MeshStandardMaterial({
      ...common,
      color: 0xfef3c7,
      roughness: 0.3,
      metalness: 0.12,
      emissive: 0xf59e0b,
      emissiveIntensity: 1.1 * glowMult,
    }),
    cyanAccent: new THREE.MeshStandardMaterial({
      ...common,
      color: 0xbae6fd,
      roughness: 0.25,
      metalness: 0.18,
      emissive: 0x38bdf8,
      emissiveIntensity: 0.95 * glowMult,
    }),
  };
}

function buildArchetypeGroup(
  archetype: MeshArchetype,
  lm: SkylineLandmark,
  mats: LandmarkMaterials,
): THREE.Group {
  const group = new THREE.Group();
  const h = Math.max(36, lm.height ?? lm.height_m ?? 110);
  const r = Math.max(12, (lm.radius ?? lm.radius_m ?? 32) * 0.55);

  if (archetype === 'galata') {
    // Iconic Genoese cylindrical stone tower with masonry bands, arched gallery & conical spire
    const base = new THREE.Mesh(new THREE.CylinderGeometry(r * 1.15, r * 1.28, h * 0.16, 20), mats.stoneTrim);
    base.position.y = h * 0.08;
    const shaft = new THREE.Mesh(new THREE.CylinderGeometry(r * 0.88, r * 1.02, h * 0.56, 20), mats.stone);
    shaft.position.y = h * 0.42;
    const ring = new THREE.Mesh(new THREE.CylinderGeometry(r * 1.08, r * 0.96, h * 0.05, 20), mats.stoneTrim);
    ring.position.y = h * 0.69;
    const gallery = new THREE.Mesh(new THREE.CylinderGeometry(r * 1.16, r * 1.12, h * 0.075, 20), mats.warmGlow);
    gallery.position.y = h * 0.74;
    const parapet = new THREE.Mesh(new THREE.CylinderGeometry(r * 0.9, r * 0.94, h * 0.05, 20), mats.stone);
    parapet.position.y = h * 0.8;
    const cone = new THREE.Mesh(new THREE.ConeGeometry(r * 0.96, h * 0.26, 20), mats.copperRoof);
    cone.position.y = h * 0.94;
    const finial = new THREE.Mesh(new THREE.CylinderGeometry(0.4, 0.9, h * 0.09, 8), mats.warmGlow);
    finial.position.y = h * 1.09;
    group.add(base, shaft, ring, gallery, parapet, cone, finial);
  } else if (archetype === 'camlica') {
    // Organically tapered 369m broadcast tower with tiered glowing observation decks & needle mast
    const plinth = new THREE.Mesh(new THREE.CylinderGeometry(r * 0.85, r * 1.15, h * 0.07, 16), mats.stoneTrim);
    plinth.position.y = h * 0.035;
    const lowerShaft = new THREE.Mesh(new THREE.CylinderGeometry(r * 0.44, r * 0.72, h * 0.45, 16), mats.steelBridge);
    lowerShaft.position.y = h * 0.28;
    const podLow = new THREE.Mesh(new THREE.CylinderGeometry(r * 0.84, r * 0.54, h * 0.08, 18), mats.glassTower);
    podLow.position.y = h * 0.52;
    const podBand1 = new THREE.Mesh(new THREE.CylinderGeometry(r * 0.92, r * 0.92, h * 0.032, 18), mats.cyanAccent);
    podBand1.position.y = h * 0.565;
    const podMid = new THREE.Mesh(new THREE.CylinderGeometry(r * 0.88, r * 0.94, h * 0.06, 18), mats.glassTower);
    podMid.position.y = h * 0.605;
    const podBand2 = new THREE.Mesh(new THREE.CylinderGeometry(r * 0.82, r * 0.82, h * 0.028, 18), mats.warmGlow);
    podBand2.position.y = h * 0.642;
    const podTop = new THREE.Mesh(new THREE.CylinderGeometry(r * 0.34, r * 0.76, h * 0.07, 18), mats.steelBridge);
    podTop.position.y = h * 0.685;
    const spire = new THREE.Mesh(new THREE.CylinderGeometry(1.1, r * 0.24, h * 0.32, 12), mats.cyanAccent);
    spire.position.y = h * 0.86;
    group.add(plinth, lowerShaft, podLow, podBand1, podMid, podBand2, podTop, spire);
  } else if (archetype === 'atakule') {
    // Ankara Atakule: slender travertine shaft, glowing revolving saucer & dome cupola
    const podium = new THREE.Mesh(new THREE.CylinderGeometry(r * 1.1, r * 1.25, h * 0.1, 16), mats.stoneTrim);
    podium.position.y = h * 0.05;
    const shaft = new THREE.Mesh(new THREE.CylinderGeometry(r * 0.36, r * 0.44, h * 0.64, 16), mats.stone);
    shaft.position.y = h * 0.4;
    const neck = new THREE.Mesh(new THREE.CylinderGeometry(r * 0.92, r * 0.45, h * 0.07, 18), mats.stoneTrim);
    neck.position.y = h * 0.72;
    const saucer = new THREE.Mesh(new THREE.CylinderGeometry(r * 1.22, r * 1.05, h * 0.075, 20), mats.warmGlow);
    saucer.position.y = h * 0.785;
    const cupola = new THREE.Mesh(
      new THREE.SphereGeometry(r * 0.94, 18, 12, 0, Math.PI * 2, 0, Math.PI * 0.55),
      mats.glassTower,
    );
    cupola.position.y = h * 0.815;
    const mast = new THREE.Mesh(new THREE.CylinderGeometry(0.8, 1.8, h * 0.22, 8), mats.cyanAccent);
    mast.position.y = h * 1.0;
    group.add(podium, shaft, neck, saucer, cupola, mast);
  } else if (archetype === 'anitkabir') {
    // Monumental ceremonial stepped plinth + colonnaded Hall of Honor (Seref Holu)
    const plaza = new THREE.Mesh(new THREE.BoxGeometry(r * 3.8, h * 0.14, r * 2.8), mats.stoneTrim);
    plaza.position.y = h * 0.07;
    const steps = new THREE.Mesh(new THREE.BoxGeometry(r * 3.2, h * 0.16, r * 2.2), mats.stone);
    steps.position.y = h * 0.22;
    const core = new THREE.Mesh(new THREE.BoxGeometry(r * 2.35, h * 0.48, r * 1.45), mats.stoneTrim);
    core.position.y = h * 0.54;
    const warmInner = new THREE.Mesh(new THREE.BoxGeometry(r * 2.45, h * 0.36, r * 1.52), mats.warmGlow);
    warmInner.position.y = h * 0.52;
    const cornice = new THREE.Mesh(new THREE.BoxGeometry(r * 2.95, h * 0.14, r * 1.98), mats.stone);
    cornice.position.y = h * 0.84;
    const frieze = new THREE.Mesh(new THREE.BoxGeometry(r * 3.02, h * 0.045, r * 2.04), mats.warmGlow);
    frieze.position.y = h * 0.78;
    group.add(plaza, steps, core, warmInner, cornice, frieze);

    // Colonnade perimeter pillars
    const colGeo = new THREE.BoxGeometry(r * 0.16, h * 0.48, r * 0.16);
    for (let i = -3; i <= 3; i += 1) {
      const cx = i * (r * 0.42);
      const pFront = new THREE.Mesh(colGeo, mats.stone);
      pFront.position.set(cx, h * 0.54, r * 0.88);
      const pBack = new THREE.Mesh(colGeo, mats.stone);
      pBack.position.set(cx, h * 0.54, -r * 0.88);
      group.add(pFront, pBack);
    }
    for (let j = -1; j <= 1; j += 1) {
      const cz = j * (r * 0.46);
      const pLeft = new THREE.Mesh(colGeo, mats.stone);
      pLeft.position.set(-r * 1.32, h * 0.54, cz);
      const pRight = new THREE.Mesh(colGeo, mats.stone);
      pRight.position.set(r * 1.32, h * 0.54, cz);
      group.add(pLeft, pRight);
    }
  } else if (archetype === 'mosque' || archetype === 'mosque_6') {
    // Imperial Ottoman mosque: raised terraced plinth (clears OSM footprint), grand dome, semi-domes & 4/6 minarets
    const courtyard = new THREE.Mesh(new THREE.BoxGeometry(r * 3.05, h * 0.2, r * 3.05), mats.stoneTrim);
    courtyard.position.y = h * 0.1 + 1.5;
    const hall = new THREE.Mesh(new THREE.BoxGeometry(r * 2.25, h * 0.38, r * 2.25), mats.stone);
    hall.position.y = h * 0.34 + 1.5;
    const drum = new THREE.Mesh(new THREE.CylinderGeometry(r * 0.96, r * 1.0, h * 0.12, 20), mats.warmGlow);
    drum.position.y = h * 0.56 + 1.5;
    const mainDome = new THREE.Mesh(
      new THREE.SphereGeometry(r * 1.0, 22, 14, 0, Math.PI * 2, 0, Math.PI * 0.52),
      mats.domeLead,
    );
    mainDome.position.y = h * 0.6 + 1.5;
    const domeFinial = new THREE.Mesh(new THREE.CylinderGeometry(0.5, 1.0, h * 0.14, 8), mats.warmGlow);
    domeFinial.position.y = h * 0.96 + 1.5;
    group.add(courtyard, hall, drum, mainDome, domeFinial);

    // 4 cascading semi-domes
    const semiDirs: [number, number][] = [
      [r * 0.78, 0],
      [-r * 0.78, 0],
      [0, r * 0.78],
      [0, -r * 0.78],
    ];
    for (const [sx, sz] of semiDirs) {
      const sd = new THREE.Mesh(
        new THREE.SphereGeometry(r * 0.52, 14, 10, 0, Math.PI * 2, 0, Math.PI * 0.5),
        mats.domeLead,
      );
      sd.position.set(sx, h * 0.45, sz);
      group.add(sd);
    }

    // 4 or 6 slender minarets with glowing balconies (serefe) and conical lead spires
    const minaretCoords: [number, number][] = [
      [-r * 1.28, -r * 1.28],
      [r * 1.28, -r * 1.28],
      [-r * 1.28, r * 1.28],
      [r * 1.28, r * 1.28],
    ];
    if (archetype === 'mosque_6') {
      minaretCoords.push([-r * 1.38, 0], [r * 1.38, 0]);
    }
    for (const [mx, mz] of minaretCoords) {
      const shaft = new THREE.Mesh(new THREE.CylinderGeometry(r * 0.085, r * 0.135, h * 0.98, 10), mats.stone);
      shaft.position.set(mx, h * 0.49, mz);
      const balc1 = new THREE.Mesh(new THREE.CylinderGeometry(r * 0.15, r * 0.12, h * 0.045, 10), mats.warmGlow);
      balc1.position.set(mx, h * 0.64, mz);
      const balc2 = new THREE.Mesh(new THREE.CylinderGeometry(r * 0.14, r * 0.11, h * 0.04, 10), mats.warmGlow);
      balc2.position.set(mx, h * 0.84, mz);
      const spire = new THREE.Mesh(new THREE.ConeGeometry(r * 0.095, h * 0.24, 10), mats.copperRoof);
      spire.position.set(mx, h * 1.09, mz);
      group.add(shaft, balc1, balc2, spire);
    }
  } else if (archetype === 'bridge' || archetype === 'bridge_aframe') {
    // Full Bosphorus suspension / cable-stayed bridge with illuminated deck, twin pylons & cables
    const span = Math.max(960, lm.span_m ?? 1540);
    const pylonH = Math.max(155, h);
    const deckY = 64;
    const deckW = 36;
    const pylonX = span * 0.34;

    // Roadway deck + illuminated side rails
    const deck = new THREE.Mesh(new THREE.BoxGeometry(span, 7, deckW), mats.deckRoad);
    deck.position.y = deckY;
    const edgeL = new THREE.Mesh(new THREE.BoxGeometry(span, 3.5, 3), mats.cyanAccent);
    edgeL.position.set(0, deckY + 2, -deckW / 2);
    const edgeR = new THREE.Mesh(new THREE.BoxGeometry(span, 3.5, 3), mats.cyanAccent);
    edgeR.position.set(0, deckY + 2, deckW / 2);
    group.add(deck, edgeL, edgeR);

    for (const dir of [-1, 1]) {
      const px = dir * pylonX;
      if (archetype === 'bridge_aframe') {
        // YSS-style towering A-frame pylons
        const legL = new THREE.Mesh(new THREE.BoxGeometry(14, pylonH * 1.02, 12), mats.steelBridge);
        legL.position.set(px, pylonH * 0.5, -deckW * 0.32);
        legL.rotation.x = 0.075;
        const legR = new THREE.Mesh(new THREE.BoxGeometry(14, pylonH * 1.02, 12), mats.steelBridge);
        legR.position.set(px, pylonH * 0.5, deckW * 0.32);
        legR.rotation.x = -0.075;
        const cap = new THREE.Mesh(new THREE.BoxGeometry(16, 14, 18), mats.warmGlow);
        cap.position.set(px, pylonH * 0.99, 0);
        const midBeam = new THREE.Mesh(new THREE.BoxGeometry(10, 9, deckW * 0.85), mats.steelBridge);
        midBeam.position.set(px, deckY - 6, 0);
        group.add(legL, legR, cap, midBeam);
      } else {
        // 15 Temmuz / FSM twin H-frame steel pylons with 3 cross-beams & warm top beacons
        const legL = new THREE.Mesh(new THREE.BoxGeometry(11, pylonH, 11), mats.steelBridge);
        legL.position.set(px, pylonH * 0.5, -deckW * 0.56);
        const legR = new THREE.Mesh(new THREE.BoxGeometry(11, pylonH, 11), mats.steelBridge);
        legR.position.set(px, pylonH * 0.5, deckW * 0.56);
        group.add(legL, legR);

        for (const frac of [0.36, 0.68, 0.94]) {
          const cross = new THREE.Mesh(
            new THREE.BoxGeometry(9, 8, deckW * 1.18),
            frac > 0.9 ? mats.warmGlow : mats.steelBridge,
          );
          cross.position.set(px, pylonH * frac, 0);
          group.add(cross);
        }
      }
    }

    // Sweeping catenary main cables + illuminated suspender hangers
    const cablePts = [
      new THREE.Vector3(-span * 0.5, deckY + 4, 0),
      new THREE.Vector3(-pylonX, pylonH * 0.96, 0),
      new THREE.Vector3(0, deckY + 12, 0),
      new THREE.Vector3(pylonX, pylonH * 0.96, 0),
      new THREE.Vector3(span * 0.5, deckY + 4, 0),
    ];
    const curve = new THREE.CatmullRomCurve3(cablePts);
    const cableGeo = new THREE.TubeGeometry(curve, 36, 2.8, 6, false);
    const cableL = new THREE.Mesh(cableGeo, mats.warmGlow);
    cableL.position.z = -deckW * 0.52;
    const cableR = new THREE.Mesh(cableGeo, mats.warmGlow);
    cableR.position.z = deckW * 0.52;
    group.add(cableL, cableR);

    // Vertical suspender cables between pylons
    const suspenderCount = 14;
    for (let i = 1; i < suspenderCount; i += 1) {
      const t = 0.22 + (i / suspenderCount) * 0.56;
      const pt = curve.getPoint(t);
      const hangerH = Math.max(4, pt.y - deckY);
      const hangerGeo = new THREE.CylinderGeometry(0.9, 0.9, hangerH, 4);
      const hL = new THREE.Mesh(hangerGeo, mats.cyanAccent);
      hL.position.set(pt.x, deckY + hangerH / 2, -deckW * 0.52);
      const hR = new THREE.Mesh(hangerGeo, mats.cyanAccent);
      hR.position.set(pt.x, deckY + hangerH / 2, deckW * 0.52);
      group.add(hL, hR);
    }
  } else if (archetype === 'maidens_tower') {
    // Maiden's Tower (Kiz Kulesi): rocky Bosphorus islet, stone walls, lantern tower & Ottoman spire
    const islet = new THREE.Mesh(new THREE.CylinderGeometry(r * 1.9, r * 2.25, 6, 14), mats.stoneTrim);
    islet.position.y = 3;
    const wallBase = new THREE.Mesh(new THREE.BoxGeometry(r * 2.1, h * 0.28, r * 1.65), mats.stone);
    wallBase.position.y = h * 0.14 + 5;
    const tower = new THREE.Mesh(new THREE.BoxGeometry(r * 0.95, h * 0.62, r * 0.95), mats.stone);
    tower.position.y = h * 0.36 + 5;
    const lantern = new THREE.Mesh(new THREE.CylinderGeometry(r * 0.44, r * 0.46, h * 0.14, 12), mats.warmGlow);
    lantern.position.y = h * 0.72 + 5;
    const spire = new THREE.Mesh(new THREE.ConeGeometry(r * 0.48, h * 0.28, 12), mats.copperRoof);
    spire.position.y = h * 0.91 + 5;
    const tip = new THREE.Mesh(new THREE.CylinderGeometry(0.4, 0.8, h * 0.1, 6), mats.warmGlow);
    tip.position.y = h * 1.07 + 5;
    group.add(islet, wallBase, tower, lantern, spire, tip);
  } else {
    // Sleek stepped architectural glass skyscraper with glowing sky-lobby & spire crown
    const lower = new THREE.Mesh(new THREE.BoxGeometry(r * 1.55, h * 0.52, r * 1.55), mats.glassTower);
    lower.position.y = h * 0.26;
    const skyLobby = new THREE.Mesh(new THREE.BoxGeometry(r * 1.6, h * 0.035, r * 1.6), mats.cyanAccent);
    skyLobby.position.y = h * 0.53;
    const upper = new THREE.Mesh(new THREE.BoxGeometry(r * 1.15, h * 0.36, r * 1.15), mats.glassTower);
    upper.position.y = h * 0.72;
    const crown = new THREE.Mesh(new THREE.BoxGeometry(r * 1.2, h * 0.04, r * 1.2), mats.warmGlow);
    crown.position.y = h * 0.92;
    const antenna = new THREE.Mesh(new THREE.CylinderGeometry(0.6, 1.4, h * 0.16, 8), mats.cyanAccent);
    antenna.position.y = h * 1.02;
    group.add(lower, skyLobby, upper, crown, antenna);
  }

  // Never let Three.js frustum culling falsely drop meshes under MapLibre's custom matrix
  group.traverse((obj) => {
    obj.frustumCulled = false;
  });

  return group;
}

export class IconicLandmarks3DLayer implements CustomLayerInterface {
  id = 'iconic-landmarks-3d';
  type = 'custom' as const;
  renderingMode = '3d' as const;

  private map: maplibregl.Map | null = null;
  private camera = new THREE.Camera();
  private scene = new THREE.Scene();
  private renderer: THREE.WebGLRenderer | null = null;
  private landmarks: SkylineLandmark[] = [];
  private theme: MapThemeMode = 'night';
  private visible = true;
  private originMerc: maplibregl.MercatorCoordinate | null = null;
  private originScale = 1;
  private rootGroup = new THREE.Group();
  private hemiLight: THREE.HemisphereLight | null = null;
  private keyLight: THREE.DirectionalLight | null = null;
  private rimLight: THREE.DirectionalLight | null = null;

  constructor(landmarks: SkylineLandmark[], theme: MapThemeMode, visible: boolean) {
    this.landmarks = landmarks;
    this.theme = theme;
    this.visible = visible;
  }

  onAdd(map: maplibregl.Map, gl: WebGLRenderingContext): void {
    this.map = map;
    this.camera.matrixAutoUpdate = false;

    this.hemiLight = new THREE.HemisphereLight(0xdbeafe, 0x1e293b, 1.25);
    this.keyLight = new THREE.DirectionalLight(0xfff7ed, 1.35);
    this.keyLight.position.set(160, -140, 280);
    this.rimLight = new THREE.DirectionalLight(0x7dd3fc, 0.72);
    this.rimLight.position.set(-180, 190, 160);

    this.scene.add(this.hemiLight, this.keyLight, this.rimLight, this.rootGroup);
    this.syncLights();

    this.renderer = new THREE.WebGLRenderer({
      canvas: map.getCanvas(),
      context: gl,
      antialias: true,
    });
    this.renderer.autoClear = false;
    this.rebuildMeshes();
  }

  update(landmarks: SkylineLandmark[], theme: MapThemeMode, visible: boolean): void {
    const changed = this.landmarks !== landmarks || this.theme !== theme;
    this.landmarks = landmarks;
    this.theme = theme;
    this.visible = visible;
    if (changed && this.renderer) {
      this.syncLights();
      this.rebuildMeshes();
    }
    this.map?.triggerRepaint();
  }

  private syncLights(): void {
    if (!this.hemiLight || !this.keyLight || !this.rimLight) return;
    if (this.theme === 'day') {
      this.hemiLight.color.setHex(0xf8fafc);
      this.hemiLight.groundColor.setHex(0x64748b);
      this.hemiLight.intensity = 1.45;
      this.keyLight.color.setHex(0xffffff);
      this.keyLight.intensity = 1.4;
      this.rimLight.color.setHex(0xbae6fd);
      this.rimLight.intensity = 0.55;
    } else if (this.theme === 'sunset') {
      this.hemiLight.color.setHex(0xfed7aa);
      this.hemiLight.groundColor.setHex(0x312e81);
      this.hemiLight.intensity = 1.25;
      this.keyLight.color.setHex(0xfdba74);
      this.keyLight.intensity = 1.5;
      this.rimLight.color.setHex(0x93c5fd);
      this.rimLight.intensity = 0.65;
    } else {
      this.hemiLight.color.setHex(0xcfe8ff);
      this.hemiLight.groundColor.setHex(0x0f172a);
      this.hemiLight.intensity = 1.15;
      this.keyLight.color.setHex(0xfef3c7);
      this.keyLight.intensity = 1.15;
      this.rimLight.color.setHex(0x38bdf8);
      this.rimLight.intensity = 0.85;
    }
  }

  private disposeRootChildren(): void {
    this.rootGroup.traverse((obj) => {
      if (obj instanceof THREE.Mesh) {
        obj.geometry.dispose();
      }
    });
    while (this.rootGroup.children.length > 0) {
      this.rootGroup.remove(this.rootGroup.children[0]);
    }
  }

  private rebuildMeshes(): void {
    this.disposeRootChildren();

    const heroItems = this.landmarks.filter(
      (lm) => lm.iconic || lm.landmark || Boolean(lm.archetype),
    );
    if (heroItems.length === 0) {
      this.originMerc = null;
      return;
    }

    const first = heroItems[0];
    this.originMerc = maplibregl.MercatorCoordinate.fromLngLat([first.lng, first.lat], 0);
    this.originScale = this.originMerc.meterInMercatorCoordinateUnits();
    const mats = createLandmarkMaterials(this.theme);

    for (const lm of heroItems) {
      const merc = maplibregl.MercatorCoordinate.fromLngLat([lm.lng, lm.lat], 0);
      const dx = (merc.x - this.originMerc.x) / this.originScale;
      const dy = -(merc.y - this.originMerc.y) / this.originScale;
      const archetype = classifyArchetype(lm);

      const wrapper = new THREE.Group();
      const modelGroup = buildArchetypeGroup(archetype, lm, mats);
      if (typeof lm.bearing === 'number' && Number.isFinite(lm.bearing)) {
        modelGroup.rotation.y = (-lm.bearing * Math.PI) / 180;
      }

      // MapLibre Mercator uses Z=up; rotating the Y-up model by +PI/2 around X aligns local Y -> +Z up
      wrapper.rotation.x = Math.PI / 2;
      wrapper.position.set(dx, dy, 0);
      wrapper.add(modelGroup);
      this.rootGroup.add(wrapper);
    }
  }

  render(
    gl: WebGLRenderingContext | WebGL2RenderingContext,
    options: CustomRenderMethodInput,
  ): void {
    if (!this.visible || !this.renderer || !this.originMerc) return;
    if (this.map && this.map.getZoom() < 9.5) return;

    const rawMatrix =
      options.defaultProjectionData?.mainMatrix ?? options.modelViewProjectionMatrix;
    if (!rawMatrix) return;

    const m = new THREE.Matrix4().fromArray(Array.from(rawMatrix));
    const l = new THREE.Matrix4()
      .makeTranslation(this.originMerc.x, this.originMerc.y, this.originMerc.z)
      .scale(new THREE.Vector3(this.originScale, -this.originScale, this.originScale));

    try {
      this.camera.projectionMatrix.copy(m).multiply(l);
      this.camera.projectionMatrixInverse.copy(this.camera.projectionMatrix).invert();

      this.renderer.resetState();
      this.renderer.setViewport(0, 0, gl.drawingBufferWidth, gl.drawingBufferHeight);
      this.renderer.render(this.scene, this.camera);
      this.renderer.resetState();
      if ('bindVertexArray' in gl && typeof gl.bindVertexArray === 'function') {
        gl.bindVertexArray(null);
      }
    } catch {
      // Guard against transient WebGL context loss
    }
  }

  onRemove(): void {
    this.disposeRootChildren();
    this.renderer = null;
    this.map = null;
  }
}

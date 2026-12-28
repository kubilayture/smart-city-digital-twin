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
  | 'camlica'
  | 'maidens_tower'
  | 'mosque'
  | 'anitkabir'
  | 'atakule'
  | 'skyscraper';

function classifyArchetype(lm: SkylineLandmark): MeshArchetype {
  const n = (lm.name || '').toLowerCase();
  if (n.includes('galata')) return 'galata';
  if (n.includes('köprü') || n.includes('kopru') || n.includes('bridge')) return 'bridge';
  if (n.includes('çamlıca') || n.includes('camlica')) return 'camlica';
  if (n.includes('kız kulesi') || n.includes('kiz kulesi')) return 'maidens_tower';
  if (n.includes('ayasofya') || n.includes('sultanahmet') || n.includes('süleymaniye') || n.includes('cami')) {
    return 'mosque';
  }
  if (n.includes('anıtkabir') || n.includes('anitkabir')) return 'anitkabir';
  if (n.includes('atakule')) return 'atakule';
  return 'skyscraper';
}

function buildArchetypeGroup(
  archetype: MeshArchetype,
  heightM: number,
  radiusM: number,
  theme: MapThemeMode,
): THREE.Group {
  const group = new THREE.Group();
  const isNight = theme === 'night';
  const emissiveBoost = isNight ? 0.55 : theme === 'sunset' ? 0.35 : 0.1;

  const stoneMat = new THREE.MeshStandardMaterial({
    color: theme === 'day' ? 0xd6cbb8 : 0x9c8e7a,
    roughness: 0.72,
    metalness: 0.1,
    emissive: 0x3b2f20,
    emissiveIntensity: emissiveBoost * 0.4,
  });
  const glassMat = new THREE.MeshStandardMaterial({
    color: theme === 'day' ? 0x60a5fa : 0x38bdf8,
    roughness: 0.22,
    metalness: 0.72,
    emissive: 0x0ea5e9,
    emissiveIntensity: emissiveBoost,
  });
  const roofMat = new THREE.MeshStandardMaterial({
    color: 0x334155,
    roughness: 0.5,
    metalness: 0.35,
  });
  const goldGlowMat = new THREE.MeshStandardMaterial({
    color: 0xfde68a,
    emissive: 0xf59e0b,
    emissiveIntensity: isNight ? 1.15 : 0.45,
    roughness: 0.3,
    metalness: 0.6,
  });

  const h = Math.max(35, heightM);
  const r = Math.max(12, radiusM * 0.45);

  if (archetype === 'galata') {
    const shaft = new THREE.Mesh(new THREE.CylinderGeometry(r * 0.85, r, h * 0.72, 16), stoneMat);
    shaft.position.y = h * 0.36;
    const gallery = new THREE.Mesh(new THREE.CylinderGeometry(r * 1.1, r * 1.0, h * 0.08, 16), goldGlowMat);
    gallery.position.y = h * 0.72;
    const cone = new THREE.Mesh(new THREE.ConeGeometry(r * 0.98, h * 0.28, 16), roofMat);
    cone.position.y = h * 0.88;
    group.add(shaft, gallery, cone);
  } else if (archetype === 'camlica') {
    const base = new THREE.Mesh(new THREE.CylinderGeometry(r * 0.38, r * 0.65, h * 0.62, 14), glassMat);
    base.position.y = h * 0.31;
    const pod = new THREE.Mesh(new THREE.CylinderGeometry(r * 0.78, r * 0.68, h * 0.14, 14), goldGlowMat);
    pod.position.y = h * 0.64;
    const spire = new THREE.Mesh(new THREE.CylinderGeometry(r * 0.08, r * 0.22, h * 0.38, 10), glassMat);
    spire.position.y = h * 0.88;
    group.add(base, pod, spire);
  } else if (archetype === 'atakule') {
    const shaft = new THREE.Mesh(new THREE.CylinderGeometry(r * 0.38, r * 0.46, h * 0.72, 14), stoneMat);
    shaft.position.y = h * 0.36;
    const saucer = new THREE.Mesh(new THREE.CylinderGeometry(r * 1.1, r * 0.85, h * 0.12, 16), goldGlowMat);
    saucer.position.y = h * 0.74;
    const dome = new THREE.Mesh(new THREE.SphereGeometry(r * 0.82, 14, 10), glassMat);
    dome.position.y = h * 0.82;
    const needle = new THREE.Mesh(new THREE.CylinderGeometry(r * 0.07, r * 0.14, h * 0.22, 8), goldGlowMat);
    needle.position.y = h * 0.96;
    group.add(shaft, saucer, dome, needle);
  } else if (archetype === 'anitkabir') {
    const plinth = new THREE.Mesh(new THREE.BoxGeometry(r * 3.8, h * 0.32, r * 2.6), stoneMat);
    plinth.position.y = h * 0.16;
    const hall = new THREE.Mesh(new THREE.BoxGeometry(r * 3.0, h * 0.52, r * 1.9), stoneMat);
    hall.position.y = h * 0.56;
    const frieze = new THREE.Mesh(new THREE.BoxGeometry(r * 3.2, h * 0.12, r * 2.05), goldGlowMat);
    frieze.position.y = h * 0.86;
    group.add(plinth, hall, frieze);
  } else if (archetype === 'mosque') {
    const hall = new THREE.Mesh(new THREE.BoxGeometry(r * 2.2, h * 0.42, r * 2.2), stoneMat);
    hall.position.y = h * 0.21;
    const dome = new THREE.Mesh(new THREE.SphereGeometry(r * 1.15, 16, 12, 0, Math.PI * 2, 0, Math.PI * 0.55), roofMat);
    dome.position.y = h * 0.4;
    group.add(hall, dome);
    const offsets: [number, number][] = [
      [-r * 1.35, -r * 1.35],
      [r * 1.35, -r * 1.35],
      [-r * 1.35, r * 1.35],
      [r * 1.35, r * 1.35],
    ];
    for (const [ox, oz] of offsets) {
      const min = new THREE.Mesh(new THREE.CylinderGeometry(r * 0.12, r * 0.18, h * 1.05, 8), stoneMat);
      min.position.set(ox, h * 0.525, oz);
      group.add(min);
    }
  } else if (archetype === 'bridge') {
    const span = Math.max(420, r * 16);
    const pylonH = Math.max(145, h * 1.25);
    const deck = new THREE.Mesh(new THREE.BoxGeometry(span, 8, 28), glassMat);
    deck.position.y = 58;
    group.add(deck);
    for (const dir of [-1, 1]) {
      const px = dir * span * 0.26;
      const legL = new THREE.Mesh(new THREE.BoxGeometry(10, pylonH, 10), goldGlowMat);
      legL.position.set(px, pylonH / 2, -13);
      const legR = new THREE.Mesh(new THREE.BoxGeometry(10, pylonH, 10), goldGlowMat);
      legR.position.set(px, pylonH / 2, 13);
      const cross = new THREE.Mesh(new THREE.BoxGeometry(8, 8, 30), goldGlowMat);
      cross.position.set(px, pylonH * 0.88, 0);
      group.add(legL, legR, cross);
    }
    // Sweeping catenary main cables
    const cablePts = [
      new THREE.Vector3(-span * 0.48, 60, 0),
      new THREE.Vector3(-span * 0.26, pylonH * 0.94, 0),
      new THREE.Vector3(0, 68, 0),
      new THREE.Vector3(span * 0.26, pylonH * 0.94, 0),
      new THREE.Vector3(span * 0.48, 60, 0),
    ];
    const curve = new THREE.CatmullRomCurve3(cablePts);
    const cableGeo = new THREE.TubeGeometry(curve, 24, 2.2, 6, false);
    const cableL = new THREE.Mesh(cableGeo, goldGlowMat);
    cableL.position.z = -12;
    const cableR = new THREE.Mesh(cableGeo, goldGlowMat);
    cableR.position.z = 12;
    group.add(cableL, cableR);
  } else if (archetype === 'maidens_tower') {
    const island = new THREE.Mesh(new THREE.CylinderGeometry(r * 1.6, r * 1.8, 8, 10), stoneMat);
    island.position.y = 4;
    const tower = new THREE.Mesh(new THREE.BoxGeometry(r * 0.95, h * 0.72, r * 0.95), stoneMat);
    tower.position.y = h * 0.36 + 6;
    const cap = new THREE.Mesh(new THREE.ConeGeometry(r * 0.72, h * 0.26, 8), goldGlowMat);
    cap.position.y = h * 0.85 + 6;
    group.add(island, tower, cap);
  } else {
    // Stepped tapered architectural skyscraper with glowing crown
    const lower = new THREE.Mesh(new THREE.BoxGeometry(r * 1.6, h * 0.55, r * 1.6), glassMat);
    lower.position.y = h * 0.275;
    const upper = new THREE.Mesh(new THREE.BoxGeometry(r * 1.15, h * 0.4, r * 1.15), glassMat);
    upper.position.y = h * 0.75;
    const crown = new THREE.Mesh(new THREE.BoxGeometry(r * 1.2, 4, r * 1.2), goldGlowMat);
    crown.position.y = h * 0.96;
    group.add(lower, upper, crown);
  }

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

  constructor(landmarks: SkylineLandmark[], theme: MapThemeMode, visible: boolean) {
    this.landmarks = landmarks;
    this.theme = theme;
    this.visible = visible;
  }

  onAdd(map: maplibregl.Map, gl: WebGLRenderingContext): void {
    this.map = map;
    this.scene.add(new THREE.AmbientLight(0xdbeafe, 0.95));
    const dir = new THREE.DirectionalLight(0xffffff, 1.15);
    dir.position.set(80, 220, 110);
    this.scene.add(dir);
    this.scene.add(this.rootGroup);

    this.renderer = new THREE.WebGLRenderer({
      canvas: map.getCanvas(),
      context: gl,
      antialias: true,
    });
    this.renderer.autoClear = false;
    this.rebuildMeshes();
  }

  update(landmarks: SkylineLandmark[], theme: MapThemeMode, visible: boolean): void {
    const changed =
      this.landmarks !== landmarks || this.theme !== theme;
    this.landmarks = landmarks;
    this.theme = theme;
    this.visible = visible;
    if (changed && this.renderer) {
      this.rebuildMeshes();
    }
    this.map?.triggerRepaint();
  }

  private rebuildMeshes(): void {
    while (this.rootGroup.children.length > 0) {
      this.rootGroup.remove(this.rootGroup.children[0]);
    }
    const heroItems = this.landmarks.filter((lm) => lm.landmark || (lm.height ?? lm.height_m ?? 0) >= 120);
    if (heroItems.length === 0) {
      this.originMerc = null;
      return;
    }

    const first = heroItems[0];
    this.originMerc = maplibregl.MercatorCoordinate.fromLngLat([first.lng, first.lat], 0);
    this.originScale = this.originMerc.meterInMercatorCoordinateUnits();

    for (const lm of heroItems) {
      const merc = maplibregl.MercatorCoordinate.fromLngLat([lm.lng, lm.lat], 0);
      const dx = (merc.x - this.originMerc.x) / this.originScale;
      const dy = -(merc.y - this.originMerc.y) / this.originScale;
      const archetype = classifyArchetype(lm);
      const h = lm.height ?? lm.height_m ?? 110;
      const r = lm.radius ?? lm.radius_m ?? 28;
      const meshGroup = buildArchetypeGroup(archetype, h, r, this.theme);
      // MapLibre mercator: X=east, Y=south, Z=up; Three.js local group has Y=up -> rotateX(+PI/2)
      meshGroup.rotation.x = Math.PI / 2;
      meshGroup.position.set(dx, dy, 0);
      this.rootGroup.add(meshGroup);
    }
  }

  render(
    _gl: WebGLRenderingContext | WebGL2RenderingContext,
    options: CustomRenderMethodInput,
  ): void {
    if (!this.visible || !this.renderer || !this.originMerc) return;
    if (this.map && this.map.getZoom() < 10.0) return;

    const rawMatrix =
      options.defaultProjectionData?.mainMatrix ?? options.modelViewProjectionMatrix;
    if (!rawMatrix) return;

    const m = new THREE.Matrix4().fromArray(Array.from(rawMatrix));
    const l = new THREE.Matrix4()
      .makeTranslation(this.originMerc.x, this.originMerc.y, this.originMerc.z)
      .scale(new THREE.Vector3(this.originScale, -this.originScale, this.originScale));

    try {
      this.camera.projectionMatrix = m.multiply(l);
      this.renderer.resetState();
      this.renderer.render(this.scene, this.camera);
    } catch {
      // Guard against transient WebGL context loss
    }
  }

  onRemove(): void {
    this.rootGroup.clear();
    this.renderer = null;
    this.map = null;
  }
}

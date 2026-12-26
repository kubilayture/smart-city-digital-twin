import {
  ArcLayer,
  ColumnLayer,
  ScatterplotLayer,
  TextLayer,
} from '@deck.gl/layers';
import type { Layer, PickingInfo } from '@deck.gl/core';
import type { ViewportLod } from '../../lib/viewportLod';
import type {
  AffectedHotspot,
  CascadeLink,
  CascadeStatusResponse,
  CrisisHoverTarget,
} from './types';
import {
  getCrisisDomainMeta,
  isFiniteCoord,
  safeNum,
} from './utils';

export const CRISIS_LOOP_LENGTH = 120;

interface CrisisDynamicCacheEntry {
  hotspots: AffectedHotspot[];
}

const crisisDynamicCache = new WeakMap<CascadeStatusResponse, CrisisDynamicCacheEntry>();

function getCrisisDynamicCached(status: CascadeStatusResponse): CrisisDynamicCacheEntry {
  let entry = crisisDynamicCache.get(status);
  if (!entry) {
    entry = {
      hotspots: (status.affected_hotspots ?? []).filter((h) =>
        isFiniteCoord(h.lng, h.lat),
      ),
    };
    crisisDynamicCache.set(status, entry);
  }
  return entry;
}

function getSeverityRank(severity?: string): number {
  const sev = String(severity ?? 'medium').toLowerCase();
  if (sev === 'critical') return 4;
  if (sev === 'high') return 3;
  if (sev === 'elevated' || sev === 'medium') return 2;
  return 1;
}

function getHotspotColumnHeight(hotspot: AffectedHotspot): number {
  const sev = String(hotspot.severity ?? 'medium').toLowerCase();
  const baseBySeverity =
    sev === 'critical' ? 620 : sev === 'high' ? 460 : sev === 'elevated' || sev === 'medium' ? 320 : 210;
  const radiusBoost = Math.min(340, Math.sqrt(Math.max(100, safeNum(hotspot.radius_m, 350))) * 7.5);
  return Math.min(980, Math.max(190, baseBySeverity + radiusBoost));
}

function getClampedHotspotRadius(hotspot: AffectedHotspot): number {
  return Math.max(140, Math.min(2400, safeNum(hotspot.radius_m, 420)));
}

export interface CrisisLayerCallbacks {
  onHover: (target: CrisisHoverTarget | null, info: PickingInfo) => void;
  onSelectHotspot: (hotspot: AffectedHotspot) => void;
  onSelectLink: (link: CascadeLink) => void;
}

export interface CrisisStaticLayerParams {
  status?: CascadeStatusResponse;
  selectedStepIndex: number | null;
  showCascadeArcs: boolean;
  showHotspots: boolean;
  lod?: ViewportLod;
  callbacks: CrisisLayerCallbacks;
}

export interface CrisisStaticLayerBundle {
  hotspotLayers: Layer[];
  arcLayers: Layer[];
  overLayers: Layer[];
}

/**
 * Builds stable GPU layers for Phase 6 Cross-Module Crisis Command mode.
 */
export function buildCrisisStaticLayers({
  status,
  selectedStepIndex,
  showCascadeArcs,
  showHotspots,
  lod = 2,
  callbacks,
}: CrisisStaticLayerParams): CrisisStaticLayerBundle {
  const hotspotLayers: Layer[] = [];
  const arcLayers: Layer[] = [];
  const overLayers: Layer[] = [];

  const hotspots = (status?.affected_hotspots ?? []).filter((h) =>
    isFiniteCoord(h.lng, h.lat),
  );
  const links = (status?.cascade_links ?? []).filter(
    (l) => isFiniteCoord(l.from_lng, l.from_lat) && isFiniteCoord(l.to_lng, l.to_lat),
  );

  // 1. 3D Crisis Impact Pillars + Core Beacons + LOD-capped Domain-Tagged Labels
  if (showHotspots && hotspots.length > 0) {
    hotspotLayers.push(
      new ColumnLayer<AffectedHotspot>({
        id: 'crisis-impact-columns',
        data: hotspots,
        diskResolution: 6,
        radius: 66,
        extruded: true,
        stroked: true,
        filled: true,
        pickable: true,
        elevationScale: 1,
        material: {
          ambient: 0.52,
          diffuse: 0.85,
          shininess: 80,
          specularColor: [255, 228, 230],
        },
        getPosition: (h) => [h.lng, h.lat],
        getElevation: (h) => getHotspotColumnHeight(h),
        getFillColor: (h) => {
          const domMeta = getCrisisDomainMeta(h.domain);
          const isCrit = String(h.severity ?? '').toLowerCase() === 'critical';
          if (isCrit) {
            return [
              Math.min(255, Math.round(domMeta.rgb[0] * 0.55 + 244 * 0.45)),
              Math.round(domMeta.rgb[1] * 0.55 + 63 * 0.45),
              Math.round(domMeta.rgb[2] * 0.55 + 94 * 0.45),
              238,
            ];
          }
          return [domMeta.rgb[0], domMeta.rgb[1], domMeta.rgb[2], 226];
        },
        getLineColor: (h) => {
          const isCrit = String(h.severity ?? '').toLowerCase() === 'critical';
          return isCrit ? [254, 205, 211, 255] : [241, 245, 249, 230];
        },
        lineWidthMinPixels: 1.6,
        transitions: {
          getElevation: 600,
          getFillColor: 400,
        },
        onHover: (info: PickingInfo<AffectedHotspot>) => {
          callbacks.onHover(
            info.object ? { kind: 'crisis-hotspot', hotspot: info.object } : null,
            info,
          );
        },
        onClick: (info: PickingInfo<AffectedHotspot>) => {
          if (info.object) {
            callbacks.onSelectHotspot(info.object);
          }
        },
      }),
    );

    overLayers.push(
      new ScatterplotLayer<AffectedHotspot>({
        id: 'crisis-hotspots-core',
        data: hotspots,
        pickable: true,
        stroked: true,
        filled: true,
        radiusUnits: 'meters',
        radiusMinPixels: 7,
        radiusMaxPixels: 22,
        lineWidthMinPixels: 2.2,
        getPosition: (h) => [h.lng, h.lat, 24],
        getRadius: (h) => Math.max(70, Math.min(180, getClampedHotspotRadius(h) * 0.22)),
        getFillColor: (h) => {
          const domMeta = getCrisisDomainMeta(h.domain);
          return [domMeta.rgb[0], domMeta.rgb[1], domMeta.rgb[2], 145];
        },
        getLineColor: (h) => {
          const isCrit = String(h.severity ?? '').toLowerCase() === 'critical';
          return isCrit ? [255, 228, 230, 255] : [255, 255, 255, 240];
        },
        onHover: (info: PickingInfo<AffectedHotspot>) => {
          callbacks.onHover(
            info.object ? { kind: 'crisis-hotspot', hotspot: info.object } : null,
            info,
          );
        },
        onClick: (info: PickingInfo<AffectedHotspot>) => {
          if (info.object) {
            callbacks.onSelectHotspot(info.object);
          }
        },
      }),
    );

    const labelCap = lod === 0 ? 20 : lod === 1 ? 45 : hotspots.length;
    const labeledHotspots =
      lod < 2
        ? [...hotspots]
            .sort((a, b) => getSeverityRank(b.severity) - getSeverityRank(a.severity))
            .slice(0, labelCap)
        : hotspots;

    overLayers.push(
      new TextLayer<AffectedHotspot>({
        id: 'crisis-hotspots-labels',
        data: labeledHotspots,
        pickable: false,
        getPosition: (h) => [h.lng, h.lat, getHotspotColumnHeight(h) + 64],
        getText: (h) => {
          const domMeta = getCrisisDomainMeta(h.domain);
          return `${domMeta.tag} ${h.label}`;
        },
        getSize: 11.5,
        sizeUnits: 'pixels',
        getPixelOffset: [0, -16],
        getColor: (h) => {
          const domMeta = getCrisisDomainMeta(h.domain);
          return [
            Math.min(255, domMeta.rgb[0] + 60),
            Math.min(255, domMeta.rgb[1] + 60),
            Math.min(255, domMeta.rgb[2] + 60),
            255,
          ];
        },
        outlineColor: [6, 10, 22, 250],
        outlineWidth: 4,
        fontFamily: 'Inter, sans-serif',
        fontWeight: 700,
        billboard: true,
        characterSet: 'auto',
      }),
    );
  }

  // 2. 3D Glowing Cross-Module Cascade Arcs (from_domain -> to_domain)
  if (showCascadeArcs && links.length > 0) {
    arcLayers.push(
      new ArcLayer<CascadeLink>({
        id: 'crisis-cascade-arcs',
        data: links,
        pickable: true,
        greatCircle: false,
        getSourcePosition: (l) => [l.from_lng, l.from_lat, 175],
        getTargetPosition: (l) => [l.to_lng, l.to_lat, 175],
        getSourceColor: (l) => {
          const fromMeta = getCrisisDomainMeta(l.from_domain);
          const isSelected =
            selectedStepIndex !== null &&
            (l.step_order === selectedStepIndex || l.step_order === selectedStepIndex + 1);
          return [
            fromMeta.rgb[0],
            fromMeta.rgb[1],
            fromMeta.rgb[2],
            isSelected ? 255 : 235,
          ];
        },
        getTargetColor: (l) => {
          const toMeta = getCrisisDomainMeta(l.to_domain);
          const isSelected =
            selectedStepIndex !== null &&
            (l.step_order === selectedStepIndex || l.step_order === selectedStepIndex + 1);
          return [
            toMeta.rgb[0],
            toMeta.rgb[1],
            toMeta.rgb[2],
            isSelected ? 255 : 240,
          ];
        },
        getWidth: (l) => {
          const isSelected =
            selectedStepIndex !== null &&
            (l.step_order === selectedStepIndex || l.step_order === selectedStepIndex + 1);
          const isCrit = String(l.severity ?? '').toLowerCase() === 'critical';
          if (isSelected) return 10;
          return isCrit ? 7.5 : 5.5;
        },
        getHeight: (l) => {
          const stepBoost = (safeNum(l.step_order, 1) % 3) * 0.14;
          return 0.56 + stepBoost;
        },
        widthMinPixels: 3.5,
        widthMaxPixels: 13,
        updateTriggers: {
          getSourceColor: [selectedStepIndex],
          getTargetColor: [selectedStepIndex],
          getWidth: [selectedStepIndex],
        },
        onHover: (info: PickingInfo<CascadeLink>) => {
          callbacks.onHover(
            info.object ? { kind: 'crisis-cascade-arc', link: info.object } : null,
            info,
          );
        },
        onClick: (info: PickingInfo<CascadeLink>) => {
          if (info.object) {
            callbacks.onSelectLink(info.object);
          }
        },
      }),
    );
  }

  return { hotspotLayers, arcLayers, overLayers };
}

export interface CrisisDynamicLayerParams {
  status?: CascadeStatusResponse;
  showHotspots: boolean;
  pulse: number; // 0..1 sine wave
  lod?: ViewportLod;
}

export interface CrisisDynamicLayerBundle {
  hotspotsWaveLayer: Layer | null;
}

/**
 * Zero-allocation 60 FPS animated shockwave rings around every affected crisis hotspot
 * using WeakMap-cached arrays and GPU shader uniforms (`radiusScale`, `opacity`).
 */
export function buildCrisisDynamicLayers({
  status,
  showHotspots,
  pulse,
}: CrisisDynamicLayerParams): CrisisDynamicLayerBundle {
  let hotspotsWaveLayer: Layer | null = null;

  const cached = status ? getCrisisDynamicCached(status) : null;

  if (showHotspots && cached && cached.hotspots.length > 0) {
    hotspotsWaveLayer = new ScatterplotLayer<AffectedHotspot>({
      id: 'crisis-hotspots-wave',
      data: cached.hotspots,
      pickable: false,
      stroked: true,
      filled: true,
      radiusUnits: 'meters',
      radiusMinPixels: 16,
      radiusMaxPixels: 110,
      lineWidthMinPixels: 2.5,
      radiusScale: 0.48 + pulse * 0.72,
      opacity: 0.22 + (1 - pulse) * 0.78,
      getPosition: (h) => [h.lng, h.lat, 18],
      getRadius: (h) => getClampedHotspotRadius(h),
      getFillColor: (h) => {
        const domMeta = getCrisisDomainMeta(h.domain);
        return [domMeta.rgb[0], domMeta.rgb[1], domMeta.rgb[2], 92];
      },
      getLineColor: (h) => {
        const domMeta = getCrisisDomainMeta(h.domain);
        return [domMeta.rgb[0], domMeta.rgb[1], domMeta.rgb[2], 245];
      },
    });
  }

  return { hotspotsWaveLayer };
}

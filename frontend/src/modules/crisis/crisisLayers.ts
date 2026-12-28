import { ArcLayer, ScatterplotLayer } from '@deck.gl/layers';
import type { Layer, PickingInfo } from '@deck.gl/core';
import type { ViewportLod } from '../../lib/viewportLod';
import {
  create3DColumnLayer,
  createBillboardLabelLayer,
  createPulsingBeaconLayer,
  createWeakCache,
  DEFAULT_LOOP_LENGTH,
} from '../../map/deckPrimitives';
import type {
  AffectedHotspot,
  CascadeLink,
  CascadeStatusResponse,
  CrisisHoverTarget,
} from './types';
import { getCrisisDomainMeta, isFiniteCoord, safeNum } from './utils';

export const CRISIS_LOOP_LENGTH = DEFAULT_LOOP_LENGTH;

const getCrisisDynamicCached = createWeakCache((status: CascadeStatusResponse) => ({
  hotspots: (status.affected_hotspots ?? []).filter((h) => isFiniteCoord(h.lng, h.lat)),
}));

const getSeverityRank = (severity?: string) => {
  const sev = String(severity ?? 'medium').toLowerCase();
  return sev === 'critical' ? 4 : sev === 'high' ? 3 : sev === 'elevated' || sev === 'medium' ? 2 : 1;
};

const getHotspotColumnHeight = (h: AffectedHotspot) => {
  const sev = String(h.severity ?? 'medium').toLowerCase();
  const base =
    sev === 'critical' ? 620 : sev === 'high' ? 460 : sev === 'elevated' || sev === 'medium' ? 320 : 210;
  return Math.min(980, Math.max(190, base + Math.min(340, Math.sqrt(Math.max(100, safeNum(h.radius_m, 350))) * 7.5)));
};

const getClampedHotspotRadius = (h: AffectedHotspot) =>
  Math.max(140, Math.min(2400, safeNum(h.radius_m, 420)));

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

  const hotspots = (status?.affected_hotspots ?? []).filter((h) => isFiniteCoord(h.lng, h.lat));
  const links = (status?.cascade_links ?? []).filter(
    (l) => isFiniteCoord(l.from_lng, l.from_lat) && isFiniteCoord(l.to_lng, l.to_lat),
  );

  if (showHotspots && hotspots.length > 0) {
    const hoverHotspot = (info: PickingInfo<AffectedHotspot>) =>
      callbacks.onHover(info.object ? { kind: 'crisis-hotspot', hotspot: info.object } : null, info);
    const clickHotspot = (info: PickingInfo<AffectedHotspot>) => {
      if (info.object) callbacks.onSelectHotspot(info.object);
    };

    hotspotLayers.push(
      create3DColumnLayer<AffectedHotspot>({
        id: 'crisis-impact-columns',
        data: hotspots,
        radius: 66,
        specularColor: [255, 228, 230],
        elevationTransitionMs: 600,
        getPosition: (h) => [h.lng, h.lat],
        getElevation: getHotspotColumnHeight,
        getFillColor: (h) => {
          const dom = getCrisisDomainMeta(h.domain);
          if (String(h.severity ?? '').toLowerCase() === 'critical') {
            return [
              Math.min(255, Math.round(dom.rgb[0] * 0.55 + 244 * 0.45)),
              Math.round(dom.rgb[1] * 0.55 + 63 * 0.45),
              Math.round(dom.rgb[2] * 0.55 + 94 * 0.45),
              238,
            ];
          }
          return [dom.rgb[0], dom.rgb[1], dom.rgb[2], 226];
        },
        getLineColor: (h) =>
          String(h.severity ?? '').toLowerCase() === 'critical'
            ? [254, 205, 211, 255]
            : [241, 245, 249, 230],
        onHover: hoverHotspot,
        onClick: clickHotspot,
      }),
    );

    const labelCap = lod === 0 ? 20 : lod === 1 ? 45 : hotspots.length;
    const labeledHotspots =
      lod < 2
        ? [...hotspots].sort((a, b) => getSeverityRank(b.severity) - getSeverityRank(a.severity)).slice(0, labelCap)
        : hotspots;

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
          const dom = getCrisisDomainMeta(h.domain);
          return [dom.rgb[0], dom.rgb[1], dom.rgb[2], 145];
        },
        getLineColor: (h) =>
          String(h.severity ?? '').toLowerCase() === 'critical'
            ? [255, 228, 230, 255]
            : [255, 255, 255, 240],
        onHover: hoverHotspot,
        onClick: clickHotspot,
      }),
      createBillboardLabelLayer<AffectedHotspot>({
        id: 'crisis-hotspots-labels',
        data: labeledHotspots,
        size: 11.5,
        outlineWidth: 4,
        getPosition: (h) => [h.lng, h.lat, getHotspotColumnHeight(h) + 64],
        getText: (h) => `${getCrisisDomainMeta(h.domain).tag} ${h.label}`,
        getColor: (h) => {
          const dom = getCrisisDomainMeta(h.domain);
          return [Math.min(255, dom.rgb[0] + 60), Math.min(255, dom.rgb[1] + 60), Math.min(255, dom.rgb[2] + 60), 255];
        },
        outlineColor: [6, 10, 22, 250],
      }),
    );
  }

  if (showCascadeArcs && links.length > 0) {
    const isLinkSelected = (l: CascadeLink) =>
      selectedStepIndex !== null &&
      (l.step_order === selectedStepIndex || l.step_order === selectedStepIndex + 1);

    arcLayers.push(
      new ArcLayer<CascadeLink>({
        id: 'crisis-cascade-arcs',
        data: links,
        pickable: true,
        greatCircle: false,
        getSourcePosition: (l) => [l.from_lng, l.from_lat, 175],
        getTargetPosition: (l) => [l.to_lng, l.to_lat, 175],
        getSourceColor: (l) => [...getCrisisDomainMeta(l.from_domain).rgb, isLinkSelected(l) ? 255 : 235],
        getTargetColor: (l) => [...getCrisisDomainMeta(l.to_domain).rgb, isLinkSelected(l) ? 255 : 240],
        getWidth: (l) =>
          isLinkSelected(l) ? 10 : String(l.severity ?? '').toLowerCase() === 'critical' ? 7.5 : 5.5,
        getHeight: (l) => 0.56 + (safeNum(l.step_order, 1) % 3) * 0.14,
        widthMinPixels: 3.5,
        widthMaxPixels: 13,
        updateTriggers: {
          getSourceColor: [selectedStepIndex],
          getTargetColor: [selectedStepIndex],
          getWidth: [selectedStepIndex],
        },
        onHover: (info: PickingInfo<CascadeLink>) =>
          callbacks.onHover(info.object ? { kind: 'crisis-cascade-arc', link: info.object } : null, info),
        onClick: (info: PickingInfo<CascadeLink>) => {
          if (info.object) callbacks.onSelectLink(info.object);
        },
      }),
    );
  }

  return { hotspotLayers, arcLayers, overLayers };
}

export interface CrisisDynamicLayerParams {
  status?: CascadeStatusResponse;
  showHotspots: boolean;
  pulse: number;
  lod?: ViewportLod;
}

export interface CrisisDynamicLayerBundle {
  hotspotsWaveLayer: Layer | null;
}

export function buildCrisisDynamicLayers({
  status,
  showHotspots,
  pulse,
}: CrisisDynamicLayerParams): CrisisDynamicLayerBundle {
  const cached = status ? getCrisisDynamicCached(status) : null;

  return {
    hotspotsWaveLayer:
      showHotspots && cached && cached.hotspots.length > 0
        ? createPulsingBeaconLayer<AffectedHotspot>({
            id: 'crisis-hotspots-wave',
            data: cached.hotspots,
            pulse,
            radiusMinPixels: 16,
            radiusMaxPixels: 110,
            lineWidthMinPixels: 2.5,
            radiusScaleRange: [0.48, 0.72],
            opacityRange: [0.22, 0.78],
            getPosition: (h) => [h.lng, h.lat, 18],
            getRadius: getClampedHotspotRadius,
            getFillColor: (h) => [...getCrisisDomainMeta(h.domain).rgb, 92],
            getLineColor: (h) => [...getCrisisDomainMeta(h.domain).rgb, 245],
          })
        : null,
  };
}

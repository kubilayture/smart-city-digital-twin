import { useMemo } from 'react';
import { ScatterplotLayer, TextLayer } from '@deck.gl/layers';
import { MVTLayer } from '@deck.gl/geo-layers';
import type { Layer, PickingInfo } from '@deck.gl/core';
import { FLAT_GROUND_LAYER_PROPS } from '../deckPrimitives';
import { getGeometryCentroid } from '../mapGeometry';
import { clearMapHoverTooltipKinds, setMapHoverTooltip } from '../tooltipStore';
import { useCommandStore } from '../../store/useCommandStore';
import type {
  DistrictFeature,
  DistrictFeatureCollection,
  LiveSeismicEvent,
  LiveSeismicResponse,
  PilotFeatureCollection,
} from '../../types';

const SEISMIC_TOOLTIP_KINDS = ['seismic-event'] as const;

interface UseBaseDeckLayersParams {
  districts?: DistrictFeatureCollection;
  pilotNeighborhoods?: PilotFeatureCollection;
  seismic?: LiveSeismicResponse;
  isNetworkOverlayMode: boolean;
  setMapCursor: (pointer: boolean) => void;
}

export function useBaseDeckLayers({
  districts,
  pilotNeighborhoods,
  seismic,
  isNetworkOverlayMode,
  setMapCursor,
}: UseBaseDeckLayersParams): {
  baseLayers: Layer[];
  nativeLayersCount: number;
  nativeEntitiesCount: number;
} {
  const activeCitySlug = useCommandStore((s) => s.activeCitySlug);
  const activeModule = useCommandStore((s) => s.activeModule);
  const selectedDistrictSlug = useCommandStore((s) => s.selectedDistrictSlug);
  const activePilotSlug = useCommandStore((s) => s.activePilotSlug);
  const viewportZoom = useCommandStore((s) => s.viewportZoom);
  const showMartinMvt = useCommandStore((s) => s.showMartinMvt);
  const showSeismicLayer = useCommandStore((s) => s.showSeismicLayer);
  const flyToTarget = useCommandStore((s) => s.flyToTarget);

  const pilotLabels = useMemo(() => {
    if (!pilotNeighborhoods?.features?.length) return [];
    return pilotNeighborhoods.features
      .map((f) => {
        const center = getGeometryCentroid(f.geometry);
        const name = f.properties?.name || f.properties?.mahalle || '';
        if (!center || !name) return null;
        return {
          position: [center[0], center[1], 110] as [number, number, number],
          text: String(name),
        };
      })
      .filter((x): x is { position: [number, number, number]; text: string } => x !== null);
  }, [pilotNeighborhoods]);

  return useMemo(() => {
    const features: DistrictFeature[] = districts?.features ?? [];
    const baseLayers: Layer[] = [];
    const isCrisisMode = activeModule === 'crisis';

    if ((selectedDistrictSlug || activePilotSlug) && pilotLabels.length > 0 && viewportZoom < 15.2) {
      baseLayers.push(
        new TextLayer({
          id: 'pilot-neighborhood-labels',
          data: pilotLabels,
          getPosition: (d: { position: [number, number, number] }) => d.position,
          getText: (d: { text: string }) => d.text,
          getSize: 11,
          sizeUnits: 'pixels',
          getColor: isNetworkOverlayMode ? [186, 230, 253, 145] : [207, 250, 254, 230],
          outlineColor: [4, 10, 22, 230],
          outlineWidth: 3,
          fontFamily: 'Inter, sans-serif',
          fontWeight: 600,
          billboard: true,
          characterSet: 'auto',
        }),
      );
    }

    if (showMartinMvt) {
      baseLayers.push(
        new MVTLayer({
          ...FLAT_GROUND_LAYER_PROPS,
          id: 'martin-postgis-mvt',
          data: `/tiles/mvt_districts/{z}/{x}/{y}?city=${encodeURIComponent(activeCitySlug)}`,
          minZoom: 4,
          maxZoom: 16,
          filled: false,
          lineWidthMinPixels: 1.5,
          getLineColor: [52, 211, 153, 210],
        }) as unknown as Layer,
      );
    }

    if ((showSeismicLayer || isCrisisMode) && seismic?.events?.length) {
      const validEvents = seismic.events.filter(
        (ev) => Number.isFinite(ev.lng) && Number.isFinite(ev.lat),
      );
      if (validEvents.length > 0) {
        baseLayers.push(
          new ScatterplotLayer<LiveSeismicEvent>({
            id: 'live-seismic-epicenters',
            data: validEvents,
            pickable: true,
            stroked: true,
            filled: true,
            radiusUnits: 'meters',
            radiusMinPixels: 8,
            radiusMaxPixels: 34,
            lineWidthMinPixels: 2,
            getPosition: (ev) => [ev.lng, ev.lat, 45],
            getRadius: (ev) => Math.max(950, Math.pow(2.15, ev.magnitude) * 320),
            getFillColor: (ev) =>
              ev.magnitude >= 4.0
                ? [244, 63, 94, 155]
                : ev.magnitude >= 2.8
                  ? [245, 158, 11, 135]
                  : [56, 189, 248, 110],
            getLineColor: (ev) =>
              ev.magnitude >= 4.0
                ? [254, 205, 211, 245]
                : ev.magnitude >= 2.8
                  ? [253, 230, 138, 240]
                  : [186, 230, 253, 220],
            onHover: (info: PickingInfo<LiveSeismicEvent>) => {
              if (info.object) {
                setMapCursor(true);
                setMapHoverTooltip({
                  x: info.x,
                  y: info.y,
                  kind: 'seismic-event',
                  event: info.object,
                });
              } else {
                setMapCursor(false);
                clearMapHoverTooltipKinds(SEISMIC_TOOLTIP_KINDS);
              }
            },
            onClick: (info: PickingInfo<LiveSeismicEvent>) => {
              if (
                info.object &&
                Number.isFinite(info.object.lng) &&
                Number.isFinite(info.object.lat)
              ) {
                flyToTarget({
                  lng: info.object.lng,
                  lat: info.object.lat,
                  zoom: 11.4,
                  pitch: 45,
                  bearing: 0,
                  duration: 1100,
                  presetId: 'custom',
                });
              }
            },
          }),
          new TextLayer<LiveSeismicEvent>({
            id: 'live-seismic-labels',
            data: validEvents,
            getPosition: (ev) => [ev.lng, ev.lat, 80],
            getText: (ev) => `M${ev.magnitude.toFixed(1)}`,
            getSize: 11,
            sizeUnits: 'pixels',
            getColor: [255, 255, 255, 245],
            outlineColor: [15, 23, 42, 245],
            outlineWidth: 3,
            fontFamily: 'JetBrains Mono, monospace',
            fontWeight: 700,
            billboard: true,
            pickable: false,
          }),
        );
      }
    }

    const nativeLayersCount =
      (features.length > 0 ? 1 : 0) +
      ((selectedDistrictSlug || activePilotSlug) && pilotNeighborhoods?.features?.length ? 1 : 0);
    const nativeEntitiesCount =
      features.length +
      (selectedDistrictSlug || activePilotSlug ? (pilotNeighborhoods?.features?.length ?? 0) : 0);

    return { baseLayers, nativeLayersCount, nativeEntitiesCount };
  }, [
    activeCitySlug,
    activeModule,
    districts,
    pilotNeighborhoods?.features?.length,
    pilotLabels,
    selectedDistrictSlug,
    activePilotSlug,
    viewportZoom,
    showMartinMvt,
    showSeismicLayer,
    isNetworkOverlayMode,
    flyToTarget,
    setMapCursor,
  ]);
}

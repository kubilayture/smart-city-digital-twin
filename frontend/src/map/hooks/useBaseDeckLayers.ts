import { useMemo } from 'react';
import { ColumnLayer, ScatterplotLayer, TextLayer } from '@deck.gl/layers';
import { MVTLayer } from '@deck.gl/geo-layers';
import type { Layer, PickingInfo } from '@deck.gl/core';
import { buildMacroSkyline3DLayer } from '../istanbulSkyline3D';
import { FLAT_GROUND_LAYER_PROPS } from '../deckPrimitives';
import { getGeometryCentroid } from '../mapGeometry';
import { clearMapHoverTooltipKinds, setMapHoverTooltip } from '../tooltipStore';
import { useCommandStore } from '../../store/useCommandStore';
import { getDistrictMetricValue, MODULE_CONFIGS } from '../../lib/utils';
import type {
  DistrictFeature,
  DistrictFeatureCollection,
  LiveSeismicEvent,
  LiveSeismicResponse,
  PilotFeatureCollection,
  SkylineLandmark,
} from '../../types';

const DISTRICT_TOOLTIP_KINDS = ['district'] as const;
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
}: UseBaseDeckLayersParams): { baseLayers: Layer[]; nativeLayersCount: number; nativeEntitiesCount: number } {
  const activeCitySlug = useCommandStore((s) => s.activeCitySlug);
  const cities = useCommandStore((s) => s.cities);
  const activeModule = useCommandStore((s) => s.activeModule);
  const selectedDistrictSlug = useCommandStore((s) => s.selectedDistrictSlug);
  const activePilotSlug = useCommandStore((s) => s.activePilotSlug);
  const viewportZoom = useCommandStore((s) => s.viewportZoom);
  const show3DBuildings = useCommandStore((s) => s.show3DBuildings);
  const show3DColumns = useCommandStore((s) => s.show3DColumns);
  const showMartinMvt = useCommandStore((s) => s.showMartinMvt);
  const showSeismicLayer = useCommandStore((s) => s.showSeismicLayer);
  const timeMachineFrame = useCommandStore((s) => s.timeMachineFrame);
  const selectDistrict = useCommandStore((s) => s.selectDistrict);
  const flyToTarget = useCommandStore((s) => s.flyToTarget);

  const activeCity = useMemo(
    () => cities.find((c) => c.slug === activeCitySlug) ?? cities[0],
    [cities, activeCitySlug],
  );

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
    const modCfg = MODULE_CONFIGS[activeModule];
    const [r, g, b] = modCfg.accentRgb;
    const features: DistrictFeature[] = districts?.features ?? [];
    const baseLayers: Layer[] = [];
    const isCrisisMode = activeModule === 'crisis';

    const columnElevationScale =
      viewportZoom <= 11.2
        ? 1
        : viewportZoom >= 12.9
          ? 0
          : Number((1 - (viewportZoom - 11.2) / 1.7).toFixed(3));
    const columnOpacity =
      viewportZoom <= 11.8
        ? 1
        : viewportZoom >= 12.9
          ? 0
          : Number((1 - (viewportZoom - 11.8) / 1.1).toFixed(3));

    if (features.length > 0) {
      const macroSkylineLayer = buildMacroSkyline3DLayer({
        citySlug: activeCitySlug,
        districts: features,
        landmarks: activeCity?.landmarks,
        show3DBuildings,
        zoom: viewportZoom,
      });
      if (macroSkylineLayer) {
        baseLayers.push(macroSkylineLayer);
      }

      if (show3DColumns && !isNetworkOverlayMode && columnOpacity > 0.01) {
        baseLayers.push(
          new ColumnLayer<DistrictFeature>({
            id: 'district-3d-columns',
            data: features.filter(
              (f) => Array.isArray(f.properties?.center) && f.properties.center.length >= 2,
            ),
            diskResolution: 6,
            radius: 340,
            extruded: true,
            pickable: true,
            autoHighlight: true,
            highlightColor: [56, 189, 248, 95],
            opacity: columnOpacity,
            elevationScale: columnElevationScale,
            coverage: 0.92,
            material: {
              ambient: 0.45,
              diffuse: 0.75,
              shininess: 64,
              specularColor: [180, 235, 255],
            },
            getPosition: (f) => f.properties.center,
            getElevation: (f) => {
              const { normalized } = getDistrictMetricValue(f.properties, activeModule);
              const pilotBoost = f.properties.is_pilot ? 450 : 0;
              const timeScale = timeMachineFrame?.domain_scales?.[activeModule] ?? 1;
              return (480 + normalized * 4800 + pilotBoost) * timeScale;
            },
            getFillColor: (f) => {
              const { normalized } = getDistrictMetricValue(f.properties, activeModule);
              if (f.properties.slug === selectedDistrictSlug) {
                return [125, 211, 252, 240];
              }
              return [
                Math.min(255, Math.round(r * (0.55 + normalized * 0.55))),
                Math.min(255, Math.round(g * (0.55 + normalized * 0.55))),
                Math.min(255, Math.round(b * (0.55 + normalized * 0.55))),
                Math.round(165 + normalized * 80),
              ];
            },
            getLineColor: () => [224, 242, 254, 180],
            updateTriggers: {
              getElevation: [activeModule, timeMachineFrame?.index],
              getFillColor: [activeModule, selectedDistrictSlug],
            },
            transitions: { getElevation: 650, getFillColor: 450 },
            onHover: (info: PickingInfo<DistrictFeature>) => {
              if (info.object?.properties) {
                setMapCursor(true);
                setMapHoverTooltip({ x: info.x, y: info.y, kind: 'district', district: info.object.properties });
              } else {
                setMapCursor(false);
                clearMapHoverTooltipKinds(DISTRICT_TOOLTIP_KINDS);
              }
            },
            onClick: (info: PickingInfo<DistrictFeature>) => {
              const props = info.object?.properties;
              if (props) selectDistrict(props.slug, props.name, props.center);
            },
          }),
        );
      }
    }

    if (
      (selectedDistrictSlug || activePilotSlug) &&
      pilotLabels.length > 0 &&
      viewportZoom >= 12.6 &&
      viewportZoom < 14.2
    ) {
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
                setMapHoverTooltip({ x: info.x, y: info.y, kind: 'seismic-event', event: info.object });
              } else {
                setMapCursor(false);
                clearMapHoverTooltipKinds(SEISMIC_TOOLTIP_KINDS);
              }
            },
            onClick: (info: PickingInfo<LiveSeismicEvent>) => {
              if (info.object && Number.isFinite(info.object.lng) && Number.isFinite(info.object.lat)) {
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

    // Subtle clickable golden labels for iconic 3D landmarks so users can spot & fly to them
    if (show3DBuildings && viewportZoom >= 10.6 && activeCity?.landmarks?.length) {
      const iconicItems = activeCity.landmarks.filter(
        (lm) => lm.iconic && Number.isFinite(lm.lng) && Number.isFinite(lm.lat),
      );
      if (iconicItems.length > 0) {
        baseLayers.push(
          new TextLayer<SkylineLandmark>({
            id: 'iconic-landmark-labels',
            data: iconicItems,
            pickable: true,
            billboard: true,
            getPosition: (lm) => [lm.lng, lm.lat, Math.max(70, (lm.height ?? lm.height_m ?? 90) + 32)],
            getText: (lm) => lm.name,
            getSize: viewportZoom >= 13.5 ? 12 : 10.5,
            sizeUnits: 'pixels',
            getColor: [253, 230, 138, 240],
            background: true,
            getBackgroundColor: [6, 13, 26, 195],
            getBorderColor: [245, 158, 11, 165],
            getBorderWidth: 1,
            backgroundPadding: [6, 3, 6, 3],
            fontFamily: 'Inter, system-ui, sans-serif',
            fontWeight: 600,
            characterSet: 'auto',
            onHover: (info: PickingInfo<SkylineLandmark>) => {
              setMapCursor(Boolean(info.object));
            },
            onClick: (info: PickingInfo<SkylineLandmark>) => {
              const lm = info.object;
              if (!lm) return;
              const isBridge =
                lm.archetype === 'bridge' || lm.archetype === 'bridge_aframe' || Boolean(lm.span_m);
              const isTallTower = (lm.height ?? lm.height_m ?? 0) >= 240;
              flyToTarget({
                lng: lm.lng,
                lat: lm.lat,
                zoom: isBridge ? 14.45 : isTallTower ? 14.95 : 15.85,
                pitch: 62,
                bearing: isBridge ? (lm.bearing ?? 30) - 22 : -22,
                duration: 1200,
                presetId: `lm:${lm.name}`,
              });
            },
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
    activeCity?.landmarks,
    activeModule,
    districts,
    pilotNeighborhoods?.features?.length,
    pilotLabels,
    selectedDistrictSlug,
    activePilotSlug,
    viewportZoom,
    show3DBuildings,
    show3DColumns,
    showMartinMvt,
    showSeismicLayer,
    timeMachineFrame,
    seismic,
    isNetworkOverlayMode,
    selectDistrict,
    flyToTarget,
    setMapCursor,
  ]);
}

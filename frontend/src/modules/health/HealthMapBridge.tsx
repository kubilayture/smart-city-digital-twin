import { useEffect, useMemo, useRef } from 'react';
import type maplibregl from 'maplibre-gl';
import type { Layer, PickingInfo } from '@deck.gl/core';
import { Crosshair, X } from 'lucide-react';
import { clearMapHoverTooltipKinds, setMapHoverTooltip } from '../../map/tooltipStore';
import { IDLE_MODULE_LAYER_STATE, type ModuleMapBridgeProps } from '../../map/mapAdapterTypes';
import { useCommandStore } from '../../store/useCommandStore';
import { useHealthStore } from './useHealthStore';
import { useHealthNetworkQuery, useHealthSimMutations } from './useHealthData';
import {
  buildHealthDynamicLayers,
  buildHealthStaticLayers,
  HEALTH_LOOP_LENGTH,
} from './healthLayers';
import { isFiniteCoord } from './utils';
import type { HealthFacility, HealthHoverTarget } from './types';

const HEALTH_TOOLTIP_KINDS = [
  'health-facility',
  'health-isochrone-origin',
  'health-dispatch-arc',
  'health-diversion-arc',
] as const;

export function HealthMapBridge({
  map,
  mapReady,
  setMapCursor,
  onLayerStateChange,
}: ModuleMapBridgeProps) {
  const viewportLod = useCommandStore((s) => s.viewportLod);
  const setScenariosDrawerOpen = useCommandStore((s) => s.setScenariosDrawerOpen);

  const selectedFacilityId = useHealthStore((s) => s.selectedFacilityId);
  const isochronePinMode = useHealthStore((s) => s.isochronePinMode);
  const showIsochrone = useHealthStore((s) => s.showIsochrone);
  const showDiversionArcs = useHealthStore((s) => s.showDiversionArcs);
  const selectFacility = useHealthStore((s) => s.selectFacility);
  const setIsochronePinMode = useHealthStore((s) => s.setIsochronePinMode);

  const { data: healthNetwork } = useHealthNetworkQuery(true, 'all');
  const { isochroneMutation } = useHealthSimMutations();
  const lastFacilityClickRef = useRef(0);
  const versionRef = useRef(0);

  const callbacks = useMemo(
    () => ({
      onHover: (target: HealthHoverTarget | null, info: PickingInfo) => {
        if (target) {
          setMapCursor(true);
          setMapHoverTooltip({ x: info.x, y: info.y, ...target });
        } else {
          setMapCursor(false);
          clearMapHoverTooltipKinds(HEALTH_TOOLTIP_KINDS);
        }
      },
      onSelectFacility: (facility: HealthFacility) => {
        lastFacilityClickRef.current = Date.now();
        setScenariosDrawerOpen(false);
        selectFacility(facility.id);
      },
    }),
    [selectFacility, setMapCursor, setScenariosDrawerOpen],
  );

  // Map click handler when 112 Isochrone Pin Mode is armed
  useEffect(() => {
    if (!map || !mapReady || !isochronePinMode) return;

    const handleMapClick = (ev: maplibregl.MapMouseEvent) => {
      if (Date.now() - lastFacilityClickRef.current < 160) return;
      const { lng, lat } = ev.lngLat;
      if (!isFiniteCoord(lng, lat)) return;
      setScenariosDrawerOpen(false);
      setIsochronePinMode(false);
      isochroneMutation.mutate({
        lng,
        lat,
        origin_name: 'Harita Olay Noktası',
        district: 'all',
      });
    };

    map.on('click', handleMapClick);
    return () => {
      map.off('click', handleMapClick);
    };
  }, [map, mapReady, isochronePinMode, isochroneMutation, setIsochronePinMode, setScenariosDrawerOpen]);

  const staticBundle = useMemo(
    () =>
      buildHealthStaticLayers({
        network: healthNetwork,
        selectedFacilityId,
        showIsochrone,
        showDiversionArcs,
        lod: viewportLod,
        callbacks,
      }),
    [healthNetwork, selectedFacilityId, showIsochrone, showDiversionArcs, viewportLod, callbacks],
  );

  const hasPulseTargets = useMemo(() => {
    if (!healthNetwork) return false;
    if (showIsochrone && healthNetwork.active_isochrone) return true;
    return (healthNetwork.facilities ?? []).some(
      (f) => f.status === 'diverting' || f.status === 'critical',
    );
  }, [healthNetwork, showIsochrone]);

  useEffect(() => {
    versionRef.current += 1;
    onLayerStateChange({
      version: versionRef.current,
      shouldAnimate: hasPulseTargets,
      loopLength: HEALTH_LOOP_LENGTH,
      speedRate: 32,
      isCrosshairActive: isochronePinMode,
      banner: isochronePinMode ? (
        <div className="pointer-events-auto fixed top-20 left-1/2 z-30 flex -translate-x-1/2 items-center gap-2.5 rounded-full border border-cyan-300/65 bg-[#041822]/92 px-4 py-2 text-xs font-semibold text-cyan-100 shadow-[0_0_24px_rgba(6,182,212,0.38)] backdrop-blur-xl">
          <Crosshair className="h-4 w-4 animate-pulse text-emerald-300" />
          <span>Haritada bir olay noktasına tıklayın</span>
          <button
            type="button"
            onClick={() => setIsochronePinMode(false)}
            className="ml-1 inline-flex items-center gap-1 rounded-full border border-slate-600/70 bg-slate-900/80 px-2 py-0.5 text-[10px] font-medium text-slate-300 transition hover:border-cyan-400/50 hover:text-white cursor-pointer"
          >
            <X className="h-3 w-3" />
            İptal
          </button>
        </div>
      ) : null,
      compose: (baseLayers: Layer[], _animTime: number, pulse: number) => {
        const dyn = buildHealthDynamicLayers({
          network: healthNetwork,
          showIsochrone,
          pulse,
          lod: viewportLod,
        });
        const layers: Layer[] = [
          ...baseLayers,
          ...staticBundle.isochroneLayers,
          ...staticBundle.facilityLayers,
        ];
        if (dyn.originPulseLayer) layers.push(dyn.originPulseLayer);
        if (dyn.divertingPulseLayer) layers.push(dyn.divertingPulseLayer);
        layers.push(...staticBundle.arcLayers, ...staticBundle.overLayers);
        return layers;
      },
    });
  }, [
    onLayerStateChange,
    staticBundle,
    healthNetwork,
    showIsochrone,
    hasPulseTargets,
    isochronePinMode,
    setIsochronePinMode,
    viewportLod,
  ]);

  useEffect(() => {
    return () => {
      setIsochronePinMode(false);
      clearMapHoverTooltipKinds(HEALTH_TOOLTIP_KINDS);
      setMapCursor(false);
      onLayerStateChange(IDLE_MODULE_LAYER_STATE);
    };
  }, [onLayerStateChange, setIsochronePinMode, setMapCursor]);

  return null;
}

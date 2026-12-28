import { useEffect, useMemo, useRef } from 'react';
import type maplibregl from 'maplibre-gl';
import type { Layer, PickingInfo } from '@deck.gl/core';
import { Crosshair, X } from 'lucide-react';
import { clearMapHoverTooltipKinds, setMapHoverTooltip } from '../../map/tooltipStore';
import { IDLE_MODULE_LAYER_STATE, type ModuleMapBridgeProps } from '../../map/mapAdapterTypes';
import { useCommandStore } from '../../store/useCommandStore';
import { useEducationStore } from './useEducationStore';
import { useEducationNetworkQuery, useEducationSimMutations } from './useEducationData';
import {
  buildEducationDynamicLayers,
  buildEducationStaticLayers,
  EDUCATION_LOOP_LENGTH,
} from './educationLayers';
import { isFiniteCoord, PLACEMENT_TYPE_META } from './utils';
import type { EducationFacility, EducationHoverTarget } from './types';

const EDUCATION_TOOLTIP_KINDS = [
  'education-facility',
  'education-relief-arc',
  'education-shuttle-zone',
] as const;

export function EducationMapBridge({
  map,
  mapReady,
  setMapCursor,
  onLayerStateChange,
}: ModuleMapBridgeProps) {
  const viewportLod = useCommandStore((s) => s.viewportLod);
  const setScenariosDrawerOpen = useCommandStore((s) => s.setScenariosDrawerOpen);

  const selectedFacilityId = useEducationStore((s) => s.selectedFacilityId);
  const placementMode = useEducationStore((s) => s.placementMode);
  const placementType = useEducationStore((s) => s.placementType);
  const showCoverageRings = useEducationStore((s) => s.showCoverageRings);
  const showShuttleZones = useEducationStore((s) => s.showShuttleZones);
  const selectFacility = useEducationStore((s) => s.selectFacility);
  const setPlacementMode = useEducationStore((s) => s.setPlacementMode);

  const { data: educationNetwork } = useEducationNetworkQuery(true, 'all');
  const { placeMutation } = useEducationSimMutations();
  const lastFacilityClickRef = useRef(0);
  const versionRef = useRef(0);

  const callbacks = useMemo(
    () => ({
      onHover: (target: EducationHoverTarget | null, info: PickingInfo) => {
        if (target) {
          setMapCursor(true);
          setMapHoverTooltip({ x: info.x, y: info.y, ...target });
        } else {
          setMapCursor(false);
          clearMapHoverTooltipKinds(EDUCATION_TOOLTIP_KINDS);
        }
      },
      onSelectFacility: (facility: EducationFacility) => {
        lastFacilityClickRef.current = Date.now();
        setScenariosDrawerOpen(false);
        selectFacility(facility.id);
      },
    }),
    [selectFacility, setMapCursor, setScenariosDrawerOpen],
  );

  // Map click handler for New Education Facility Placement Mode
  useEffect(() => {
    if (!map || !mapReady || !placementMode) return;

    const handleMapClick = (ev: maplibregl.MapMouseEvent) => {
      if (Date.now() - lastFacilityClickRef.current < 160) return;
      const { lng, lat } = ev.lngLat;
      if (!isFiniteCoord(lng, lat)) return;
      const meta = PLACEMENT_TYPE_META[placementType] ?? PLACEMENT_TYPE_META.primary_school;
      setScenariosDrawerOpen(false);
      setPlacementMode(false);
      placeMutation.mutate({
        lng,
        lat,
        facility_type: placementType,
        name: meta.newLabel,
        capacity: meta.defaultCapacity,
        district: 'all',
      });
    };

    map.on('click', handleMapClick);
    return () => {
      map.off('click', handleMapClick);
    };
  }, [map, mapReady, placementMode, placementType, placeMutation, setPlacementMode, setScenariosDrawerOpen]);

  const staticBundle = useMemo(
    () =>
      buildEducationStaticLayers({
        network: educationNetwork,
        selectedFacilityId,
        showCoverageRings,
        lod: viewportLod,
        callbacks,
      }),
    [educationNetwork, selectedFacilityId, showCoverageRings, viewportLod, callbacks],
  );

  const hasPulseTargets = useMemo(() => {
    if (!educationNetwork) return false;
    if (
      showShuttleZones &&
      educationNetwork.rush_hour_mode !== 'normal' &&
      (educationNetwork.school_traffic_zones?.length ?? 0) > 0
    ) {
      return true;
    }
    if ((educationNetwork.placed_facilities?.length ?? 0) > 0) return true;
    return (educationNetwork.facilities ?? []).some(
      (f) => f.status === 'overloaded' || Boolean(f.is_planned),
    );
  }, [educationNetwork, showShuttleZones]);

  useEffect(() => {
    versionRef.current += 1;
    onLayerStateChange({
      version: versionRef.current,
      shouldAnimate: hasPulseTargets,
      loopLength: EDUCATION_LOOP_LENGTH,
      speedRate: 32,
      isCrosshairActive: placementMode,
      banner: placementMode ? (
        <div className="pointer-events-auto fixed top-20 left-1/2 z-30 flex -translate-x-1/2 items-center gap-2.5 rounded-full border border-emerald-300/70 bg-[#081529]/94 px-4 py-2 text-xs font-semibold text-emerald-100 shadow-[0_0_24px_rgba(16,185,129,0.4)] backdrop-blur-xl">
          <Crosshair className="h-4 w-4 animate-pulse text-emerald-300" />
          <span>Haritada yeni tesis yerleştirmek istediğiniz noktaya tıklayın</span>
          <span className="rounded-full border border-indigo-400/50 bg-indigo-500/25 px-2 py-0.5 text-[10px] font-bold text-indigo-100">
            {PLACEMENT_TYPE_META[placementType]?.newLabel ?? 'Yeni Tesis'}
          </span>
          <button
            type="button"
            onClick={() => setPlacementMode(false)}
            className="ml-1 inline-flex items-center gap-1 rounded-full border border-slate-600/70 bg-slate-900/80 px-2 py-0.5 text-[10px] font-medium text-slate-300 transition hover:border-emerald-400/50 hover:text-white cursor-pointer"
          >
            <X className="h-3 w-3" />
            İptal
          </button>
        </div>
      ) : null,
      compose: (baseLayers: Layer[], _animTime: number, pulse: number) => {
        const dyn = buildEducationDynamicLayers({
          network: educationNetwork,
          showShuttleZones,
          pulse,
          lod: viewportLod,
          callbacks,
        });
        const layers: Layer[] = [...baseLayers, ...staticBundle.coverageLayers];
        if (dyn.shuttleZonesLayer) layers.push(dyn.shuttleZonesLayer);
        layers.push(...staticBundle.facilityLayers);
        if (dyn.overloadedPulseLayer) layers.push(dyn.overloadedPulseLayer);
        if (dyn.placedPulseLayer) layers.push(dyn.placedPulseLayer);
        layers.push(...staticBundle.arcLayers, ...staticBundle.overLayers);
        return layers;
      },
    });
  }, [
    onLayerStateChange,
    staticBundle,
    educationNetwork,
    showShuttleZones,
    hasPulseTargets,
    placementMode,
    placementType,
    setPlacementMode,
    viewportLod,
    callbacks,
  ]);

  useEffect(() => {
    return () => {
      setPlacementMode(false);
      clearMapHoverTooltipKinds(EDUCATION_TOOLTIP_KINDS);
      setMapCursor(false);
      onLayerStateChange(IDLE_MODULE_LAYER_STATE);
    };
  }, [onLayerStateChange, setPlacementMode, setMapCursor]);

  return null;
}

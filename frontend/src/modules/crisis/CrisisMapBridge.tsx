import { useEffect, useMemo, useRef } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import type { Layer, PickingInfo } from '@deck.gl/core';
import { clearMapHoverTooltipKinds, setMapHoverTooltip } from '../../map/tooltipStore';
import { IDLE_MODULE_LAYER_STATE, type ModuleMapBridgeProps } from '../../map/mapAdapterTypes';
import { useCommandStore } from '../../store/useCommandStore';
import { invalidateAllCityModules } from '../../lib/queryInvalidation';
import { useCrisisStore } from './useCrisisStore';
import { useCascadeStatusQuery } from './useCrisisData';
import { fetchEarthquakeStatus, fetchFloodStatus, runEarthquakeSim } from './hazardApi';
import {
  buildEarthquakeLayers,
  buildFloodLayers,
  buildOptimizerLayers,
} from './hazardLayers';
import {
  buildCrisisDynamicLayers,
  buildCrisisStaticLayers,
  CRISIS_LOOP_LENGTH,
} from './crisisLayers';
import { isFiniteCoord } from './utils';
import type { AffectedHotspot, CascadeLink, CrisisHoverTarget } from './types';

const CRISIS_TOOLTIP_KINDS = ['crisis-hotspot', 'crisis-cascade-arc'] as const;

export function CrisisMapBridge({ setMapCursor, onLayerStateChange }: ModuleMapBridgeProps) {
  const queryClient = useQueryClient();
  const activeCitySlug = useCommandStore((s) => s.activeCitySlug);
  const viewportLod = useCommandStore((s) => s.viewportLod);
  const flyToTarget = useCommandStore((s) => s.flyToTarget);
  const setScenariosDrawerOpen = useCommandStore((s) => s.setScenariosDrawerOpen);

  const activeSubTab = useCrisisStore((s) => s.activeSubTab);
  const earthquakePinMode = useCrisisStore((s) => s.earthquakePinMode);
  const setEarthquakePinMode = useCrisisStore((s) => s.setEarthquakePinMode);
  const optimizerResult = useCrisisStore((s) => s.optimizerResult);
  const selectedStepIndex = useCrisisStore((s) => s.selectedStepIndex);
  const showCascadeArcs = useCrisisStore((s) => s.showCascadeArcs);
  const showHotspots = useCrisisStore((s) => s.showHotspots);
  const setSelectedStepIndex = useCrisisStore((s) => s.setSelectedStepIndex);

  const { data: cascadeStatus } = useCascadeStatusQuery(true);
  const { data: earthquakeStatus } = useQuery({
    queryKey: ['earthquake-status', activeCitySlug],
    queryFn: fetchEarthquakeStatus,
    staleTime: 10_000,
  });
  const { data: floodStatus } = useQuery({
    queryKey: ['flood-status', activeCitySlug],
    queryFn: fetchFloodStatus,
    staleTime: 10_000,
  });

  const pinEqMutation = useMutation({
    mutationFn: runEarthquakeSim,
    onSuccess: (updated) => {
      queryClient.setQueryData(['earthquake-status', activeCitySlug], updated);
      setEarthquakePinMode(false);
      invalidateAllCityModules(queryClient, activeCitySlug);
    },
  });

  const pinEqMutateRef = useRef(pinEqMutation.mutate);
  pinEqMutateRef.current = pinEqMutation.mutate;

  const versionRef = useRef(0);

  const callbacks = useMemo(
    () => ({
      onHover: (target: CrisisHoverTarget | null, info: PickingInfo) => {
        if (target) {
          setMapCursor(true);
          setMapHoverTooltip({ x: info.x, y: info.y, ...target });
        } else {
          setMapCursor(false);
          clearMapHoverTooltipKinds(CRISIS_TOOLTIP_KINDS);
        }
      },
      onSelectHotspot: (hotspot: AffectedHotspot) => {
        setScenariosDrawerOpen(false);
        if (isFiniteCoord(hotspot.lng, hotspot.lat)) {
          flyToTarget({
            lng: hotspot.lng,
            lat: hotspot.lat,
            zoom: 14.2,
            pitch: 56,
            bearing: 14,
            duration: 1100,
            presetId: 'custom',
          });
        }
      },
      onSelectLink: (link: CascadeLink) => {
        setScenariosDrawerOpen(false);
        setSelectedStepIndex(Math.max(0, (link.step_order ?? 1) - 1));
        if (isFiniteCoord(link.from_lng, link.from_lat) && isFiniteCoord(link.to_lng, link.to_lat)) {
          flyToTarget({
            lng: (link.from_lng + link.to_lng) / 2,
            lat: (link.from_lat + link.to_lat) / 2,
            zoom: 13.4,
            pitch: 56,
            bearing: 16,
            duration: 1100,
            presetId: 'custom',
          });
        }
      },
    }),
    [flyToTarget, setMapCursor, setScenariosDrawerOpen, setSelectedStepIndex],
  );

  const staticBundle = useMemo(
    () =>
      buildCrisisStaticLayers({
        status: cascadeStatus,
        selectedStepIndex,
        showCascadeArcs,
        showHotspots,
        lod: viewportLod,
        callbacks,
      }),
    [cascadeStatus, selectedStepIndex, showCascadeArcs, showHotspots, viewportLod, callbacks],
  );

  const showEq = activeSubTab === 'earthquake' || Boolean(earthquakeStatus?.active);
  const showFlood = activeSubTab === 'flood' || Boolean(floodStatus?.active);
  const showOpt = activeSubTab === 'optimizer' && Boolean(optimizerResult);

  const hasPulseTargets =
    (showHotspots && (cascadeStatus?.affected_hotspots?.length ?? 0) > 0) ||
    Boolean(earthquakeStatus?.active) ||
    Boolean(floodStatus?.active) ||
    Boolean(showOpt && optimizerResult?.selected_projects?.length);

  useEffect(() => {
    versionRef.current += 1;
    onLayerStateChange({
      version: versionRef.current,
      shouldAnimate: hasPulseTargets,
      loopLength: CRISIS_LOOP_LENGTH,
      speedRate: 32,
      isCrosshairActive: earthquakePinMode,
      onMapClick: earthquakePinMode
        ? (lng: number, lat: number) => {
            pinEqMutateRef.current({ lng, lat, magnitude: 6.9, depth_km: 11, couple_infrastructure: true });
          }
        : undefined,
      compose: (baseLayers: Layer[], _animTime: number, pulse: number) => {
        const dyn = buildCrisisDynamicLayers({
          status: cascadeStatus,
          showHotspots,
          pulse,
          lod: viewportLod,
        });
        const layers: Layer[] = [...baseLayers];
        if (dyn.hotspotsWaveLayer) layers.push(dyn.hotspotsWaveLayer);
        layers.push(
          ...staticBundle.hotspotLayers,
          ...staticBundle.arcLayers,
          ...staticBundle.overLayers,
          ...buildEarthquakeLayers(earthquakeStatus, pulse, showEq),
          ...buildFloodLayers(floodStatus, pulse, showFlood),
          ...buildOptimizerLayers(optimizerResult, pulse, showOpt),
        );
        return layers;
      },
    });
  }, [
    onLayerStateChange,
    staticBundle,
    cascadeStatus,
    earthquakeStatus,
    floodStatus,
    optimizerResult,
    showHotspots,
    showEq,
    showFlood,
    showOpt,
    earthquakePinMode,
    hasPulseTargets,
    viewportLod,
  ]);

  useEffect(() => {
    return () => {
      clearMapHoverTooltipKinds(CRISIS_TOOLTIP_KINDS);
      setMapCursor(false);
      onLayerStateChange(IDLE_MODULE_LAYER_STATE);
    };
  }, [onLayerStateChange, setMapCursor]);

  return null;
}

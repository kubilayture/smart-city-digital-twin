import { useEffect, useMemo, useRef } from 'react';
import type { Layer, PickingInfo } from '@deck.gl/core';
import { clearMapHoverTooltipKinds, setMapHoverTooltip } from '../../map/tooltipStore';
import { IDLE_MODULE_LAYER_STATE, type ModuleMapBridgeProps } from '../../map/mapAdapterTypes';
import { useCommandStore } from '../../store/useCommandStore';
import { useCrisisStore } from './useCrisisStore';
import { useCascadeStatusQuery } from './useCrisisData';
import {
  buildCrisisDynamicLayers,
  buildCrisisStaticLayers,
  CRISIS_LOOP_LENGTH,
} from './crisisLayers';
import { isFiniteCoord } from './utils';
import type { AffectedHotspot, CascadeLink, CrisisHoverTarget } from './types';

const CRISIS_TOOLTIP_KINDS = ['crisis-hotspot', 'crisis-cascade-arc'] as const;

export function CrisisMapBridge({ setMapCursor, onLayerStateChange }: ModuleMapBridgeProps) {
  const viewportLod = useCommandStore((s) => s.viewportLod);
  const flyToTarget = useCommandStore((s) => s.flyToTarget);
  const setScenariosDrawerOpen = useCommandStore((s) => s.setScenariosDrawerOpen);

  const selectedStepIndex = useCrisisStore((s) => s.selectedStepIndex);
  const showCascadeArcs = useCrisisStore((s) => s.showCascadeArcs);
  const showHotspots = useCrisisStore((s) => s.showHotspots);
  const setSelectedStepIndex = useCrisisStore((s) => s.setSelectedStepIndex);

  const { data: cascadeStatus } = useCascadeStatusQuery(true);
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

  const hasPulseTargets = showHotspots && (cascadeStatus?.affected_hotspots?.length ?? 0) > 0;

  useEffect(() => {
    versionRef.current += 1;
    onLayerStateChange({
      version: versionRef.current,
      shouldAnimate: hasPulseTargets,
      loopLength: CRISIS_LOOP_LENGTH,
      speedRate: 32,
      isCrosshairActive: false,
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
        );
        return layers;
      },
    });
  }, [onLayerStateChange, staticBundle, cascadeStatus, showHotspots, hasPulseTargets, viewportLod]);

  useEffect(() => {
    return () => {
      clearMapHoverTooltipKinds(CRISIS_TOOLTIP_KINDS);
      setMapCursor(false);
      onLayerStateChange(IDLE_MODULE_LAYER_STATE);
    };
  }, [onLayerStateChange, setMapCursor]);

  return null;
}

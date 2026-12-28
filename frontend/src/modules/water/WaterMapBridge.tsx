import { useEffect, useMemo, useRef } from 'react';
import type { Layer, PickingInfo } from '@deck.gl/core';
import { clearMapHoverTooltipKinds, setMapHoverTooltip } from '../../map/tooltipStore';
import { IDLE_MODULE_LAYER_STATE, type ModuleMapBridgeProps } from '../../map/mapAdapterTypes';
import { useCommandStore } from '../../store/useCommandStore';
import { useWaterStore } from './useWaterStore';
import { useWaterDamsQuery, useWaterNetworkQuery } from './useWaterData';
import {
  buildWaterDynamicLayers,
  buildWaterStaticLayers,
  buildWaterTripData,
  WATER_LOOP_LENGTH,
} from './waterLayers';
import type { DamItem, WaterEdge, WaterHoverTarget, WaterNode } from './types';

const WATER_TOOLTIP_KINDS = ['dam', 'valve', 'pipe', 'facility'] as const;

export function WaterMapBridge({ setMapCursor, onLayerStateChange }: ModuleMapBridgeProps) {
  const viewportLod = useCommandStore((s) => s.viewportLod);
  const setScenariosDrawerOpen = useCommandStore((s) => s.setScenariosDrawerOpen);

  const selectedValveId = useWaterStore((s) => s.selectedValveId);
  const selectedEdgeId = useWaterStore((s) => s.selectedEdgeId);
  const selectedDamId = useWaterStore((s) => s.selectedDamId);
  const showFlowAnimation = useWaterStore((s) => s.showFlowAnimation);
  const selectValve = useWaterStore((s) => s.selectValve);
  const selectEdge = useWaterStore((s) => s.selectEdge);
  const selectDam = useWaterStore((s) => s.selectDam);

  const { data: waterDamsData } = useWaterDamsQuery(true);
  const { data: waterNetwork } = useWaterNetworkQuery(true, 'all');
  const versionRef = useRef(0);

  const callbacks = useMemo(
    () => ({
      onHover: (target: WaterHoverTarget | null, info: PickingInfo) => {
        if (target) {
          setMapCursor(true);
          setMapHoverTooltip({ x: info.x, y: info.y, ...target });
        } else {
          setMapCursor(false);
          clearMapHoverTooltipKinds(WATER_TOOLTIP_KINDS);
        }
      },
      onSelectValve: (node: WaterNode) => {
        setScenariosDrawerOpen(false);
        selectValve(node.id);
      },
      onSelectEdge: (edge: WaterEdge) => {
        setScenariosDrawerOpen(false);
        selectEdge(edge.id);
      },
      onSelectDam: (dam: DamItem) => selectDam(dam.id),
    }),
    [selectDam, selectEdge, selectValve, setMapCursor, setScenariosDrawerOpen],
  );

  const staticBundle = useMemo(
    () =>
      buildWaterStaticLayers({
        dams: waterDamsData?.dams ?? [],
        network: waterNetwork,
        selectedValveId,
        selectedEdgeId,
        selectedDamId,
        lod: viewportLod,
        callbacks,
      }),
    [waterDamsData?.dams, waterNetwork, selectedValveId, selectedEdgeId, selectedDamId, viewportLod, callbacks],
  );

  const tripData = useMemo(
    () => (waterNetwork?.edges?.length ? buildWaterTripData(waterNetwork.edges, viewportLod) : []),
    [waterNetwork?.edges, viewportLod],
  );

  useEffect(() => {
    versionRef.current += 1;
    onLayerStateChange({
      version: versionRef.current,
      shouldAnimate: showFlowAnimation,
      loopLength: WATER_LOOP_LENGTH,
      speedRate: 32,
      isCrosshairActive: false,
      compose: (baseLayers: Layer[], animTime: number, pulse: number) => {
        const dyn = buildWaterDynamicLayers({
          network: waterNetwork,
          tripData,
          showFlowAnimation,
          currentTime: animTime,
          pulse,
          lod: viewportLod,
        });
        const layers: Layer[] = [...baseLayers];
        if (dyn.affectedNeighborhoodLayer) layers.push(dyn.affectedNeighborhoodLayer);
        layers.push(...staticBundle.underLayers, ...staticBundle.pipeLayers);
        if (dyn.burstPulseLayer) layers.push(dyn.burstPulseLayer);
        if (dyn.tripsLayer) layers.push(dyn.tripsLayer);
        if (dyn.facilityPulseLayer) layers.push(dyn.facilityPulseLayer);
        layers.push(...staticBundle.overLayers);
        return layers;
      },
    });
  }, [onLayerStateChange, staticBundle, waterNetwork, tripData, showFlowAnimation, viewportLod]);

  useEffect(() => {
    return () => {
      clearMapHoverTooltipKinds(WATER_TOOLTIP_KINDS);
      setMapCursor(false);
      onLayerStateChange(IDLE_MODULE_LAYER_STATE);
    };
  }, [onLayerStateChange, setMapCursor]);

  return null;
}

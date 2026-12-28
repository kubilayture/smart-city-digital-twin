import { useEffect, useMemo, useRef } from 'react';
import type { Layer, PickingInfo } from '@deck.gl/core';
import { clearMapHoverTooltipKinds, setMapHoverTooltip } from '../../map/tooltipStore';
import { IDLE_MODULE_LAYER_STATE, type ModuleMapBridgeProps } from '../../map/mapAdapterTypes';
import { useCommandStore } from '../../store/useCommandStore';
import { useEnergyStore } from './useEnergyStore';
import { useEnergyNetworkQuery } from './useEnergyData';
import {
  buildEnergyDynamicLayers,
  buildEnergyPowerTrips,
  buildEnergyStaticLayers,
  ENERGY_LOOP_LENGTH,
} from './energyLayers';
import type { EnergyHoverTarget, EnergyNode } from './types';

const ENERGY_TOOLTIP_KINDS = [
  'energy-node',
  'energy-edge',
  'energy-transfer',
  'energy-facility',
] as const;

export function EnergyMapBridge({ setMapCursor, onLayerStateChange }: ModuleMapBridgeProps) {
  const viewportLod = useCommandStore((s) => s.viewportLod);
  const setScenariosDrawerOpen = useCommandStore((s) => s.setScenariosDrawerOpen);

  const selectedNodeId = useEnergyStore((s) => s.selectedNodeId);
  const showPowerFlow = useEnergyStore((s) => s.showPowerFlow);
  const showBackupTies = useEnergyStore((s) => s.showBackupTies);
  const selectEnergyNode = useEnergyStore((s) => s.selectNode);

  const { data: energyNetwork } = useEnergyNetworkQuery(true, 'all');
  const versionRef = useRef(0);

  const callbacks = useMemo(
    () => ({
      onHover: (target: EnergyHoverTarget | null, info: PickingInfo) => {
        if (target) {
          setMapCursor(true);
          setMapHoverTooltip({ x: info.x, y: info.y, ...target });
        } else {
          setMapCursor(false);
          clearMapHoverTooltipKinds(ENERGY_TOOLTIP_KINDS);
        }
      },
      onSelectNode: (node: EnergyNode) => {
        setScenariosDrawerOpen(false);
        selectEnergyNode(node.id);
      },
    }),
    [selectEnergyNode, setMapCursor, setScenariosDrawerOpen],
  );

  const staticBundle = useMemo(
    () =>
      buildEnergyStaticLayers({
        network: energyNetwork,
        selectedNodeId,
        showBackupTies,
        lod: viewportLod,
        callbacks,
      }),
    [energyNetwork, selectedNodeId, showBackupTies, viewportLod, callbacks],
  );

  const powerTrips = useMemo(
    () =>
      energyNetwork?.edges?.length
        ? buildEnergyPowerTrips(
            energyNetwork.edges,
            energyNetwork.load_transfers ?? [],
            showBackupTies,
            viewportLod,
          )
        : [],
    [energyNetwork?.edges, energyNetwork?.load_transfers, showBackupTies, viewportLod],
  );

  useEffect(() => {
    versionRef.current += 1;
    onLayerStateChange({
      version: versionRef.current,
      shouldAnimate: showPowerFlow,
      loopLength: ENERGY_LOOP_LENGTH,
      speedRate: 36,
      isCrosshairActive: false,
      compose: (baseLayers: Layer[], animTime: number, pulse: number) => {
        const dyn = buildEnergyDynamicLayers({
          network: energyNetwork,
          powerTrips,
          showPowerFlow,
          currentTime: animTime,
          pulse,
          lod: viewportLod,
        });
        const layers: Layer[] = [...baseLayers];
        if (dyn.affectedNeighborhoodLayer) layers.push(dyn.affectedNeighborhoodLayer);
        layers.push(...staticBundle.lineLayers);
        if (dyn.overloadPulseLayer) layers.push(dyn.overloadPulseLayer);
        if (dyn.powerTripsLayer) layers.push(dyn.powerTripsLayer);
        if (dyn.nodeFaultPulseLayer) layers.push(dyn.nodeFaultPulseLayer);
        layers.push(...staticBundle.towerLayers);
        if (dyn.facilityPulseLayer) layers.push(dyn.facilityPulseLayer);
        layers.push(...staticBundle.overLayers);
        return layers;
      },
    });
  }, [onLayerStateChange, staticBundle, energyNetwork, powerTrips, showPowerFlow, viewportLod]);

  useEffect(() => {
    return () => {
      clearMapHoverTooltipKinds(ENERGY_TOOLTIP_KINDS);
      setMapCursor(false);
      onLayerStateChange(IDLE_MODULE_LAYER_STATE);
    };
  }, [onLayerStateChange, setMapCursor]);

  return null;
}

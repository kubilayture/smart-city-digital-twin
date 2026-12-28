import { useEffect, useMemo, useRef } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ScatterplotLayer } from '@deck.gl/layers';
import type { Layer, PickingInfo } from '@deck.gl/core';
import { requestJson } from '../../lib/httpClient';
import { invalidateDomainQueries } from '../../lib/queryInvalidation';
import { clearMapHoverTooltipKinds, setMapHoverTooltip } from '../../map/tooltipStore';
import { IDLE_MODULE_LAYER_STATE, type ModuleMapBridgeProps } from '../../map/mapAdapterTypes';
import { create3DColumnLayer, createPulsingBeaconLayer } from '../../map/deckPrimitives';
import { useCommandStore } from '../../store/useCommandStore';
import { useEnergyStore } from './useEnergyStore';
import { useEnergyNetworkQuery } from './useEnergyData';
import { fetchClimateUhiStatus, type ClimateUhiStatus } from './EnergyClimatePanel';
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

function buildClimateUhiLayers(
  climate: ClimateUhiStatus | undefined,
  pulse: number,
  visible: boolean,
): Layer[] {
  if (!visible || !climate) return [];
  const layers: Layer[] = [];
  if (climate.heat_zones.length > 0) {
    layers.push(
      new ScatterplotLayer({
        id: 'energy-uhi-heat-zones',
        data: climate.heat_zones,
        pickable: false,
        stroked: true,
        filled: true,
        radiusUnits: 'meters',
        radiusMinPixels: 14,
        radiusMaxPixels: 64,
        getPosition: (z) => [z.lng, z.lat, 8],
        getRadius: (z) => z.radius_m,
        getFillColor: (z) =>
          z.effective_anomaly_c >= 4.5 ? [239, 68, 68, 62] : [249, 115, 22, 48],
        getLineColor: [251, 146, 60, 180],
        lineWidthMinPixels: 1.5,
      }),
    );
  }
  if (climate.interventions.length > 0) {
    layers.push(
      createPulsingBeaconLayer({
        id: 'energy-climate-iv-pulses',
        data: climate.interventions,
        pulse,
        radiusMinPixels: 14,
        radiusMaxPixels: 68,
        getPosition: (iv) => [iv.lng, iv.lat, 12],
        getRadius: (iv) => iv.radius_m,
        getFillColor: (iv) =>
          iv.type === 'solar_pv'
            ? [245, 158, 11, 52]
            : iv.type === 'urban_park'
              ? [16, 185, 129, 55]
              : [56, 189, 248, 50],
        getLineColor: (iv) =>
          iv.type === 'solar_pv'
            ? [251, 191, 36, 235]
            : iv.type === 'urban_park'
              ? [52, 211, 153, 235]
              : [125, 211, 252, 235],
      }),
      create3DColumnLayer({
        id: 'energy-climate-iv-columns',
        data: climate.interventions,
        radius: 170,
        diskResolution: 10,
        getPosition: (iv) => [iv.lng, iv.lat],
        getElevation: (iv) => 160 + iv.total_relief_mw * 35,
        getFillColor: (iv) =>
          iv.type === 'solar_pv'
            ? [245, 158, 11, 225]
            : iv.type === 'urban_park'
              ? [16, 185, 129, 225]
              : [56, 189, 248, 220],
        getLineColor: [255, 255, 255, 220],
      }),
    );
  }
  return layers;
}

export function EnergyMapBridge({ setMapCursor, onLayerStateChange }: ModuleMapBridgeProps) {
  const queryClient = useQueryClient();
  const activeCitySlug = useCommandStore((s) => s.activeCitySlug);
  const viewportLod = useCommandStore((s) => s.viewportLod);
  const setScenariosDrawerOpen = useCommandStore((s) => s.setScenariosDrawerOpen);

  const activeSubTab = useEnergyStore((s) => s.activeSubTab);
  const climatePinMode = useEnergyStore((s) => s.climatePinMode);
  const setClimatePinMode = useEnergyStore((s) => s.setClimatePinMode);
  const climateInterventionType = useEnergyStore((s) => s.climateInterventionType);
  const selectedNodeId = useEnergyStore((s) => s.selectedNodeId);
  const showPowerFlow = useEnergyStore((s) => s.showPowerFlow);
  const showBackupTies = useEnergyStore((s) => s.showBackupTies);
  const selectEnergyNode = useEnergyStore((s) => s.selectNode);

  const { data: energyNetwork } = useEnergyNetworkQuery(true, 'all');
  const { data: climateStatus } = useQuery({
    queryKey: ['energy-climate-status', activeCitySlug],
    queryFn: fetchClimateUhiStatus,
    staleTime: 15_000,
  });

  const placeMutation = useMutation({
    mutationFn: (payload: { lng: number; lat: number; intervention_type: string }) =>
      requestJson<ClimateUhiStatus>(
        '/energy/climate/intervene',
        { method: 'POST', body: JSON.stringify(payload) },
        'Climate API',
      ),
    onSuccess: (updated) => {
      queryClient.setQueryData(['energy-climate-status', activeCitySlug], updated);
      setClimatePinMode(false);
      invalidateDomainQueries(queryClient, 'energy', activeCitySlug);
    },
  });

  const placeMutateRef = useRef(placeMutation.mutate);
  placeMutateRef.current = placeMutation.mutate;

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

  const showClimate = activeSubTab === 'climate' || Boolean(climateStatus?.active);

  useEffect(() => {
    versionRef.current += 1;
    onLayerStateChange({
      version: versionRef.current,
      shouldAnimate: showPowerFlow || Boolean(climateStatus?.active),
      loopLength: ENERGY_LOOP_LENGTH,
      speedRate: 36,
      isCrosshairActive: climatePinMode,
      onMapClick: climatePinMode
        ? (lng: number, lat: number) => {
            placeMutateRef.current({ lng, lat, intervention_type: climateInterventionType });
          }
        : undefined,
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
        layers.push(
          ...staticBundle.overLayers,
          ...buildClimateUhiLayers(climateStatus, pulse, showClimate),
        );
        return layers;
      },
    });
  }, [
    onLayerStateChange,
    staticBundle,
    energyNetwork,
    climateStatus,
    powerTrips,
    showPowerFlow,
    showClimate,
    climatePinMode,
    climateInterventionType,
    viewportLod,
  ]);

  useEffect(() => {
    return () => {
      clearMapHoverTooltipKinds(ENERGY_TOOLTIP_KINDS);
      setMapCursor(false);
      onLayerStateChange(IDLE_MODULE_LAYER_STATE);
    };
  }, [onLayerStateChange, setMapCursor]);

  return null;
}

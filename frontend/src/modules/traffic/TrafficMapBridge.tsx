import { useEffect, useMemo, useRef } from 'react';
import type { Layer, PickingInfo } from '@deck.gl/core';
import { clearMapHoverTooltipKinds, setMapHoverTooltip } from '../../map/tooltipStore';
import { IDLE_MODULE_LAYER_STATE, type ModuleMapBridgeProps } from '../../map/mapAdapterTypes';
import { useCommandStore } from '../../store/useCommandStore';
import { useTrafficStore } from './useTrafficStore';
import { useTrafficNetworkQuery } from './useTrafficData';
import {
  buildTrafficDiversionTrips,
  buildTrafficDynamicLayers,
  buildTrafficStaticLayers,
  buildTrafficVehicleTrips,
  TRAFFIC_LOOP_LENGTH,
} from './trafficLayers';
import type {
  ActiveTrafficIncident,
  GridlockedStreet,
  TrafficEdge,
  TrafficHoverTarget,
} from './types';

const TRAFFIC_TOOLTIP_KINDS = [
  'traffic-road',
  'transit-line',
  'traffic-incident',
  'traffic-gridlock',
] as const;

export function TrafficMapBridge({ setMapCursor, onLayerStateChange }: ModuleMapBridgeProps) {
  const viewportLod = useCommandStore((s) => s.viewportLod);
  const setScenariosDrawerOpen = useCommandStore((s) => s.setScenariosDrawerOpen);

  const selectedEdgeId = useTrafficStore((s) => s.selectedEdgeId);
  const showVehicleFlow = useTrafficStore((s) => s.showVehicleFlow);
  const showTransitLines = useTrafficStore((s) => s.showTransitLines);
  const showDiversions = useTrafficStore((s) => s.showDiversions);
  const selectTrafficEdge = useTrafficStore((s) => s.selectEdge);

  const { data: trafficNetwork } = useTrafficNetworkQuery(true, 'all');
  const versionRef = useRef(0);

  const callbacks = useMemo(
    () => ({
      onHover: (target: TrafficHoverTarget | null, info: PickingInfo) => {
        if (target) {
          setMapCursor(true);
          setMapHoverTooltip({ x: info.x, y: info.y, ...target });
        } else {
          setMapCursor(false);
          clearMapHoverTooltipKinds(TRAFFIC_TOOLTIP_KINDS);
        }
      },
      onSelectEdge: (edge: TrafficEdge) => {
        setScenariosDrawerOpen(false);
        selectTrafficEdge(edge.id);
      },
      onSelectIncident: (inc: ActiveTrafficIncident) => {
        setScenariosDrawerOpen(false);
        selectTrafficEdge(inc.edge_id);
      },
      onSelectGridlocked: (st: GridlockedStreet) => {
        setScenariosDrawerOpen(false);
        selectTrafficEdge(st.edge_id);
      },
    }),
    [selectTrafficEdge, setMapCursor, setScenariosDrawerOpen],
  );

  const staticBundle = useMemo(
    () =>
      buildTrafficStaticLayers({
        network: trafficNetwork,
        selectedEdgeId,
        showTransitLines,
        showDiversions,
        lod: viewportLod,
        callbacks,
      }),
    [trafficNetwork, selectedEdgeId, showTransitLines, showDiversions, viewportLod, callbacks],
  );

  const vehicleTrips = useMemo(
    () => (trafficNetwork?.edges?.length ? buildTrafficVehicleTrips(trafficNetwork.edges, viewportLod) : []),
    [trafficNetwork?.edges, viewportLod],
  );

  const diversionTrips = useMemo(
    () =>
      trafficNetwork?.diversion_routes?.length
        ? buildTrafficDiversionTrips(trafficNetwork.diversion_routes, viewportLod)
        : [],
    [trafficNetwork?.diversion_routes, viewportLod],
  );

  useEffect(() => {
    versionRef.current += 1;
    onLayerStateChange({
      version: versionRef.current,
      shouldAnimate: showVehicleFlow,
      loopLength: TRAFFIC_LOOP_LENGTH,
      speedRate: 24,
      isCrosshairActive: false,
      compose: (baseLayers: Layer[], animTime: number, pulse: number) => {
        const dyn = buildTrafficDynamicLayers({
          network: trafficNetwork,
          vehicleTrips,
          diversionTrips,
          showVehicleFlow,
          showDiversions,
          currentTime: animTime,
          pulse,
          lod: viewportLod,
        });
        const layers: Layer[] = [
          ...baseLayers,
          ...staticBundle.transitLayers,
          ...staticBundle.roadLayers,
        ];
        if (dyn.incidentRoadPulseLayer) layers.push(dyn.incidentRoadPulseLayer);
        if (dyn.vehicleTripsLayer) layers.push(dyn.vehicleTripsLayer);
        layers.push(...staticBundle.diversionLayers);
        if (dyn.diversionTripsLayer) layers.push(dyn.diversionTripsLayer);
        if (dyn.gridlockBeaconPulseLayer) layers.push(dyn.gridlockBeaconPulseLayer);
        if (dyn.incidentBeaconPulseLayer) layers.push(dyn.incidentBeaconPulseLayer);
        layers.push(...staticBundle.overLayers);
        return layers;
      },
    });
  }, [
    onLayerStateChange,
    staticBundle,
    trafficNetwork,
    vehicleTrips,
    diversionTrips,
    showVehicleFlow,
    showDiversions,
    viewportLod,
  ]);

  useEffect(() => {
    return () => {
      clearMapHoverTooltipKinds(TRAFFIC_TOOLTIP_KINDS);
      setMapCursor(false);
      onLayerStateChange(IDLE_MODULE_LAYER_STATE);
    };
  }, [onLayerStateChange, setMapCursor]);

  return null;
}

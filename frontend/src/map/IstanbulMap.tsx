import { Suspense, useCallback, useEffect, useRef, useState } from 'react';
import { MapHoverTooltip } from './MapHoverTooltip';
import { BuildingInspectorCard } from '../components/hud/BuildingInspectorCard';
import { IDLE_MODULE_LAYER_STATE, type ModuleLayerState } from './mapAdapterTypes';
import { useMapLibreInstance } from './hooks/useMapLibreInstance';
import { useNativeBoundaryLayers } from './hooks/useNativeBoundaryLayers';
import { useBaseDeckLayers } from './hooks/useBaseDeckLayers';
import { useDeckAnimationLoop } from './hooks/useDeckAnimationLoop';
import { useBuildingInspector } from './hooks/useBuildingInspector';
import { getDomainModule } from '../modules/registry';
import { useCommandStore } from '../store/useCommandStore';
import type {
  DistrictFeatureCollection,
  LiveSeismicResponse,
  PilotFeatureCollection,
} from '../types';

interface IstanbulMapProps {
  districts?: DistrictFeatureCollection;
  pilotNeighborhoods?: PilotFeatureCollection;
  seismic?: LiveSeismicResponse;
}

/**
 * Slim city-agnostic 3D MapLibre + Deck.gl command map canvas.
 * Native MapLibre MSAA handles districts/neighborhoods with zero Z-fighting;
 * Deck.gl renders 3D skyline, metric columns, seismic markers, and the active
 * domain module's lazy-mounted MapBridge via MODULE_REGISTRY (OCP + DIP).
 */
export function IstanbulMap({ districts, pilotNeighborhoods, seismic }: IstanbulMapProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const [moduleState, setModuleState] = useState<ModuleLayerState>(IDLE_MODULE_LAYER_STATE);

  const activeModule = useCommandStore((s) => s.activeModule);
  const show3DTerrain = useCommandStore((s) => s.show3DTerrain);
  const viewportLod = useCommandStore((s) => s.viewportLod);
  const viewportZoom = useCommandStore((s) => s.viewportZoom);

  const domainModule = getDomainModule(activeModule);
  const ActiveMapBridge = domainModule?.MapBridge ?? null;
  const isNetworkOverlayMode = Boolean(ActiveMapBridge);
  const isCrosshairActive = moduleState.isCrosshairActive;

  const {
    mapRef,
    overlayRef,
    isDraggingRef,
    hoveredDistrictIdRef,
    hoveredNeighborhoodIdRef,
    mapReady,
    terrainRevision,
    tileNotice,
  } = useMapLibreInstance(containerRef);

  const setMapCursor = useCallback(
    (pointer: boolean) => {
      const canvas = mapRef.current?.getCanvas();
      if (!canvas) return;
      canvas.style.cursor = pointer ? 'pointer' : isCrosshairActive ? 'crosshair' : '';
    },
    [mapRef, isCrosshairActive],
  );

  // Sync crosshair cursor & forward map clicks whenever pin / placement mode is active
  useEffect(() => {
    const map = mapRef.current;
    const canvas = map?.getCanvas();
    if (canvas) {
      canvas.style.cursor = isCrosshairActive ? 'crosshair' : '';
    }
    if (!map || !isCrosshairActive || !moduleState.onMapClick) return;
    const handler = (ev: maplibregl.MapMouseEvent) => {
      moduleState.onMapClick?.(ev.lngLat.lng, ev.lngLat.lat);
    };
    map.on('click', handler);
    return () => {
      map.off('click', handler);
    };
  }, [mapRef, isCrosshairActive, moduleState]);

  // Reset module layer state immediately when returning to overview
  useEffect(() => {
    if (!ActiveMapBridge) {
      setModuleState(IDLE_MODULE_LAYER_STATE);
    }
  }, [ActiveMapBridge]);

  useNativeBoundaryLayers({
    mapRef,
    overlayRef,
    isDraggingRef,
    hoveredDistrictIdRef,
    hoveredNeighborhoodIdRef,
    mapReady,
    districts,
    pilotNeighborhoods,
    isCrosshairModeActive: isCrosshairActive,
    isNetworkOverlayMode,
    setMapCursor,
  });

  const { baseLayers, nativeLayersCount, nativeEntitiesCount } = useBaseDeckLayers({
    districts,
    pilotNeighborhoods,
    seismic,
    isNetworkOverlayMode,
    setMapCursor,
  });

  const { inspectedBuilding, clearInspectedBuilding } = useBuildingInspector({
    mapRef,
    overlayRef,
    mapReady,
    isCrosshairActive,
  });

  useDeckAnimationLoop({
    mapRef,
    overlayRef,
    mapReady,
    show3DTerrain,
    terrainRevision,
    baseLayers,
    nativeLayersCount,
    nativeEntitiesCount,
    moduleState,
    viewportLod,
    viewportZoom,
  });

  return (
    <div className="fixed inset-0 z-0 select-none bg-[#040812]">
      <div ref={containerRef} className="h-full w-full" />

      <div
        className="pointer-events-none fixed inset-0"
        style={{
          background:
            'radial-gradient(circle at 50% 50%, transparent 62%, rgba(2, 6, 15, 0.58) 100%)',
        }}
      />

      {tileNotice && (
        <div className="pointer-events-none fixed bottom-20 left-1/2 z-10 -translate-x-1/2 rounded-full border border-amber-500/30 bg-slate-950/80 px-3 py-1 text-[11px] text-amber-300 backdrop-blur-md">
          {tileNotice}
        </div>
      )}

      {ActiveMapBridge && (
        <Suspense fallback={null}>
          <ActiveMapBridge
            key={activeModule}
            map={mapRef.current}
            mapReady={mapReady}
            setMapCursor={setMapCursor}
            onLayerStateChange={setModuleState}
          />
        </Suspense>
      )}

      {moduleState.banner}

      <BuildingInspectorCard
        building={inspectedBuilding}
        onClose={clearInspectedBuilding}
      />

      <MapHoverTooltip />
    </div>
  );
}

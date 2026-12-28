import { useEffect, useRef, useState, type RefObject } from 'react';
import maplibregl from 'maplibre-gl';
import { MapboxOverlay } from '@deck.gl/mapbox';
import { ISTANBUL_DARK_STYLE } from '../styles';
import { CAMERA_PRESETS } from '../cameraPresets';
import { clearMapHoverTooltipKinds } from '../tooltipStore';
import { getMapBoundsTuple } from '../mapGeometry';
import { ensureProceduralBuildingLayers } from '../proceduralFacades';
import { probeAndRegisterRealBuildingsSource } from '../realBuildingsSource';
import { clearTerrainDrapeLayers, ensureTerrainDrapeLayers } from '../terrainDrapeManager';
import { syncMapTerrain, TERRAIN_DEM_SOURCE_ID } from '../terrainManager';
import { useCommandStore } from '../../store/useCommandStore';
import {
  computeLodWithHysteresis,
  expandAndQuantizeBbox,
  formatBboxParam,
  isViewportInsidePadded,
  type ViewportBbox,
  type ViewportLod,
} from '../../lib/viewportLod';
import { updatePerfMeta } from '../../lib/usePerfTelemetry';

const DISTRICT_TOOLTIP_KINDS = ['district'] as const;
const NEIGHBORHOOD_TOOLTIP_KINDS = ['neighborhood'] as const;

function addNativeBoundarySourcesAndLayers(map: maplibregl.Map): void {
  const emptyCollection: GeoJSON.FeatureCollection = { type: 'FeatureCollection', features: [] };
  const beforeRoads = map.getLayer('roads-minor')
    ? 'roads-minor'
    : map.getLayer('buildings-3d')
      ? 'buildings-3d'
      : undefined;
  const beforeLabels = map.getLayer('place-neighbourhood') ? 'place-neighbourhood' : undefined;

  if (!map.getSource('twin-districts')) {
    map.addSource('twin-districts', { type: 'geojson', data: emptyCollection });
  }
  if (!map.getSource('twin-neighborhoods')) {
    map.addSource('twin-neighborhoods', { type: 'geojson', data: emptyCollection });
  }

  if (!map.getLayer('twin-districts-fill')) {
    map.addLayer(
      {
        id: 'twin-districts-fill',
        type: 'fill',
        source: 'twin-districts',
        paint: {
          'fill-color': [
            'case',
            ['boolean', ['feature-state', 'hover'], false],
            '#38bdf8',
            ['coalesce', ['get', '_fillColor'], '#0ea5e9'],
          ],
          'fill-opacity': [
            'case',
            ['boolean', ['feature-state', 'hover'], false],
            ['coalesce', ['get', '_hoverFillOpacity'], 0.34],
            ['coalesce', ['get', '_fillOpacity'], 0.18],
          ],
          'fill-antialias': true,
        },
      },
      beforeRoads,
    );
  }

  if (!map.getLayer('twin-neighborhoods-fill')) {
    map.addLayer(
      {
        id: 'twin-neighborhoods-fill',
        type: 'fill',
        source: 'twin-neighborhoods',
        paint: {
          'fill-color': '#22d3ee',
          'fill-opacity': [
            'case',
            ['boolean', ['feature-state', 'hover'], false],
            ['coalesce', ['get', '_hoverFillOpacity'], 0.22],
            ['coalesce', ['get', '_fillOpacity'], 0.06],
          ],
          'fill-antialias': true,
        },
      },
      beforeRoads,
    );
  }

  if (!map.getLayer('twin-districts-outline')) {
    map.addLayer(
      {
        id: 'twin-districts-outline',
        type: 'line',
        source: 'twin-districts',
        layout: { 'line-join': 'round', 'line-cap': 'round' },
        paint: {
          'line-color': [
            'case',
            ['boolean', ['feature-state', 'hover'], false],
            '#bae6fd',
            ['coalesce', ['get', '_lineColor'], '#38bdf8'],
          ],
          'line-width': [
            'case',
            ['boolean', ['feature-state', 'hover'], false],
            ['+', ['coalesce', ['get', '_lineWidth'], 1.2], 0.9],
            ['coalesce', ['get', '_lineWidth'], 1.2],
          ],
          'line-opacity': ['coalesce', ['get', '_lineOpacity'], 0.72],
          'line-blur': 0.45,
        },
      },
      beforeLabels,
    );
  }

  if (!map.getLayer('twin-neighborhoods-outline')) {
    map.addLayer(
      {
        id: 'twin-neighborhoods-outline',
        type: 'line',
        source: 'twin-neighborhoods',
        layout: { 'line-join': 'round', 'line-cap': 'round' },
        paint: {
          'line-color': [
            'case',
            ['boolean', ['feature-state', 'hover'], false],
            '#cffafe',
            '#38e0ff',
          ],
          'line-width': ['case', ['boolean', ['feature-state', 'hover'], false], 2.5, 1.6],
          'line-opacity': [
            'case',
            ['boolean', ['feature-state', 'hover'], false],
            0.96,
            ['coalesce', ['get', '_lineOpacity'], 0.78],
          ],
          'line-blur': 0.4,
        },
      },
      beforeLabels,
    );
  }
}

export interface MapLibreInstanceResult {
  mapRef: RefObject<maplibregl.Map | null>;
  overlayRef: RefObject<MapboxOverlay | null>;
  isDraggingRef: RefObject<boolean>;
  hoveredDistrictIdRef: RefObject<string | number | null>;
  hoveredNeighborhoodIdRef: RefObject<string | number | null>;
  mapReady: boolean;
  terrainRevision: number;
  tileNotice: string | null;
}

export function useMapLibreInstance(
  containerRef: RefObject<HTMLDivElement | null>,
): MapLibreInstanceResult {
  const mapRef = useRef<maplibregl.Map | null>(null);
  const overlayRef = useRef<MapboxOverlay | null>(null);
  const lastLodRef = useRef<ViewportLod>(0);
  const lastPaddedBboxRef = useRef<ViewportBbox | null>(null);
  const isDraggingRef = useRef<boolean>(false);
  const hoveredDistrictIdRef = useRef<string | number | null>(null);
  const hoveredNeighborhoodIdRef = useRef<string | number | null>(null);

  const [mapReady, setMapReady] = useState(false);
  const [realBuildingsReady, setRealBuildingsReady] = useState(false);
  const [terrainRevision, setTerrainRevision] = useState(0);
  const [tileNotice, setTileNotice] = useState<string | null>(null);
  const terrainNeedsSyncRef = useRef<boolean>(true);
  const show3DTerrainRef = useRef<boolean>(true);

  const activeCitySlug = useCommandStore((s) => s.activeCitySlug);
  const activeModule = useCommandStore((s) => s.activeModule);
  const cameraTarget = useCommandStore((s) => s.cameraTarget);
  const cameraNonce = useCommandStore((s) => s.cameraNonce);
  const mapThemeMode = useCommandStore((s) => s.mapThemeMode);
  const show3DBuildings = useCommandStore((s) => s.show3DBuildings);
  const show3DTerrain = useCommandStore((s) => s.show3DTerrain);
  const showMartinMvt = useCommandStore((s) => s.showMartinMvt);
  const setViewportLodState = useCommandStore((s) => s.setViewportLodState);

  show3DTerrainRef.current = show3DTerrain;

  useEffect(() => {
    lastLodRef.current = 0;
    lastPaddedBboxRef.current = null;
    terrainNeedsSyncRef.current = true;
  }, [activeCitySlug]);

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;

    const initial = CAMERA_PRESETS.istanbul;
    const map = new maplibregl.Map({
      container: containerRef.current,
      style: ISTANBUL_DARK_STYLE,
      center: [initial.lng, initial.lat],
      zoom: initial.zoom,
      pitch: initial.pitch,
      bearing: initial.bearing,
      maxPitch: 75,
      minZoom: 8.5,
      maxZoom: 18.2,
      attributionControl: { compact: true },
      canvasContextAttributes: { antialias: true, depth: true, stencil: true },
    });

    const overlay = new MapboxOverlay({ interleaved: true, layers: [] });
    map.addControl(overlay as unknown as maplibregl.IControl);

    let lastZoomThrottleTs = 0;
    let zoomTrailingTimer: number | null = null;
    let moveEndDebounceTimer: number | null = null;
    let terrainBumpTimer: number | null = null;

    const scheduleTerrainElevationRefresh = (delayMs = 220) => {
      if (!show3DTerrainRef.current || isDraggingRef.current) return;
      if (terrainBumpTimer !== null) window.clearTimeout(terrainBumpTimer);
      terrainBumpTimer = window.setTimeout(() => {
        terrainBumpTimer = null;
        if (!show3DTerrainRef.current || isDraggingRef.current) return;
        const c = map.getCenter();
        const qElev = map.queryTerrainElevation([c.lng, c.lat]);
        const tElev = (map as unknown as { transform?: { elevation?: number } }).transform?.elevation;
        // MapLibre v5 can leave transform.elevation stale after an async city flyTo before DEM tiles
        // decode (e.g. -31m from Istanbul Sea -> Ankara +1458m plateau). Re-clamp center elevation cleanly.
        if (
          !map.isMoving() &&
          typeof qElev === 'number' &&
          Number.isFinite(qElev) &&
          Math.abs((typeof tElev === 'number' ? tElev : 0) - Math.max(0, qElev)) > 35 &&
          typeof map.setCenterElevation === 'function'
        ) {
          map.setCenterElevation(Math.max(0, qElev));
        }
        setTerrainRevision((r) => r + 1);
      }, delayMs);
    };

    const commitViewportState = (fromMoveEnd: boolean) => {
      const zoom = Math.round(map.getZoom() * 100) / 100;
      const prevLod = lastLodRef.current;
      const nextLod = computeLodWithHysteresis(zoom, prevLod);

      if (nextLod === 0) {
        lastLodRef.current = 0;
        lastPaddedBboxRef.current = null;
        setViewportLodState(0, zoom, null);
        updatePerfMeta({ lod: 0, zoom });
        return;
      }

      const viewBounds = getMapBoundsTuple(map);
      if (
        nextLod === prevLod &&
        lastPaddedBboxRef.current !== null &&
        (!fromMoveEnd || isViewportInsidePadded(viewBounds, lastPaddedBboxRef.current))
      ) {
        setViewportLodState(nextLod, zoom, formatBboxParam(lastPaddedBboxRef.current));
        updatePerfMeta({ lod: nextLod, zoom });
        return;
      }

      const nextPadded = expandAndQuantizeBbox(viewBounds, nextLod);
      lastLodRef.current = nextLod;
      lastPaddedBboxRef.current = nextPadded;
      setViewportLodState(nextLod, zoom, formatBboxParam(nextPadded));
      updatePerfMeta({ lod: nextLod, zoom });
    };

    const handleZoom = () => {
      const now = performance.now();
      if (now - lastZoomThrottleTs >= 100) {
        lastZoomThrottleTs = now;
        commitViewportState(false);
      } else if (zoomTrailingTimer === null) {
        zoomTrailingTimer = window.setTimeout(() => {
          zoomTrailingTimer = null;
          lastZoomThrottleTs = performance.now();
          commitViewportState(false);
        }, 100);
      }
    };

    const handleMoveEnd = () => {
      terrainNeedsSyncRef.current = true;
      if (moveEndDebounceTimer !== null) window.clearTimeout(moveEndDebounceTimer);
      moveEndDebounceTimer = window.setTimeout(() => {
        moveEndDebounceTimer = null;
        commitViewportState(true);
        scheduleTerrainElevationRefresh(140);
      }, 180);
    };

    const handleSourceData = (ev: maplibregl.MapSourceDataEvent) => {
      if (
        show3DTerrainRef.current &&
        ev.sourceId === TERRAIN_DEM_SOURCE_ID &&
        (ev.isSourceLoaded || Boolean((ev as { tile?: unknown }).tile))
      ) {
        terrainNeedsSyncRef.current = true;
        scheduleTerrainElevationRefresh(240);
      }
    };

    const handleIdle = () => {
      if (show3DTerrainRef.current && terrainNeedsSyncRef.current) {
        terrainNeedsSyncRef.current = false;
        scheduleTerrainElevationRefresh(80);
      }
    };

    const clearNativeHoverStates = () => {
      if (hoveredDistrictIdRef.current !== null && map.getSource('twin-districts')) {
        map.setFeatureState({ source: 'twin-districts', id: hoveredDistrictIdRef.current }, { hover: false });
        hoveredDistrictIdRef.current = null;
      }
      if (hoveredNeighborhoodIdRef.current !== null && map.getSource('twin-neighborhoods')) {
        map.setFeatureState({ source: 'twin-neighborhoods', id: hoveredNeighborhoodIdRef.current }, { hover: false });
        hoveredNeighborhoodIdRef.current = null;
      }
    };

    const handleInteractionStart = () => {
      isDraggingRef.current = true;
      clearNativeHoverStates();
      clearMapHoverTooltipKinds(DISTRICT_TOOLTIP_KINDS);
      clearMapHoverTooltipKinds(NEIGHBORHOOD_TOOLTIP_KINDS);
    };
    const handleInteractionEnd = () => {
      isDraggingRef.current = false;
    };

    map.on('load', () => {
      addNativeBoundarySourcesAndLayers(map);
      ensureTerrainDrapeLayers(map);
      setMapReady(true);
      commitViewportState(true);
    });

    map.on('dragstart', handleInteractionStart);
    map.on('rotatestart', handleInteractionStart);
    map.on('pitchstart', handleInteractionStart);
    map.on('dragend', handleInteractionEnd);
    map.on('rotateend', handleInteractionEnd);
    map.on('pitchend', handleInteractionEnd);
    map.on('zoom', handleZoom);
    map.on('moveend', handleMoveEnd);
    map.on('sourcedata', handleSourceData);
    map.on('idle', handleIdle);

    map.on('error', (ev) => {
      const msg = ev?.error?.message || '';
      if (msg.includes('elevation-tiles-prod')) {
        return;
      }
      if (msg.includes('openfreemap') || msg.includes('Failed to fetch') || msg.includes('NetworkError')) {
        setTileNotice('Çevrimdışı vektör harita modu — 3B ilçe katmanları aktif');
      }
    });

    mapRef.current = map;
    overlayRef.current = overlay;

    return () => {
      if (zoomTrailingTimer !== null) window.clearTimeout(zoomTrailingTimer);
      if (moveEndDebounceTimer !== null) window.clearTimeout(moveEndDebounceTimer);
      if (terrainBumpTimer !== null) window.clearTimeout(terrainBumpTimer);
      map.off('dragstart', handleInteractionStart);
      map.off('rotatestart', handleInteractionStart);
      map.off('pitchstart', handleInteractionStart);
      map.off('dragend', handleInteractionEnd);
      map.off('rotateend', handleInteractionEnd);
      map.off('pitchend', handleInteractionEnd);
      map.off('zoom', handleZoom);
      map.off('moveend', handleMoveEnd);
      map.off('sourcedata', handleSourceData);
      map.off('idle', handleIdle);
      try {
        clearTerrainDrapeLayers(map);
        map.removeControl(overlay as unknown as maplibregl.IControl);
      } catch {
        // ignore teardown errors
      }
      map.remove();
      mapRef.current = null;
      overlayRef.current = null;
      setMapReady(false);
    };
  }, [containerRef, setViewportLodState]);

  // Smooth camera transitions on cameraTarget / cameraNonce updates
  useEffect(() => {
    const map = mapRef.current;
    if (!map || cameraNonce === 0) return;
    if (!Number.isFinite(cameraTarget.lng) || !Number.isFinite(cameraTarget.lat)) return;
    map.flyTo({
      center: [cameraTarget.lng, cameraTarget.lat],
      zoom: cameraTarget.zoom,
      pitch: cameraTarget.pitch,
      bearing: cameraTarget.bearing,
      duration: cameraTarget.duration ?? 1500,
      essential: true,
      curve: 1.35,
    });
  }, [cameraTarget, cameraNonce]);

  // Probe Martin once on mapReady to mount real-height GlobalBuildingAtlas PMTiles if built
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReady) return;
    const controller = new AbortController();
    probeAndRegisterRealBuildingsSource(map, controller.signal).then((available) => {
      if (!controller.signal.aborted) {
        setRealBuildingsReady(available);
      }
    });
    return () => {
      controller.abort();
    };
  }, [mapReady]);

  // Apply architectural 3D building shading, 3D DEM terrain/hillshade & dynamic atmosphere lighting
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReady) return;
    syncMapTerrain(map, mapThemeMode, show3DTerrain);
    ensureProceduralBuildingLayers(map, mapThemeMode, show3DBuildings, realBuildingsReady);
    ensureTerrainDrapeLayers(map);
    terrainNeedsSyncRef.current = true;
    setTerrainRevision((r) => r + 1);
  }, [show3DBuildings, show3DTerrain, mapThemeMode, mapReady, realBuildingsReady]);

  // Refresh DEM elevation cache when switching simulation modules so new overlays sample freshly decoded tiles
  useEffect(() => {
    if (!mapReady || !show3DTerrain) return;
    terrainNeedsSyncRef.current = true;
    setTerrainRevision((r) => r + 1);
  }, [activeModule, mapReady, show3DTerrain]);

  // Native terrain-draped PostGIS MVT boundary overlay (never buries underground on 3D terrain)
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReady) return;
    const MVT_SOURCE_ID = 'twin-martin-mvt';
    const MVT_LINE_ID = 'twin-martin-mvt-line';

    if (map.getLayer(MVT_LINE_ID)) map.removeLayer(MVT_LINE_ID);
    if (map.getSource(MVT_SOURCE_ID)) map.removeSource(MVT_SOURCE_ID);

    if (!showMartinMvt) return;

    const origin = window.location.origin;
    map.addSource(MVT_SOURCE_ID, {
      type: 'vector',
      tiles: [
        `${origin}/tiles/mvt_districts/{z}/{x}/{y}?city=${encodeURIComponent(activeCitySlug)}`,
      ],
      minzoom: 4,
      maxzoom: 16,
    });
    const beforeLabels = map.getLayer('place-neighbourhood') ? 'place-neighbourhood' : undefined;
    map.addLayer(
      {
        id: MVT_LINE_ID,
        type: 'line',
        source: MVT_SOURCE_ID,
        'source-layer': 'mvt_districts',
        layout: { 'line-join': 'round', 'line-cap': 'round' },
        paint: {
          'line-color': '#34d399',
          'line-width': 1.8,
          'line-opacity': 0.85,
        },
      },
      beforeLabels,
    );
  }, [showMartinMvt, activeCitySlug, mapReady]);

  return {
    mapRef,
    overlayRef,
    isDraggingRef,
    hoveredDistrictIdRef,
    hoveredNeighborhoodIdRef,
    mapReady,
    terrainRevision,
    tileNotice,
  };
}

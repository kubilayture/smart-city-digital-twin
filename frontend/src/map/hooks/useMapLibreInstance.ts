import { useEffect, useRef, useState, type RefObject } from 'react';
import maplibregl from 'maplibre-gl';
import { MapboxOverlay } from '@deck.gl/mapbox';
import { ISTANBUL_DARK_STYLE } from '../styles';
import { CAMERA_PRESETS } from '../cameraPresets';
import { clearMapHoverTooltipKinds } from '../tooltipStore';
import { getMapBoundsTuple } from '../mapGeometry';
import { ensureProceduralBuildingLayers } from '../proceduralFacades';
import { IconicLandmarks3DLayer } from '../iconicLandmarks3D';
import { useCommandStore } from '../../store/useCommandStore';
import { getActiveCityManifest } from '../../store/slices/citySlice';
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
  tileNotice: string | null;
}

export function useMapLibreInstance(
  containerRef: RefObject<HTMLDivElement | null>,
): MapLibreInstanceResult {
  const mapRef = useRef<maplibregl.Map | null>(null);
  const overlayRef = useRef<MapboxOverlay | null>(null);
  const landmarksLayerRef = useRef<IconicLandmarks3DLayer | null>(null);
  const lastLodRef = useRef<ViewportLod>(0);
  const lastPaddedBboxRef = useRef<ViewportBbox | null>(null);
  const isDraggingRef = useRef<boolean>(false);
  const hoveredDistrictIdRef = useRef<string | number | null>(null);
  const hoveredNeighborhoodIdRef = useRef<string | number | null>(null);

  const [mapReady, setMapReady] = useState(false);
  const [tileNotice, setTileNotice] = useState<string | null>(null);

  const activeCity = useCommandStore(getActiveCityManifest);
  const activeCitySlug = useCommandStore((s) => s.activeCitySlug);
  const cameraTarget = useCommandStore((s) => s.cameraTarget);
  const cameraNonce = useCommandStore((s) => s.cameraNonce);
  const mapThemeMode = useCommandStore((s) => s.mapThemeMode);
  const show3DBuildings = useCommandStore((s) => s.show3DBuildings);
  const setViewportLodState = useCommandStore((s) => s.setViewportLodState);

  useEffect(() => {
    lastLodRef.current = 0;
    lastPaddedBboxRef.current = null;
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
      if (moveEndDebounceTimer !== null) window.clearTimeout(moveEndDebounceTimer);
      moveEndDebounceTimer = window.setTimeout(() => {
        moveEndDebounceTimer = null;
        commitViewportState(true);
      }, 180);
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

    map.on('error', (ev) => {
      const msg = ev?.error?.message || '';
      if (msg.includes('openfreemap') || msg.includes('Failed to fetch') || msg.includes('NetworkError')) {
        setTileNotice('Çevrimdışı vektör harita modu — 3B ilçe katmanları aktif');
      }
    });

    mapRef.current = map;
    overlayRef.current = overlay;

    return () => {
      if (zoomTrailingTimer !== null) window.clearTimeout(zoomTrailingTimer);
      if (moveEndDebounceTimer !== null) window.clearTimeout(moveEndDebounceTimer);
      map.off('dragstart', handleInteractionStart);
      map.off('rotatestart', handleInteractionStart);
      map.off('pitchstart', handleInteractionStart);
      map.off('dragend', handleInteractionEnd);
      map.off('rotateend', handleInteractionEnd);
      map.off('pitchend', handleInteractionEnd);
      map.off('zoom', handleZoom);
      map.off('moveend', handleMoveEnd);
      try {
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

  // Apply procedural architectural facades, dynamic lighting & iconic 3D landmark meshes
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReady) return;
    ensureProceduralBuildingLayers(map, mapThemeMode, show3DBuildings);

    const landmarks = activeCity.landmarks ?? [];
    if (!landmarksLayerRef.current) {
      const layer = new IconicLandmarks3DLayer(landmarks, mapThemeMode, show3DBuildings);
      landmarksLayerRef.current = layer;
      if (!map.getLayer(layer.id)) {
        const beforeLabels = map.getLayer('place-neighbourhood') ? 'place-neighbourhood' : undefined;
        map.addLayer(layer, beforeLabels);
      }
    } else {
      landmarksLayerRef.current.update(landmarks, mapThemeMode, show3DBuildings);
    }
  }, [show3DBuildings, mapThemeMode, activeCity.landmarks, mapReady]);

  return {
    mapRef,
    overlayRef,
    isDraggingRef,
    hoveredDistrictIdRef,
    hoveredNeighborhoodIdRef,
    mapReady,
    tileNotice,
  };
}

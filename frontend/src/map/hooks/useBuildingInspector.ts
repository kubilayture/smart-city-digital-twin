import { useCallback, useEffect, useRef, useState, type RefObject } from 'react';
import type maplibregl from 'maplibre-gl';
import type { MapboxOverlay } from '@deck.gl/mapbox';
import { DEFAULT_TERRAIN_EXAGGERATION } from '../terrainManager';
import { pickSingleBuildingFromHits } from '../buildingPicking';
import { useCommandStore } from '../../store/useCommandStore';

export interface ReverseGeocodeResult {
  available: boolean;
  lat: number;
  lng: number;
  building_name: string | null;
  road: string | null;
  house_number: string | null;
  neighbourhood: string | null;
  district: string | null;
  city: string | null;
  postcode: string | null;
  category: string | null;
  display_name: string | null;
  source: string;
  cached: boolean;
}

export interface InspectedBuilding {
  lng: number;
  lat: number;
  heightM: number;
  estimatedFloors: number;
  groundElevationM: number | null;
  loading: boolean;
  address: ReverseGeocodeResult | null;
}

const HIGHLIGHT_SOURCE_ID = 'twin-selected-building';
const HIGHLIGHT_EXTRUSION_ID = 'twin-selected-building-highlight';
const HIGHLIGHT_OUTLINE_ID = 'twin-selected-building-outline';
const BUILDING_QUERY_LAYERS = ['buildings-3d-roofs', 'buildings-3d-body'] as const;

const EMPTY_FC: GeoJSON.FeatureCollection = { type: 'FeatureCollection', features: [] };

function ensureHighlightLayer(map: maplibregl.Map): void {
  if (!map.getSource(HIGHLIGHT_SOURCE_ID)) {
    map.addSource(HIGHLIGHT_SOURCE_ID, { type: 'geojson', data: EMPTY_FC });
  }
  const beforeLabels = map.getLayer('place-neighbourhood') ? 'place-neighbourhood' : undefined;
  if (!map.getLayer(HIGHLIGHT_OUTLINE_ID)) {
    map.addLayer(
      {
        id: HIGHLIGHT_OUTLINE_ID,
        type: 'line',
        source: HIGHLIGHT_SOURCE_ID,
        paint: {
          'line-color': '#7dd3fc',
          'line-width': 2.5,
          'line-opacity': 0.95,
        },
      },
      beforeLabels,
    );
  }
  if (!map.getLayer(HIGHLIGHT_EXTRUSION_ID)) {
    map.addLayer(
      {
        id: HIGHLIGHT_EXTRUSION_ID,
        type: 'fill-extrusion',
        source: HIGHLIGHT_SOURCE_ID,
        paint: {
          'fill-extrusion-color': '#38bdf8',
          'fill-extrusion-height': ['coalesce', ['get', '_highlightHeight'], 16],
          'fill-extrusion-base': ['coalesce', ['get', '_highlightBase'], 0],
          'fill-extrusion-opacity': 0.65,
          'fill-extrusion-vertical-gradient': false,
        },
      },
      beforeLabels,
    );
  }
}

function setHighlightGeometry(
  map: maplibregl.Map | null,
  geometry: GeoJSON.Polygon | null,
  heightM = 16,
  baseM = 0,
): void {
  if (!map) return;
  const src = map.getSource(HIGHLIGHT_SOURCE_ID) as maplibregl.GeoJSONSource | undefined;
  if (!src) return;
  if (!geometry) {
    src.setData(EMPTY_FC);
    return;
  }
  src.setData({
    type: 'FeatureCollection',
    features: [
      {
        type: 'Feature',
        geometry,
        properties: {
          _highlightHeight: heightM + 0.5,
          _highlightBase: baseM,
        },
      },
    ],
  });
}

interface UseBuildingInspectorParams {
  mapRef: RefObject<maplibregl.Map | null>;
  overlayRef: RefObject<MapboxOverlay | null>;
  mapReady: boolean;
  isCrosshairActive: boolean;
}

export function useBuildingInspector({
  mapRef,
  overlayRef,
  mapReady,
  isCrosshairActive,
}: UseBuildingInspectorParams): {
  inspectedBuilding: InspectedBuilding | null;
  clearInspectedBuilding: () => void;
} {
  const [inspectedBuilding, setInspectedBuilding] = useState<InspectedBuilding | null>(null);
  const abortRef = useRef<AbortController | null>(null);
  const activeCitySlug = useCommandStore((s) => s.activeCitySlug);
  const show3DBuildings = useCommandStore((s) => s.show3DBuildings);
  const show3DTerrain = useCommandStore((s) => s.show3DTerrain);
  const show3DTerrainRef = useRef(show3DTerrain);
  show3DTerrainRef.current = show3DTerrain;
  const isCrosshairRef = useRef(isCrosshairActive);
  isCrosshairRef.current = isCrosshairActive;

  const clearInspectedBuilding = useCallback(() => {
    abortRef.current?.abort();
    abortRef.current = null;
    setInspectedBuilding(null);
    setHighlightGeometry(mapRef.current, null);
  }, [mapRef]);

  // Clear building selection when switching city, hiding 3D buildings, or entering placement mode
  useEffect(() => {
    clearInspectedBuilding();
  }, [activeCitySlug, show3DBuildings, isCrosshairActive, clearInspectedBuilding]);

  // Escape key closes inspector cleanly
  useEffect(() => {
    if (!inspectedBuilding) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') clearInspectedBuilding();
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [inspectedBuilding, clearInspectedBuilding]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReady) return;
    ensureHighlightLayer(map);

    const handleClick = (ev: maplibregl.MapMouseEvent) => {
      if (isCrosshairRef.current) return;
      if (map.getZoom() < 13.0) {
        clearInspectedBuilding();
        return;
      }

      // Let Deck.gl pickable infrastructure nodes (valves, substations, hospitals, schools) win
      try {
        const picked = overlayRef.current?.pickObject({ x: ev.point.x, y: ev.point.y, radius: 5 });
        if (picked?.object) {
          clearInspectedBuilding();
          return;
        }
      } catch {
        // continue to building inspection
      }

      const activeLayers = BUILDING_QUERY_LAYERS.filter((id) => Boolean(map.getLayer(id)));
      if (activeLayers.length === 0) return;

      const hits = map.queryRenderedFeatures(
        [
          [ev.point.x - 6, ev.point.y - 6],
          [ev.point.x + 6, ev.point.y + 6],
        ],
        { layers: activeLayers },
      );
      if (hits.length === 0) {
        clearInspectedBuilding();
        return;
      }

      const single = pickSingleBuildingFromHits(map, hits, ev.point, ev.lngLat);
      if (!single) {
        clearInspectedBuilding();
        return;
      }

      const { polygon, queryLngLat, heightM, baseM } = single;
      const estimatedFloors = Math.max(1, Math.round(heightM / 3.2));
      const [lng, lat] = queryLngLat;

      let groundElevationM: number | null = null;
      try {
        const qElev = map.queryTerrainElevation([lng, lat]);
        if (typeof qElev === 'number' && Number.isFinite(qElev)) {
          const factor =
            show3DTerrainRef.current && map.getTerrain() ? DEFAULT_TERRAIN_EXAGGERATION : 1;
          groundElevationM = Math.max(0, Math.round(qElev / factor));
        }
      } catch {
        groundElevationM = null;
      }

      setHighlightGeometry(map, polygon, heightM, baseM);

      abortRef.current?.abort();
      const controller = new AbortController();
      abortRef.current = controller;

      setInspectedBuilding({
        lng,
        lat,
        heightM,
        estimatedFloors,
        groundElevationM,
        loading: true,
        address: null,
      });

      fetch(`/api/v1/geo/reverse?lat=${lat.toFixed(6)}&lng=${lng.toFixed(6)}`, {
        signal: controller.signal,
      })
        .then((res) => (res.ok ? res.json() : null))
        .then((data: ReverseGeocodeResult | null) => {
          if (controller.signal.aborted) return;
          setInspectedBuilding((prev) =>
            prev ? { ...prev, loading: false, address: data } : null,
          );
        })
        .catch(() => {
          if (controller.signal.aborted) return;
          setInspectedBuilding((prev) =>
            prev ? { ...prev, loading: false, address: null } : null,
          );
        });
    };

    map.on('click', handleClick);
    return () => {
      map.off('click', handleClick);
    };
  }, [mapRef, overlayRef, mapReady, clearInspectedBuilding]);

  return { inspectedBuilding, clearInspectedBuilding };
}

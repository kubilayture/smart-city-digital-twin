import { useEffect, useRef, type RefObject } from 'react';
import type maplibregl from 'maplibre-gl';
import type { MapboxOverlay } from '@deck.gl/mapbox';
import { clearMapHoverTooltipKinds, setMapHoverTooltip } from '../tooltipStore';
import { useCommandStore } from '../../store/useCommandStore';
import { getDistrictMetricValue, MODULE_CONFIGS } from '../../lib/utils';
import type {
  DistrictFeature,
  DistrictFeatureCollection,
  DistrictProperties,
  PilotFeatureCollection,
  PilotNeighborhoodProperties,
} from '../../types';

const DISTRICT_TOOLTIP_KINDS = ['district'] as const;
const NEIGHBORHOOD_TOOLTIP_KINDS = ['neighborhood'] as const;

interface UseNativeBoundaryLayersParams {
  mapRef: RefObject<maplibregl.Map | null>;
  overlayRef: RefObject<MapboxOverlay | null>;
  isDraggingRef: RefObject<boolean>;
  hoveredDistrictIdRef: RefObject<string | number | null>;
  hoveredNeighborhoodIdRef: RefObject<string | number | null>;
  mapReady: boolean;
  districts?: DistrictFeatureCollection;
  pilotNeighborhoods?: PilotFeatureCollection;
  isCrosshairModeActive: boolean;
  isNetworkOverlayMode: boolean;
  setMapCursor: (pointer: boolean) => void;
}

export function useNativeBoundaryLayers({
  mapRef,
  overlayRef,
  isDraggingRef,
  hoveredDistrictIdRef,
  hoveredNeighborhoodIdRef,
  mapReady,
  districts,
  pilotNeighborhoods,
  isCrosshairModeActive,
  isNetworkOverlayMode,
  setMapCursor,
}: UseNativeBoundaryLayersParams) {
  const districtBySlugRef = useRef<Map<string, DistrictProperties>>(new Map());
  const neighborhoodByIdRef = useRef<Map<string, PilotNeighborhoodProperties>>(new Map());
  const interactionFlagsRef = useRef({ isCrosshairModeActive, isNetworkOverlayMode });

  const activeCitySlug = useCommandStore((s) => s.activeCitySlug);
  const activeModule = useCommandStore((s) => s.activeModule);
  const selectedDistrictSlug = useCommandStore((s) => s.selectedDistrictSlug);
  const activePilotSlug = useCommandStore((s) => s.activePilotSlug);
  const viewportZoom = useCommandStore((s) => s.viewportZoom);
  const selectDistrict = useCommandStore((s) => s.selectDistrict);

  interactionFlagsRef.current = { isCrosshairModeActive, isNetworkOverlayMode };

  // Clear stale hover state when switching district or city
  useEffect(() => {
    const map = mapRef.current;
    if (map && mapReady) {
      if (hoveredDistrictIdRef.current !== null && map.getSource('twin-districts')) {
        map.setFeatureState({ source: 'twin-districts', id: hoveredDistrictIdRef.current }, { hover: false });
        hoveredDistrictIdRef.current = null;
      }
      if (hoveredNeighborhoodIdRef.current !== null && map.getSource('twin-neighborhoods')) {
        map.setFeatureState({ source: 'twin-neighborhoods', id: hoveredNeighborhoodIdRef.current }, { hover: false });
        hoveredNeighborhoodIdRef.current = null;
      }
    }
    clearMapHoverTooltipKinds(NEIGHBORHOOD_TOOLTIP_KINDS);
    clearMapHoverTooltipKinds(DISTRICT_TOOLTIP_KINDS);
  }, [selectedDistrictSlug, activeCitySlug, mapReady, mapRef, hoveredDistrictIdRef, hoveredNeighborhoodIdRef]);

  // Sync GeoJSON data into native MSAA MapLibre sources
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReady) return;

    const modCfg = MODULE_CONFIGS[activeModule];
    const [r, g, b] = modCfg.accentRgb;
    const features: DistrictFeature[] = districts?.features ?? [];
    const isStreetBuildingZoom = viewportZoom >= 13.0;

    const districtSource = map.getSource('twin-districts') as maplibregl.GeoJSONSource | undefined;
    if (districtSource) {
      const nextDistrictMap = new Map<string, DistrictProperties>();
      const overlayScale = (isNetworkOverlayMode ? 0.42 : 1) * (isStreetBuildingZoom ? 0.36 : 1);

      const styledDistrictFeatures = features.map((f, idx) => {
        const props = f.properties;
        const slug = props.slug;
        nextDistrictMap.set(slug, props);

        const { normalized } = getDistrictMetricValue(props, activeModule);
        const isSelected = slug === selectedDistrictSlug;
        const isPilot = Boolean(props.is_pilot);
        const t = Math.max(0, Math.min(1, normalized));

        // Perceptual choropleth ramp (replaces vertical 3D poles with clean terrain-draped shading)
        const lowRgb: [number, number, number] = [18, 48, 78];
        const midRgb: [number, number, number] = [r, g, b];
        const highRgb: [number, number, number] = [
          Math.min(255, Math.round(r * 0.72 + 125)),
          Math.min(255, Math.round(g * 0.78 + 75)),
          Math.min(255, Math.round(b * 0.52 + 40)),
        ];
        const mixRgb = (
          a: [number, number, number],
          c: [number, number, number],
          k: number,
        ): string =>
          `rgb(${Math.round(a[0] + (c[0] - a[0]) * k)}, ${Math.round(a[1] + (c[1] - a[1]) * k)}, ${Math.round(a[2] + (c[2] - a[2]) * k)})`;

        let fillColor: string;
        let fillOpacity: number;
        if (isSelected) {
          fillColor = '#38bdf8';
          fillOpacity = Number(((118 / 255) * overlayScale).toFixed(3));
        } else {
          fillColor = t < 0.55 ? mixRgb(lowRgb, midRgb, t / 0.55) : mixRgb(midRgb, highRgb, (t - 0.55) / 0.45);
          const baseAlpha = (isPilot ? 54 : 36) + t * 76;
          fillOpacity = Number(((baseAlpha / 255) * overlayScale).toFixed(3));
        }

        return {
          type: 'Feature' as const,
          id: typeof f.id === 'number' ? f.id : idx + 1,
          geometry: f.geometry,
          properties: {
            slug,
            _fillColor: fillColor,
            _fillOpacity: fillOpacity,
            _hoverFillOpacity: isStreetBuildingZoom ? 0.06 : 0.3,
            _lineColor: isSelected ? '#7dd3fc' : isPilot ? '#22d3ee' : `rgb(${r}, ${g}, ${b})`,
            _lineOpacity: isSelected
              ? 0.94
              : isPilot
                ? isNetworkOverlayMode
                  ? 0.68
                  : 0.86
                : isNetworkOverlayMode
                  ? 0.28
                  : 0.42,
            _lineWidth: isSelected ? 2.5 : isPilot ? 1.8 : 1.15,
          },
        };
      });

      districtBySlugRef.current = nextDistrictMap;
      districtSource.setData({ type: 'FeatureCollection', features: styledDistrictFeatures });
    }

    const neighborhoodSource = map.getSource('twin-neighborhoods') as
      | maplibregl.GeoJSONSource
      | undefined;
    if (neighborhoodSource) {
      const nextNbMap = new Map<string, PilotNeighborhoodProperties>();
      if ((selectedDistrictSlug || activePilotSlug) && pilotNeighborhoods?.features?.length) {
        const nbFillOpacity = isNetworkOverlayMode ? 0.03 : isStreetBuildingZoom ? 0.03 : 0.09;
        const nbHoverOpacity = isNetworkOverlayMode ? 0.06 : isStreetBuildingZoom ? 0.08 : 0.22;
        const nbLineOpacity = isNetworkOverlayMode ? 0.45 : 0.8;

        const styledNeighborhoods = pilotNeighborhoods.features.map((f, idx) => {
          const stableId = typeof f.id === 'number' ? f.id : idx + 1;
          nextNbMap.set(String(stableId), f.properties);
          return {
            type: 'Feature' as const,
            id: stableId,
            geometry: f.geometry,
            properties: {
              _nbKey: String(stableId),
              _fillOpacity: nbFillOpacity,
              _hoverFillOpacity: nbHoverOpacity,
              _lineOpacity: nbLineOpacity,
            },
          };
        });

        neighborhoodByIdRef.current = nextNbMap;
        neighborhoodSource.setData({ type: 'FeatureCollection', features: styledNeighborhoods });
      } else {
        neighborhoodByIdRef.current = nextNbMap;
        neighborhoodSource.setData({ type: 'FeatureCollection', features: [] });
      }
    }
  }, [
    mapRef,
    mapReady,
    districts,
    pilotNeighborhoods,
    activeModule,
    selectedDistrictSlug,
    activePilotSlug,
    viewportZoom,
    isNetworkOverlayMode,
  ]);

  // Native MapLibre hover + click handlers (paused while dragging for tear-free pan/rotate)
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReady) return;

    const clearHover = () => {
      if (hoveredDistrictIdRef.current !== null && map.getSource('twin-districts')) {
        map.setFeatureState({ source: 'twin-districts', id: hoveredDistrictIdRef.current }, { hover: false });
        hoveredDistrictIdRef.current = null;
      }
      if (hoveredNeighborhoodIdRef.current !== null && map.getSource('twin-neighborhoods')) {
        map.setFeatureState({ source: 'twin-neighborhoods', id: hoveredNeighborhoodIdRef.current }, { hover: false });
        hoveredNeighborhoodIdRef.current = null;
      }
    };

    const handleMouseMove = (ev: maplibregl.MapMouseEvent) => {
      const { isCrosshairModeActive: crosshair, isNetworkOverlayMode: networkMode } =
        interactionFlagsRef.current;
      if (isDraggingRef.current || crosshair || networkMode) return;

      if (map.getLayer('twin-neighborhoods-fill')) {
        const nbHits = map.queryRenderedFeatures(ev.point, { layers: ['twin-neighborhoods-fill'] });
        if (nbHits.length > 0 && nbHits[0].id !== undefined) {
          const hitId = nbHits[0].id;
          if (hoveredDistrictIdRef.current !== null && map.getSource('twin-districts')) {
            map.setFeatureState({ source: 'twin-districts', id: hoveredDistrictIdRef.current }, { hover: false });
            hoveredDistrictIdRef.current = null;
          }
          if (hoveredNeighborhoodIdRef.current !== hitId) {
            if (hoveredNeighborhoodIdRef.current !== null) {
              map.setFeatureState({ source: 'twin-neighborhoods', id: hoveredNeighborhoodIdRef.current }, { hover: false });
            }
            hoveredNeighborhoodIdRef.current = hitId;
            map.setFeatureState({ source: 'twin-neighborhoods', id: hitId }, { hover: true });
          }
          const nbProps = neighborhoodByIdRef.current.get(String(hitId));
          if (nbProps) {
            setMapCursor(true);
            setMapHoverTooltip({ x: ev.point.x, y: ev.point.y, kind: 'neighborhood', neighborhood: nbProps });
            return;
          }
        }
      }

      if (hoveredNeighborhoodIdRef.current !== null && map.getSource('twin-neighborhoods')) {
        map.setFeatureState({ source: 'twin-neighborhoods', id: hoveredNeighborhoodIdRef.current }, { hover: false });
        hoveredNeighborhoodIdRef.current = null;
        clearMapHoverTooltipKinds(NEIGHBORHOOD_TOOLTIP_KINDS);
      }

      if (map.getLayer('twin-districts-fill')) {
        const distHits = map.queryRenderedFeatures(ev.point, { layers: ['twin-districts-fill'] });
        if (distHits.length > 0 && distHits[0].id !== undefined) {
          const hitId = distHits[0].id;
          const slug = String(distHits[0].properties?.slug ?? '');
          if (hoveredDistrictIdRef.current !== hitId) {
            if (hoveredDistrictIdRef.current !== null) {
              map.setFeatureState({ source: 'twin-districts', id: hoveredDistrictIdRef.current }, { hover: false });
            }
            hoveredDistrictIdRef.current = hitId;
            map.setFeatureState({ source: 'twin-districts', id: hitId }, { hover: true });
          }
          const distProps = districtBySlugRef.current.get(slug);
          if (distProps) {
            setMapCursor(true);
            setMapHoverTooltip({ x: ev.point.x, y: ev.point.y, kind: 'district', district: distProps });
            return;
          }
        }
      }

      clearHover();
      setMapCursor(false);
      clearMapHoverTooltipKinds(DISTRICT_TOOLTIP_KINDS);
      clearMapHoverTooltipKinds(NEIGHBORHOOD_TOOLTIP_KINDS);
    };

    const handleMouseOut = () => {
      clearHover();
      setMapCursor(false);
      clearMapHoverTooltipKinds(DISTRICT_TOOLTIP_KINDS);
      clearMapHoverTooltipKinds(NEIGHBORHOOD_TOOLTIP_KINDS);
    };

    const handleDistrictClick = (ev: maplibregl.MapMouseEvent) => {
      if (interactionFlagsRef.current.isCrosshairModeActive) return;
      // At street-level 3D building zoom, never yank the camera back out to district overview
      if (map.getZoom() >= 13.5) return;
      try {
        const picked = overlayRef.current?.pickObject({ x: ev.point.x, y: ev.point.y, radius: 5 });
        if (picked?.object) return;
      } catch {
        // continue to building / district selection
      }
      // When clicking near a 3D building at transition zoom (13.0..13.5), let the Building Inspector handle it
      const buildingLayers = ['buildings-3d-roofs', 'buildings-3d-body'].filter((id) =>
        Boolean(map.getLayer(id)),
      );
      if (buildingLayers.length > 0 && map.getZoom() >= 13.0) {
        const bldgHits = map.queryRenderedFeatures(
          [
            [ev.point.x - 6, ev.point.y - 6],
            [ev.point.x + 6, ev.point.y + 6],
          ],
          { layers: buildingLayers },
        );
        if (bldgHits.length > 0) return;
      }
      if (!map.getLayer('twin-districts-fill')) return;
      const hits = map.queryRenderedFeatures(ev.point, { layers: ['twin-districts-fill'] });
      if (hits.length === 0) return;
      const slug = String(hits[0].properties?.slug ?? '');
      const distProps = districtBySlugRef.current.get(slug);
      if (distProps) {
        selectDistrict(distProps.slug, distProps.name, distProps.center);
      }
    };

    map.on('mousemove', handleMouseMove);
    map.getCanvas().addEventListener('mouseleave', handleMouseOut);
    map.on('click', handleDistrictClick);

    return () => {
      map.off('mousemove', handleMouseMove);
      map.getCanvas().removeEventListener('mouseleave', handleMouseOut);
      map.off('click', handleDistrictClick);
      clearHover();
    };
  }, [mapRef, overlayRef, isDraggingRef, hoveredDistrictIdRef, hoveredNeighborhoodIdRef, mapReady, selectDistrict, setMapCursor]);
}

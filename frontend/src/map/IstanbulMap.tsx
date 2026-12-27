import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import maplibregl from 'maplibre-gl';
import { MapboxOverlay } from '@deck.gl/mapbox';
import { ColumnLayer, ScatterplotLayer, TextLayer } from '@deck.gl/layers';
import { MVTLayer } from '@deck.gl/geo-layers';
import type { Layer, PickingInfo } from '@deck.gl/core';
import type { Geometry, Position } from 'geojson';
import { Crosshair, X } from 'lucide-react';
import { ISTANBUL_DARK_STYLE } from './styles';
import { CAMERA_PRESETS } from './cameraPresets';
import { buildMacroSkyline3DLayer } from './istanbulSkyline3D';
import {
  clearMapHoverTooltipKinds,
  MapHoverTooltip,
  setMapHoverTooltip,
} from './MapHoverTooltip';
import { useCommandStore } from '../store/useCommandStore';
import {
  computeLodWithHysteresis,
  expandAndQuantizeBbox,
  formatBboxParam,
  isViewportInsidePadded,
  type ViewportBbox,
  type ViewportLod,
} from '../lib/viewportLod';
import { recordPerfFrame, updatePerfMeta } from '../lib/usePerfTelemetry';
import { getDistrictMetricValue, MODULE_CONFIGS } from '../lib/utils';
import type {
  DistrictFeature,
  DistrictFeatureCollection,
  DistrictProperties,
  LiveSeismicEvent,
  LiveSeismicResponse,
  PilotFeatureCollection,
  PilotNeighborhoodProperties,
} from '../types';
import { useWaterStore } from '../modules/water/useWaterStore';
import { useWaterDamsQuery, useWaterNetworkQuery } from '../modules/water/useWaterData';
import {
  buildWaterDynamicLayers,
  buildWaterStaticLayers,
  buildWaterTripData,
  WATER_LOOP_LENGTH,
  type WaterStaticLayerBundle,
} from '../modules/water/waterLayers';
import type {
  DamItem,
  WaterEdge,
  WaterHoverTarget,
  WaterNode,
} from '../modules/water/types';
import { useTrafficStore } from '../modules/traffic/useTrafficStore';
import { useTrafficNetworkQuery } from '../modules/traffic/useTrafficData';
import {
  buildTrafficDiversionTrips,
  buildTrafficDynamicLayers,
  buildTrafficStaticLayers,
  buildTrafficVehicleTrips,
  TRAFFIC_LOOP_LENGTH,
  type TrafficStaticLayerBundle,
} from '../modules/traffic/trafficLayers';
import type {
  ActiveTrafficIncident,
  GridlockedStreet,
  TrafficEdge,
  TrafficHoverTarget,
} from '../modules/traffic/types';
import { useEnergyStore } from '../modules/energy/useEnergyStore';
import { useEnergyNetworkQuery } from '../modules/energy/useEnergyData';
import {
  buildEnergyDynamicLayers,
  buildEnergyPowerTrips,
  buildEnergyStaticLayers,
  ENERGY_LOOP_LENGTH,
  type EnergyStaticLayerBundle,
} from '../modules/energy/energyLayers';
import type { EnergyHoverTarget, EnergyNode } from '../modules/energy/types';
import { useHealthStore } from '../modules/health/useHealthStore';
import { useHealthNetworkQuery, useHealthSimMutations } from '../modules/health/useHealthData';
import {
  buildHealthDynamicLayers,
  buildHealthStaticLayers,
  HEALTH_LOOP_LENGTH,
  type HealthStaticLayerBundle,
} from '../modules/health/healthLayers';
import { isFiniteCoord as isFiniteHealthCoord } from '../modules/health/utils';
import type { HealthFacility, HealthHoverTarget } from '../modules/health/types';
import { useEducationStore } from '../modules/education/useEducationStore';
import {
  useEducationNetworkQuery,
  useEducationSimMutations,
} from '../modules/education/useEducationData';
import {
  buildEducationDynamicLayers,
  buildEducationStaticLayers,
  EDUCATION_LOOP_LENGTH,
  type EducationStaticLayerBundle,
} from '../modules/education/educationLayers';
import {
  isFiniteCoord as isFiniteEducationCoord,
  PLACEMENT_TYPE_META,
} from '../modules/education/utils';
import type { EducationFacility, EducationHoverTarget } from '../modules/education/types';
import { useCrisisStore } from '../modules/crisis/useCrisisStore';
import { useCascadeStatusQuery } from '../modules/crisis/useCrisisData';
import {
  buildCrisisDynamicLayers,
  buildCrisisStaticLayers,
  CRISIS_LOOP_LENGTH,
  type CrisisStaticLayerBundle,
} from '../modules/crisis/crisisLayers';
import { isFiniteCoord as isFiniteCrisisCoord } from '../modules/crisis/utils';
import type {
  AffectedHotspot,
  CascadeLink,
  CrisisHoverTarget,
} from '../modules/crisis/types';

interface IstanbulMapProps {
  districts?: DistrictFeatureCollection;
  pilotNeighborhoods?: PilotFeatureCollection;
  seismic?: LiveSeismicResponse;
}

const WATER_TOOLTIP_KINDS = ['dam', 'valve', 'pipe', 'facility'] as const;
const TRAFFIC_TOOLTIP_KINDS = [
  'traffic-road',
  'transit-line',
  'traffic-incident',
  'traffic-gridlock',
] as const;
const ENERGY_TOOLTIP_KINDS = [
  'energy-node',
  'energy-edge',
  'energy-transfer',
  'energy-facility',
] as const;
const HEALTH_TOOLTIP_KINDS = [
  'health-facility',
  'health-isochrone-origin',
  'health-dispatch-arc',
  'health-diversion-arc',
] as const;
const EDUCATION_TOOLTIP_KINDS = [
  'education-facility',
  'education-relief-arc',
  'education-shuttle-zone',
] as const;
const CRISIS_TOOLTIP_KINDS = ['crisis-hotspot', 'crisis-cascade-arc'] as const;
const DISTRICT_TOOLTIP_KINDS = ['district'] as const;
const NEIGHBORHOOD_TOOLTIP_KINDS = ['neighborhood'] as const;
const SEISMIC_TOOLTIP_KINDS = ['seismic-event'] as const;

function getGeometryCentroid(geometry?: Geometry | null): [number, number] | null {
  if (!geometry) return null;
  let coords: Position[] = [];
  if (geometry.type === 'Polygon') {
    coords = geometry.coordinates[0] ?? [];
  } else if (geometry.type === 'MultiPolygon') {
    let largest: Position[] = [];
    for (const poly of geometry.coordinates) {
      if (poly[0] && poly[0].length > largest.length) {
        largest = poly[0];
      }
    }
    coords = largest;
  } else if (geometry.type === 'Point') {
    return [geometry.coordinates[0], geometry.coordinates[1]];
  }
  if (coords.length === 0) return null;
  let sumLng = 0;
  let sumLat = 0;
  for (const pt of coords) {
    sumLng += pt[0];
    sumLat += pt[1];
  }
  return [sumLng / coords.length, sumLat / coords.length];
}

function getMapBoundsTuple(map: maplibregl.Map): ViewportBbox {
  const b = map.getBounds();
  return [b.getWest(), b.getSouth(), b.getEast(), b.getNorth()];
}

function countRenderedEntities(layers: Layer[]): number {
  let total = 0;
  for (let i = 0; i < layers.length; i += 1) {
    const data = (layers[i].props as { data?: unknown })?.data;
    if (Array.isArray(data)) {
      total += data.length;
    } else if (
      data &&
      typeof data === 'object' &&
      Array.isArray((data as { features?: unknown[] }).features)
    ) {
      total += (data as { features: unknown[] }).features.length;
    }
  }
  return total;
}

export function IstanbulMap({ districts, pilotNeighborhoods, seismic }: IstanbulMapProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const overlayRef = useRef<MapboxOverlay | null>(null);
  const baseLayersRef = useRef<Layer[]>([]);
  const waterStaticRef = useRef<WaterStaticLayerBundle>({
    underLayers: [],
    pipeLayers: [],
    overLayers: [],
  });
  const trafficStaticRef = useRef<TrafficStaticLayerBundle>({
    transitLayers: [],
    roadLayers: [],
    diversionLayers: [],
    overLayers: [],
  });
  const energyStaticRef = useRef<EnergyStaticLayerBundle>({
    lineLayers: [],
    towerLayers: [],
    overLayers: [],
  });
  const healthStaticRef = useRef<HealthStaticLayerBundle>({
    isochroneLayers: [],
    facilityLayers: [],
    arcLayers: [],
    overLayers: [],
  });
  const educationStaticRef = useRef<EducationStaticLayerBundle>({
    coverageLayers: [],
    facilityLayers: [],
    arcLayers: [],
    overLayers: [],
  });
  const crisisStaticRef = useRef<CrisisStaticLayerBundle>({
    hotspotLayers: [],
    arcLayers: [],
    overLayers: [],
  });
  const lastHealthFacilityClickRef = useRef<number>(0);
  const lastEducationFacilityClickRef = useRef<number>(0);
  const lastLodRef = useRef<ViewportLod>(0);
  const lastPaddedBboxRef = useRef<ViewportBbox | null>(null);
  const isDraggingRef = useRef<boolean>(false);
  const hoveredDistrictIdRef = useRef<string | number | null>(null);
  const hoveredNeighborhoodIdRef = useRef<string | number | null>(null);
  const districtBySlugRef = useRef<Map<string, DistrictProperties>>(new Map());
  const neighborhoodByIdRef = useRef<Map<string, PilotNeighborhoodProperties>>(new Map());
  const interactionFlagsRef = useRef({
    isCrosshairModeActive: false,
    isNetworkOverlayMode: false,
  });
  const nativeMetaRef = useRef({ layers: 0, entities: 0 });

  const [mapReady, setMapReady] = useState(false);
  const [tileNotice, setTileNotice] = useState<string | null>(null);

  const activeCitySlug = useCommandStore((s) => s.activeCitySlug);
  const activeModule = useCommandStore((s) => s.activeModule);
  const selectedDistrictSlug = useCommandStore((s) => s.selectedDistrictSlug);
  const activePilotSlug = useCommandStore((s) => s.activePilotSlug);
  const cameraTarget = useCommandStore((s) => s.cameraTarget);
  const cameraNonce = useCommandStore((s) => s.cameraNonce);
  const show3DBuildings = useCommandStore((s) => s.show3DBuildings);
  const show3DColumns = useCommandStore((s) => s.show3DColumns);
  const showMartinMvt = useCommandStore((s) => s.showMartinMvt);
  const showSeismicLayer = useCommandStore((s) => s.showSeismicLayer);
  const viewportLod = useCommandStore((s) => s.viewportLod);
  const viewportZoom = useCommandStore((s) => s.viewportZoom);
  const timeMachineFrame = useCommandStore((s) => s.timeMachineFrame);
  const selectDistrict = useCommandStore((s) => s.selectDistrict);
  const flyToTarget = useCommandStore((s) => s.flyToTarget);
  const setScenariosDrawerOpen = useCommandStore((s) => s.setScenariosDrawerOpen);
  const setViewportLodState = useCommandStore((s) => s.setViewportLodState);

  // Reset cached frustum bbox when switching cities
  useEffect(() => {
    lastLodRef.current = 0;
    lastPaddedBboxRef.current = null;
  }, [activeCitySlug]);

  // Water module state & data
  const isWaterMode = activeModule === 'water';
  const selectedValveId = useWaterStore((s) => s.selectedValveId);
  const selectedEdgeId = useWaterStore((s) => s.selectedEdgeId);
  const selectedDamId = useWaterStore((s) => s.selectedDamId);
  const showFlowAnimation = useWaterStore((s) => s.showFlowAnimation);
  const selectValve = useWaterStore((s) => s.selectValve);
  const selectEdge = useWaterStore((s) => s.selectEdge);
  const selectDam = useWaterStore((s) => s.selectDam);

  const { data: waterDamsData } = useWaterDamsQuery(isWaterMode);
  const { data: waterNetwork } = useWaterNetworkQuery(isWaterMode, 'all');

  // Traffic module state & data
  const isTrafficMode = activeModule === 'traffic';
  const selectedTrafficEdgeId = useTrafficStore((s) => s.selectedEdgeId);
  const showVehicleFlow = useTrafficStore((s) => s.showVehicleFlow);
  const showTransitLines = useTrafficStore((s) => s.showTransitLines);
  const showDiversions = useTrafficStore((s) => s.showDiversions);
  const selectTrafficEdge = useTrafficStore((s) => s.selectEdge);

  const { data: trafficNetwork } = useTrafficNetworkQuery(isTrafficMode, 'all');

  // Energy module state & data
  const isEnergyMode = activeModule === 'energy';
  const selectedEnergyNodeId = useEnergyStore((s) => s.selectedNodeId);
  const showPowerFlow = useEnergyStore((s) => s.showPowerFlow);
  const showBackupTies = useEnergyStore((s) => s.showBackupTies);
  const selectEnergyNode = useEnergyStore((s) => s.selectNode);

  const { data: energyNetwork } = useEnergyNetworkQuery(isEnergyMode, 'all');

  // Health module state & data
  const isHealthMode = activeModule === 'health';
  const selectedHealthFacilityId = useHealthStore((s) => s.selectedFacilityId);
  const isochronePinMode = useHealthStore((s) => s.isochronePinMode);
  const showIsochrone = useHealthStore((s) => s.showIsochrone);
  const showDiversionArcs = useHealthStore((s) => s.showDiversionArcs);
  const selectHealthFacility = useHealthStore((s) => s.selectFacility);
  const setIsochronePinMode = useHealthStore((s) => s.setIsochronePinMode);

  const { data: healthNetwork } = useHealthNetworkQuery(isHealthMode, 'all');
  const { isochroneMutation: healthIsochroneMutation } = useHealthSimMutations();

  // Education module state & data
  const isEducationMode = activeModule === 'education';
  const selectedEducationFacilityId = useEducationStore((s) => s.selectedFacilityId);
  const educationPlacementMode = useEducationStore((s) => s.placementMode);
  const educationPlacementType = useEducationStore((s) => s.placementType);
  const showEducationCoverageRings = useEducationStore((s) => s.showCoverageRings);
  const showEducationShuttleZones = useEducationStore((s) => s.showShuttleZones);
  const selectEducationFacility = useEducationStore((s) => s.selectFacility);
  const setEducationPlacementMode = useEducationStore((s) => s.setPlacementMode);

  const { data: educationNetwork } = useEducationNetworkQuery(isEducationMode, 'all');
  const { placeMutation: educationPlaceMutation } = useEducationSimMutations();

  // Crisis module state & data
  const isCrisisMode = activeModule === 'crisis';
  const selectedCrisisStepIndex = useCrisisStore((s) => s.selectedStepIndex);
  const showCascadeArcs = useCrisisStore((s) => s.showCascadeArcs);
  const showCrisisHotspots = useCrisisStore((s) => s.showHotspots);
  const setSelectedCrisisStepIndex = useCrisisStore((s) => s.setSelectedStepIndex);

  const { data: cascadeStatus } = useCascadeStatusQuery(isCrisisMode);

  const isHealthPinActive = isHealthMode && isochronePinMode;
  const isEducationPlacementActive = isEducationMode && educationPlacementMode;
  const isCrosshairModeActive = isHealthPinActive || isEducationPlacementActive;

  const setMapCursor = useCallback(
    (pointer: boolean) => {
      const canvas = mapRef.current?.getCanvas();
      if (canvas) {
        if (pointer) {
          canvas.style.cursor = 'pointer';
        } else {
          canvas.style.cursor = isCrosshairModeActive ? 'crosshair' : '';
        }
      }
    },
    [isCrosshairModeActive],
  );

  // Initialize MapLibre + Deck.gl MapboxOverlay + Viewport LOD/BBox frustum tracker once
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
      canvasContextAttributes: {
        antialias: true,
        depth: true,
        stencil: true,
      },
    });

    const overlay = new MapboxOverlay({
      interleaved: true,
      layers: [],
    });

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
      const lodChanged = nextLod !== prevLod;

      if (
        !lodChanged &&
        lastPaddedBboxRef.current !== null &&
        (!fromMoveEnd || isViewportInsidePadded(viewBounds, lastPaddedBboxRef.current))
      ) {
        // Still inside +30% padded frustum: keep bbox identical so TanStack Query skips refetch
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
      if (moveEndDebounceTimer !== null) {
        window.clearTimeout(moveEndDebounceTimer);
      }
      moveEndDebounceTimer = window.setTimeout(() => {
        moveEndDebounceTimer = null;
        commitViewportState(true);
      }, 180);
    };

    const emptyFeatureCollection: GeoJSON.FeatureCollection = {
      type: 'FeatureCollection',
      features: [],
    };

    const clearNativeHoverStates = () => {
      if (hoveredDistrictIdRef.current !== null && map.getSource('twin-districts')) {
        map.setFeatureState(
          { source: 'twin-districts', id: hoveredDistrictIdRef.current },
          { hover: false },
        );
        hoveredDistrictIdRef.current = null;
      }
      if (hoveredNeighborhoodIdRef.current !== null && map.getSource('twin-neighborhoods')) {
        map.setFeatureState(
          { source: 'twin-neighborhoods', id: hoveredNeighborhoodIdRef.current },
          { hover: false },
        );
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
      // Native MapLibre GeoJSON sources & layers for districts + neighborhoods:
      // 100% locked to MapLibre camera with hardware MSAA, zero WebGL Z-fighting,
      // smooth fills under 3D OSM buildings, and unbroken anti-aliased borders above buildings.
      const beforeBuildings = map.getLayer('buildings-3d') ? 'buildings-3d' : undefined;
      const beforeLabels = map.getLayer('place-neighbourhood')
        ? 'place-neighbourhood'
        : undefined;

      if (!map.getSource('twin-districts')) {
        map.addSource('twin-districts', {
          type: 'geojson',
          data: emptyFeatureCollection,
        });
      }
      if (!map.getSource('twin-neighborhoods')) {
        map.addSource('twin-neighborhoods', {
          type: 'geojson',
          data: emptyFeatureCollection,
        });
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
          beforeBuildings,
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
          beforeBuildings,
        );
      }

      if (!map.getLayer('twin-districts-outline')) {
        map.addLayer(
          {
            id: 'twin-districts-outline',
            type: 'line',
            source: 'twin-districts',
            layout: {
              'line-join': 'round',
              'line-cap': 'round',
            },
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
            layout: {
              'line-join': 'round',
              'line-cap': 'round',
            },
            paint: {
              'line-color': [
                'case',
                ['boolean', ['feature-state', 'hover'], false],
                '#cffafe',
                '#38e0ff',
              ],
              'line-width': [
                'case',
                ['boolean', ['feature-state', 'hover'], false],
                2.5,
                1.6,
              ],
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
      if (
        msg.includes('openfreemap') ||
        msg.includes('Failed to fetch') ||
        msg.includes('NetworkError')
      ) {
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
  }, [setViewportLodState]);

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

  // Toggle true 3D MapLibre buildings layer
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReady) return;
    if (map.getLayer('buildings-3d')) {
      map.setLayoutProperty(
        'buildings-3d',
        'visibility',
        show3DBuildings ? 'visible' : 'none',
      );
    }
  }, [show3DBuildings, mapReady]);

  // Clear stale neighborhood/district hover tooltips when switching district or city
  useEffect(() => {
    const map = mapRef.current;
    if (map && mapReady) {
      if (hoveredDistrictIdRef.current !== null && map.getSource('twin-districts')) {
        map.setFeatureState(
          { source: 'twin-districts', id: hoveredDistrictIdRef.current },
          { hover: false },
        );
        hoveredDistrictIdRef.current = null;
      }
      if (hoveredNeighborhoodIdRef.current !== null && map.getSource('twin-neighborhoods')) {
        map.setFeatureState(
          { source: 'twin-neighborhoods', id: hoveredNeighborhoodIdRef.current },
          { hover: false },
        );
        hoveredNeighborhoodIdRef.current = null;
      }
    }
    clearMapHoverTooltipKinds(NEIGHBORHOOD_TOOLTIP_KINDS);
    clearMapHoverTooltipKinds(DISTRICT_TOOLTIP_KINDS);
  }, [selectedDistrictSlug, activeCitySlug, mapReady]);

  // Native MapLibre hover + click interaction for districts & neighborhoods (paused while dragging!)
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReady) return;

    const clearHover = () => {
      if (hoveredDistrictIdRef.current !== null && map.getSource('twin-districts')) {
        map.setFeatureState(
          { source: 'twin-districts', id: hoveredDistrictIdRef.current },
          { hover: false },
        );
        hoveredDistrictIdRef.current = null;
      }
      if (hoveredNeighborhoodIdRef.current !== null && map.getSource('twin-neighborhoods')) {
        map.setFeatureState(
          { source: 'twin-neighborhoods', id: hoveredNeighborhoodIdRef.current },
          { hover: false },
        );
        hoveredNeighborhoodIdRef.current = null;
      }
    };

    const handleMouseMove = (ev: maplibregl.MapMouseEvent) => {
      const { isCrosshairModeActive: crosshair, isNetworkOverlayMode: networkMode } =
        interactionFlagsRef.current;
      if (isDraggingRef.current || crosshair || networkMode) return;

      // 1. Check neighborhood hover first (zero WebGL readPixels stall — pure native MapLibre!)
      if (map.getLayer('twin-neighborhoods-fill')) {
        const nbHits = map.queryRenderedFeatures(ev.point, {
          layers: ['twin-neighborhoods-fill'],
        });
        if (nbHits.length > 0 && nbHits[0].id !== undefined) {
          const hitId = nbHits[0].id;
          if (hoveredDistrictIdRef.current !== null && map.getSource('twin-districts')) {
            map.setFeatureState(
              { source: 'twin-districts', id: hoveredDistrictIdRef.current },
              { hover: false },
            );
            hoveredDistrictIdRef.current = null;
          }
          if (hoveredNeighborhoodIdRef.current !== hitId) {
            if (hoveredNeighborhoodIdRef.current !== null) {
              map.setFeatureState(
                { source: 'twin-neighborhoods', id: hoveredNeighborhoodIdRef.current },
                { hover: false },
              );
            }
            hoveredNeighborhoodIdRef.current = hitId;
            map.setFeatureState(
              { source: 'twin-neighborhoods', id: hitId },
              { hover: true },
            );
          }
          const nbProps = neighborhoodByIdRef.current.get(String(hitId));
          if (nbProps) {
            setMapCursor(true);
            setMapHoverTooltip({
              x: ev.point.x,
              y: ev.point.y,
              kind: 'neighborhood',
              neighborhood: nbProps,
            });
            return;
          }
        }
      }

      // Clear neighborhood hover if pointer left neighborhoods
      if (hoveredNeighborhoodIdRef.current !== null && map.getSource('twin-neighborhoods')) {
        map.setFeatureState(
          { source: 'twin-neighborhoods', id: hoveredNeighborhoodIdRef.current },
          { hover: false },
        );
        hoveredNeighborhoodIdRef.current = null;
        clearMapHoverTooltipKinds(NEIGHBORHOOD_TOOLTIP_KINDS);
      }

      // 2. Check district hover
      if (map.getLayer('twin-districts-fill')) {
        const distHits = map.queryRenderedFeatures(ev.point, {
          layers: ['twin-districts-fill'],
        });
        if (distHits.length > 0 && distHits[0].id !== undefined) {
          const hitId = distHits[0].id;
          const slug = String(distHits[0].properties?.slug ?? '');
          if (hoveredDistrictIdRef.current !== hitId) {
            if (hoveredDistrictIdRef.current !== null) {
              map.setFeatureState(
                { source: 'twin-districts', id: hoveredDistrictIdRef.current },
                { hover: false },
              );
            }
            hoveredDistrictIdRef.current = hitId;
            map.setFeatureState({ source: 'twin-districts', id: hitId }, { hover: true });
          }
          const distProps = districtBySlugRef.current.get(slug);
          if (distProps) {
            setMapCursor(true);
            setMapHoverTooltip({
              x: ev.point.x,
              y: ev.point.y,
              kind: 'district',
              district: distProps,
            });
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
      try {
        const picked = overlayRef.current?.pickObject({
          x: ev.point.x,
          y: ev.point.y,
          radius: 5,
        });
        if (picked?.object) return;
      } catch {
        // continue to district selection
      }
      if (!map.getLayer('twin-districts-fill')) return;
      const hits = map.queryRenderedFeatures(ev.point, {
        layers: ['twin-districts-fill'],
      });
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
  }, [mapReady, selectDistrict, setMapCursor]);

  // Clear stale module tooltips when leaving a mode
  useEffect(() => {
    if (!isWaterMode) {
      clearMapHoverTooltipKinds(WATER_TOOLTIP_KINDS);
      setMapCursor(false);
    }
  }, [isWaterMode, setMapCursor]);

  useEffect(() => {
    if (!isTrafficMode) {
      clearMapHoverTooltipKinds(TRAFFIC_TOOLTIP_KINDS);
      setMapCursor(false);
    }
  }, [isTrafficMode, setMapCursor]);

  useEffect(() => {
    if (!isEnergyMode) {
      clearMapHoverTooltipKinds(ENERGY_TOOLTIP_KINDS);
      setMapCursor(false);
    }
  }, [isEnergyMode, setMapCursor]);

  useEffect(() => {
    if (!isHealthMode) {
      setIsochronePinMode(false);
      clearMapHoverTooltipKinds(HEALTH_TOOLTIP_KINDS);
      setMapCursor(false);
    }
  }, [isHealthMode, setIsochronePinMode, setMapCursor]);

  useEffect(() => {
    if (!isEducationMode) {
      setEducationPlacementMode(false);
      clearMapHoverTooltipKinds(EDUCATION_TOOLTIP_KINDS);
      setMapCursor(false);
    }
  }, [isEducationMode, setEducationPlacementMode, setMapCursor]);

  useEffect(() => {
    if (!isCrisisMode) {
      clearMapHoverTooltipKinds(CRISIS_TOOLTIP_KINDS);
      setMapCursor(false);
    }
  }, [isCrisisMode, setMapCursor]);

  // Sync crosshair cursor when health pin mode or education placement mode toggles
  useEffect(() => {
    const canvas = mapRef.current?.getCanvas();
    if (!canvas) return;
    canvas.style.cursor = isCrosshairModeActive ? 'crosshair' : '';
  }, [isCrosshairModeActive]);

  // Map click handler for Health 112 Isochrone Pin Mode
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReady || !isHealthPinActive) return;

    const handleMapClick = (ev: maplibregl.MapMouseEvent) => {
      if (Date.now() - lastHealthFacilityClickRef.current < 160) {
        return;
      }
      const { lng, lat } = ev.lngLat;
      if (!isFiniteHealthCoord(lng, lat)) return;
      setScenariosDrawerOpen(false);
      setIsochronePinMode(false);
      healthIsochroneMutation.mutate({
        lng,
        lat,
        origin_name: 'Harita Olay Noktası',
        district: 'all',
      });
    };

    map.on('click', handleMapClick);
    return () => {
      map.off('click', handleMapClick);
    };
  }, [
    mapReady,
    isHealthPinActive,
    healthIsochroneMutation,
    setIsochronePinMode,
    setScenariosDrawerOpen,
  ]);

  // Map click handler for Education New Facility Placement Mode
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReady || !isEducationPlacementActive) return;

    const handleMapClick = (ev: maplibregl.MapMouseEvent) => {
      if (Date.now() - lastEducationFacilityClickRef.current < 160) {
        return;
      }
      const { lng, lat } = ev.lngLat;
      if (!isFiniteEducationCoord(lng, lat)) return;
      const meta =
        PLACEMENT_TYPE_META[educationPlacementType] ?? PLACEMENT_TYPE_META.primary_school;
      setScenariosDrawerOpen(false);
      setEducationPlacementMode(false);
      educationPlaceMutation.mutate({
        lng,
        lat,
        facility_type: educationPlacementType,
        name: meta.newLabel,
        capacity: meta.defaultCapacity,
        district: 'all',
      });
    };

    map.on('click', handleMapClick);
    return () => {
      map.off('click', handleMapClick);
    };
  }, [
    mapReady,
    isEducationPlacementActive,
    educationPlacementType,
    educationPlaceMutation,
    setEducationPlacementMode,
    setScenariosDrawerOpen,
  ]);

  // Prepare neighborhood centroid label data (for any selected district)
  const pilotLabels = useMemo(() => {
    if (!pilotNeighborhoods?.features?.length) return [];
    return pilotNeighborhoods.features
      .map((f) => {
        const center = getGeometryCentroid(f.geometry);
        const name = f.properties?.name || f.properties?.mahalle || '';
        if (!center || !name) return null;
        return {
          position: [center[0], center[1], 110] as [number, number, number],
          text: String(name),
        };
      })
      .filter((x): x is { position: [number, number, number]; text: string } => x !== null);
  }, [pilotNeighborhoods]);

  // Precompute LOD-capped flowing water droplet paths
  const waterTripData = useMemo(() => {
    if (!isWaterMode || !waterNetwork?.edges?.length) return [];
    return buildWaterTripData(waterNetwork.edges, viewportLod);
  }, [isWaterMode, waterNetwork?.edges, viewportLod]);

  // Precompute LOD-capped live vehicle flow & diversion trajectories for Traffic mode
  const trafficVehicleTrips = useMemo(() => {
    if (!isTrafficMode || !trafficNetwork?.edges?.length) return [];
    return buildTrafficVehicleTrips(trafficNetwork.edges, viewportLod);
  }, [isTrafficMode, trafficNetwork?.edges, viewportLod]);

  const trafficDiversionTrips = useMemo(() => {
    if (!isTrafficMode || !trafficNetwork?.diversion_routes?.length) return [];
    return buildTrafficDiversionTrips(trafficNetwork.diversion_routes, viewportLod);
  }, [isTrafficMode, trafficNetwork?.diversion_routes, viewportLod]);

  // Precompute LOD-capped live electric current pulses & cyan transfer arcs for Energy mode
  const energyPowerTrips = useMemo(() => {
    if (!isEnergyMode || !energyNetwork?.edges?.length) return [];
    return buildEnergyPowerTrips(
      energyNetwork.edges,
      energyNetwork.load_transfers ?? [],
      showBackupTies,
      viewportLod,
    );
  }, [
    isEnergyMode,
    energyNetwork?.edges,
    energyNetwork?.load_transfers,
    showBackupTies,
    viewportLod,
  ]);

  // Stable callbacks for energy Deck.gl layers (zero IstanbulMap re-renders on hover)
  const energyCallbacks = useMemo(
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

  // Stable callbacks for health Deck.gl layers
  const healthCallbacks = useMemo(
    () => ({
      onHover: (target: HealthHoverTarget | null, info: PickingInfo) => {
        if (target) {
          setMapCursor(true);
          setMapHoverTooltip({ x: info.x, y: info.y, ...target });
        } else {
          setMapCursor(false);
          clearMapHoverTooltipKinds(HEALTH_TOOLTIP_KINDS);
        }
      },
      onSelectFacility: (facility: HealthFacility) => {
        lastHealthFacilityClickRef.current = Date.now();
        setScenariosDrawerOpen(false);
        selectHealthFacility(facility.id);
      },
    }),
    [selectHealthFacility, setMapCursor, setScenariosDrawerOpen],
  );

  // Stable callbacks for education Deck.gl layers
  const educationCallbacks = useMemo(
    () => ({
      onHover: (target: EducationHoverTarget | null, info: PickingInfo) => {
        if (target) {
          setMapCursor(true);
          setMapHoverTooltip({ x: info.x, y: info.y, ...target });
        } else {
          setMapCursor(false);
          clearMapHoverTooltipKinds(EDUCATION_TOOLTIP_KINDS);
        }
      },
      onSelectFacility: (facility: EducationFacility) => {
        lastEducationFacilityClickRef.current = Date.now();
        setScenariosDrawerOpen(false);
        selectEducationFacility(facility.id);
      },
    }),
    [selectEducationFacility, setMapCursor, setScenariosDrawerOpen],
  );

  // Stable callbacks for crisis Deck.gl layers
  const crisisCallbacks = useMemo(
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
        if (isFiniteCrisisCoord(hotspot.lng, hotspot.lat)) {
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
        setSelectedCrisisStepIndex(Math.max(0, (link.step_order ?? 1) - 1));
        if (
          isFiniteCrisisCoord(link.from_lng, link.from_lat) &&
          isFiniteCrisisCoord(link.to_lng, link.to_lat)
        ) {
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
    [flyToTarget, setMapCursor, setScenariosDrawerOpen, setSelectedCrisisStepIndex],
  );

  // Stable callbacks for traffic Deck.gl layers
  const trafficCallbacks = useMemo(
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
      onSelectIncident: (incident: ActiveTrafficIncident) => {
        setScenariosDrawerOpen(false);
        selectTrafficEdge(incident.edge_id);
      },
      onSelectGridlocked: (street: GridlockedStreet) => {
        setScenariosDrawerOpen(false);
        selectTrafficEdge(street.edge_id);
      },
    }),
    [selectTrafficEdge, setMapCursor, setScenariosDrawerOpen],
  );

  // Stable callbacks for water Deck.gl layers
  const waterCallbacks = useMemo(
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
      onSelectDam: (dam: DamItem) => {
        selectDam(dam.id);
      },
    }),
    [selectDam, selectEdge, selectValve, setMapCursor, setScenariosDrawerOpen],
  );

  // Compose ordered Deck.gl layer stack without touching React state
  const composeLayers = useCallback(
    (animTime: number, pulse: number): Layer[] => {
      if (isWaterMode) {
        const dyn = buildWaterDynamicLayers({
          network: waterNetwork,
          tripData: waterTripData,
          showFlowAnimation,
          currentTime: animTime,
          pulse,
          lod: viewportLod,
        });

        const layers: Layer[] = [...baseLayersRef.current];
        if (dyn.affectedNeighborhoodLayer) {
          layers.push(dyn.affectedNeighborhoodLayer);
        }
        layers.push(...waterStaticRef.current.underLayers);
        layers.push(...waterStaticRef.current.pipeLayers);
        if (dyn.burstPulseLayer) {
          layers.push(dyn.burstPulseLayer);
        }
        if (dyn.tripsLayer) {
          layers.push(dyn.tripsLayer);
        }
        if (dyn.facilityPulseLayer) {
          layers.push(dyn.facilityPulseLayer);
        }
        layers.push(...waterStaticRef.current.overLayers);
        return layers;
      }

      if (isTrafficMode) {
        const dyn = buildTrafficDynamicLayers({
          network: trafficNetwork,
          vehicleTrips: trafficVehicleTrips,
          diversionTrips: trafficDiversionTrips,
          showVehicleFlow,
          showDiversions,
          currentTime: animTime,
          pulse,
          lod: viewportLod,
        });

        const layers: Layer[] = [...baseLayersRef.current];
        layers.push(...trafficStaticRef.current.transitLayers);
        layers.push(...trafficStaticRef.current.roadLayers);
        if (dyn.incidentRoadPulseLayer) {
          layers.push(dyn.incidentRoadPulseLayer);
        }
        if (dyn.vehicleTripsLayer) {
          layers.push(dyn.vehicleTripsLayer);
        }
        layers.push(...trafficStaticRef.current.diversionLayers);
        if (dyn.diversionTripsLayer) {
          layers.push(dyn.diversionTripsLayer);
        }
        if (dyn.gridlockBeaconPulseLayer) {
          layers.push(dyn.gridlockBeaconPulseLayer);
        }
        if (dyn.incidentBeaconPulseLayer) {
          layers.push(dyn.incidentBeaconPulseLayer);
        }
        layers.push(...trafficStaticRef.current.overLayers);
        return layers;
      }

      if (isEnergyMode) {
        const dyn = buildEnergyDynamicLayers({
          network: energyNetwork,
          powerTrips: energyPowerTrips,
          showPowerFlow,
          currentTime: animTime,
          pulse,
          lod: viewportLod,
        });

        const layers: Layer[] = [...baseLayersRef.current];
        if (dyn.affectedNeighborhoodLayer) {
          layers.push(dyn.affectedNeighborhoodLayer);
        }
        layers.push(...energyStaticRef.current.lineLayers);
        if (dyn.overloadPulseLayer) {
          layers.push(dyn.overloadPulseLayer);
        }
        if (dyn.powerTripsLayer) {
          layers.push(dyn.powerTripsLayer);
        }
        if (dyn.nodeFaultPulseLayer) {
          layers.push(dyn.nodeFaultPulseLayer);
        }
        layers.push(...energyStaticRef.current.towerLayers);
        if (dyn.facilityPulseLayer) {
          layers.push(dyn.facilityPulseLayer);
        }
        layers.push(...energyStaticRef.current.overLayers);
        return layers;
      }

      if (isHealthMode) {
        const dyn = buildHealthDynamicLayers({
          network: healthNetwork,
          showIsochrone,
          pulse,
          lod: viewportLod,
        });

        const layers: Layer[] = [...baseLayersRef.current];
        layers.push(...healthStaticRef.current.isochroneLayers);
        layers.push(...healthStaticRef.current.facilityLayers);
        if (dyn.originPulseLayer) {
          layers.push(dyn.originPulseLayer);
        }
        if (dyn.divertingPulseLayer) {
          layers.push(dyn.divertingPulseLayer);
        }
        layers.push(...healthStaticRef.current.arcLayers);
        layers.push(...healthStaticRef.current.overLayers);
        return layers;
      }

      if (isEducationMode) {
        const dyn = buildEducationDynamicLayers({
          network: educationNetwork,
          showShuttleZones: showEducationShuttleZones,
          pulse,
          lod: viewportLod,
          callbacks: educationCallbacks,
        });

        const layers: Layer[] = [...baseLayersRef.current];
        layers.push(...educationStaticRef.current.coverageLayers);
        if (dyn.shuttleZonesLayer) {
          layers.push(dyn.shuttleZonesLayer);
        }
        layers.push(...educationStaticRef.current.facilityLayers);
        if (dyn.overloadedPulseLayer) {
          layers.push(dyn.overloadedPulseLayer);
        }
        if (dyn.placedPulseLayer) {
          layers.push(dyn.placedPulseLayer);
        }
        layers.push(...educationStaticRef.current.arcLayers);
        layers.push(...educationStaticRef.current.overLayers);
        return layers;
      }

      if (isCrisisMode) {
        const dyn = buildCrisisDynamicLayers({
          status: cascadeStatus,
          showHotspots: showCrisisHotspots,
          pulse,
          lod: viewportLod,
        });

        const layers: Layer[] = [...baseLayersRef.current];
        if (dyn.hotspotsWaveLayer) {
          layers.push(dyn.hotspotsWaveLayer);
        }
        layers.push(...crisisStaticRef.current.hotspotLayers);
        layers.push(...crisisStaticRef.current.arcLayers);
        layers.push(...crisisStaticRef.current.overLayers);
        return layers;
      }

      return baseLayersRef.current;
    },
    [
      viewportLod,
      isWaterMode,
      showFlowAnimation,
      waterNetwork,
      waterTripData,
      isTrafficMode,
      trafficNetwork,
      trafficVehicleTrips,
      trafficDiversionTrips,
      showVehicleFlow,
      showDiversions,
      isEnergyMode,
      energyNetwork,
      energyPowerTrips,
      showPowerFlow,
      isHealthMode,
      healthNetwork,
      showIsochrone,
      isEducationMode,
      educationNetwork,
      showEducationShuttleZones,
      educationCallbacks,
      isCrisisMode,
      cascadeStatus,
      showCrisisHotspots,
    ],
  );

  // 1. Build static Phase 0 + Active Module layers when data/LOD/selection changes
  useEffect(() => {
    const overlay = overlayRef.current;
    if (!overlay) return;

    const modCfg = MODULE_CONFIGS[activeModule];
    const [r, g, b] = modCfg.accentRgb;
    const features: DistrictFeature[] = districts?.features ?? [];
    const baseLayers: Layer[] = [];
    const isNetworkOverlayMode =
      isWaterMode ||
      isTrafficMode ||
      isEnergyMode ||
      isHealthMode ||
      isEducationMode ||
      isCrisisMode;

    // Smooth zoom attenuation for 3D district metric columns:
    // visible at macro/regional zoom (LOD 0/1), smoothly fades & hides completely at z >= 12.9
    // so street-level 3D OSM buildings are 100% unobstructed when inspecting any of the 39 districts.
    const columnElevationScale =
      viewportZoom <= 11.2
        ? 1
        : viewportZoom >= 12.9
          ? 0
          : Number((1 - (viewportZoom - 11.2) / 1.7).toFixed(3));
    const columnOpacity =
      viewportZoom <= 11.8
        ? 1
        : viewportZoom >= 12.9
          ? 0
          : Number((1 - (viewportZoom - 11.8) / 1.1).toFixed(3));

    // Flat 2D ground polygons must disable depth testing & depth writes in interleaved MapLibre mode
    // to eliminate WebGL Z-fighting (color tearing, triangular flicker & chopped border lines while panning).
    const flatGroundParameters = {
      depthWriteEnabled: false,
      depthCompare: 'always' as const,
    };

    // Clear stale district/neighborhood hover tooltip whenever selection or city changes
    // Sync native MapLibre GeoJSON sources & Deck.gl 3D layers
    const isStreetBuildingZoom = viewportZoom >= 13.0;
    interactionFlagsRef.current = {
      isCrosshairModeActive,
      isNetworkOverlayMode,
    };

    // 1a. Sync Native MapLibre District Polygons & Outlines (hardware MSAA, zero Z-fighting)
    const map = mapRef.current;
    const districtSource = map?.getSource('twin-districts') as maplibregl.GeoJSONSource | undefined;
    if (districtSource) {
      const nextDistrictMap = new Map<string, DistrictProperties>();
      const overlayScale =
        (isNetworkOverlayMode ? 0.42 : 1) * (isStreetBuildingZoom ? 0.36 : 1);

      const styledDistrictFeatures = features.map((f, idx) => {
        const props = f.properties;
        const slug = props.slug;
        nextDistrictMap.set(slug, props);

        const { normalized } = getDistrictMetricValue(props, activeModule);
        const isSelected = slug === selectedDistrictSlug;
        const isPilot = Boolean(props.is_pilot);

        let fillColor: string;
        let fillOpacity: number;
        if (isSelected) {
          fillColor = '#38bdf8';
          fillOpacity = Number(((105 / 255) * overlayScale).toFixed(3));
        } else if (isPilot) {
          fillColor = `rgb(${Math.round(r * 0.55 + 24)}, ${Math.round(g * 0.75 + 48)}, ${Math.round(b * 0.85 + 35)})`;
          fillOpacity = Number((((48 + normalized * 64) / 255) * overlayScale).toFixed(3));
        } else {
          fillColor = `rgb(${Math.round(r * (0.35 + normalized * 0.65))}, ${Math.round(g * (0.35 + normalized * 0.65))}, ${Math.round(b * (0.35 + normalized * 0.65))})`;
          fillOpacity = Number((((24 + normalized * 78) / 255) * overlayScale).toFixed(3));
        }

        const lineColor = isSelected
          ? '#7dd3fc'
          : isPilot
            ? '#22d3ee'
            : `rgb(${r}, ${g}, ${b})`;
        const lineOpacity = isSelected
          ? 0.94
          : isPilot
            ? isNetworkOverlayMode
              ? 0.68
              : 0.86
            : isNetworkOverlayMode
              ? 0.28
              : 0.42;
        const lineWidth = isSelected ? 2.5 : isPilot ? 1.8 : 1.15;

        return {
          type: 'Feature' as const,
          id: typeof f.id === 'number' ? f.id : idx + 1,
          geometry: f.geometry,
          properties: {
            slug,
            _fillColor: fillColor,
            _fillOpacity: fillOpacity,
            _hoverFillOpacity: isStreetBuildingZoom ? 0.16 : 0.34,
            _lineColor: lineColor,
            _lineOpacity: lineOpacity,
            _lineWidth: lineWidth,
          },
        };
      });

      districtBySlugRef.current = nextDistrictMap;
      districtSource.setData({
        type: 'FeatureCollection',
        features: styledDistrictFeatures,
      });
    }

    // 1a-ter. Sync Native MapLibre Neighborhood Polygons & Unbroken Anti-Aliased Outlines
    const neighborhoodSource = map?.getSource('twin-neighborhoods') as
      | maplibregl.GeoJSONSource
      | undefined;
    if (neighborhoodSource) {
      const nextNbMap = new Map<string, PilotNeighborhoodProperties>();
      if ((selectedDistrictSlug || activePilotSlug) && pilotNeighborhoods?.features?.length) {
        const nbFillOpacity = isNetworkOverlayMode ? 0.035 : isStreetBuildingZoom ? 0.055 : 0.1;
        const nbHoverOpacity = isNetworkOverlayMode ? 0.08 : isStreetBuildingZoom ? 0.16 : 0.24;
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
        neighborhoodSource.setData({
          type: 'FeatureCollection',
          features: styledNeighborhoods,
        });
      } else {
        neighborhoodByIdRef.current = nextNbMap;
        neighborhoodSource.setData({
          type: 'FeatureCollection',
          features: [],
        });
      }
    }

    if (features.length > 0) {
      // 1a-bis. Macro 3D Urban Skyline & Iconic Landmarks Layer (LOD 0/1, z < 13.35)
      // Smoothly hands off to real OpenFreeMap OSM 3D extruded buildings (`buildings-3d`) at z >= 13.0
      const macroSkylineLayer = buildMacroSkyline3DLayer({
        citySlug: activeCitySlug,
        districts: features,
        show3DBuildings,
        zoom: viewportZoom,
      });
      if (macroSkylineLayer) {
        baseLayers.push(macroSkylineLayer);
      }

      // 1b. 3D Glowing Metric Columns with GPU autoHighlight & zoom-attenuated elevation/opacity
      // Automatically hides at z >= 12.9 so street-level 3D OSM buildings stay 100% unobstructed
      if (show3DColumns && !isNetworkOverlayMode && columnOpacity > 0.01) {
        baseLayers.push(
          new ColumnLayer<DistrictFeature>({
            id: 'district-3d-columns',
            data: features.filter(
              (f) => Array.isArray(f.properties?.center) && f.properties.center.length >= 2,
            ),
            diskResolution: 6,
            radius: 340,
            extruded: true,
            pickable: true,
            autoHighlight: true,
            highlightColor: [56, 189, 248, 95],
            opacity: columnOpacity,
            elevationScale: columnElevationScale,
            coverage: 0.92,
            material: {
              ambient: 0.45,
              diffuse: 0.75,
              shininess: 64,
              specularColor: [180, 235, 255],
            },
            getPosition: (f) => f.properties.center,
            getElevation: (f) => {
              const { normalized } = getDistrictMetricValue(f.properties, activeModule);
              const pilotBoost = f.properties.is_pilot ? 450 : 0;
              const timeScale = timeMachineFrame?.domain_scales?.[activeModule] ?? 1;
              return (480 + normalized * 4800 + pilotBoost) * timeScale;
            },
            getFillColor: (f) => {
              const { normalized } = getDistrictMetricValue(f.properties, activeModule);
              const isSelected = f.properties.slug === selectedDistrictSlug;
              if (isSelected) {
                return [125, 211, 252, 240];
              }
              return [
                Math.min(255, Math.round(r * (0.55 + normalized * 0.55))),
                Math.min(255, Math.round(g * (0.55 + normalized * 0.55))),
                Math.min(255, Math.round(b * (0.55 + normalized * 0.55))),
                Math.round(165 + normalized * 80),
              ];
            },
            getLineColor: () => [224, 242, 254, 180],
            updateTriggers: {
              getElevation: [activeModule, timeMachineFrame?.index],
              getFillColor: [activeModule, selectedDistrictSlug],
            },
            transitions: {
              getElevation: 650,
              getFillColor: 450,
            },
            onHover: (info: PickingInfo<DistrictFeature>) => {
              if (info.object?.properties) {
                setMapCursor(true);
                setMapHoverTooltip({
                  x: info.x,
                  y: info.y,
                  kind: 'district',
                  district: info.object.properties,
                });
              } else {
                setMapCursor(false);
                clearMapHoverTooltipKinds(DISTRICT_TOOLTIP_KINDS);
              }
            },
            onClick: (info: PickingInfo<DistrictFeature>) => {
              const props = info.object?.properties;
              if (props) {
                selectDistrict(props.slug, props.name, props.center);
              }
            },
          }),
        );
      }
    }

    // 1c. District Neighborhood Zoom-Gated Labels (polygons & unbroken borders rendered natively in MapLibre above)
    if ((selectedDistrictSlug || activePilotSlug) && pilotNeighborhoods?.features?.length) {
      // Show custom neighborhood labels ONLY in the crisp mid-zoom sweet spot [12.6, 14.2)
      // to avoid clutter when zoomed out and prevent double mahalle labels with OpenFreeMap at >= 14.2
      if (pilotLabels.length > 0 && viewportZoom >= 12.6 && viewportZoom < 14.2) {
        baseLayers.push(
          new TextLayer({
            id: 'pilot-neighborhood-labels',
            data: pilotLabels,
            getPosition: (d: { position: [number, number, number] }) => d.position,
            getText: (d: { text: string }) => d.text,
            getSize: 11,
            sizeUnits: 'pixels',
            getColor: isNetworkOverlayMode ? [186, 230, 253, 145] : [207, 250, 254, 230],
            outlineColor: [4, 10, 22, 230],
            outlineWidth: 3,
            fontFamily: 'Inter, sans-serif',
            fontWeight: 600,
            billboard: true,
            characterSet: 'auto',
          }),
        );
      }
    }

    // 1c-bis. Live Martin PostGIS MVT Vector Tile Stream (LOD-aware SQL function)
    if (showMartinMvt) {
      baseLayers.push(
        new MVTLayer({
          ...({ beforeId: 'buildings-3d' } as object),
          id: 'martin-postgis-mvt',
          data: `/tiles/mvt_districts/{z}/{x}/{y}?city=${encodeURIComponent(activeCitySlug)}`,
          parameters: flatGroundParameters,
          minZoom: 4,
          maxZoom: 16,
          stroked: true,
          filled: false,
          lineJointRounded: true,
          lineCapRounded: true,
          lineMiterLimit: 2,
          lineWidthMinPixels: 1.5,
          getLineColor: [52, 211, 153, 210],
          pickable: false,
        }) as unknown as Layer,
      );
    }

    // 1c-ter. Live EMSC Regional Seismic Epicenters Overlay
    if ((showSeismicLayer || isCrisisMode) && seismic?.events?.length) {
      const validEvents = seismic.events.filter(
        (ev) => Number.isFinite(ev.lng) && Number.isFinite(ev.lat),
      );
      if (validEvents.length > 0) {
        baseLayers.push(
          new ScatterplotLayer<LiveSeismicEvent>({
            id: 'live-seismic-epicenters',
            data: validEvents,
            pickable: true,
            stroked: true,
            filled: true,
            radiusUnits: 'meters',
            radiusMinPixels: 8,
            radiusMaxPixels: 34,
            lineWidthMinPixels: 2,
            getPosition: (ev) => [ev.lng, ev.lat, 45],
            getRadius: (ev) => Math.max(950, Math.pow(2.15, ev.magnitude) * 320),
            getFillColor: (ev) =>
              ev.magnitude >= 4.0
                ? [244, 63, 94, 155]
                : ev.magnitude >= 2.8
                  ? [245, 158, 11, 135]
                  : [56, 189, 248, 110],
            getLineColor: (ev) =>
              ev.magnitude >= 4.0
                ? [254, 205, 211, 245]
                : ev.magnitude >= 2.8
                  ? [253, 230, 138, 240]
                  : [186, 230, 253, 220],
            onHover: (info: PickingInfo<LiveSeismicEvent>) => {
              if (info.object) {
                setMapCursor(true);
                setMapHoverTooltip({
                  x: info.x,
                  y: info.y,
                  kind: 'seismic-event',
                  event: info.object,
                });
              } else {
                setMapCursor(false);
                clearMapHoverTooltipKinds(SEISMIC_TOOLTIP_KINDS);
              }
            },
            onClick: (info: PickingInfo<LiveSeismicEvent>) => {
              if (
                info.object &&
                Number.isFinite(info.object.lng) &&
                Number.isFinite(info.object.lat)
              ) {
                flyToTarget({
                  lng: info.object.lng,
                  lat: info.object.lat,
                  zoom: 11.4,
                  pitch: 45,
                  bearing: 0,
                  duration: 1100,
                  presetId: 'custom',
                });
              }
            },
          }),
          new TextLayer<LiveSeismicEvent>({
            id: 'live-seismic-labels',
            data: validEvents,
            getPosition: (ev) => [ev.lng, ev.lat, 80],
            getText: (ev) => `M${ev.magnitude.toFixed(1)}`,
            getSize: 11,
            sizeUnits: 'pixels',
            getColor: [255, 255, 255, 245],
            outlineColor: [15, 23, 42, 245],
            outlineWidth: 3,
            fontFamily: 'JetBrains Mono, monospace',
            fontWeight: 700,
            billboard: true,
            pickable: false,
          }),
        );
      }
    }

    baseLayersRef.current = baseLayers;

    // 1d. Phase 1 Water Static Layers
    if (isWaterMode) {
      waterStaticRef.current = buildWaterStaticLayers({
        dams: waterDamsData?.dams ?? [],
        network: waterNetwork,
        selectedValveId,
        selectedEdgeId,
        selectedDamId,
        lod: viewportLod,
        callbacks: waterCallbacks,
      });
    } else {
      waterStaticRef.current = { underLayers: [], pipeLayers: [], overLayers: [] };
    }

    // 1e. Phase 2 Traffic Static Layers
    if (isTrafficMode) {
      trafficStaticRef.current = buildTrafficStaticLayers({
        network: trafficNetwork,
        selectedEdgeId: selectedTrafficEdgeId,
        showTransitLines,
        showDiversions,
        lod: viewportLod,
        callbacks: trafficCallbacks,
      });
    } else {
      trafficStaticRef.current = {
        transitLayers: [],
        roadLayers: [],
        diversionLayers: [],
        overLayers: [],
      };
    }

    // 1f. Phase 3 Energy Static Layers
    if (isEnergyMode) {
      energyStaticRef.current = buildEnergyStaticLayers({
        network: energyNetwork,
        selectedNodeId: selectedEnergyNodeId,
        showBackupTies,
        lod: viewportLod,
        callbacks: energyCallbacks,
      });
    } else {
      energyStaticRef.current = {
        lineLayers: [],
        towerLayers: [],
        overLayers: [],
      };
    }

    // 1g. Phase 4 Health Static Layers
    if (isHealthMode) {
      healthStaticRef.current = buildHealthStaticLayers({
        network: healthNetwork,
        selectedFacilityId: selectedHealthFacilityId,
        showIsochrone,
        showDiversionArcs,
        lod: viewportLod,
        callbacks: healthCallbacks,
      });
    } else {
      healthStaticRef.current = {
        isochroneLayers: [],
        facilityLayers: [],
        arcLayers: [],
        overLayers: [],
      };
    }

    // 1h. Phase 5 Education Static Layers
    if (isEducationMode) {
      educationStaticRef.current = buildEducationStaticLayers({
        network: educationNetwork,
        selectedFacilityId: selectedEducationFacilityId,
        showCoverageRings: showEducationCoverageRings,
        lod: viewportLod,
        callbacks: educationCallbacks,
      });
    } else {
      educationStaticRef.current = {
        coverageLayers: [],
        facilityLayers: [],
        arcLayers: [],
        overLayers: [],
      };
    }

    // 1i. Phase 6 Crisis Unified Cascade Static Layers
    if (isCrisisMode) {
      crisisStaticRef.current = buildCrisisStaticLayers({
        status: cascadeStatus,
        selectedStepIndex: selectedCrisisStepIndex,
        showCascadeArcs,
        showHotspots: showCrisisHotspots,
        lod: viewportLod,
        callbacks: crisisCallbacks,
      });
    } else {
      crisisStaticRef.current = {
        hotspotLayers: [],
        arcLayers: [],
        overLayers: [],
      };
    }

    const composed = composeLayers(0, 0.5);
    overlay.setProps({ layers: composed });
    const nativeGeoLayers =
      (features.length > 0 ? 1 : 0) +
      ((selectedDistrictSlug || activePilotSlug) && pilotNeighborhoods?.features?.length ? 1 : 0);
    const nativeEntities =
      features.length +
      ((selectedDistrictSlug || activePilotSlug) ? (pilotNeighborhoods?.features?.length ?? 0) : 0);
    nativeMetaRef.current = { layers: nativeGeoLayers, entities: nativeEntities };
    updatePerfMeta({
      lod: viewportLod,
      zoom: viewportZoom,
      activeDeckLayers: composed.length + nativeGeoLayers,
      renderedEntities: countRenderedEntities(composed) + nativeEntities,
    });
  }, [
    mapReady,
    activeCitySlug,
    districts,
    pilotNeighborhoods,
    pilotLabels,
    activeModule,
    isWaterMode,
    isTrafficMode,
    isEnergyMode,
    isHealthMode,
    isEducationMode,
    isCrisisMode,
    isCrosshairModeActive,
    selectedDistrictSlug,
    activePilotSlug,
    viewportLod,
    viewportZoom,
    show3DBuildings,
    show3DColumns,
    showMartinMvt,
    showSeismicLayer,
    timeMachineFrame,
    seismic,
    selectDistrict,
    flyToTarget,
    waterDamsData?.dams,
    waterNetwork,
    selectedValveId,
    selectedEdgeId,
    selectedDamId,
    waterCallbacks,
    trafficNetwork,
    selectedTrafficEdgeId,
    showTransitLines,
    showDiversions,
    trafficCallbacks,
    energyNetwork,
    selectedEnergyNodeId,
    showBackupTies,
    energyCallbacks,
    healthNetwork,
    selectedHealthFacilityId,
    showIsochrone,
    showDiversionArcs,
    healthCallbacks,
    educationNetwork,
    selectedEducationFacilityId,
    showEducationCoverageRings,
    educationCallbacks,
    cascadeStatus,
    selectedCrisisStepIndex,
    showCascadeArcs,
    showCrisisHotspots,
    crisisCallbacks,
    composeLayers,
    setMapCursor,
  ]);

  const hasHealthPulseTargets = useMemo(() => {
    if (!isHealthMode || !healthNetwork) return false;
    if (showIsochrone && healthNetwork.active_isochrone) return true;
    return (healthNetwork.facilities ?? []).some(
      (f) => f.status === 'diverting' || f.status === 'critical',
    );
  }, [isHealthMode, healthNetwork, showIsochrone]);

  const hasEducationPulseTargets = useMemo(() => {
    if (!isEducationMode || !educationNetwork) return false;
    if (
      showEducationShuttleZones &&
      educationNetwork.rush_hour_mode !== 'normal' &&
      (educationNetwork.school_traffic_zones?.length ?? 0) > 0
    ) {
      return true;
    }
    if ((educationNetwork.placed_facilities?.length ?? 0) > 0) return true;
    return (educationNetwork.facilities ?? []).some(
      (f) => f.status === 'overloaded' || Boolean(f.is_planned),
    );
  }, [isEducationMode, educationNetwork, showEducationShuttleZones]);

  const hasCrisisPulseTargets = useMemo(() => {
    if (!isCrisisMode || !showCrisisHotspots) return false;
    return (cascadeStatus?.affected_hotspots?.length ?? 0) > 0;
  }, [isCrisisMode, showCrisisHotspots, cascadeStatus?.affected_hotspots?.length]);

  // 2. Visibility-aware 60 FPS GPU animation loop with perf telemetry recording
  useEffect(() => {
    const overlay = overlayRef.current;
    if (!overlay) return;

    const shouldAnimateWater = isWaterMode && showFlowAnimation;
    const shouldAnimateTraffic = isTrafficMode && showVehicleFlow;
    const shouldAnimateEnergy = isEnergyMode && showPowerFlow;
    const shouldAnimateHealth = isHealthMode && hasHealthPulseTargets;
    const shouldAnimateEducation = isEducationMode && hasEducationPulseTargets;
    const shouldAnimateCrisis = isCrisisMode && hasCrisisPulseTargets;

    if (
      !shouldAnimateWater &&
      !shouldAnimateTraffic &&
      !shouldAnimateEnergy &&
      !shouldAnimateHealth &&
      !shouldAnimateEducation &&
      !shouldAnimateCrisis
    ) {
      const staticLayers = composeLayers(0, 0.5);
      overlay.setProps({ layers: staticLayers });
      updatePerfMeta({
        lod: viewportLod,
        zoom: viewportZoom,
        activeDeckLayers: staticLayers.length + nativeMetaRef.current.layers,
        renderedEntities: countRenderedEntities(staticLayers) + nativeMetaRef.current.entities,
      });
      return;
    }

    const loopLength = shouldAnimateTraffic
      ? TRAFFIC_LOOP_LENGTH
      : shouldAnimateEnergy
        ? ENERGY_LOOP_LENGTH
        : shouldAnimateHealth
          ? HEALTH_LOOP_LENGTH
          : shouldAnimateEducation
            ? EDUCATION_LOOP_LENGTH
            : shouldAnimateCrisis
              ? CRISIS_LOOP_LENGTH
              : WATER_LOOP_LENGTH;
    const speedRate = shouldAnimateTraffic ? 24 : shouldAnimateEnergy ? 36 : 32;

    let rafId = 0;
    let startTs: number | null = null;
    let prevTs: number | null = null;
    let metaTickCounter = 0;

    const tick = (now: number) => {
      rafId = 0;
      if (document.hidden) {
        prevTs = null;
        return;
      }

      if (startTs === null) startTs = now;
      if (prevTs !== null) {
        recordPerfFrame(now - prevTs);
      }
      prevTs = now;

      const elapsedSec = (now - startTs) / 1000;
      const animTime = (elapsedSec * speedRate) % loopLength;
      const pulse = 0.5 + 0.5 * Math.sin(elapsedSec * 3.8);

      const layers = composeLayers(animTime, pulse);
      overlayRef.current?.setProps({ layers });

      metaTickCounter += 1;
      if (metaTickCounter % 30 === 1) {
        updatePerfMeta({
          lod: viewportLod,
          zoom: viewportZoom,
          activeDeckLayers: layers.length + nativeMetaRef.current.layers,
          renderedEntities: countRenderedEntities(layers) + nativeMetaRef.current.entities,
        });
      }

      rafId = window.requestAnimationFrame(tick);
    };

    const startLoop = () => {
      if (!document.hidden && rafId === 0) {
        prevTs = null;
        rafId = window.requestAnimationFrame(tick);
      }
    };

    const handleVisibilityChange = () => {
      if (document.hidden) {
        if (rafId !== 0) {
          window.cancelAnimationFrame(rafId);
          rafId = 0;
        }
        prevTs = null;
      } else {
        startLoop();
      }
    };

    document.addEventListener('visibilitychange', handleVisibilityChange);
    startLoop();

    return () => {
      document.removeEventListener('visibilitychange', handleVisibilityChange);
      if (rafId !== 0) {
        window.cancelAnimationFrame(rafId);
      }
    };
  }, [
    viewportLod,
    viewportZoom,
    isWaterMode,
    showFlowAnimation,
    isTrafficMode,
    showVehicleFlow,
    isEnergyMode,
    showPowerFlow,
    isHealthMode,
    hasHealthPulseTargets,
    isEducationMode,
    hasEducationPulseTargets,
    isCrisisMode,
    hasCrisisPulseTargets,
    composeLayers,
  ]);

  return (
    <div className="fixed inset-0 z-0 select-none bg-[#040812]">
      <div ref={containerRef} className="h-full w-full" />

      {/* Subtle vignette for cinematic depth around HUD edges */}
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

      {/* Health 112 Isochrone Pin-Mode Top Banner */}
      {isHealthPinActive && (
        <div className="pointer-events-auto fixed top-20 left-1/2 z-30 flex -translate-x-1/2 items-center gap-2.5 rounded-full border border-cyan-300/65 bg-[#041822]/92 px-4 py-2 text-xs font-semibold text-cyan-100 shadow-[0_0_24px_rgba(6,182,212,0.38)] backdrop-blur-xl">
          <Crosshair className="h-4 w-4 animate-pulse text-emerald-300" />
          <span>Haritada bir olay noktasına tıklayın</span>
          <button
            type="button"
            onClick={() => setIsochronePinMode(false)}
            className="ml-1 inline-flex items-center gap-1 rounded-full border border-slate-600/70 bg-slate-900/80 px-2 py-0.5 text-[10px] font-medium text-slate-300 transition hover:border-cyan-400/50 hover:text-white cursor-pointer"
          >
            <X className="h-3 w-3" />
            İptal
          </button>
        </div>
      )}

      {/* Education New Facility Placement Top Banner */}
      {isEducationPlacementActive && (
        <div className="pointer-events-auto fixed top-20 left-1/2 z-30 flex -translate-x-1/2 items-center gap-2.5 rounded-full border border-emerald-300/70 bg-[#081529]/94 px-4 py-2 text-xs font-semibold text-emerald-100 shadow-[0_0_24px_rgba(16,185,129,0.4)] backdrop-blur-xl">
          <Crosshair className="h-4 w-4 animate-pulse text-emerald-300" />
          <span>Haritada yeni tesis yerleştirmek istediğiniz noktaya tıklayın</span>
          <span className="rounded-full border border-indigo-400/50 bg-indigo-500/25 px-2 py-0.5 text-[10px] font-bold text-indigo-100">
            {PLACEMENT_TYPE_META[educationPlacementType]?.newLabel ?? 'Yeni Tesis'}
          </span>
          <button
            type="button"
            onClick={() => setEducationPlacementMode(false)}
            className="ml-1 inline-flex items-center gap-1 rounded-full border border-slate-600/70 bg-slate-900/80 px-2 py-0.5 text-[10px] font-medium text-slate-300 transition hover:border-emerald-400/50 hover:text-white cursor-pointer"
          >
            <X className="h-3 w-3" />
            İptal
          </button>
        </div>
      )}

      {/* Isolated Portal Hover Tooltip — hover updates never re-render IstanbulMap */}
      <MapHoverTooltip />
    </div>
  );
}

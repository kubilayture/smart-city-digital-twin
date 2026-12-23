import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import maplibregl from 'maplibre-gl';
import { MapboxOverlay } from '@deck.gl/mapbox';
import { ColumnLayer, GeoJsonLayer, ScatterplotLayer, TextLayer } from '@deck.gl/layers';
import { MVTLayer } from '@deck.gl/geo-layers';
import type { Layer, PickingInfo } from '@deck.gl/core';
import type { Geometry, Position } from 'geojson';
import { Crosshair, X } from 'lucide-react';
import { ISTANBUL_DARK_STYLE } from './styles';
import { CAMERA_PRESETS } from './cameraPresets';
import { useCommandStore } from '../store/useCommandStore';
import {
  cn,
  formatCompact,
  formatNumber,
  getDistrictMetricValue,
  MODULE_CONFIGS,
} from '../lib/utils';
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
import {
  DISTRICT_LABELS_TR,
  EDGE_STATUS_META,
  EDGE_TYPE_LABELS_TR,
  getDamFillColorHex,
  getFacilityLabelTr,
  isControllableValve,
  NODE_STATUS_META,
  NODE_TYPE_LABELS_TR,
} from '../modules/water/utils';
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
import {
  INCIDENT_LABELS_TR,
  ROAD_CLASS_LABELS_TR,
  TRAFFIC_DISTRICT_LABELS_TR,
  TRAFFIC_STATUS_META,
  TRANSIT_MODE_LABELS_TR,
} from '../modules/traffic/utils';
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
import {
  ENERGY_DISTRICT_LABELS_TR,
  ENERGY_EDGE_STATUS_META,
  ENERGY_EDGE_TYPE_LABELS_TR,
  ENERGY_IMPACT_META,
  ENERGY_NODE_STATUS_META,
  ENERGY_NODE_TYPE_LABELS_TR,
  getEnergyFacilityLabelTr,
} from '../modules/energy/utils';
import type {
  EnergyHoverTarget,
  EnergyNode,
} from '../modules/energy/types';
import { useHealthStore } from '../modules/health/useHealthStore';
import { useHealthNetworkQuery, useHealthSimMutations } from '../modules/health/useHealthData';
import {
  buildHealthDynamicLayers,
  buildHealthStaticLayers,
  HEALTH_LOOP_LENGTH,
  type HealthStaticLayerBundle,
} from '../modules/health/healthLayers';
import {
  getDistrictLabelTr as getHealthDistrictLabelTr,
  getFacilityTypeLabelTr,
  getTraumaLevelBadge,
  HOSPITAL_STATUS_META,
  isFiniteCoord as isFiniteHealthCoord,
  safeFixed,
  safeNum,
} from '../modules/health/utils';
import type {
  HealthFacility,
  HealthHoverTarget,
} from '../modules/health/types';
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
  EDUCATION_STATUS_META,
  getEducationDistrictLabelTr,
  getEducationTypeLabelTr,
  getFacilityColorMeta,
  isFiniteCoord as isFiniteEducationCoord,
  PLACEMENT_TYPE_META,
} from '../modules/education/utils';
import type {
  EducationFacility,
  EducationHoverTarget,
} from '../modules/education/types';
import { useCrisisStore } from '../modules/crisis/useCrisisStore';
import { useCascadeStatusQuery } from '../modules/crisis/useCrisisData';
import {
  buildCrisisDynamicLayers,
  buildCrisisStaticLayers,
  CRISIS_LOOP_LENGTH,
  type CrisisStaticLayerBundle,
} from '../modules/crisis/crisisLayers';
import {
  getCrisisDomainMeta,
  getSeverityBadgeMeta,
  isFiniteCoord as isFiniteCrisisCoord,
} from '../modules/crisis/utils';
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

type HoverTooltipState =
  | {
      x: number;
      y: number;
      kind: 'district';
      district: DistrictProperties;
    }
  | {
      x: number;
      y: number;
      kind: 'neighborhood';
      neighborhood: PilotNeighborhoodProperties;
    }
  | {
      x: number;
      y: number;
      kind: 'seismic-event';
      event: LiveSeismicEvent;
    }
  | ({
      x: number;
      y: number;
    } & WaterHoverTarget)
  | ({
      x: number;
      y: number;
    } & TrafficHoverTarget)
  | ({
      x: number;
      y: number;
    } & EnergyHoverTarget)
  | ({
      x: number;
      y: number;
    } & HealthHoverTarget)
  | ({
      x: number;
      y: number;
    } & EducationHoverTarget)
  | ({
      x: number;
      y: number;
    } & CrisisHoverTarget);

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

  const [mapReady, setMapReady] = useState(false);
  const [hoveredSlug, setHoveredSlug] = useState<string | null>(null);
  const [tooltip, setTooltip] = useState<HoverTooltipState | null>(null);
  const [tileNotice, setTileNotice] = useState<string | null>(null);

  const activeModule = useCommandStore((s) => s.activeModule);
  const selectedDistrictSlug = useCommandStore((s) => s.selectedDistrictSlug);
  const activePilotSlug = useCommandStore((s) => s.activePilotSlug);
  const cameraTarget = useCommandStore((s) => s.cameraTarget);
  const cameraNonce = useCommandStore((s) => s.cameraNonce);
  const show3DBuildings = useCommandStore((s) => s.show3DBuildings);
  const show3DColumns = useCommandStore((s) => s.show3DColumns);
  const showMartinMvt = useCommandStore((s) => s.showMartinMvt);
  const showSeismicLayer = useCommandStore((s) => s.showSeismicLayer);
  const timeMachineFrame = useCommandStore((s) => s.timeMachineFrame);
  const rightDrawerOpen = useCommandStore((s) => s.rightDrawerOpen);
  const selectDistrict = useCommandStore((s) => s.selectDistrict);
  const flyToTarget = useCommandStore((s) => s.flyToTarget);
  const setScenariosDrawerOpen = useCommandStore((s) => s.setScenariosDrawerOpen);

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

  // Initialize MapLibre + Deck.gl MapboxOverlay once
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
    });

    const overlay = new MapboxOverlay({
      interleaved: true,
      layers: [],
    });

    map.addControl(overlay as unknown as maplibregl.IControl);

    map.on('load', () => {
      setMapReady(true);
    });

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
  }, []);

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

  // Clear stale water tooltips when leaving water mode
  useEffect(() => {
    if (!isWaterMode) {
      setTooltip((prev) =>
        prev &&
        (prev.kind === 'dam' ||
          prev.kind === 'valve' ||
          prev.kind === 'pipe' ||
          prev.kind === 'facility')
          ? null
          : prev,
      );
      setMapCursor(false);
    }
  }, [isWaterMode, setMapCursor]);

  // Clear stale traffic tooltips when leaving traffic mode
  useEffect(() => {
    if (!isTrafficMode) {
      setTooltip((prev) =>
        prev &&
        (prev.kind === 'traffic-road' ||
          prev.kind === 'transit-line' ||
          prev.kind === 'traffic-incident' ||
          prev.kind === 'traffic-gridlock')
          ? null
          : prev,
      );
      setMapCursor(false);
    }
  }, [isTrafficMode, setMapCursor]);

  // Clear stale energy tooltips when leaving energy mode
  useEffect(() => {
    if (!isEnergyMode) {
      setTooltip((prev) =>
        prev &&
        (prev.kind === 'energy-node' ||
          prev.kind === 'energy-edge' ||
          prev.kind === 'energy-transfer' ||
          prev.kind === 'energy-facility')
          ? null
          : prev,
      );
      setMapCursor(false);
    }
  }, [isEnergyMode, setMapCursor]);

  // Clear stale health tooltips & pin mode when leaving health mode
  useEffect(() => {
    if (!isHealthMode) {
      setIsochronePinMode(false);
      setTooltip((prev) =>
        prev &&
        (prev.kind === 'health-facility' ||
          prev.kind === 'health-isochrone-origin' ||
          prev.kind === 'health-dispatch-arc' ||
          prev.kind === 'health-diversion-arc')
          ? null
          : prev,
      );
      setMapCursor(false);
    }
  }, [isHealthMode, setIsochronePinMode, setMapCursor]);

  // Clear stale education tooltips & placement mode when leaving education mode
  useEffect(() => {
    if (!isEducationMode) {
      setEducationPlacementMode(false);
      setTooltip((prev) =>
        prev &&
        (prev.kind === 'education-facility' ||
          prev.kind === 'education-relief-arc' ||
          prev.kind === 'education-shuttle-zone')
          ? null
          : prev,
      );
      setMapCursor(false);
    }
  }, [isEducationMode, setEducationPlacementMode, setMapCursor]);

  // Clear stale crisis tooltips when leaving crisis mode
  useEffect(() => {
    if (!isCrisisMode) {
      setTooltip((prev) =>
        prev &&
        (prev.kind === 'crisis-hotspot' || prev.kind === 'crisis-cascade-arc')
          ? null
          : prev,
      );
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
      // Ignore if the user just clicked directly on a hospital column/marker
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
      // Ignore if the user just clicked directly on an existing education facility column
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

  // Prepare pilot neighborhood centroid label data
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

  // Precompute flowing water droplet paths (recomputed only when pipe statuses/flows change)
  const waterTripData = useMemo(() => {
    if (!isWaterMode || !waterNetwork?.edges?.length) return [];
    return buildWaterTripData(waterNetwork.edges);
  }, [isWaterMode, waterNetwork?.edges]);

  // Precompute live vehicle flow & diversion trajectories for Traffic mode
  const trafficVehicleTrips = useMemo(() => {
    if (!isTrafficMode || !trafficNetwork?.edges?.length) return [];
    return buildTrafficVehicleTrips(trafficNetwork.edges);
  }, [isTrafficMode, trafficNetwork?.edges]);

  const trafficDiversionTrips = useMemo(() => {
    if (!isTrafficMode || !trafficNetwork?.diversion_routes?.length) return [];
    return buildTrafficDiversionTrips(trafficNetwork.diversion_routes);
  }, [isTrafficMode, trafficNetwork?.diversion_routes]);

  // Precompute live electric current pulses & cyan transfer arcs for Energy mode
  const energyPowerTrips = useMemo(() => {
    if (!isEnergyMode || !energyNetwork?.edges?.length) return [];
    return buildEnergyPowerTrips(
      energyNetwork.edges,
      energyNetwork.load_transfers ?? [],
      showBackupTies,
    );
  }, [isEnergyMode, energyNetwork?.edges, energyNetwork?.load_transfers, showBackupTies]);

  // Stable callbacks for energy Deck.gl layers
  const energyCallbacks = useMemo(
    () => ({
      onHover: (target: EnergyHoverTarget | null, info: PickingInfo) => {
        if (target) {
          setMapCursor(true);
          setTooltip({ x: info.x, y: info.y, ...target });
        } else {
          setMapCursor(false);
          setTooltip((prev) =>
            prev &&
            (prev.kind === 'energy-node' ||
              prev.kind === 'energy-edge' ||
              prev.kind === 'energy-transfer' ||
              prev.kind === 'energy-facility')
              ? null
              : prev,
          );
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
          setTooltip({ x: info.x, y: info.y, ...target });
        } else {
          setMapCursor(false);
          setTooltip((prev) =>
            prev &&
            (prev.kind === 'health-facility' ||
              prev.kind === 'health-isochrone-origin' ||
              prev.kind === 'health-dispatch-arc' ||
              prev.kind === 'health-diversion-arc')
              ? null
              : prev,
          );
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
          setTooltip({ x: info.x, y: info.y, ...target });
        } else {
          setMapCursor(false);
          setTooltip((prev) =>
            prev &&
            (prev.kind === 'education-facility' ||
              prev.kind === 'education-relief-arc' ||
              prev.kind === 'education-shuttle-zone')
              ? null
              : prev,
          );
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
          setTooltip({ x: info.x, y: info.y, ...target });
        } else {
          setMapCursor(false);
          setTooltip((prev) =>
            prev &&
            (prev.kind === 'crisis-hotspot' || prev.kind === 'crisis-cascade-arc')
              ? null
              : prev,
          );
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
          setTooltip({ x: info.x, y: info.y, ...target });
        } else {
          setMapCursor(false);
          setTooltip((prev) =>
            prev &&
            (prev.kind === 'traffic-road' ||
              prev.kind === 'transit-line' ||
              prev.kind === 'traffic-incident' ||
              prev.kind === 'traffic-gridlock')
              ? null
              : prev,
          );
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
          setTooltip({ x: info.x, y: info.y, ...target });
        } else {
          setMapCursor(false);
          setTooltip((prev) =>
            prev &&
            (prev.kind === 'dam' ||
              prev.kind === 'valve' ||
              prev.kind === 'pipe' ||
              prev.kind === 'facility')
              ? null
              : prev,
          );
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

  // 1. Build static Phase 0 + Water layers when data/selection changes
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

    // 1a. 39 Istanbul Districts GeoJsonLayer
    if (features.length > 0) {
      baseLayers.push(
        new GeoJsonLayer<DistrictProperties>({
          id: 'istanbul-districts',
          data: districts,
          pickable: !isCrosshairModeActive,
          stroked: true,
          filled: true,
          extruded: false,
          lineWidthMinPixels: 1.2,
          lineWidthMaxPixels: 3.5,
          getFillColor: (f) => {
            const props = f.properties;
            const { normalized } = getDistrictMetricValue(props, activeModule);
            const isSelected = props.slug === selectedDistrictSlug;
            const isHovered = props.slug === hoveredSlug;
            const isPilot = Boolean(props.is_pilot);

            // In Water/Traffic modes, keep district polygons translucent so 3D networks & flows pop
            const overlayScale = isNetworkOverlayMode ? 0.42 : 1;

            if (isSelected) {
              return [56, 189, 248, Math.round(125 * overlayScale)];
            }
            if (isHovered) {
              return [r, g, b, Math.round(115 * overlayScale)];
            }
            if (isPilot) {
              return [
                Math.round(r * 0.55 + 24),
                Math.round(g * 0.75 + 48),
                Math.round(b * 0.85 + 35),
                Math.round((48 + normalized * 64) * overlayScale),
              ];
            }
            return [
              Math.round(r * (0.35 + normalized * 0.65)),
              Math.round(g * (0.35 + normalized * 0.65)),
              Math.round(b * (0.35 + normalized * 0.65)),
              Math.round((24 + normalized * 78) * overlayScale),
            ];
          },
          getLineColor: (f) => {
            const props = f.properties;
            if (props.slug === selectedDistrictSlug) return [125, 211, 252, 245];
            if (props.is_pilot) return [34, 211, 238, isNetworkOverlayMode ? 175 : 225];
            if (props.slug === hoveredSlug) return [224, 242, 254, 210];
            return [r, g, b, isNetworkOverlayMode ? 60 : 92];
          },
          getLineWidth: (f) => {
            const props = f.properties;
            if (props.slug === selectedDistrictSlug) return 110;
            if (props.is_pilot) return 85;
            return 42;
          },
          updateTriggers: {
            getFillColor: [activeModule, selectedDistrictSlug, hoveredSlug, isNetworkOverlayMode],
            getLineColor: [activeModule, selectedDistrictSlug, hoveredSlug, isNetworkOverlayMode],
            getLineWidth: [selectedDistrictSlug],
          },
          onHover: (info: PickingInfo<DistrictFeature>) => {
            if (info.object?.properties) {
              setMapCursor(true);
              setHoveredSlug(info.object.properties.slug);
              setTooltip({
                x: info.x,
                y: info.y,
                kind: 'district',
                district: info.object.properties,
              });
            } else {
              setMapCursor(false);
              setHoveredSlug(null);
              setTooltip((prev) => (prev?.kind === 'district' ? null : prev));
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

      // 1b. 3D Glowing Metric Columns (disabled in Water/Traffic modes so 3D infrastructure networks stand out cleanly)
      if (show3DColumns && !isNetworkOverlayMode) {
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
            elevationScale: 1,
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
              const isHovered = f.properties.slug === hoveredSlug;
              if (isSelected || isHovered) {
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
              getFillColor: [activeModule, selectedDistrictSlug, hoveredSlug],
            },
            transitions: {
              getElevation: 650,
              getFillColor: 450,
            },
            onHover: (info: PickingInfo<DistrictFeature>) => {
              if (info.object?.properties) {
                setMapCursor(true);
                setHoveredSlug(info.object.properties.slug);
                setTooltip({
                  x: info.x,
                  y: info.y,
                  kind: 'district',
                  district: info.object.properties,
                });
              } else {
                setMapCursor(false);
                setHoveredSlug(null);
                setTooltip((prev) => (prev?.kind === 'district' ? null : prev));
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

    // 1c. Pilot District Neighborhoods GeoJsonLayer + Labels
    if (activePilotSlug && pilotNeighborhoods?.features?.length) {
      baseLayers.push(
        new GeoJsonLayer<PilotNeighborhoodProperties>({
          id: 'pilot-neighborhoods',
          data: pilotNeighborhoods,
          pickable: !isNetworkOverlayMode,
          stroked: true,
          filled: true,
          lineWidthMinPixels: 1.4,
          lineWidthMaxPixels: 2.5,
          getFillColor: isNetworkOverlayMode ? [6, 182, 212, 12] : [34, 211, 238, 28],
          getLineColor: isNetworkOverlayMode ? [56, 224, 255, 110] : [56, 224, 255, 235],
          getLineWidth: 14,
          autoHighlight: !isNetworkOverlayMode,
          highlightColor: [34, 211, 238, 85],
          onHover: (info: PickingInfo<GeoJSON.Feature<Geometry, PilotNeighborhoodProperties>>) => {
            if (info.object?.properties) {
              setTooltip({
                x: info.x,
                y: info.y,
                kind: 'neighborhood',
                neighborhood: info.object.properties,
              });
            } else {
              setTooltip((prev) => (prev?.kind === 'neighborhood' ? null : prev));
            }
          },
        }),
      );

      if (pilotLabels.length > 0) {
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

    // 1c-bis. Live Martin PostGIS MVT Vector Tile Stream (/tiles/districts/{z}/{x}/{y})
    if (showMartinMvt) {
      baseLayers.push(
        new MVTLayer({
          id: 'martin-postgis-mvt',
          data: '/tiles/districts/{z}/{x}/{y}',
          minZoom: 4,
          maxZoom: 16,
          stroked: true,
          filled: false,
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
                setTooltip({
                  x: info.x,
                  y: info.y,
                  kind: 'seismic-event',
                  event: info.object,
                });
              } else {
                setMapCursor(false);
                setTooltip((prev) => (prev?.kind === 'seismic-event' ? null : prev));
              }
            },
            onClick: (info: PickingInfo<LiveSeismicEvent>) => {
              if (info.object && Number.isFinite(info.object.lng) && Number.isFinite(info.object.lat)) {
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
        callbacks: crisisCallbacks,
      });
    } else {
      crisisStaticRef.current = {
        hotspotLayers: [],
        arcLayers: [],
        overLayers: [],
      };
    }

    overlay.setProps({ layers: composeLayers(0, 0.5) });
  }, [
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
    hoveredSlug,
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

  // 2. Dedicated 60 FPS GPU animation loop ONLY when Water, Traffic, Energy, Health, Education, or Crisis pulse is active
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
      overlay.setProps({ layers: composeLayers(0, 0.5) });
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

    const tick = (now: number) => {
      if (startTs === null) startTs = now;
      const elapsedSec = (now - startTs) / 1000;
      const animTime = (elapsedSec * speedRate) % loopLength;
      const pulse = 0.5 + 0.5 * Math.sin(elapsedSec * 3.8);

      overlayRef.current?.setProps({
        layers: composeLayers(animTime, pulse),
      });

      rafId = window.requestAnimationFrame(tick);
    };

    rafId = window.requestAnimationFrame(tick);
    return () => {
      window.cancelAnimationFrame(rafId);
    };
  }, [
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

  const activeModMeta = MODULE_CONFIGS[activeModule];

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

      {/* Interactive Tooltip rendered via Portal into document.body (escapes map z-0 stacking context) */}
      {tooltip &&
        createPortal(
          <div
            className="pointer-events-none fixed z-[9990] min-w-[228px] max-w-[280px] rounded-xl border border-cyan-400/35 bg-[#050d1d]/95 p-3 text-xs shadow-2xl backdrop-blur-xl transition-opacity duration-100"
            style={{
              left: Math.max(
                84,
                Math.min(
                  tooltip.x + 16,
                  window.innerWidth - (rightDrawerOpen ? 396 : 16) - 288,
                ),
              ),
              top: Math.max(74, Math.min(tooltip.y + 16, window.innerHeight - 260)),
            }}
          >
          {/* District Tooltip */}
          {tooltip.kind === 'district' && (
            <div>
              <div className="flex items-center justify-between gap-2">
                <span className="font-semibold text-slate-50 text-sm">
                  {tooltip.district.name}
                </span>
                <div className="flex items-center gap-1">
                  {tooltip.district.is_pilot && (
                    <span className="rounded bg-cyan-500/20 px-1.5 py-0.5 text-[10px] font-semibold text-cyan-300 border border-cyan-400/30">
                      PİLOT
                    </span>
                  )}
                  <span className="rounded bg-slate-800/90 px-1.5 py-0.5 text-[10px] text-slate-300">
                    {tooltip.district.side === 'europe' || tooltip.district.side === 'Avrupa'
                      ? 'Avrupa'
                      : tooltip.district.side === 'asia' || tooltip.district.side === 'Anadolu'
                        ? 'Anadolu'
                        : tooltip.district.side}
                  </span>
                </div>
              </div>

              <div className="mt-2 flex items-baseline justify-between border-y border-cyan-500/15 py-1.5">
                <span className="text-[11px] text-slate-400">{activeModMeta.metricLabel}</span>
                <span
                  className="font-mono text-sm font-bold"
                  style={{ color: activeModMeta.colorHex }}
                >
                  {getDistrictMetricValue(tooltip.district, activeModule).formatted}
                </span>
              </div>

              <div className="mt-2 grid grid-cols-2 gap-x-3 gap-y-1 text-[11px]">
                <div className="flex justify-between text-slate-400">
                  <span>Nüfus</span>
                  <span className="font-mono text-slate-200">
                    {formatCompact(tooltip.district.population)}
                  </span>
                </div>
                <div className="flex justify-between text-slate-400">
                  <span>Alan</span>
                  <span className="font-mono text-slate-200">
                    {formatNumber(tooltip.district.area_km2, 1)} km²
                  </span>
                </div>
                <div className="flex justify-between text-slate-400">
                  <span>Trafik</span>
                  <span className="font-mono text-amber-300">
                    %{Math.round(tooltip.district.metrics?.traffic_index ?? 0)}
                  </span>
                </div>
                <div className="flex justify-between text-slate-400">
                  <span>Enerji</span>
                  <span className="font-mono text-purple-300">
                    {(tooltip.district.metrics?.energy_mw ?? 0).toFixed(0)} MW
                  </span>
                </div>
              </div>

              <div className="mt-2 text-[10px] text-cyan-300/80">
                Kamera odaklamak için tıklayın →
              </div>
            </div>
          )}

          {/* Live EMSC Seismic Event Tooltip */}
          {tooltip.kind === 'seismic-event' && (
            <div>
              <div className="flex items-center justify-between gap-2">
                <span className="font-semibold text-rose-100 text-sm leading-tight">
                  M{tooltip.event.magnitude.toFixed(1)} Deprem
                </span>
                <span className="shrink-0 rounded border border-rose-400/55 bg-rose-500/20 px-1.5 py-0.5 font-mono text-[9.5px] font-bold text-rose-200">
                  CANLI EMSC
                </span>
              </div>
              <div className="mt-1 text-[11px] font-medium text-slate-200">
                {tooltip.event.place}
              </div>
              <div className="mt-1.5 grid grid-cols-2 gap-2 border-t border-rose-500/20 pt-1.5 text-[11px]">
                <div>
                  <div className="text-[9px] text-slate-400">Derinlik</div>
                  <div className="font-mono font-bold text-amber-300">
                    {tooltip.event.depth_km.toFixed(1)} km
                  </div>
                </div>
                <div>
                  <div className="text-[9px] text-slate-400">Merkeze Uzaklık</div>
                  <div className="font-mono font-bold text-cyan-300">
                    {tooltip.event.distance_km.toFixed(0)} km
                  </div>
                </div>
              </div>
              <div className="mt-1.5 text-[10px] text-slate-400">
                Merkeze odaklanmak için tıklayın →
              </div>
            </div>
          )}

          {/* Neighborhood Tooltip */}
          {tooltip.kind === 'neighborhood' && (
            <div>
              <div className="flex items-center justify-between gap-2">
                <span className="font-semibold text-cyan-200 text-sm">
                  {String(tooltip.neighborhood.name || tooltip.neighborhood.mahalle || 'Mahalle')}
                </span>
                <span className="rounded bg-cyan-500/20 px-1.5 py-0.5 text-[10px] font-medium text-cyan-300">
                  Mahalle
                </span>
              </div>
              {typeof tooltip.neighborhood.population === 'number' && (
                <div className="mt-1.5 flex justify-between text-[11px] text-slate-400">
                  <span>Nüfus</span>
                  <span className="font-mono text-slate-200">
                    {formatNumber(tooltip.neighborhood.population)}
                  </span>
                </div>
              )}
            </div>
          )}

          {/* Water Dam 3D Column Tooltip */}
          {tooltip.kind === 'dam' && (
            <div>
              <div className="flex items-center justify-between gap-2">
                <span className="font-semibold text-slate-50 text-sm">
                  {tooltip.dam.name.toLowerCase().includes('baraj')
                    ? tooltip.dam.name
                    : `${tooltip.dam.name} Barajı`}
                </span>
                <span
                  className="rounded border px-1.5 py-0.5 font-mono text-[10px] font-bold"
                  style={{
                    color: getDamFillColorHex(tooltip.dam.fill_pct),
                    borderColor: `${getDamFillColorHex(tooltip.dam.fill_pct)}55`,
                    backgroundColor: `${getDamFillColorHex(tooltip.dam.fill_pct)}1a`,
                  }}
                >
                  %{tooltip.dam.fill_pct.toFixed(1)}
                </span>
              </div>
              <div className="mt-2 space-y-1 border-t border-cyan-500/15 pt-1.5 text-[11px]">
                <div className="flex justify-between text-slate-400">
                  <span>Mevcut / Kapasite</span>
                  <span className="font-mono text-slate-100">
                    {tooltip.dam.current_mcm.toFixed(1)} / {tooltip.dam.capacity_mcm.toFixed(1)} hm³
                  </span>
                </div>
                <div className="flex justify-between text-slate-400">
                  <span>Günlük Su Arzı</span>
                  <span className="font-mono text-cyan-300">
                    {formatCompact(tooltip.dam.daily_supply_m3)} m³
                  </span>
                </div>
              </div>
              <div className="mt-2 text-[10px] text-cyan-300/80">
                3B silindirde incelemek için tıklayın →
              </div>
            </div>
          )}

          {/* Water Valve / Node Tooltip */}
          {tooltip.kind === 'valve' && (
            <div>
              <div className="flex items-center justify-between gap-2">
                <span className="font-semibold text-slate-50 text-sm leading-tight">
                  {tooltip.node.name}
                </span>
                <span
                  className={cn(
                    'shrink-0 rounded border px-1.5 py-0.5 text-[10px] font-semibold',
                    NODE_STATUS_META[tooltip.node.status]?.badgeClass,
                  )}
                >
                  {NODE_STATUS_META[tooltip.node.status]?.label ?? tooltip.node.status}
                </span>
              </div>
              <div className="mt-1 text-[10px] text-slate-400">
                {NODE_TYPE_LABELS_TR[tooltip.node.node_type]} •{' '}
                {DISTRICT_LABELS_TR[tooltip.node.district_slug] ?? tooltip.node.district_slug}
                {tooltip.node.neighborhood ? ` / ${tooltip.node.neighborhood}` : ''}
              </div>
              <div className="mt-2 grid grid-cols-2 gap-2 border-t border-cyan-500/15 pt-1.5 text-[11px]">
                <div>
                  <div className="text-[10px] text-slate-400">Açıklık</div>
                  <div className="font-mono font-bold text-cyan-300">
                    %{Math.round(tooltip.node.open_ratio * 100)}
                  </div>
                </div>
                <div>
                  <div className="text-[10px] text-slate-400">Basınç</div>
                  <div className="font-mono font-bold text-slate-100">
                    {tooltip.node.pressure_bar.toFixed(2)} bar
                  </div>
                </div>
              </div>
              <div className="mt-2 text-[10px] font-medium text-cyan-300">
                {isControllableValve(tooltip.node)
                  ? 'Kontrol için tıklayın →'
                  : 'Detay için tıklayın →'}
              </div>
            </div>
          )}

          {/* Water Pipe / Edge Tooltip */}
          {tooltip.kind === 'pipe' && (
            <div>
              <div className="flex items-center justify-between gap-2">
                <span className="font-semibold text-slate-50 text-sm leading-tight">
                  {tooltip.edge.street_name || tooltip.edge.name}
                </span>
                <span
                  className={cn(
                    'shrink-0 rounded border px-1.5 py-0.5 text-[10px] font-semibold',
                    EDGE_STATUS_META[tooltip.edge.status]?.badgeClass,
                  )}
                >
                  {EDGE_STATUS_META[tooltip.edge.status]?.label ?? tooltip.edge.status}
                </span>
              </div>
              <div className="mt-1 text-[10px] text-slate-400">
                {EDGE_TYPE_LABELS_TR[tooltip.edge.edge_type]} • Ø{tooltip.edge.diameter_mm} mm
              </div>
              <div className="mt-2 grid grid-cols-2 gap-2 border-t border-cyan-500/15 pt-1.5 text-[11px]">
                <div>
                  <div className="text-[10px] text-slate-400">Anlık Debi</div>
                  <div className="font-mono font-bold text-cyan-300">
                    {tooltip.edge.flow_ls.toFixed(1)} L/s
                  </div>
                </div>
                <div>
                  <div className="text-[10px] text-slate-400">Basınç</div>
                  <div className="font-mono font-bold text-amber-300">
                    {tooltip.edge.pressure_bar.toFixed(2)} bar
                  </div>
                </div>
              </div>
              <div className="mt-2 text-[10px] font-medium text-cyan-300">
                Boru patlağı / detay için tıklayın →
              </div>
            </div>
          )}

          {/* Affected Critical Facility Tooltip */}
          {tooltip.kind === 'facility' && (
            <div>
              <div className="flex items-center justify-between gap-2">
                <span className="font-semibold text-red-100 text-sm leading-tight">
                  {tooltip.facility.name}
                </span>
                <span
                  className={cn(
                    'shrink-0 rounded border px-1.5 py-0.5 text-[10px] font-bold',
                    tooltip.facility.impact_level === 'no_water'
                      ? 'border-red-400/55 bg-red-500/25 text-red-200'
                      : 'border-amber-400/55 bg-amber-500/20 text-amber-200',
                  )}
                >
                  {getFacilityLabelTr(tooltip.facility.facility_type, tooltip.facility.domain)}
                </span>
              </div>
              <div className="mt-1.5 text-[11px] text-slate-300">
                {DISTRICT_LABELS_TR[tooltip.facility.district_slug] ??
                  tooltip.facility.district_slug}{' '}
                • {tooltip.facility.neighborhood}
              </div>
              <div className="mt-1.5 text-[10px] font-semibold text-red-300">
                {tooltip.facility.impact_level === 'no_water'
                  ? 'KRİTİK: Tesiste su kesintisi!'
                  : 'UYARI: Tesiste düşük su basıncı'}
              </div>
            </div>
          )}

          {/* Traffic Road Tooltip */}
          {tooltip.kind === 'traffic-road' && (
            <div>
              <div className="flex items-center justify-between gap-2">
                <span className="font-semibold text-slate-50 text-sm leading-tight">
                  {tooltip.edge.road_name || tooltip.edge.name}
                </span>
                <span
                  className={cn(
                    'shrink-0 rounded border px-1.5 py-0.5 text-[10px] font-semibold',
                    TRAFFIC_STATUS_META[tooltip.edge.status]?.badgeClass,
                  )}
                >
                  {TRAFFIC_STATUS_META[tooltip.edge.status]?.label ?? tooltip.edge.status}
                </span>
              </div>
              <div className="mt-1 text-[10px] text-slate-400">
                {ROAD_CLASS_LABELS_TR[tooltip.edge.road_class]} ({tooltip.edge.lanes} şerit) •{' '}
                {TRAFFIC_DISTRICT_LABELS_TR[tooltip.edge.district_slug] ??
                  tooltip.edge.district_slug}
                {tooltip.edge.neighborhood ? ` / ${tooltip.edge.neighborhood}` : ''}
              </div>
              <div className="mt-2 grid grid-cols-3 gap-1.5 border-t border-amber-500/15 pt-1.5 text-[11px]">
                <div>
                  <div className="text-[9px] text-slate-400">Hız</div>
                  <div
                    className="font-mono font-bold tabular-nums"
                    style={{
                      color: TRAFFIC_STATUS_META[tooltip.edge.status]?.hex ?? '#f59e0b',
                    }}
                  >
                    {tooltip.edge.current_speed_kmh.toFixed(0)} km/s
                  </div>
                </div>
                <div>
                  <div className="text-[9px] text-slate-400">v/C</div>
                  <div className="font-mono font-bold text-slate-100 tabular-nums">
                    %{Math.round(tooltip.edge.vc_ratio * 100)}
                  </div>
                </div>
                <div>
                  <div className="text-[9px] text-slate-400">Gecikme</div>
                  <div className="font-mono font-bold text-amber-300 tabular-nums">
                    +{tooltip.edge.delay_min.toFixed(1)} dk
                  </div>
                </div>
              </div>
              {tooltip.edge.diverted_added_vph > 0 && (
                <div className="mt-1.5 rounded bg-sky-500/15 px-1.5 py-0.5 font-mono text-[10px] text-sky-300">
                  Yönlendirilen Ek Yük: +{formatNumber(tooltip.edge.diverted_added_vph)} araç/saat
                </div>
              )}
              <div className="mt-2 text-[10px] font-medium text-amber-300">
                Yol çalışması / kapatma için tıklayın →
              </div>
            </div>
          )}

          {/* Istanbul Transit / Rail Line Tooltip */}
          {tooltip.kind === 'transit-line' && (
            <div>
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-1.5 min-w-0">
                  <span
                    className="h-2.5 w-2.5 shrink-0 rounded-full"
                    style={{ backgroundColor: tooltip.line.color }}
                  />
                  <span className="truncate font-semibold text-slate-50 text-sm">
                    {tooltip.line.code} {tooltip.line.name}
                  </span>
                </div>
                <span className="shrink-0 rounded bg-slate-800 px-1.5 py-0.5 text-[10px] text-sky-300">
                  {TRANSIT_MODE_LABELS_TR[tooltip.line.mode] ?? tooltip.line.mode}
                </span>
              </div>
              <div className="mt-1.5 flex items-center justify-between border-t border-cyan-500/15 pt-1.5 text-[11px]">
                <span className="text-slate-400">Günlük Yolcu</span>
                <span className="font-mono font-bold text-sky-300 tabular-nums">
                  {formatNumber(tooltip.line.daily_riders)} yolcu/gün
                </span>
              </div>
            </div>
          )}

          {/* Active Traffic Incident Beacon Tooltip */}
          {tooltip.kind === 'traffic-incident' && (
            <div>
              <div className="flex items-center justify-between gap-2">
                <span className="font-semibold text-rose-100 text-sm leading-tight">
                  {tooltip.incident.road_name}
                </span>
                <span className="shrink-0 rounded border border-rose-400/55 bg-rose-500/25 px-1.5 py-0.5 text-[10px] font-bold text-rose-100">
                  {INCIDENT_LABELS_TR[tooltip.incident.incident_type]}
                </span>
              </div>
              <div className="mt-1 text-[10px] text-slate-300">
                {TRAFFIC_DISTRICT_LABELS_TR[tooltip.incident.district_slug] ??
                  tooltip.incident.district_slug}{' '}
                • {tooltip.incident.neighborhood}
              </div>
              <div className="mt-1.5 flex items-center justify-between border-t border-rose-500/20 pt-1.5 text-[11px]">
                <span className="text-slate-400">Yönlendirilen Trafik</span>
                <span className="font-mono font-bold text-sky-300 tabular-nums">
                  {formatNumber(tooltip.incident.displaced_vph)} araç/saat
                </span>
              </div>
              <div className="mt-1.5 text-[10px] font-medium text-rose-300">
                Kontrol panelini açmak için tıklayın →
              </div>
            </div>
          )}

          {/* Gridlocked Street Beacon Tooltip */}
          {tooltip.kind === 'traffic-gridlock' && (
            <div>
              <div className="flex items-center justify-between gap-2">
                <span className="font-semibold text-red-100 text-sm leading-tight">
                  {tooltip.street.road_name}
                </span>
                <span className="shrink-0 rounded border border-red-400/55 bg-red-500/25 px-1.5 py-0.5 text-[10px] font-bold text-red-100">
                  KİLİTLENDİ
                </span>
              </div>
              <div className="mt-1 text-[10px] text-slate-300">
                {TRAFFIC_DISTRICT_LABELS_TR[tooltip.street.district_slug] ??
                  tooltip.street.district_slug}{' '}
                • {tooltip.street.neighborhood}
              </div>
              <div className="mt-1.5 grid grid-cols-2 gap-2 border-t border-red-500/20 pt-1.5 text-[11px]">
                <div>
                  <div className="text-[9px] text-slate-400">Doygunluk / Hız</div>
                  <div className="font-mono font-bold text-red-300 tabular-nums">
                    %{Math.round(tooltip.street.vc_ratio * 100)} •{' '}
                    {tooltip.street.current_speed_kmh.toFixed(0)} km/s
                  </div>
                </div>
                <div>
                  <div className="text-[9px] text-slate-400">Ek Yönlendirme</div>
                  <div className="font-mono font-bold text-sky-300 tabular-nums">
                    +{formatNumber(tooltip.street.diverted_added_vph)} a/s
                  </div>
                </div>
              </div>
            </div>
          )}

          {/* Energy Substation / Transformer Tower Tooltip */}
          {tooltip.kind === 'energy-node' && (
            <div>
              <div className="flex items-center justify-between gap-2">
                <span className="font-semibold text-slate-50 text-sm leading-tight">
                  {tooltip.node.name}
                </span>
                <span
                  className={cn(
                    'shrink-0 rounded border px-1.5 py-0.5 text-[10px] font-semibold',
                    ENERGY_NODE_STATUS_META[tooltip.node.status]?.badgeClass,
                  )}
                >
                  {ENERGY_NODE_STATUS_META[tooltip.node.status]?.label ?? tooltip.node.status}
                </span>
              </div>
              <div className="mt-1 text-[10px] text-slate-400">
                {tooltip.node.voltage_kv} kV •{' '}
                {ENERGY_NODE_TYPE_LABELS_TR[tooltip.node.node_type] ?? tooltip.node.node_type} •{' '}
                {ENERGY_DISTRICT_LABELS_TR[tooltip.node.district_slug] ??
                  tooltip.node.district_slug}
              </div>
              <div className="mt-2 grid grid-cols-3 gap-1.5 border-t border-purple-500/20 pt-1.5 text-[11px]">
                <div>
                  <div className="text-[9px] text-slate-400">Yük</div>
                  <div className="font-mono font-bold text-purple-200 tabular-nums">
                    {tooltip.node.current_load_mw.toFixed(1)} MW
                  </div>
                </div>
                <div>
                  <div className="text-[9px] text-slate-400">Kullanım</div>
                  <div
                    className="font-mono font-bold tabular-nums"
                    style={{
                      color: ENERGY_NODE_STATUS_META[tooltip.node.status]?.hex ?? '#a855f7',
                    }}
                  >
                    %{Math.round(tooltip.node.utilization_pct)}
                  </div>
                </div>
                <div>
                  <div className="text-[9px] text-slate-400">Abone</div>
                  <div className="font-mono font-bold text-slate-100 tabular-nums">
                    {formatCompact(tooltip.node.served_customers)}
                  </div>
                </div>
              </div>
              <div className="mt-2 text-[10px] font-medium text-purple-300">
                Trafo arıza / enerji kontrolü için tıklayın →
              </div>
            </div>
          )}

          {/* Energy Feeder / Power Line Tooltip */}
          {tooltip.kind === 'energy-edge' && (
            <div>
              <div className="flex items-center justify-between gap-2">
                <span className="font-semibold text-slate-50 text-sm leading-tight">
                  {tooltip.edge.name}
                </span>
                <span
                  className={cn(
                    'shrink-0 rounded border px-1.5 py-0.5 text-[10px] font-semibold',
                    ENERGY_EDGE_STATUS_META[tooltip.edge.status]?.badgeClass,
                  )}
                >
                  {ENERGY_EDGE_STATUS_META[tooltip.edge.status]?.label ?? tooltip.edge.status}
                </span>
              </div>
              <div className="mt-1 text-[10px] text-slate-400">
                {ENERGY_EDGE_TYPE_LABELS_TR[tooltip.edge.edge_type]} • {tooltip.edge.voltage_kv} kV
              </div>
              <div className="mt-2 grid grid-cols-2 gap-2 border-t border-purple-500/20 pt-1.5 text-[11px]">
                <div>
                  <div className="text-[9px] text-slate-400">Anlık Akım</div>
                  <div className="font-mono font-bold text-purple-200 tabular-nums">
                    {tooltip.edge.current_load_mw.toFixed(1)} MW
                  </div>
                </div>
                <div>
                  <div className="text-[9px] text-slate-400">Kapasite</div>
                  <div className="font-mono font-bold text-slate-200 tabular-nums">
                    {tooltip.edge.capacity_mw.toFixed(0)} MW
                  </div>
                </div>
              </div>
            </div>
          )}

          {/* Energy Backup Load Transfer Arc Tooltip */}
          {tooltip.kind === 'energy-transfer' && (
            <div>
              <div className="flex items-center justify-between gap-2">
                <span className="font-semibold text-cyan-100 text-sm leading-tight">
                  Yedek Fider Yük Aktarımı
                </span>
                <span className="shrink-0 rounded border border-cyan-400/55 bg-cyan-500/20 px-1.5 py-0.5 font-mono text-[10px] font-bold text-cyan-200">
                  +{tooltip.transfer.transferred_mw.toFixed(1)} MW
                </span>
              </div>
              <div className="mt-1.5 text-[11px] text-slate-200">
                {tooltip.transfer.from_name} → <strong className="text-cyan-200">{tooltip.transfer.to_name}</strong>
              </div>
              <div className="mt-1.5 flex items-center justify-between border-t border-cyan-500/20 pt-1.5 text-[11px]">
                <span className="text-slate-400">Yedek Trafo Kullanımı</span>
                <span className="font-mono font-bold text-amber-300 tabular-nums">
                  %{Math.round(tooltip.transfer.backup_utilization_pct)}
                </span>
              </div>
            </div>
          )}

          {/* Energy Affected Critical Facility Tooltip */}
          {tooltip.kind === 'energy-facility' && (
            <div>
              <div className="flex items-center justify-between gap-2">
                <span className="font-semibold text-slate-50 text-sm leading-tight">
                  {tooltip.facility.name}
                </span>
                {tooltip.facility.generator_active ? (
                  <span className="shrink-0 rounded border border-emerald-400/55 bg-emerald-500/22 px-1.5 py-0.5 font-mono text-[9.5px] font-bold text-emerald-200">
                    JENERATÖR
                  </span>
                ) : (
                  <span
                    className={cn(
                      'shrink-0 rounded border px-1.5 py-0.5 text-[10px] font-bold',
                      ENERGY_IMPACT_META[tooltip.facility.impact_level]?.badgeClass,
                    )}
                  >
                    {getEnergyFacilityLabelTr(
                      tooltip.facility.facility_type,
                      tooltip.facility.domain,
                    )}
                  </span>
                )}
              </div>
              <div className="mt-1 text-[11px] text-slate-300">
                {ENERGY_DISTRICT_LABELS_TR[tooltip.facility.district_slug] ??
                  tooltip.facility.district_slug}{' '}
                • {tooltip.facility.neighborhood}
              </div>
              <div
                className={cn(
                  'mt-1.5 text-[10px] font-semibold',
                  tooltip.facility.generator_active ? 'text-emerald-300' : 'text-red-300',
                )}
              >
                {tooltip.facility.generator_active
                  ? 'Şebeke kesik — Hastane acil jeneratörü devrede'
                  : tooltip.facility.impact_level === 'backup_powered'
                    ? 'Yedek fider üzerinden besleniyor'
                    : 'KRİTİK: Tesiste şebeke enerjisi kesildi!'}
              </div>
            </div>
          )}

          {/* Health Hospital / Facility Tooltip */}
          {tooltip.kind === 'health-facility' && (
            <div>
              <div className="flex items-center justify-between gap-2">
                <span className="font-semibold text-slate-50 text-sm leading-tight">
                  {tooltip.facility.name}
                </span>
                <span
                  className={cn(
                    'shrink-0 rounded border px-1.5 py-0.5 text-[10px] font-semibold',
                    HOSPITAL_STATUS_META[tooltip.facility.status]?.badgeClass,
                  )}
                >
                  {HOSPITAL_STATUS_META[tooltip.facility.status]?.shortTag ??
                    tooltip.facility.status}
                </span>
              </div>
              <div className="mt-1 text-[10px] text-slate-400">
                {getFacilityTypeLabelTr(tooltip.facility.facility_type)} •{' '}
                {getTraumaLevelBadge(tooltip.facility.trauma_level)} •{' '}
                {getHealthDistrictLabelTr(tooltip.facility.district_slug)}
              </div>
              <div className="mt-2 grid grid-cols-3 gap-1.5 border-t border-emerald-500/20 pt-1.5 text-[11px]">
                <div>
                  <div className="text-[9px] text-slate-400">Acil Doluluk</div>
                  <div
                    className="font-mono font-bold tabular-nums"
                    style={{
                      color:
                        HOSPITAL_STATUS_META[tooltip.facility.status]?.hex ?? '#10b981',
                    }}
                  >
                    %{safeFixed(tooltip.facility.er_occupancy_pct, 0)}
                  </div>
                </div>
                <div>
                  <div className="text-[9px] text-slate-400">Boş Acil</div>
                  <div className="font-mono font-bold text-emerald-300 tabular-nums">
                    {formatNumber(safeNum(tooltip.facility.er_free_beds, 0))}
                  </div>
                </div>
                <div>
                  <div className="text-[9px] text-slate-400">Yoğun Bakım</div>
                  <div className="font-mono font-bold text-cyan-300 tabular-nums">
                    %{safeFixed(tooltip.facility.icu_occupancy_pct, 0)}
                  </div>
                </div>
              </div>
              <div className="mt-2 text-[10px] font-medium text-emerald-300">
                Acil yoğunluk / sevk kontrolü için tıklayın →
              </div>
            </div>
          )}

          {/* Health 112 Isochrone Origin Tooltip */}
          {tooltip.kind === 'health-isochrone-origin' && (
            <div>
              <div className="flex items-center justify-between gap-2">
                <span className="font-semibold text-emerald-100 text-sm leading-tight">
                  {tooltip.isochrone.origin_name || '112 Olay Noktası'}
                </span>
                <span className="shrink-0 rounded border border-emerald-400/55 bg-emerald-500/22 px-1.5 py-0.5 font-mono text-[10px] font-bold text-emerald-200">
                  112 OLAY
                </span>
              </div>
              <div className="mt-1 text-[10px] text-slate-400">
                {getHealthDistrictLabelTr(tooltip.isochrone.district_slug)} • Trafik Yoğunluğu %
                {Math.round(safeNum(tooltip.isochrone.traffic_congestion_pct, 0))}
              </div>
              <div className="mt-2 grid grid-cols-3 gap-1.5 border-t border-emerald-500/20 pt-1.5 text-[10px]">
                {(tooltip.isochrone.bands ?? []).map((b) => (
                  <div key={b.minutes}>
                    <div className="font-mono font-bold text-cyan-300">{b.minutes} dk</div>
                    <div className="text-slate-200">
                      {formatNumber(safeNum(b.reachable_hospitals_count, 0))} hast.
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Health Ambulance Dispatch Arc Tooltip */}
          {tooltip.kind === 'health-dispatch-arc' && (
            <div>
              <div className="flex items-center justify-between gap-2">
                <span className="font-semibold text-cyan-100 text-sm leading-tight">
                  112 Ambulans Rotası #{tooltip.dispatch.priority_rank}
                </span>
                <span className="shrink-0 rounded border border-cyan-400/55 bg-cyan-500/20 px-1.5 py-0.5 font-mono text-[10px] font-bold text-cyan-200 tabular-nums">
                  {safeFixed(tooltip.dispatch.eta_min, 1)} dk
                </span>
              </div>
              <div className="mt-1.5 text-[11px] text-slate-200">
                {tooltip.dispatch.origin_name} →{' '}
                <strong className="text-emerald-200">{tooltip.dispatch.hospital_name}</strong>
              </div>
              <div className="mt-1.5 flex items-center justify-between border-t border-cyan-500/20 pt-1.5 text-[11px]">
                <span className="text-slate-400">
                  Mesafe: {safeFixed(tooltip.dispatch.distance_km, 1)} km
                </span>
                <span className="font-mono font-bold text-emerald-300 tabular-nums">
                  {formatNumber(safeNum(tooltip.dispatch.er_free_beds, 0))} boş yatak
                </span>
              </div>
            </div>
          )}

          {/* Health Patient Diversion Arc Tooltip */}
          {tooltip.kind === 'health-diversion-arc' && (
            <div>
              <div className="flex items-center justify-between gap-2">
                <span className="font-semibold text-red-100 text-sm leading-tight">
                  Otomatik Hasta Sevki
                </span>
                <span className="shrink-0 rounded border border-red-400/55 bg-red-500/22 px-1.5 py-0.5 font-mono text-[10px] font-bold text-red-200 tabular-nums">
                  {formatNumber(safeNum(tooltip.diversion.diverted_patients, 0))} hasta
                </span>
              </div>
              <div className="mt-1.5 text-[11px] text-slate-200">
                {tooltip.diversion.from_name} →{' '}
                <strong className="text-emerald-200">{tooltip.diversion.to_name}</strong>
              </div>
              <div className="mt-1.5 flex items-center justify-between border-t border-red-500/20 pt-1.5 text-[11px]">
                <span className="text-slate-400">Tahmini Transfer</span>
                <span className="font-mono font-bold text-emerald-300 tabular-nums">
                  {safeFixed(tooltip.diversion.eta_min, 1)} dk
                </span>
              </div>
            </div>
          )}

          {/* Education Facility Tooltip */}
          {tooltip.kind === 'education-facility' && (
            <div>
              <div className="flex items-center justify-between gap-2">
                <span className="font-semibold text-slate-50 text-sm leading-tight">
                  {tooltip.facility.name}
                </span>
                {tooltip.facility.is_planned ? (
                  <span className="shrink-0 rounded border border-emerald-400/60 bg-emerald-500/24 px-1.5 py-0.5 text-[10px] font-bold text-emerald-100">
                    YENİ TESİS
                  </span>
                ) : (
                  <span
                    className={cn(
                      'shrink-0 rounded border px-1.5 py-0.5 text-[10px] font-semibold',
                      EDUCATION_STATUS_META[tooltip.facility.status]?.badgeClass,
                    )}
                  >
                    {EDUCATION_STATUS_META[tooltip.facility.status]?.shortTag ??
                      tooltip.facility.status}
                  </span>
                )}
              </div>
              <div className="mt-1 text-[10px] text-slate-400">
                {getEducationTypeLabelTr(tooltip.facility.facility_type)} •{' '}
                {getEducationDistrictLabelTr(tooltip.facility.district_slug)}
                {tooltip.facility.neighborhood ? ` / ${tooltip.facility.neighborhood}` : ''}
              </div>
              <div className="mt-2 grid grid-cols-3 gap-1.5 border-t border-indigo-500/20 pt-1.5 text-[11px]">
                <div>
                  <div className="text-[9px] text-slate-400">Doluluk</div>
                  <div
                    className="font-mono font-bold tabular-nums"
                    style={{ color: getFacilityColorMeta(tooltip.facility).hex }}
                  >
                    %{safeFixed(tooltip.facility.occupancy_pct, 0)}
                  </div>
                </div>
                <div>
                  <div className="text-[9px] text-slate-400">Derslik</div>
                  <div className="font-mono font-bold text-indigo-200 tabular-nums">
                    {safeFixed(tooltip.facility.students_per_classroom, 1)}
                  </div>
                </div>
                <div>
                  <div className="text-[9px] text-slate-400">Servis</div>
                  <div className="font-mono font-bold text-amber-300 tabular-nums">
                    {formatNumber(safeNum(tooltip.facility.shuttle_buses, 0))}
                  </div>
                </div>
              </div>
              {tooltip.placed ? (
                <div className="mt-1.5 rounded bg-emerald-500/15 px-1.5 py-0.5 font-mono text-[10px] text-emerald-200">
                  Kapsam: {formatCompact(safeNum(tooltip.placed.covered_population, 0))} nüfus •{' '}
                  -{safeFixed(tooltip.placed.avg_class_size_drop, 1)} öğr/snf
                </div>
              ) : safeNum(tooltip.facility.relieved_students, 0) > 0 ? (
                <div className="mt-1.5 rounded bg-emerald-500/15 px-1.5 py-0.5 font-mono text-[10px] text-emerald-200">
                  Rahatlatılan: -{formatNumber(safeNum(tooltip.facility.relieved_students, 0))} öğrenci
                </div>
              ) : null}
              <div className="mt-2 text-[10px] font-medium text-indigo-300">
                Kurum detayları için tıklayın →
              </div>
            </div>
          )}

          {/* Education Overcrowding Relief Arc Tooltip */}
          {tooltip.kind === 'education-relief-arc' && (
            <div>
              <div className="flex items-center justify-between gap-2">
                <span className="font-semibold text-emerald-100 text-sm leading-tight">
                  Yoğunluk Rahatlama Aktarımı
                </span>
                <span className="shrink-0 rounded border border-emerald-400/55 bg-emerald-500/22 px-1.5 py-0.5 font-mono text-[10px] font-bold text-emerald-200 tabular-nums">
                  -{formatNumber(safeNum(tooltip.arc.relieved_students, 0))} öğr
                </span>
              </div>
              <div className="mt-1.5 text-[11px] text-slate-200">
                <span className="text-rose-200">{tooltip.arc.from_name}</span> →{' '}
                <strong className="text-emerald-200">{tooltip.arc.to_name}</strong>
              </div>
              {typeof tooltip.arc.old_class_size === 'number' &&
                typeof tooltip.arc.new_class_size === 'number' && (
                  <div className="mt-1.5 flex items-center justify-between border-t border-emerald-500/20 pt-1.5 text-[11px]">
                    <span className="text-slate-400">Derslik Mevcudu</span>
                    <span className="font-mono font-bold text-indigo-200 tabular-nums">
                      {safeFixed(tooltip.arc.old_class_size, 1)} →{' '}
                      {safeFixed(tooltip.arc.new_class_size, 1)} öğr/snf
                    </span>
                  </div>
                )}
            </div>
          )}

          {/* Education School Rush-Hour Shuttle Zone Tooltip */}
          {tooltip.kind === 'education-shuttle-zone' && (
            <div>
              <div className="flex items-center justify-between gap-2">
                <span className="font-semibold text-amber-100 text-sm leading-tight">
                  {tooltip.zone.name}
                </span>
                <span className="shrink-0 rounded border border-amber-400/60 bg-amber-500/24 px-1.5 py-0.5 font-mono text-[10px] font-bold text-amber-100 tabular-nums">
                  +{safeFixed(tooltip.zone.congestion_added_pct, 1)}%
                </span>
              </div>
              <div className="mt-1 text-[10px] text-slate-400">
                Okul Servis Trafiği Zonu •{' '}
                {getEducationDistrictLabelTr(tooltip.zone.district_slug)}
                {tooltip.zone.neighborhood ? ` / ${tooltip.zone.neighborhood}` : ''}
              </div>
              <div className="mt-1.5 flex items-center justify-between border-t border-amber-500/20 pt-1.5 text-[11px]">
                <span className="text-slate-400">Aktif Servis Aracı</span>
                <span className="font-mono font-bold text-amber-300 tabular-nums">
                  {formatNumber(safeNum(tooltip.zone.shuttle_buses, 0))} servis ({Math.round(safeNum(tooltip.zone.radius_m, 0))}m)
                </span>
              </div>
            </div>
          )}

          {/* Crisis Hotspot Tooltip */}
          {tooltip.kind === 'crisis-hotspot' && (
            <div>
              <div className="flex items-center justify-between gap-2">
                <span className="font-semibold text-slate-50 text-sm leading-tight">
                  {tooltip.hotspot.label}
                </span>
                <span
                  className={cn(
                    'shrink-0 rounded border px-1.5 py-0.5 font-mono text-[9.5px] font-bold',
                    getSeverityBadgeMeta(tooltip.hotspot.severity).badgeClass,
                  )}
                >
                  {getSeverityBadgeMeta(tooltip.hotspot.severity).label}
                </span>
              </div>
              <div className="mt-1 flex items-center gap-1.5 text-[10px]">
                <span
                  className={cn(
                    'rounded border px-1.5 py-0.5 font-semibold',
                    getCrisisDomainMeta(tooltip.hotspot.domain).badgeClass,
                  )}
                >
                  {getCrisisDomainMeta(tooltip.hotspot.domain).tag}{' '}
                  {getCrisisDomainMeta(tooltip.hotspot.domain).label}
                </span>
                <span className="font-mono text-slate-400">
                  Ø{Math.round(safeNum(tooltip.hotspot.radius_m, 0))}m
                </span>
              </div>
              <p className="mt-1.5 border-t border-rose-500/20 pt-1.5 text-[11px] leading-snug text-slate-300">
                {tooltip.hotspot.detail}
              </p>
              <div className="mt-1.5 text-[10px] font-medium text-rose-300">
                Odaklanmak için tıklayın →
              </div>
            </div>
          )}

          {/* Crisis Cascade Arc Tooltip */}
          {tooltip.kind === 'crisis-cascade-arc' && (
            <div>
              <div className="flex items-center justify-between gap-2">
                <span className="font-semibold text-rose-100 text-sm leading-tight">
                  Zincirleme Etki Adımı #{tooltip.link.step_order}
                </span>
                <span className="shrink-0 rounded border border-cyan-400/50 bg-cyan-500/18 px-1.5 py-0.5 font-mono text-[10px] font-bold text-cyan-200">
                  T+{safeNum(tooltip.link.time_offset_min, 0)} dk
                </span>
              </div>
              <div className="mt-1.5 flex items-center gap-1.5 text-[10.5px]">
                <span
                  className="font-semibold"
                  style={{ color: getCrisisDomainMeta(tooltip.link.from_domain).hex }}
                >
                  {tooltip.link.from_label}
                </span>
                <span className="text-slate-400">→</span>
                <span
                  className="font-semibold"
                  style={{ color: getCrisisDomainMeta(tooltip.link.to_domain).hex }}
                >
                  {tooltip.link.to_label}
                </span>
              </div>
              <p className="mt-1.5 border-t border-rose-500/20 pt-1.5 text-[11px] leading-snug text-slate-300">
                {tooltip.link.description}
              </p>
            </div>
          )}
          </div>,
          document.body,
        )}
    </div>
  );
}

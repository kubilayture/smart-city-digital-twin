import { ArcLayer, GeoJsonLayer, ScatterplotLayer } from '@deck.gl/layers';
import type { Layer, PickingInfo } from '@deck.gl/core';
import type { Feature, Geometry } from 'geojson';
import type { ViewportLod } from '../../lib/viewportLod';
import {
  create3DColumnLayer,
  createBillboardLabelLayer,
  createPulsingBeaconLayer,
  createWeakCache,
  DEFAULT_LOOP_LENGTH,
  FLAT_GROUND_LAYER_PROPS,
  selectLodLabeledItems,
} from '../../map/deckPrimitives';
import type {
  EducationFacility,
  EducationHoverTarget,
  EducationNetworkResponse,
  PlacedEducationFacility,
  ReliefArc,
  SchoolTrafficZone,
} from './types';
import { getFacilityColorMeta, isFiniteCoord, safeNum } from './utils';

export const EDUCATION_LOOP_LENGTH = DEFAULT_LOOP_LENGTH;

function getFacilityColumnHeight(facility: EducationFacility): number {
  if (facility.is_planned) {
    return Math.min(720, Math.max(280, 175 + Math.sqrt(Math.max(350, safeNum(facility.student_capacity, 720))) * 14));
  }
  const ft = String(facility.facility_type ?? '').toLowerCase();
  if (ft === 'university') {
    return Math.min(920, Math.max(360, 220 + Math.sqrt(Math.max(1200, safeNum(facility.enrolled_students, 4000))) * 5.8));
  }
  if (ft === 'library') {
    return Math.min(420, Math.max(150, 100 + Math.sqrt(Math.max(150, safeNum(facility.student_capacity, 300))) * 9));
  }
  const students = Math.max(180, safeNum(facility.enrolled_students, safeNum(facility.student_capacity, 600)));
  return Math.min(780, Math.max(165, 110 + Math.sqrt(students) * 12.5));
}

const getRingType = (f: Feature<Geometry, Record<string, unknown>>) =>
  String((f.properties ?? {}).ring_type ?? (f.properties ?? {}).type ?? (f.properties ?? {}).kind ?? 'walk').toLowerCase();

export function buildMergedEducationFacilities(network?: EducationNetworkResponse): {
  facilities: EducationFacility[];
  placedById: Map<string, PlacedEducationFacility>;
} {
  const placedById = new Map<string, PlacedEducationFacility>();
  for (const p of network?.placed_facilities ?? []) {
    if (isFiniteCoord(p.lng, p.lat)) placedById.set(p.id, p);
  }

  const seenIds = new Set<string>();
  const merged: EducationFacility[] = [];

  for (const f of network?.facilities ?? []) {
    if (!isFiniteCoord(f.lng, f.lat)) continue;
    seenIds.add(f.id);
    merged.push(Boolean(f.is_planned) || placedById.has(f.id) ? { ...f, is_planned: true } : f);
  }

  for (const p of network?.placed_facilities ?? []) {
    if (seenIds.has(p.id) || !isFiniteCoord(p.lng, p.lat)) continue;
    const capacity = Math.max(1, safeNum(p.capacity, 720));
    const enrolled = safeNum(p.covered_students, 0);
    const classrooms = Math.max(1, Math.round(capacity / 28));
    merged.push({
      id: p.id,
      name: p.name,
      facility_type: p.facility_type,
      district_slug: p.district_slug,
      neighborhood: p.neighborhood,
      student_capacity: capacity,
      enrolled_students: enrolled,
      classrooms,
      students_per_classroom: enrolled > 0 ? enrolled / classrooms : 0,
      shuttle_buses: p.facility_type === 'library' ? 0 : Math.max(4, Math.round(enrolled / 70)),
      occupancy_pct: Math.min(100, Math.round((enrolled / capacity) * 100)),
      relieved_students: enrolled,
      status: 'optimal',
      is_planned: true,
      lng: p.lng,
      lat: p.lat,
    });
  }

  return { facilities: merged, placedById };
}

const getEducationDynamicCached = createWeakCache((network: EducationNetworkResponse) => {
  const { facilities } = buildMergedEducationFacilities(network);
  return {
    zones: (network.school_traffic_zones ?? []).filter((z) => isFiniteCoord(z.lng, z.lat)),
    plannedList: facilities.filter((f) => f.is_planned),
    overloadedList: facilities.filter((f) => !f.is_planned && f.status === 'overloaded'),
  };
});

export interface EducationLayerCallbacks {
  onHover: (target: EducationHoverTarget | null, info: PickingInfo) => void;
  onSelectFacility: (facility: EducationFacility) => void;
}

export interface EducationStaticLayerParams {
  network?: EducationNetworkResponse;
  selectedFacilityId: string | null;
  showCoverageRings: boolean;
  lod?: ViewportLod;
  callbacks: EducationLayerCallbacks;
}

export interface EducationStaticLayerBundle {
  coverageLayers: Layer[];
  facilityLayers: Layer[];
  arcLayers: Layer[];
  overLayers: Layer[];
}

export function buildEducationStaticLayers({
  network,
  selectedFacilityId,
  showCoverageRings,
  lod = 2,
  callbacks,
}: EducationStaticLayerParams): EducationStaticLayerBundle {
  const coverageLayers: Layer[] = [];
  const facilityLayers: Layer[] = [];
  const arcLayers: Layer[] = [];
  const overLayers: Layer[] = [];

  const { facilities, placedById } = buildMergedEducationFacilities(network);

  const coverageGeo = network?.coverage_geojson;
  if (showCoverageRings && coverageGeo?.features?.length) {
    const sortedFeatures = [...coverageGeo.features].sort((a, b) => {
      const aOut = getRingType(a as Feature<Geometry, Record<string, unknown>>).includes('service') ? 1 : 0;
      const bOut = getRingType(b as Feature<Geometry, Record<string, unknown>>).includes('service') ? 1 : 0;
      return bOut - aOut;
    });
    coverageLayers.push(
      new GeoJsonLayer({
        ...FLAT_GROUND_LAYER_PROPS,
        id: 'education-coverage-rings',
        data: { type: 'FeatureCollection', features: sortedFeatures },
        lineWidthMinPixels: 2,
        lineWidthMaxPixels: 4,
        getFillColor: (f: Feature<Geometry, Record<string, unknown>>) => {
          const t = getRingType(f);
          return t.includes('service') || t.includes('outer') ? [99, 102, 241, 44] : [16, 185, 129, 68];
        },
        getLineColor: (f: Feature<Geometry, Record<string, unknown>>) => {
          const t = getRingType(f);
          return t.includes('service') || t.includes('outer') ? [129, 140, 248, 220] : [52, 211, 153, 245];
        },
        getLineWidth: (f: Feature<Geometry, Record<string, unknown>>) => {
          const t = getRingType(f);
          return t.includes('service') || t.includes('outer') ? 26 : 36;
        },
      }),
    );
  } else if (showCoverageRings && placedById.size > 0) {
    coverageLayers.push(
      new ScatterplotLayer<PlacedEducationFacility>({
        id: 'education-coverage-rings',
        data: Array.from(placedById.values()),
        pickable: false,
        stroked: true,
        filled: true,
        radiusUnits: 'meters',
        lineWidthMinPixels: 2,
        getPosition: (p) => [p.lng, p.lat, 8],
        getRadius: (p) => Math.max(400, safeNum(p.walk_radius_m, 800)),
        getFillColor: [16, 185, 129, 58],
        getLineColor: [52, 211, 153, 235],
      }),
    );
  }

  if (facilities.length > 0) {
    const hoverFacility = (info: PickingInfo<EducationFacility>) =>
      callbacks.onHover(
        info.object
          ? { kind: 'education-facility', facility: info.object, placed: placedById.get(info.object.id) }
          : null,
        info,
      );

    facilityLayers.push(
      create3DColumnLayer<EducationFacility>({
        id: 'education-facilities-3d',
        data: facilities,
        radius: 56,
        lineWidthMinPixels: 1.5,
        specularColor: [224, 231, 255],
        getPosition: (f) => [f.lng, f.lat],
        getElevation: getFacilityColumnHeight,
        getFillColor: (f) => {
          if (f.id === selectedFacilityId) return [238, 242, 255, 252];
          const { rgb } = getFacilityColorMeta(f);
          return [rgb[0], rgb[1], rgb[2], f.is_planned ? 248 : 230];
        },
        getLineColor: (f) =>
          f.id === selectedFacilityId
            ? [255, 255, 255, 255]
            : f.is_planned
              ? [167, 243, 208, 255]
              : f.status === 'overloaded'
                ? [254, 205, 211, 248]
                : f.status === 'crowded'
                  ? [254, 240, 138, 238]
                  : f.facility_type === 'university'
                    ? [221, 214, 254, 235]
                    : f.facility_type === 'library'
                      ? [153, 246, 228, 235]
                      : [199, 210, 254, 225],
        updateTriggers: { getFillColor: [selectedFacilityId], getLineColor: [selectedFacilityId] },
        onHover: hoverFacility,
        onClick: (info: PickingInfo<EducationFacility>) => {
          if (info.object) callbacks.onSelectFacility(info.object);
        },
      }),
    );

    overLayers.push(
      new ScatterplotLayer<EducationFacility>({
        id: 'education-facilities-base',
        data: facilities,
        pickable: true,
        stroked: true,
        filled: true,
        radiusUnits: 'meters',
        radiusMinPixels: 5.5,
        radiusMaxPixels: 19,
        lineWidthMinPixels: 2,
        getPosition: (f) => [f.lng, f.lat, 16],
        getRadius: (f) => (f.id === selectedFacilityId ? 105 : f.is_planned ? 94 : 76),
        getFillColor: (f) => {
          if (f.id === selectedFacilityId) return [199, 210, 254, 98];
          const { rgb } = getFacilityColorMeta(f);
          return [rgb[0], rgb[1], rgb[2], f.is_planned ? 88 : 48];
        },
        getLineColor: (f) => {
          if (f.id === selectedFacilityId) return [255, 255, 255, 255];
          const { rgb } = getFacilityColorMeta(f);
          return [rgb[0], rgb[1], rgb[2], 240];
        },
        updateTriggers: {
          getRadius: [selectedFacilityId],
          getFillColor: [selectedFacilityId],
          getLineColor: [selectedFacilityId],
        },
        onHover: hoverFacility,
        onClick: (info: PickingInfo<EducationFacility>) => {
          if (info.object) callbacks.onSelectFacility(info.object);
        },
      }),
    );

    const labeledFacilities = selectLodLabeledItems(
      facilities,
      lod,
      (f) =>
        Boolean(f.is_planned) ||
        f.status === 'overloaded' ||
        f.id === selectedFacilityId ||
        safeNum(f.relieved_students, 0) > 0,
      (f) => f.facility_type === 'university',
      (f) => (f.is_planned ? 100000 : safeNum(f.enrolled_students, 0)),
      { lod0: 22, lod1: 50 },
    );

    if (labeledFacilities.length > 0) {
      overLayers.push(
        createBillboardLabelLayer<EducationFacility>({
          id: 'education-facilities-labels',
          data: labeledFacilities,
          pixelOffset: [0, -14],
          getPosition: (f) => [f.lng, f.lat, getFacilityColumnHeight(f) + 48],
          getText: (f) => {
            if (f.is_planned) return `[YENİ TESİS] ${f.name}`;
            if (f.status === 'overloaded') return `[AŞIRI %${Math.round(safeNum(f.occupancy_pct, 0))}] ${f.name}`;
            if (safeNum(f.relieved_students, 0) > 0) return `[-${Math.round(safeNum(f.relieved_students, 0))} öğr.] ${f.name}`;
            return f.name;
          },
          getColor: (f) =>
            f.is_planned
              ? [167, 243, 208, 255]
              : f.status === 'overloaded'
                ? [254, 205, 211, 255]
                : f.id === selectedFacilityId
                  ? [255, 255, 255, 255]
                  : f.facility_type === 'university'
                    ? [221, 214, 254, 248]
                    : [199, 210, 254, 238],
          outlineColor: [8, 12, 28, 248],
        }),
      );
    }
  }

  const reliefArcs = (network?.relief_arcs ?? []).filter(
    (arc) => isFiniteCoord(arc.from_lng, arc.from_lat) && isFiniteCoord(arc.to_lng, arc.to_lat),
  );

  if (reliefArcs.length > 0) {
    arcLayers.push(
      new ArcLayer<ReliefArc>({
        id: 'education-relief-arcs',
        data: reliefArcs,
        pickable: true,
        greatCircle: false,
        getSourcePosition: (a) => [a.from_lng, a.from_lat, 140],
        getTargetPosition: (a) => [a.to_lng, a.to_lat, 165],
        getSourceColor: [244, 63, 94, 248],
        getTargetColor: [16, 185, 129, 252],
        getWidth: (a) => Math.max(4, Math.min(9.5, 3.4 + safeNum(a.relieved_students, 40) / 38)),
        getHeight: 0.58,
        widthMinPixels: 3,
        widthMaxPixels: 11,
        onHover: (info: PickingInfo<ReliefArc>) =>
          callbacks.onHover(info.object ? { kind: 'education-relief-arc', arc: info.object } : null, info),
        onClick: (info: PickingInfo<ReliefArc>) => {
          if (!info.object) return;
          const target =
            facilities.find((f) => f.id === info.object!.to_placed_id) ??
            facilities.find((f) => f.id === info.object!.from_school_id);
          if (target) callbacks.onSelectFacility(target);
        },
      }),
    );
  }

  return { coverageLayers, facilityLayers, arcLayers, overLayers };
}

export interface EducationDynamicLayerParams {
  network?: EducationNetworkResponse;
  showShuttleZones: boolean;
  pulse: number;
  lod?: ViewportLod;
  callbacks: EducationLayerCallbacks;
}

export interface EducationDynamicLayerBundle {
  shuttleZonesLayer: Layer | null;
  placedPulseLayer: Layer | null;
  overloadedPulseLayer: Layer | null;
}

export function buildEducationDynamicLayers({
  network,
  showShuttleZones,
  pulse,
  callbacks,
}: EducationDynamicLayerParams): EducationDynamicLayerBundle {
  if (!network) {
    return { shuttleZonesLayer: null, placedPulseLayer: null, overloadedPulseLayer: null };
  }
  const cached = getEducationDynamicCached(network);
  const isRushHour = Boolean(network.rush_hour_mode) && network.rush_hour_mode !== 'normal';
  const isAfternoon = network.rush_hour_mode === 'afternoon_pickup';

  return {
    shuttleZonesLayer:
      showShuttleZones && isRushHour && cached.zones.length > 0
        ? createPulsingBeaconLayer<SchoolTrafficZone>({
            id: 'education-shuttle-zones',
            data: cached.zones,
            pulse,
            pickable: true,
            radiusMinPixels: 14,
            radiusMaxPixels: 90,
            lineWidthMinPixels: 2.2,
            radiusScaleRange: [0.86, 0.28],
            opacityRange: [0.58, 0.42],
            getPosition: (z) => [z.lng, z.lat, 12],
            getRadius: (z) =>
              Math.max(120, safeNum(z.radius_m, 260)) +
              Math.min(180, safeNum(z.shuttle_buses, 8) * 5.5) * 0.45,
            getFillColor: (z) => {
              const alpha = Math.round(46 + Math.min(1, safeNum(z.congestion_added_pct, 12) / 30) * 44);
              return isAfternoon ? [249, 115, 22, alpha] : [245, 158, 11, alpha];
            },
            getLineColor: isAfternoon ? [253, 186, 116, 235] : [252, 211, 77, 235],
            updateTriggers: { getFillColor: [isAfternoon], getLineColor: [isAfternoon] },
            onHover: (info: PickingInfo<SchoolTrafficZone>) =>
              callbacks.onHover(
                info.object ? { kind: 'education-shuttle-zone', zone: info.object } : null,
                info,
              ),
          })
        : null,
    placedPulseLayer:
      cached.plannedList.length > 0
        ? createPulsingBeaconLayer<EducationFacility>({
            id: 'education-placed-pulse',
            data: cached.plannedList,
            pulse,
            radiusMinPixels: 14,
            radiusMaxPixels: 64,
            lineWidthMinPixels: 2.4,
            radiusScaleRange: [0.66, 1.14],
            getPosition: (f) => [f.lng, f.lat, 24],
            getRadius: 145,
            getFillColor: [16, 185, 129, 98],
            getLineColor: [52, 211, 153, 245],
          })
        : null,
    overloadedPulseLayer:
      cached.overloadedList.length > 0
        ? createPulsingBeaconLayer<EducationFacility>({
            id: 'education-overloaded-pulse',
            data: cached.overloadedList,
            pulse,
            radiusMinPixels: 11,
            radiusMaxPixels: 46,
            radiusScaleRange: [0.7, 0.88],
            getPosition: (f) => [f.lng, f.lat, 20],
            getRadius: 112,
            getFillColor: [244, 63, 94, 82],
            getLineColor: [253, 164, 175, 230],
          })
        : null,
  };
}

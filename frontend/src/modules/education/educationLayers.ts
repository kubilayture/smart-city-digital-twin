import {
  ArcLayer,
  ColumnLayer,
  GeoJsonLayer,
  ScatterplotLayer,
  TextLayer,
} from '@deck.gl/layers';
import type { Layer, PickingInfo } from '@deck.gl/core';
import type { Feature, Geometry } from 'geojson';
import type {
  EducationFacility,
  EducationHoverTarget,
  EducationNetworkResponse,
  PlacedEducationFacility,
  ReliefArc,
  SchoolTrafficZone,
} from './types';
import {
  getFacilityColorMeta,
  isFiniteCoord,
  safeNum,
} from './utils';

export const EDUCATION_LOOP_LENGTH = 120;

function getFacilityColumnHeight(facility: EducationFacility): number {
  if (facility.is_planned) {
    const cap = Math.max(350, safeNum(facility.student_capacity, 720));
    return Math.min(720, Math.max(280, 175 + Math.sqrt(cap) * 14));
  }
  const ft = String(facility.facility_type ?? '').toLowerCase();
  if (ft === 'university') {
    const enrolled = Math.max(1200, safeNum(facility.enrolled_students, 4000));
    return Math.min(920, Math.max(360, 220 + Math.sqrt(enrolled) * 5.8));
  }
  if (ft === 'library') {
    const cap = Math.max(150, safeNum(facility.student_capacity, 300));
    return Math.min(420, Math.max(150, 100 + Math.sqrt(cap) * 9));
  }
  const students = Math.max(
    180,
    safeNum(facility.enrolled_students, safeNum(facility.student_capacity, 600)),
  );
  return Math.min(780, Math.max(165, 110 + Math.sqrt(students) * 12.5));
}

function getRingType(f: Feature<Geometry, Record<string, unknown>>): string {
  const props = f.properties ?? {};
  return String(props.ring_type ?? props.type ?? props.kind ?? 'walk').toLowerCase();
}

/**
 * Merges `network.facilities` with any `network.placed_facilities` not already
 * represented in `facilities`, tagging planned items consistently so they always
 * appear as glowing emerald 3D columns with `[YENİ TESİS]` labels.
 */
export function buildMergedEducationFacilities(
  network?: EducationNetworkResponse,
): {
  facilities: EducationFacility[];
  placedById: Map<string, PlacedEducationFacility>;
} {
  const placedById = new Map<string, PlacedEducationFacility>();
  for (const p of network?.placed_facilities ?? []) {
    if (isFiniteCoord(p.lng, p.lat)) {
      placedById.set(p.id, p);
    }
  }

  const seenIds = new Set<string>();
  const merged: EducationFacility[] = [];

  for (const f of network?.facilities ?? []) {
    if (!isFiniteCoord(f.lng, f.lat)) continue;
    seenIds.add(f.id);
    const isPlanned = Boolean(f.is_planned) || placedById.has(f.id);
    merged.push(isPlanned ? { ...f, is_planned: true } : f);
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

export interface EducationLayerCallbacks {
  onHover: (target: EducationHoverTarget | null, info: PickingInfo) => void;
  onSelectFacility: (facility: EducationFacility) => void;
}

export interface EducationStaticLayerParams {
  network?: EducationNetworkResponse;
  selectedFacilityId: string | null;
  showCoverageRings: boolean;
  callbacks: EducationLayerCallbacks;
}

export interface EducationStaticLayerBundle {
  coverageLayers: Layer[];
  facilityLayers: Layer[];
  arcLayers: Layer[];
  overLayers: Layer[];
}

/**
 * Builds stable GPU layers for Phase 5 Education mode.
 * Rebuilt only when network data, visibility toggles, or selection changes.
 */
export function buildEducationStaticLayers({
  network,
  selectedFacilityId,
  showCoverageRings,
  callbacks,
}: EducationStaticLayerParams): EducationStaticLayerBundle {
  const coverageLayers: Layer[] = [];
  const facilityLayers: Layer[] = [];
  const arcLayers: Layer[] = [];
  const overLayers: Layer[] = [];

  const { facilities, placedById } = buildMergedEducationFacilities(network);

  // 1. Coverage Rings (800m walking & service catchment rings around user-placed facilities)
  const coverageGeo = network?.coverage_geojson;
  if (
    showCoverageRings &&
    coverageGeo &&
    Array.isArray(coverageGeo.features) &&
    coverageGeo.features.length > 0
  ) {
    // Render outer service catchment first, inner 800m walking ring on top
    const sortedFeatures = [...coverageGeo.features].sort((a, b) => {
      const aOuter = getRingType(a as Feature<Geometry, Record<string, unknown>>).includes('service')
        ? 1
        : 0;
      const bOuter = getRingType(b as Feature<Geometry, Record<string, unknown>>).includes('service')
        ? 1
        : 0;
      return bOuter - aOuter;
    });

    const sortedCollection: GeoJSON.FeatureCollection = {
      type: 'FeatureCollection',
      features: sortedFeatures,
    };

    coverageLayers.push(
      new GeoJsonLayer({
        id: 'education-coverage-rings',
        data: sortedCollection,
        pickable: false,
        stroked: true,
        filled: true,
        extruded: false,
        lineWidthMinPixels: 2,
        lineWidthMaxPixels: 4,
        getFillColor: (f: Feature<Geometry, Record<string, unknown>>) => {
          const ringType = getRingType(f);
          if (ringType.includes('service') || ringType.includes('outer')) {
            return [99, 102, 241, 44]; // luminous indigo catchment
          }
          return [16, 185, 129, 68]; // glowing emerald 800m walk ring
        },
        getLineColor: (f: Feature<Geometry, Record<string, unknown>>) => {
          const ringType = getRingType(f);
          if (ringType.includes('service') || ringType.includes('outer')) {
            return [129, 140, 248, 220];
          }
          return [52, 211, 153, 245];
        },
        getLineWidth: (f: Feature<Geometry, Record<string, unknown>>) => {
          const ringType = getRingType(f);
          return ringType.includes('service') || ringType.includes('outer') ? 26 : 36;
        },
      }),
    );
  } else if (showCoverageRings && placedById.size > 0) {
    // Defensive fallback if coverage_geojson is empty while placed facilities exist
    const placedList = Array.from(placedById.values());
    coverageLayers.push(
      new ScatterplotLayer<PlacedEducationFacility>({
        id: 'education-coverage-rings',
        data: placedList,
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

  // 2. 3D Education Facility Columns + Base Rings + Labels
  if (facilities.length > 0) {
    facilityLayers.push(
      new ColumnLayer<EducationFacility>({
        id: 'education-facilities-3d',
        data: facilities,
        diskResolution: 6,
        radius: 56,
        extruded: true,
        stroked: true,
        filled: true,
        pickable: true,
        elevationScale: 1,
        material: {
          ambient: 0.5,
          diffuse: 0.82,
          shininess: 76,
          specularColor: [224, 231, 255],
        },
        getPosition: (f) => [f.lng, f.lat],
        getElevation: (f) => getFacilityColumnHeight(f),
        getFillColor: (f) => {
          if (f.id === selectedFacilityId) return [238, 242, 255, 252];
          const { rgb } = getFacilityColorMeta(f);
          return [rgb[0], rgb[1], rgb[2], f.is_planned ? 248 : 230];
        },
        getLineColor: (f) => {
          if (f.id === selectedFacilityId) return [255, 255, 255, 255];
          if (f.is_planned) return [167, 243, 208, 255];
          if (f.status === 'overloaded') return [254, 205, 211, 248];
          if (f.status === 'crowded') return [254, 240, 138, 238];
          if (f.facility_type === 'university') return [221, 214, 254, 235];
          if (f.facility_type === 'library') return [153, 246, 228, 235];
          return [199, 210, 254, 225];
        },
        lineWidthMinPixels: 1.5,
        updateTriggers: {
          getFillColor: [selectedFacilityId],
          getLineColor: [selectedFacilityId],
        },
        transitions: {
          getElevation: 550,
          getFillColor: 350,
        },
        onHover: (info: PickingInfo<EducationFacility>) => {
          callbacks.onHover(
            info.object
              ? {
                  kind: 'education-facility',
                  facility: info.object,
                  placed: placedById.get(info.object.id),
                }
              : null,
            info,
          );
        },
        onClick: (info: PickingInfo<EducationFacility>) => {
          if (info.object) {
            callbacks.onSelectFacility(info.object);
          }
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
        getRadius: (f) =>
          f.id === selectedFacilityId ? 105 : f.is_planned ? 94 : 76,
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
        onHover: (info: PickingInfo<EducationFacility>) => {
          callbacks.onHover(
            info.object
              ? {
                  kind: 'education-facility',
                  facility: info.object,
                  placed: placedById.get(info.object.id),
                }
              : null,
            info,
          );
        },
        onClick: (info: PickingInfo<EducationFacility>) => {
          if (info.object) {
            callbacks.onSelectFacility(info.object);
          }
        },
      }),
    );

    const labeledFacilities = facilities.filter(
      (f) =>
        f.is_planned ||
        f.status === 'overloaded' ||
        f.id === selectedFacilityId ||
        f.facility_type === 'university' ||
        safeNum(f.relieved_students, 0) > 0,
    );

    overLayers.push(
      new TextLayer<EducationFacility>({
        id: 'education-facilities-labels',
        data: labeledFacilities,
        pickable: false,
        getPosition: (f) => [f.lng, f.lat, getFacilityColumnHeight(f) + 48],
        getText: (f) => {
          if (f.is_planned) return `[YENİ TESİS] ${f.name}`;
          if (f.status === 'overloaded') {
            return `[AŞIRI %${Math.round(safeNum(f.occupancy_pct, 0))}] ${f.name}`;
          }
          if (safeNum(f.relieved_students, 0) > 0) {
            return `[-${Math.round(safeNum(f.relieved_students, 0))} öğr.] ${f.name}`;
          }
          return f.name;
        },
        getSize: 11,
        sizeUnits: 'pixels',
        getPixelOffset: [0, -14],
        getColor: (f) => {
          if (f.is_planned) return [167, 243, 208, 255];
          if (f.status === 'overloaded') return [254, 205, 211, 255];
          if (f.id === selectedFacilityId) return [255, 255, 255, 255];
          if (f.facility_type === 'university') return [221, 214, 254, 248];
          return [199, 210, 254, 238];
        },
        outlineColor: [8, 12, 28, 248],
        outlineWidth: 3.5,
        fontFamily: 'Inter, sans-serif',
        fontWeight: 700,
        billboard: true,
        characterSet: 'auto',
      }),
    );
  }

  // 3. 3D Overcrowding Relief Arcs (Rose -> Glowing Emerald)
  const reliefArcs = (network?.relief_arcs ?? []).filter(
    (arc) =>
      isFiniteCoord(arc.from_lng, arc.from_lat) &&
      isFiniteCoord(arc.to_lng, arc.to_lat),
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
        getSourceColor: [244, 63, 94, 248], // overcrowded crimson/rose
        getTargetColor: [16, 185, 129, 252], // glowing emerald new facility
        getWidth: (a) =>
          Math.max(4, Math.min(9.5, 3.4 + safeNum(a.relieved_students, 40) / 38)),
        getHeight: 0.58,
        widthMinPixels: 3,
        widthMaxPixels: 11,
        onHover: (info: PickingInfo<ReliefArc>) => {
          callbacks.onHover(
            info.object ? { kind: 'education-relief-arc', arc: info.object } : null,
            info,
          );
        },
        onClick: (info: PickingInfo<ReliefArc>) => {
          if (!info.object) return;
          const target =
            facilities.find((f) => f.id === info.object!.to_placed_id) ??
            facilities.find((f) => f.id === info.object!.from_school_id);
          if (target) {
            callbacks.onSelectFacility(target);
          }
        },
      }),
    );
  }

  return { coverageLayers, facilityLayers, arcLayers, overLayers };
}

export interface EducationDynamicLayerParams {
  network?: EducationNetworkResponse;
  showShuttleZones: boolean;
  pulse: number; // 0..1 sine wave
  callbacks: EducationLayerCallbacks;
}

export interface EducationDynamicLayerBundle {
  shuttleZonesLayer: Layer | null;
  placedPulseLayer: Layer | null;
  overloadedPulseLayer: Layer | null;
}

/**
 * Lightweight 60 FPS animated layers for:
 * - School Rush-Hour Shuttle Traffic Zones (`education-shuttle-zones`)
 * - Newly placed facility emerald beacons
 * - Overloaded school subtle warning pulse
 */
export function buildEducationDynamicLayers({
  network,
  showShuttleZones,
  pulse,
  callbacks,
}: EducationDynamicLayerParams): EducationDynamicLayerBundle {
  let shuttleZonesLayer: Layer | null = null;
  let placedPulseLayer: Layer | null = null;
  let overloadedPulseLayer: Layer | null = null;

  const isRushHour =
    Boolean(network?.rush_hour_mode) && network?.rush_hour_mode !== 'normal';

  if (showShuttleZones && isRushHour) {
    const zones = (network?.school_traffic_zones ?? []).filter((z) =>
      isFiniteCoord(z.lng, z.lat),
    );

    if (zones.length > 0) {
      const isAfternoon = network?.rush_hour_mode === 'afternoon_pickup';
      shuttleZonesLayer = new ScatterplotLayer<SchoolTrafficZone>({
        id: 'education-shuttle-zones',
        data: zones,
        pickable: true,
        stroked: true,
        filled: true,
        radiusUnits: 'meters',
        radiusMinPixels: 14,
        radiusMaxPixels: 90,
        lineWidthMinPixels: 2.2,
        getPosition: (z) => [z.lng, z.lat, 12],
        getRadius: (z) => {
          const baseRadius = Math.max(120, safeNum(z.radius_m, 260));
          const busBoost = Math.min(180, safeNum(z.shuttle_buses, 8) * 5.5);
          return (baseRadius + busBoost * 0.45) * (0.86 + pulse * 0.28);
        },
        getFillColor: (z) => {
          const intensity = Math.min(1, safeNum(z.congestion_added_pct, 12) / 30);
          const alpha = Math.round((46 + intensity * 44) * (1 - pulse * 0.42));
          return isAfternoon ? [249, 115, 22, alpha] : [245, 158, 11, alpha];
        },
        getLineColor: isAfternoon
          ? [253, 186, 116, Math.round(240 * (1 - pulse * 0.36))]
          : [252, 211, 77, Math.round(240 * (1 - pulse * 0.36))],
        updateTriggers: {
          getRadius: [pulse],
          getFillColor: [pulse, isAfternoon],
          getLineColor: [pulse, isAfternoon],
        },
        onHover: (info: PickingInfo<SchoolTrafficZone>) => {
          callbacks.onHover(
            info.object ? { kind: 'education-shuttle-zone', zone: info.object } : null,
            info,
          );
        },
      });
    }
  }

  const { facilities } = buildMergedEducationFacilities(network);

  const plannedList = facilities.filter((f) => f.is_planned);
  if (plannedList.length > 0) {
    placedPulseLayer = new ScatterplotLayer<EducationFacility>({
      id: 'education-placed-pulse',
      data: plannedList,
      pickable: false,
      stroked: true,
      filled: true,
      radiusUnits: 'meters',
      radiusMinPixels: 14,
      radiusMaxPixels: 64,
      lineWidthMinPixels: 2.4,
      getPosition: (f) => [f.lng, f.lat, 24],
      getRadius: 96 + pulse * 165,
      getFillColor: [16, 185, 129, Math.round(98 * (1 - pulse * 0.72))],
      getLineColor: [52, 211, 153, Math.round(245 * (1 - pulse * 0.52))],
      updateTriggers: {
        getRadius: [pulse],
        getFillColor: [pulse],
        getLineColor: [pulse],
      },
    });
  }

  const overloadedList = facilities.filter(
    (f) => !f.is_planned && f.status === 'overloaded',
  );
  if (overloadedList.length > 0) {
    overloadedPulseLayer = new ScatterplotLayer<EducationFacility>({
      id: 'education-overloaded-pulse',
      data: overloadedList,
      pickable: false,
      stroked: true,
      filled: true,
      radiusUnits: 'meters',
      radiusMinPixels: 11,
      radiusMaxPixels: 46,
      lineWidthMinPixels: 2,
      getPosition: (f) => [f.lng, f.lat, 20],
      getRadius: 78 + pulse * 96,
      getFillColor: [244, 63, 94, Math.round(82 * (1 - pulse * 0.72))],
      getLineColor: [253, 164, 175, Math.round(230 * (1 - pulse * 0.54))],
      updateTriggers: {
        getRadius: [pulse],
        getFillColor: [pulse],
        getLineColor: [pulse],
      },
    });
  }

  return { shuttleZonesLayer, placedPulseLayer, overloadedPulseLayer };
}

import {
  ArcLayer,
  ColumnLayer,
  GeoJsonLayer,
  ScatterplotLayer,
  TextLayer,
} from '@deck.gl/layers';
import type { Layer, PickingInfo } from '@deck.gl/core';
import type { Feature, Geometry } from 'geojson';
import type { ViewportLod } from '../../lib/viewportLod';
import type {
  ActiveIsochrone,
  DispatchArcDatum,
  DiversionArc,
  HealthFacility,
  HealthHoverTarget,
  HealthNetworkResponse,
} from './types';
import {
  HOSPITAL_STATUS_META,
  isFiniteCoord,
  isHospitalFacility,
  safeNum,
} from './utils';

export const HEALTH_LOOP_LENGTH = 120;

interface HealthDynamicCacheEntry {
  originArr: ActiveIsochrone[];
  alertHospitals: HealthFacility[];
}

const healthDynamicCache = new WeakMap<HealthNetworkResponse, HealthDynamicCacheEntry>();

function getHealthDynamicCached(network: HealthNetworkResponse): HealthDynamicCacheEntry {
  let entry = healthDynamicCache.get(network);
  if (!entry) {
    const activeIso = network.active_isochrone;
    const originArr =
      activeIso && isFiniteCoord(activeIso.lng, activeIso.lat) ? [activeIso] : [];
    const alertHospitals = (network.facilities ?? []).filter(
      (f) =>
        isFiniteCoord(f.lng, f.lat) &&
        (f.status === 'diverting' || f.status === 'critical'),
    );
    entry = { originArr, alertHospitals };
    healthDynamicCache.set(network, entry);
  }
  return entry;
}

function getHospitalColumnHeight(facility: HealthFacility): number {
  const beds = Math.max(20, safeNum(facility.bed_capacity, 100));
  const scaled = 120 + Math.sqrt(beds) * 26;
  return Math.min(920, Math.max(130, scaled));
}

function getIsochroneMinutes(f: Feature<Geometry, Record<string, unknown>>): number {
  const props = f.properties ?? {};
  const raw = props.minutes ?? props.band_minutes ?? props.time_min ?? props.contour ?? 15;
  const parsed = Number(raw);
  return Number.isFinite(parsed) ? parsed : 15;
}

export interface HealthLayerCallbacks {
  onHover: (target: HealthHoverTarget | null, info: PickingInfo) => void;
  onSelectFacility: (facility: HealthFacility) => void;
}

export interface HealthStaticLayerParams {
  network?: HealthNetworkResponse;
  selectedFacilityId: string | null;
  showIsochrone: boolean;
  showDiversionArcs: boolean;
  lod?: ViewportLod;
  callbacks: HealthLayerCallbacks;
}

export interface HealthStaticLayerBundle {
  isochroneLayers: Layer[];
  facilityLayers: Layer[];
  arcLayers: Layer[];
  overLayers: Layer[];
}

/**
 * Builds stable GPU layers for Phase 4 Health mode.
 * Rebuilt only when network data, LOD, visibility toggles, or selection changes.
 */
export function buildHealthStaticLayers({
  network,
  selectedFacilityId,
  showIsochrone,
  showDiversionArcs,
  lod = 2,
  callbacks,
}: HealthStaticLayerParams): HealthStaticLayerBundle {
  const isochroneLayers: Layer[] = [];
  const facilityLayers: Layer[] = [];
  const arcLayers: Layer[] = [];
  const overLayers: Layer[] = [];

  const allFacilities = (network?.facilities ?? []).filter((f) =>
    isFiniteCoord(f.lng, f.lat),
  );
  const hospitals = allFacilities.filter((f) => isHospitalFacility(f));
  const clinics = allFacilities.filter((f) => !isHospitalFacility(f));

  const activeIso = network?.active_isochrone ?? null;
  const diversionArcs = (network?.diversion_arcs ?? []).filter(
    (arc) =>
      isFiniteCoord(arc.from_lng, arc.from_lat) &&
      isFiniteCoord(arc.to_lng, arc.to_lat),
  );

  // 1. 5 / 10 / 15-Minute Ambulance Isochrone Polygons
  if (
    showIsochrone &&
    activeIso?.geojson &&
    Array.isArray(activeIso.geojson.features) &&
    activeIso.geojson.features.length > 0
  ) {
    const sortedFeatures = [...activeIso.geojson.features].sort(
      (a, b) =>
        getIsochroneMinutes(b as Feature<Geometry, Record<string, unknown>>) -
        getIsochroneMinutes(a as Feature<Geometry, Record<string, unknown>>),
    );

    const sortedCollection: GeoJSON.FeatureCollection = {
      type: 'FeatureCollection',
      features: sortedFeatures,
    };

    isochroneLayers.push(
      new GeoJsonLayer({
        ...({ beforeId: 'buildings-3d' } as object),
        id: 'health-isochrone-bands',
        data: sortedCollection,
        parameters: {
          depthWriteEnabled: false,
          depthCompare: 'always' as const,
        },
        pickable: false,
        stroked: true,
        filled: true,
        extruded: false,
        lineBillboard: true,
        lineJointRounded: true,
        lineCapRounded: true,
        lineMiterLimit: 2,
        lineWidthMinPixels: 2.2,
        lineWidthMaxPixels: 4.5,
        getFillColor: (f: Feature<Geometry, Record<string, unknown>>) => {
          const mins = getIsochroneMinutes(f);
          if (mins <= 5) return [16, 185, 129, 78];
          if (mins <= 10) return [6, 182, 212, 54];
          return [245, 158, 11, 38];
        },
        getLineColor: (f: Feature<Geometry, Record<string, unknown>>) => {
          const mins = getIsochroneMinutes(f);
          if (mins <= 5) return [52, 211, 153, 245];
          if (mins <= 10) return [34, 211, 238, 225];
          return [251, 191, 36, 200];
        },
        getLineWidth: (f: Feature<Geometry, Record<string, unknown>>) => {
          const mins = getIsochroneMinutes(f);
          if (mins <= 5) return 38;
          if (mins <= 10) return 30;
          return 24;
        },
      }),
    );

    // Origin Incident Beacon Core + [112 OLAY NOKTASI] Label
    if (isFiniteCoord(activeIso.lng, activeIso.lat)) {
      const originArr: ActiveIsochrone[] = [activeIso];

      overLayers.push(
        new ScatterplotLayer<ActiveIsochrone>({
          id: 'health-isochrone-origin-core',
          data: originArr,
          pickable: true,
          stroked: true,
          filled: true,
          radiusUnits: 'meters',
          radiusMinPixels: 8,
          radiusMaxPixels: 18,
          lineWidthMinPixels: 2.5,
          getPosition: (iso) => [iso.lng, iso.lat, 36],
          getRadius: 56,
          getFillColor: [16, 185, 129, 255],
          getLineColor: [255, 255, 255, 255],
          onHover: (info: PickingInfo<ActiveIsochrone>) => {
            callbacks.onHover(
              info.object
                ? { kind: 'health-isochrone-origin', isochrone: info.object }
                : null,
              info,
            );
          },
        }),
      );

      overLayers.push(
        new TextLayer<ActiveIsochrone>({
          id: 'health-isochrone-origin-label',
          data: originArr,
          pickable: false,
          getPosition: (iso) => [iso.lng, iso.lat, 95],
          getText: (iso) =>
            `[112 OLAY NOKTASI] ${iso.origin_name || 'Acil Çağrı'}`,
          getSize: 12,
          sizeUnits: 'pixels',
          getPixelOffset: [0, -20],
          getColor: [167, 243, 208, 255],
          outlineColor: [4, 24, 18, 248],
          outlineWidth: 4,
          fontFamily: 'Inter, sans-serif',
          fontWeight: 700,
          billboard: true,
          characterSet: 'auto',
        }),
      );
    }
  }

  // 2. 3D Hospital Capacity Columns + Base Footprints + LOD-aware Labels
  if (hospitals.length > 0) {
    facilityLayers.push(
      new ColumnLayer<HealthFacility>({
        id: 'health-hospitals-3d',
        data: hospitals,
        diskResolution: 8,
        radius: 64,
        extruded: true,
        stroked: true,
        filled: true,
        pickable: true,
        elevationScale: 1,
        material: {
          ambient: 0.5,
          diffuse: 0.82,
          shininess: 76,
          specularColor: [209, 250, 229],
        },
        getPosition: (h) => [h.lng, h.lat],
        getElevation: (h) => getHospitalColumnHeight(h),
        getFillColor: (h) => {
          if (h.id === selectedFacilityId) return [236, 253, 245, 252];
          const [r, g, b] = HOSPITAL_STATUS_META[h.status]?.rgb ?? [16, 185, 129];
          return [r, g, b, 232];
        },
        getLineColor: (h) => {
          if (h.id === selectedFacilityId) return [255, 255, 255, 255];
          if (h.status === 'diverting') return [254, 202, 202, 250];
          if (h.status === 'critical') return [254, 215, 170, 245];
          if (h.status === 'busy') return [254, 240, 138, 235];
          return [167, 243, 208, 225];
        },
        lineWidthMinPixels: 1.6,
        updateTriggers: {
          getFillColor: [selectedFacilityId],
          getLineColor: [selectedFacilityId],
        },
        transitions: {
          getElevation: 550,
          getFillColor: 350,
        },
        onHover: (info: PickingInfo<HealthFacility>) => {
          callbacks.onHover(
            info.object ? { kind: 'health-facility', facility: info.object } : null,
            info,
          );
        },
        onClick: (info: PickingInfo<HealthFacility>) => {
          if (info.object) {
            callbacks.onSelectFacility(info.object);
          }
        },
      }),
    );

    overLayers.push(
      new ScatterplotLayer<HealthFacility>({
        id: 'health-hospitals-base',
        data: hospitals,
        pickable: true,
        stroked: true,
        filled: true,
        radiusUnits: 'meters',
        radiusMinPixels: 6,
        radiusMaxPixels: 20,
        lineWidthMinPixels: 2,
        getPosition: (h) => [h.lng, h.lat, 18],
        getRadius: (h) => (h.id === selectedFacilityId ? 112 : 88),
        getFillColor: (h) => {
          if (h.id === selectedFacilityId) return [167, 243, 208, 95];
          const [r, g, b] = HOSPITAL_STATUS_META[h.status]?.rgb ?? [16, 185, 129];
          return [r, g, b, 52];
        },
        getLineColor: (h) => {
          if (h.id === selectedFacilityId) return [255, 255, 255, 255];
          const [r, g, b] = HOSPITAL_STATUS_META[h.status]?.rgb ?? [16, 185, 129];
          return [r, g, b, 235];
        },
        updateTriggers: {
          getRadius: [selectedFacilityId],
          getFillColor: [selectedFacilityId],
          getLineColor: [selectedFacilityId],
        },
        onHover: (info: PickingInfo<HealthFacility>) => {
          callbacks.onHover(
            info.object ? { kind: 'health-facility', facility: info.object } : null,
            info,
          );
        },
        onClick: (info: PickingInfo<HealthFacility>) => {
          if (info.object) {
            callbacks.onSelectFacility(info.object);
          }
        },
      }),
    );

    const nearestIds = new Set(
      (activeIso?.nearest_hospitals ?? []).slice(0, 3).map((nh) => nh.hospital_id),
    );
    const isCriticalHospital = (h: HealthFacility) =>
      h.status === 'diverting' ||
      h.status === 'critical' ||
      h.id === selectedFacilityId ||
      nearestIds.has(h.id);

    let labeledHospitals: HealthFacility[];
    if (lod === 0) {
      labeledHospitals = hospitals.filter(isCriticalHospital).slice(0, 22);
    } else if (lod === 1) {
      labeledHospitals = hospitals
        .filter(
          (h) =>
            isCriticalHospital(h) ||
            safeNum(h.bed_capacity, 0) >= 350 ||
            h.facility_type === 'city_hospital' ||
            h.facility_type === 'training_hospital',
        )
        .sort((a, b) => {
          const diff = Number(isCriticalHospital(b)) - Number(isCriticalHospital(a));
          return diff !== 0
            ? diff
            : safeNum(b.bed_capacity, 0) - safeNum(a.bed_capacity, 0);
        })
        .slice(0, 50);
    } else {
      labeledHospitals = hospitals.filter(
        (h) =>
          isCriticalHospital(h) ||
          safeNum(h.bed_capacity, 0) >= 350 ||
          h.facility_type === 'city_hospital' ||
          h.facility_type === 'training_hospital',
      );
    }

    if (labeledHospitals.length > 0) {
      overLayers.push(
        new TextLayer<HealthFacility>({
          id: 'health-hospitals-labels',
          data: labeledHospitals,
          pickable: false,
          getPosition: (h) => [h.lng, h.lat, getHospitalColumnHeight(h) + 52],
          getText: (h) => {
            const pct = Math.round(safeNum(h.er_occupancy_pct, 0));
            if (h.status === 'diverting') return `[SEVK %${pct}] ${h.name}`;
            if (h.status === 'critical') return `[KRİTİK %${pct}] ${h.name}`;
            return `${h.name} (%${pct})`;
          },
          getSize: 11,
          sizeUnits: 'pixels',
          getPixelOffset: [0, -14],
          getColor: (h) => {
            if (h.status === 'diverting') return [254, 202, 202, 255];
            if (h.status === 'critical') return [254, 215, 170, 255];
            if (h.id === selectedFacilityId) return [255, 255, 255, 255];
            if (nearestIds.has(h.id)) return [165, 243, 252, 255];
            return [209, 250, 229, 238];
          },
          outlineColor: [4, 15, 22, 245],
          outlineWidth: 3.5,
          fontFamily: 'Inter, sans-serif',
          fontWeight: 700,
          billboard: true,
          characterSet: 'auto',
        }),
      );
    }
  }

  // Secondary ASM & Pharmacies as subtle clickable emerald/teal pins
  if (clinics.length > 0) {
    facilityLayers.push(
      new ScatterplotLayer<HealthFacility>({
        id: 'health-clinics-pins',
        data: clinics,
        pickable: true,
        stroked: true,
        filled: true,
        radiusUnits: 'meters',
        radiusMinPixels: 4.5,
        radiusMaxPixels: 11,
        lineWidthMinPixels: 1.5,
        getPosition: (f) => [f.lng, f.lat, 14],
        getRadius: (f) => (f.id === selectedFacilityId ? 44 : 28),
        getFillColor: (f) =>
          f.facility_type === 'pharmacy' ? [20, 184, 166, 215] : [52, 211, 153, 205],
        getLineColor: (f) =>
          f.id === selectedFacilityId ? [255, 255, 255, 255] : [209, 250, 229, 220],
        updateTriggers: {
          getRadius: [selectedFacilityId],
          getLineColor: [selectedFacilityId],
        },
        onHover: (info: PickingInfo<HealthFacility>) => {
          callbacks.onHover(
            info.object ? { kind: 'health-facility', facility: info.object } : null,
            info,
          );
        },
        onClick: (info: PickingInfo<HealthFacility>) => {
          if (info.object) {
            callbacks.onSelectFacility(info.object);
          }
        },
      }),
    );
  }

  // 3. 3D Ambulance Dispatch Arcs
  if (
    showIsochrone &&
    activeIso &&
    isFiniteCoord(activeIso.lng, activeIso.lat) &&
    Array.isArray(activeIso.nearest_hospitals) &&
    activeIso.nearest_hospitals.length > 0
  ) {
    const topDispatchArcs: DispatchArcDatum[] = activeIso.nearest_hospitals
      .slice(0, 3)
      .filter((nh) => isFiniteCoord(nh.lng, nh.lat))
      .map((nh, idx) => ({
        id: `dispatch-${nh.hospital_id}-${idx}`,
        origin_name: activeIso.origin_name || '112 Olay Noktası',
        from_lng: activeIso.lng,
        from_lat: activeIso.lat,
        hospital_id: nh.hospital_id,
        hospital_name: nh.name,
        to_lng: nh.lng,
        to_lat: nh.lat,
        eta_min: safeNum(nh.eta_min, 0),
        distance_km: safeNum(nh.distance_km, 0),
        er_free_beds: safeNum(nh.er_free_beds, 0),
        er_occupancy_pct: safeNum(nh.er_occupancy_pct, 0),
        priority_rank: safeNum(nh.priority_rank, idx + 1),
      }));

    if (topDispatchArcs.length > 0) {
      arcLayers.push(
        new ArcLayer<DispatchArcDatum>({
          id: 'health-dispatch-arcs',
          data: topDispatchArcs,
          pickable: true,
          greatCircle: false,
          getSourcePosition: (d) => [d.from_lng, d.from_lat, 40],
          getTargetPosition: (d) => [d.to_lng, d.to_lat, 120],
          getSourceColor: [16, 185, 129, 245],
          getTargetColor: [6, 182, 212, 245],
          getWidth: (d) => (d.priority_rank === 1 ? 6 : 4),
          getHeight: (d) => (d.priority_rank === 1 ? 0.52 : 0.4),
          widthMinPixels: 2.5,
          widthMaxPixels: 9,
          onHover: (info: PickingInfo<DispatchArcDatum>) => {
            callbacks.onHover(
              info.object
                ? { kind: 'health-dispatch-arc', dispatch: info.object }
                : null,
              info,
            );
          },
          onClick: (info: PickingInfo<DispatchArcDatum>) => {
            if (!info.object) return;
            const target = hospitals.find((h) => h.id === info.object!.hospital_id);
            if (target) {
              callbacks.onSelectFacility(target);
            }
          },
        }),
      );
    }
  }

  // 4. 3D Patient Diversion Arcs
  if (showDiversionArcs && diversionArcs.length > 0) {
    arcLayers.push(
      new ArcLayer<DiversionArc>({
        id: 'health-diversion-arcs',
        data: diversionArcs,
        pickable: true,
        greatCircle: false,
        getSourcePosition: (a) => [a.from_lng, a.from_lat, 150],
        getTargetPosition: (a) => [a.to_lng, a.to_lat, 150],
        getSourceColor: [239, 68, 68, 250],
        getTargetColor: [16, 185, 129, 250],
        getWidth: (a) => Math.max(4, Math.min(9.5, 3.5 + safeNum(a.diverted_patients, 10) / 8)),
        getHeight: 0.62,
        widthMinPixels: 3,
        widthMaxPixels: 11,
        onHover: (info: PickingInfo<DiversionArc>) => {
          callbacks.onHover(
            info.object
              ? { kind: 'health-diversion-arc', diversion: info.object }
              : null,
            info,
          );
        },
        onClick: (info: PickingInfo<DiversionArc>) => {
          if (!info.object) return;
          const target = hospitals.find((h) => h.id === info.object!.to_hospital_id);
          if (target) {
            callbacks.onSelectFacility(target);
          }
        },
      }),
    );
  }

  return { isochroneLayers, facilityLayers, arcLayers, overLayers };
}

export interface HealthDynamicLayerParams {
  network?: HealthNetworkResponse;
  showIsochrone: boolean;
  pulse: number; // 0..1 sine wave
  lod?: ViewportLod;
}

export interface HealthDynamicLayerBundle {
  originPulseLayer: Layer | null;
  divertingPulseLayer: Layer | null;
}

/**
 * Zero-allocation 60 FPS animated pulse layers for the 112 incident beacon
 * and diverting / critical hospitals using WeakMap cache & GPU shader uniforms.
 */
export function buildHealthDynamicLayers({
  network,
  showIsochrone,
  pulse,
}: HealthDynamicLayerParams): HealthDynamicLayerBundle {
  let originPulseLayer: Layer | null = null;
  let divertingPulseLayer: Layer | null = null;

  const cached = network ? getHealthDynamicCached(network) : null;

  if (showIsochrone && cached && cached.originArr.length > 0) {
    originPulseLayer = new ScatterplotLayer<ActiveIsochrone>({
      id: 'health-isochrone-origin-pulse',
      data: cached.originArr,
      pickable: false,
      stroked: true,
      filled: true,
      radiusUnits: 'meters',
      radiusMinPixels: 14,
      radiusMaxPixels: 56,
      lineWidthMinPixels: 2.5,
      radiusScale: 0.6 + pulse * 1.45,
      opacity: 0.28 + (1 - pulse) * 0.72,
      getPosition: (iso) => [iso.lng, iso.lat, 32],
      getRadius: 120,
      getFillColor: [16, 185, 129, 92],
      getLineColor: [52, 211, 153, 245],
    });
  }

  if (cached && cached.alertHospitals.length > 0) {
    divertingPulseLayer = new ScatterplotLayer<HealthFacility>({
      id: 'health-diverting-pulse',
      data: cached.alertHospitals,
      pickable: false,
      stroked: true,
      filled: true,
      radiusUnits: 'meters',
      radiusMinPixels: 14,
      radiusMaxPixels: 58,
      lineWidthMinPixels: 2.4,
      radiusScale: 0.72 + pulse * 1.15,
      opacity: 0.28 + (1 - pulse) * 0.72,
      getPosition: (h) => [h.lng, h.lat, 24],
      getRadius: (h) => (h.status === 'diverting' ? 145 : 112),
      getFillColor: (h) =>
        h.status === 'diverting' ? [239, 68, 68, 108] : [249, 115, 22, 88],
      getLineColor: (h) =>
        h.status === 'diverting' ? [252, 165, 165, 245] : [253, 186, 116, 235],
    });
  }

  return { originPulseLayer, divertingPulseLayer };
}

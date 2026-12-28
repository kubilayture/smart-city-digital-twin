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
  ActiveIsochrone,
  DispatchArcDatum,
  DiversionArc,
  HealthFacility,
  HealthHoverTarget,
  HealthNetworkResponse,
} from './types';
import { HOSPITAL_STATUS_META, isFiniteCoord, isHospitalFacility, safeNum } from './utils';

export const HEALTH_LOOP_LENGTH = DEFAULT_LOOP_LENGTH;

const getHealthDynamicCached = createWeakCache((network: HealthNetworkResponse) => {
  const activeIso = network.active_isochrone;
  return {
    originArr: activeIso && isFiniteCoord(activeIso.lng, activeIso.lat) ? [activeIso] : [],
    alertHospitals: (network.facilities ?? []).filter(
      (f) =>
        isFiniteCoord(f.lng, f.lat) &&
        (f.status === 'diverting' || f.status === 'critical'),
    ),
  };
});

const getHospitalColumnHeight = (facility: HealthFacility) =>
  Math.min(920, Math.max(130, 120 + Math.sqrt(Math.max(20, safeNum(facility.bed_capacity, 100))) * 26));

const getIsochroneMinutes = (f: Feature<Geometry, Record<string, unknown>>): number => {
  const props = f.properties ?? {};
  const parsed = Number(props.minutes ?? props.band_minutes ?? props.time_min ?? props.contour ?? 15);
  return Number.isFinite(parsed) ? parsed : 15;
};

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

  const allFacilities = (network?.facilities ?? []).filter((f) => isFiniteCoord(f.lng, f.lat));
  const hospitals = allFacilities.filter((f) => isHospitalFacility(f));
  const clinics = allFacilities.filter((f) => !isHospitalFacility(f));
  const activeIso = network?.active_isochrone ?? null;
  const diversionArcs = (network?.diversion_arcs ?? []).filter(
    (arc) => isFiniteCoord(arc.from_lng, arc.from_lat) && isFiniteCoord(arc.to_lng, arc.to_lat),
  );

  if (showIsochrone && activeIso?.geojson?.features?.length) {
    const sortedFeatures = [...activeIso.geojson.features].sort(
      (a, b) =>
        getIsochroneMinutes(b as Feature<Geometry, Record<string, unknown>>) -
        getIsochroneMinutes(a as Feature<Geometry, Record<string, unknown>>),
    );
    isochroneLayers.push(
      new GeoJsonLayer({
        ...FLAT_GROUND_LAYER_PROPS,
        id: 'health-isochrone-bands',
        data: { type: 'FeatureCollection', features: sortedFeatures },
        lineWidthMinPixels: 2.2,
        lineWidthMaxPixels: 4.5,
        getFillColor: (f: Feature<Geometry, Record<string, unknown>>) => {
          const mins = getIsochroneMinutes(f);
          return mins <= 5 ? [16, 185, 129, 78] : mins <= 10 ? [6, 182, 212, 54] : [245, 158, 11, 38];
        },
        getLineColor: (f: Feature<Geometry, Record<string, unknown>>) => {
          const mins = getIsochroneMinutes(f);
          return mins <= 5 ? [52, 211, 153, 245] : mins <= 10 ? [34, 211, 238, 225] : [251, 191, 36, 200];
        },
        getLineWidth: (f: Feature<Geometry, Record<string, unknown>>) => {
          const mins = getIsochroneMinutes(f);
          return mins <= 5 ? 38 : mins <= 10 ? 30 : 24;
        },
      }),
    );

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
          onHover: (info: PickingInfo<ActiveIsochrone>) =>
            callbacks.onHover(
              info.object ? { kind: 'health-isochrone-origin', isochrone: info.object } : null,
              info,
            ),
        }),
        createBillboardLabelLayer<ActiveIsochrone>({
          id: 'health-isochrone-origin-label',
          data: originArr,
          size: 12,
          outlineWidth: 4,
          pixelOffset: [0, -20],
          getPosition: (iso) => [iso.lng, iso.lat, 95],
          getText: (iso) => `[112 OLAY NOKTASI] ${iso.origin_name || 'Acil Çağrı'}`,
          getColor: [167, 243, 208, 255],
          outlineColor: [4, 24, 18, 248],
        }),
      );
    }
  }

  if (hospitals.length > 0) {
    facilityLayers.push(
      create3DColumnLayer<HealthFacility>({
        id: 'health-hospitals-3d',
        data: hospitals,
        diskResolution: 8,
        radius: 64,
        specularColor: [209, 250, 229],
        getPosition: (h) => [h.lng, h.lat],
        getElevation: getHospitalColumnHeight,
        getFillColor: (h) => {
          if (h.id === selectedFacilityId) return [236, 253, 245, 252];
          const [r, g, b] = HOSPITAL_STATUS_META[h.status]?.rgb ?? [16, 185, 129];
          return [r, g, b, 232];
        },
        getLineColor: (h) =>
          h.id === selectedFacilityId
            ? [255, 255, 255, 255]
            : h.status === 'diverting'
              ? [254, 202, 202, 250]
              : h.status === 'critical'
                ? [254, 215, 170, 245]
                : h.status === 'busy'
                  ? [254, 240, 138, 235]
                  : [167, 243, 208, 225],
        updateTriggers: { getFillColor: [selectedFacilityId], getLineColor: [selectedFacilityId] },
        onHover: (info: PickingInfo<HealthFacility>) =>
          callbacks.onHover(
            info.object ? { kind: 'health-facility', facility: info.object } : null,
            info,
          ),
        onClick: (info: PickingInfo<HealthFacility>) => {
          if (info.object) callbacks.onSelectFacility(info.object);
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
        onHover: (info: PickingInfo<HealthFacility>) =>
          callbacks.onHover(
            info.object ? { kind: 'health-facility', facility: info.object } : null,
            info,
          ),
        onClick: (info: PickingInfo<HealthFacility>) => {
          if (info.object) callbacks.onSelectFacility(info.object);
        },
      }),
    );

    const nearestIds = new Set(
      (activeIso?.nearest_hospitals ?? []).slice(0, 3).map((nh) => nh.hospital_id),
    );
    const labeledHospitals = selectLodLabeledItems(
      hospitals,
      lod,
      (h) =>
        h.status === 'diverting' ||
        h.status === 'critical' ||
        h.id === selectedFacilityId ||
        nearestIds.has(h.id),
      (h) =>
        safeNum(h.bed_capacity, 0) >= 350 ||
        h.facility_type === 'city_hospital' ||
        h.facility_type === 'training_hospital',
      (h) => safeNum(h.bed_capacity, 0),
      { lod0: 22, lod1: 50 },
    );

    if (labeledHospitals.length > 0) {
      overLayers.push(
        createBillboardLabelLayer<HealthFacility>({
          id: 'health-hospitals-labels',
          data: labeledHospitals,
          pixelOffset: [0, -14],
          getPosition: (h) => [h.lng, h.lat, getHospitalColumnHeight(h) + 52],
          getText: (h) => {
            const pct = Math.round(safeNum(h.er_occupancy_pct, 0));
            if (h.status === 'diverting') return `[SEVK %${pct}] ${h.name}`;
            if (h.status === 'critical') return `[KRİTİK %${pct}] ${h.name}`;
            return `${h.name} (%${pct})`;
          },
          getColor: (h) =>
            h.status === 'diverting'
              ? [254, 202, 202, 255]
              : h.status === 'critical'
                ? [254, 215, 170, 255]
                : h.id === selectedFacilityId
                  ? [255, 255, 255, 255]
                  : nearestIds.has(h.id)
                    ? [165, 243, 252, 255]
                    : [209, 250, 229, 238],
          outlineColor: [4, 15, 22, 245],
        }),
      );
    }
  }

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
        updateTriggers: { getRadius: [selectedFacilityId], getLineColor: [selectedFacilityId] },
        onHover: (info: PickingInfo<HealthFacility>) =>
          callbacks.onHover(
            info.object ? { kind: 'health-facility', facility: info.object } : null,
            info,
          ),
        onClick: (info: PickingInfo<HealthFacility>) => {
          if (info.object) callbacks.onSelectFacility(info.object);
        },
      }),
    );
  }

  if (showIsochrone && activeIso && isFiniteCoord(activeIso.lng, activeIso.lat)) {
    const topDispatchArcs: DispatchArcDatum[] = (activeIso.nearest_hospitals ?? [])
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
          onHover: (info: PickingInfo<DispatchArcDatum>) =>
            callbacks.onHover(
              info.object ? { kind: 'health-dispatch-arc', dispatch: info.object } : null,
              info,
            ),
          onClick: (info: PickingInfo<DispatchArcDatum>) => {
            const target = info.object && hospitals.find((h) => h.id === info.object!.hospital_id);
            if (target) callbacks.onSelectFacility(target);
          },
        }),
      );
    }
  }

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
        onHover: (info: PickingInfo<DiversionArc>) =>
          callbacks.onHover(
            info.object ? { kind: 'health-diversion-arc', diversion: info.object } : null,
            info,
          ),
        onClick: (info: PickingInfo<DiversionArc>) => {
          const target = info.object && hospitals.find((h) => h.id === info.object!.to_hospital_id);
          if (target) callbacks.onSelectFacility(target);
        },
      }),
    );
  }

  return { isochroneLayers, facilityLayers, arcLayers, overLayers };
}

export interface HealthDynamicLayerParams {
  network?: HealthNetworkResponse;
  showIsochrone: boolean;
  pulse: number;
  lod?: ViewportLod;
}

export interface HealthDynamicLayerBundle {
  originPulseLayer: Layer | null;
  divertingPulseLayer: Layer | null;
}

export function buildHealthDynamicLayers({
  network,
  showIsochrone,
  pulse,
}: HealthDynamicLayerParams): HealthDynamicLayerBundle {
  const cached = network ? getHealthDynamicCached(network) : null;

  return {
    originPulseLayer:
      showIsochrone && cached && cached.originArr.length > 0
        ? createPulsingBeaconLayer<ActiveIsochrone>({
            id: 'health-isochrone-origin-pulse',
            data: cached.originArr,
            pulse,
            radiusMinPixels: 14,
            radiusMaxPixels: 56,
            lineWidthMinPixels: 2.5,
            radiusScaleRange: [0.6, 1.45],
            getPosition: (iso) => [iso.lng, iso.lat, 32],
            getRadius: 120,
            getFillColor: [16, 185, 129, 92],
            getLineColor: [52, 211, 153, 245],
          })
        : null,
    divertingPulseLayer:
      cached && cached.alertHospitals.length > 0
        ? createPulsingBeaconLayer<HealthFacility>({
            id: 'health-diverting-pulse',
            data: cached.alertHospitals,
            pulse,
            radiusMinPixels: 14,
            radiusMaxPixels: 58,
            lineWidthMinPixels: 2.4,
            radiusScaleRange: [0.72, 1.15],
            getPosition: (h) => [h.lng, h.lat, 24],
            getRadius: (h) => (h.status === 'diverting' ? 145 : 112),
            getFillColor: (h) =>
              h.status === 'diverting' ? [239, 68, 68, 108] : [249, 115, 22, 88],
            getLineColor: (h) =>
              h.status === 'diverting' ? [252, 165, 165, 245] : [253, 186, 116, 235],
          })
        : null,
  };
}

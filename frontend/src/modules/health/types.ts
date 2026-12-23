export type HealthDistrictFilter = string;

export type HealthApiDistrict = string;

export type HealthFacilityType =
  | 'city_hospital'
  | 'training_hospital'
  | 'state_hospital'
  | 'private_hospital'
  | 'asm'
  | 'pharmacy'
  | (string & {});

export type HealthFacilityStatus = 'normal' | 'busy' | 'critical' | 'diverting';

export interface HealthFacility {
  id: string;
  name: string;
  facility_type: HealthFacilityType;
  district_slug: string;
  neighborhood: string;
  bed_capacity: number;
  er_beds: number;
  icu_beds: number;
  er_occupancy_pct: number;
  icu_occupancy_pct: number;
  er_free_beds: number;
  ambulances_available: number;
  trauma_level: number;
  surge_added_patients: number;
  status: HealthFacilityStatus;
  lng: number;
  lat: number;
}

export interface IsochroneBand {
  minutes: number;
  radius_km: number;
  covered_population: number;
  reachable_hospitals_count: number;
}

export interface NearestHospitalItem {
  hospital_id: string;
  name: string;
  facility_type?: string;
  eta_min: number;
  distance_km: number;
  er_free_beds: number;
  er_occupancy_pct: number;
  priority_rank: number;
  lng: number;
  lat: number;
}

export interface ActiveIsochrone {
  origin_name: string;
  lng: number;
  lat: number;
  district_slug: string;
  traffic_congestion_pct: number;
  bands: IsochroneBand[];
  geojson: GeoJSON.FeatureCollection;
  nearest_hospitals: NearestHospitalItem[];
}

export interface DiversionArc {
  id?: string;
  from_hospital_id: string;
  from_name: string;
  to_hospital_id: string;
  to_name: string;
  diverted_patients: number;
  eta_min: number;
  from_lng: number;
  from_lat: number;
  to_lng: number;
  to_lat: number;
}

export interface HealthSummary {
  total_facilities: number;
  total_hospitals: number;
  total_er_beds: number;
  free_er_beds: number;
  avg_er_occupancy_pct: number;
  avg_icu_occupancy_pct: number;
  diverting_hospitals_count: number;
  critical_hospitals_count?: number;
  avg_ambulance_eta_min: number;
  active_diversions_count: number;
  total_diverted_patients: number;
}

export interface HealthNetworkResponse {
  district: string;
  traffic_speed_factor: number;
  facilities: HealthFacility[];
  active_isochrone: ActiveIsochrone | null;
  diversion_arcs: DiversionArc[];
  summary: HealthSummary;
}

export interface SimulateIsochronePayload {
  lng: number;
  lat: number;
  origin_name?: string;
  district?: HealthApiDistrict;
}

export interface SimulateSurgePayload {
  hospital_id: string;
  added_patients: number;
  district?: HealthApiDistrict;
}

export interface ResetHealthSimPayload {
  district?: HealthApiDistrict;
}

export interface DispatchArcDatum {
  id: string;
  origin_name: string;
  from_lng: number;
  from_lat: number;
  hospital_id: string;
  hospital_name: string;
  to_lng: number;
  to_lat: number;
  eta_min: number;
  distance_km: number;
  er_free_beds: number;
  er_occupancy_pct: number;
  priority_rank: number;
}

export type HealthHoverTarget =
  | { kind: 'health-facility'; facility: HealthFacility }
  | { kind: 'health-isochrone-origin'; isochrone: ActiveIsochrone }
  | { kind: 'health-dispatch-arc'; dispatch: DispatchArcDatum }
  | { kind: 'health-diversion-arc'; diversion: DiversionArc };

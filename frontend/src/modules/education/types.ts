export type EducationDistrictFilter = string;

export type EducationApiDistrict = string;

export type EducationFacilityType =
  | 'primary_school'
  | 'high_school'
  | 'university'
  | 'library'
  | (string & {});

export type PlacementFacilityType = 'primary_school' | 'high_school' | 'library';

export type EducationFacilityStatus = 'optimal' | 'crowded' | 'overloaded';

export type RushHourMode = 'normal' | 'morning_dropoff' | 'afternoon_pickup';

export interface EducationFacility {
  id: string;
  name: string;
  facility_type: EducationFacilityType;
  district_slug: string;
  neighborhood: string;
  student_capacity: number;
  enrolled_students: number;
  classrooms: number;
  students_per_classroom: number;
  shuttle_buses: number;
  occupancy_pct: number;
  relieved_students: number;
  status: EducationFacilityStatus;
  is_planned?: boolean;
  lng: number;
  lat: number;
}

export interface PlacedEducationFacility {
  id: string;
  name: string;
  facility_type: EducationFacilityType;
  district_slug: string;
  neighborhood: string;
  capacity: number;
  walk_radius_m: number;
  covered_population: number;
  covered_students: number;
  relieved_schools_count: number;
  avg_class_size_drop: number;
  lng: number;
  lat: number;
}

export interface ReliefArc {
  id?: string;
  from_school_id: string;
  from_name: string;
  to_placed_id: string;
  to_name: string;
  relieved_students: number;
  old_class_size?: number;
  new_class_size?: number;
  from_lng: number;
  from_lat: number;
  to_lng: number;
  to_lat: number;
}

export interface SchoolTrafficZone {
  facility_id: string;
  name: string;
  district_slug: string;
  neighborhood: string;
  shuttle_buses: number;
  congestion_added_pct: number;
  radius_m: number;
  lng: number;
  lat: number;
}

export interface DistrictEducationStat {
  district_slug: string;
  name: string;
  schools_count: number;
  libraries_count: number;
  avg_class_size: number;
  occupancy_pct: number;
  deficit_score: number;
}

export interface EducationSummary {
  total_facilities: number;
  schools_count: number;
  universities_count: number;
  libraries_count: number;
  total_enrolled_students: number;
  avg_students_per_classroom: number;
  overloaded_schools_count: number;
  placed_facilities_count: number;
  total_relieved_students: number;
  active_shuttle_buses: number;
  school_zone_congestion_added_pct: number;
}

export interface EducationNetworkResponse {
  district: string;
  rush_hour_mode: RushHourMode;
  facilities: EducationFacility[];
  placed_facilities: PlacedEducationFacility[];
  coverage_geojson: GeoJSON.FeatureCollection;
  relief_arcs: ReliefArc[];
  school_traffic_zones: SchoolTrafficZone[];
  district_stats: DistrictEducationStat[];
  summary: EducationSummary;
}

export interface SimulatePlaceFacilityPayload {
  lng: number;
  lat: number;
  facility_type: PlacementFacilityType;
  name?: string;
  capacity?: number;
  district?: EducationApiDistrict;
}

export interface SimulateRushHourPayload {
  mode: RushHourMode;
  district?: EducationApiDistrict;
}

export interface ResetEducationSimPayload {
  district?: EducationApiDistrict;
}

export type EducationHoverTarget =
  | { kind: 'education-facility'; facility: EducationFacility; placed?: PlacedEducationFacility }
  | { kind: 'education-relief-arc'; arc: ReliefArc }
  | { kind: 'education-shuttle-zone'; zone: SchoolTrafficZone };

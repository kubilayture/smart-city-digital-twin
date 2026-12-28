export interface FaultPreset {
  id: string;
  name: string;
  short_label: string;
  description: string;
  lng: number;
  lat: number;
  default_magnitude: number;
  default_depth_km: number;
  length_km?: number;
}

export interface EarthquakeDistrictImpact {
  district_slug: string;
  name: string;
  lng: number;
  lat: number;
  population: number;
  distance_km: number;
  soil_amplification: number;
  pga_g: number;
  mmi: number;
  mmi_roman: string;
  intensity_label: string;
  severity: string;
  hex: string;
  heavy_damaged_buildings: number;
  moderate_damaged_buildings: number;
  displaced_population: number;
  debris_blockage_prob: number;
  estimated_er_patients: number;
}

export interface AssemblyAreaResult {
  id: string;
  name: string;
  district_slug: string;
  lng: number;
  lat: number;
  capacity_people: number;
  area_m2: number;
  assigned_people: number;
  occupancy_pct: number;
  deficit_people: number;
  status: 'available' | 'busy' | 'overloaded';
  source_districts: string[];
}

export interface EarthquakeStatusResponse {
  city: string;
  active: boolean;
  presets: FaultPreset[];
  event: {
    scenario_id?: string | null;
    scenario_name: string;
    magnitude: number;
    depth_km: number;
    lng: number;
    lat: number;
    couple_infrastructure: boolean;
    coupled_actions: string[];
    simulated_at: string;
  } | null;
  wave_rings: { label: string; radius_m: number; color: [number, number, number] }[];
  district_impacts: EarthquakeDistrictImpact[];
  assembly_areas: AssemblyAreaResult[];
  summary: {
    max_mmi: number;
    max_mmi_roman: string;
    max_pga_g: number;
    heavy_damaged_buildings: number;
    moderate_damaged_buildings: number;
    displaced_population: number;
    estimated_er_patients: number;
    high_debris_districts: number;
    total_assembly_capacity: number;
    assembly_deficit_people: number;
    overloaded_assembly_count: number;
  };
}

export interface FloodBasinResult {
  id: string;
  name: string;
  district_slug: string;
  basin_type: string;
  lng: number;
  lat: number;
  radius_m: number;
  drainage_cap_mmh: number;
  curve_number: number;
  impervious_pct: number;
  total_rain_mm: number;
  runoff_mm: number;
  excess_runoff_mm: number;
  water_depth_m: number;
  road_closed: boolean;
  substation_at_risk: boolean;
  affected_population: number;
  severity: string;
  status_label: string;
  hex: string;
}

export interface FloodStatusResponse {
  city: string;
  active: boolean;
  event: {
    rain_mm_per_hour: number;
    duration_hours: number;
    total_rain_mm: number;
    source_label: string;
    couple_infrastructure: boolean;
    coupled_actions: string[];
    simulated_at: string;
  } | null;
  basins: FloodBasinResult[];
  summary: {
    total_basins: number;
    flooded_basins_count: number;
    closed_underpasses_count: number;
    substation_risk_count: number;
    max_water_depth_m: number;
    affected_population: number;
    total_rain_mm: number;
  };
}

export interface BudgetProjectItem {
  id: string;
  domain: string;
  domain_label: string;
  title: string;
  action_detail: string;
  district_slug: string;
  lng: number;
  lat: number;
  cost_m_tl: number;
  protected_population: number;
  risk_reduction_pts: number;
  roi_score: number;
  selected: boolean;
}

export interface BudgetOptimizeResponse {
  city: string;
  budget_m_tl: number;
  focus: string;
  selected_projects: BudgetProjectItem[];
  alternative_projects: BudgetProjectItem[];
  before_scores: Record<string, number>;
  after_scores: Record<string, number>;
  summary: {
    selected_count: number;
    budget_used_m_tl: number;
    budget_remaining_m_tl: number;
    total_protected_population: number;
    before_overall_risk: number;
    after_overall_risk: number;
    risk_drop_pts: number;
    people_per_m_tl: number;
  };
}

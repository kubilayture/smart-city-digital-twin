import type { Feature, FeatureCollection, Geometry } from 'geojson';

export type ModuleId =
  | 'overview'
  | 'water'
  | 'traffic'
  | 'energy'
  | 'health'
  | 'education'
  | 'crisis';

export type DomainKey = 'water' | 'traffic' | 'energy' | 'health' | 'education';

export type PilotSlug = string;

export type CameraPresetId = string;

export interface CityCameraManifest {
  lng: number;
  lat: number;
  zoom: number;
  pitch: number;
  bearing: number;
  duration?: number;
}

export interface CityPilotManifest {
  slug: string;
  name: string;
  camera: CityCameraManifest;
  default_water_demo_label?: string;
  default_traffic_demo_label?: string;
  default_energy_demo_label?: string;
}

export interface SkylineLandmark {
  name: string;
  lng: number;
  lat: number;
  height?: number;
  height_m?: number;
  radius?: number;
  radius_m?: number;
  span_m?: number;
  bearing?: number;
  color?: [number, number, number];
  landmark?: boolean;
  iconic?: boolean;
  archetype?: string;
}

export interface CityDemoIncidentPreset {
  id: string;
  label: string;
  district_slug: string;
  origin_name: string;
  lng: number;
  lat: number;
}

export interface CityDemoDeficitPreset {
  id: string;
  label: string;
  district_slug: string;
  neighborhood: string;
  default_name_prefix: string;
  lng: number;
  lat: number;
}

export interface CityDemoPresets {
  health_incidents?: CityDemoIncidentPreset[];
  education_deficits?: CityDemoDeficitPreset[];
  energy_base_mw?: number;
  energy_load_presets?: Array<{ value: number; label: string }>;
  [key: string]: unknown;
}

export interface CityManifest {
  slug: string;
  name: string;
  plate_code: string;
  region: string;
  population: number;
  districts_count?: number;
  camera: CityCameraManifest;
  bbox: number[];
  branding: {
    title: string;
    subtitle: string;
    water_agency?: string;
    transit_agency?: string;
    energy_agency?: string;
    health_agency?: string;
    education_agency?: string;
  };
  pilots: CityPilotManifest[];
  pilot_slugs: string[];
  open_data: {
    portal_name: string;
    portal_type: string;
    base_url?: string | null;
  };
  weather_coords?: { lat: number; lng: number };
  landmarks?: SkylineLandmark[];
  demo_presets?: CityDemoPresets;
  enabled: boolean;
}

export interface CitiesResponse {
  default_city: string;
  count: number;
  cities: CityManifest[];
}

export interface CameraTarget {
  lng: number;
  lat: number;
  zoom: number;
  pitch: number;
  bearing: number;
  duration?: number;
  presetId?: CameraPresetId | 'custom';
}

export interface ModuleKpi {
  label: string;
  primary_metric: number;
  unit: string;
  secondary: string;
  status: 'normal' | 'warning' | 'critical' | 'optimal' | string;
  trend: number | string;
}

export interface OverviewKpisResponse {
  timestamp: string;
  city: string;
  city_slug?: string;
  active_scenario?: string | { id: string; name: string; domain?: string } | null;
  modules: Record<DomainKey, ModuleKpi>;
  totals: {
    districts: number;
    pilot_districts: number;
    active_alerts: number;
  };
}

export interface DistrictMetrics {
  water_usage_m3: number;
  traffic_index: number;
  energy_mw: number;
  hospital_count: number;
  school_count: number;
}

export interface DistrictProperties {
  id: number | string;
  slug: string;
  name: string;
  side: string;
  population: number;
  area_km2: number;
  is_pilot: boolean;
  center: [number, number];
  metrics: DistrictMetrics;
}

export type DistrictFeature = Feature<Geometry, DistrictProperties>;
export type DistrictFeatureCollection = FeatureCollection<Geometry, DistrictProperties>;

export interface PilotNeighborhoodProperties {
  id?: number | string;
  name?: string;
  mahalle?: string;
  district_slug?: string;
  population?: number;
  [key: string]: unknown;
}

export type PilotFeatureCollection = FeatureCollection<Geometry, PilotNeighborhoodProperties>;

export interface TelemetryPoint {
  time: string;
  domain: string;
  entity_id?: string;
  metric?: string;
  value: number;
}

export type AlertSeverity = 'critical' | 'warning' | 'info';

export interface AlertItem {
  id: string | number;
  city?: string;
  title: string;
  message: string;
  domain: string;
  severity: AlertSeverity;
  source?: 'real_feed' | 'simulation' | string;
  event_coords?: [number, number] | null;
  district?: string;
  affected_summary?: Record<string, unknown>;
  created_at: string;
  acknowledged: boolean;
  acknowledged_at?: string | null;
}

export interface ScenarioItem {
  id: string | number;
  city?: string;
  name: string;
  description?: string;
  domain?: string;
  actions?: unknown[];
  parameters?: Record<string, unknown>;
  result_summary?: Record<string, unknown>;
  created_at?: string;
  is_active?: boolean;
}

export interface CreateScenarioPayload {
  name: string;
  description?: string;
  domain?: string;
  parameters?: Record<string, unknown>;
}

export interface IbbStatusResponse {
  status: string;
  connected?: boolean;
  last_sync?: string | null;
  datasets_count?: number;
  active_feeds?: number;
  source?: string;
  message?: string;
}

export interface ToastNotification {
  id: string;
  title: string;
  message: string;
  severity: AlertSeverity;
  domain?: string;
  createdAt: number;
}

export type WsStatus = 'connecting' | 'connected' | 'disconnected';

export interface LiveWeatherResponse {
  city: string;
  city_name: string;
  source: string;
  is_live: boolean;
  observed_at: string;
  temperature_c: number;
  apparent_c: number;
  humidity_pct: number;
  wind_kmh: number;
  precipitation_mm: number;
  solar_radiation_wm2: number;
  weather_code: number;
  weather_label_tr: string;
  infra_coupling?: {
    recommended_energy_multiplier: number;
    wind_output_pct: number;
    solar_output_pct: number;
    dam_inflow_status: string;
    stress_note: string;
  };
}

export interface LiveSeismicEvent {
  id: string;
  magnitude: number;
  depth_km: number;
  place: string;
  time: string;
  lng: number;
  lat: number;
  distance_km: number;
  severity: 'info' | 'warning' | 'critical' | string;
}

export interface LiveSeismicResponse {
  city: string;
  city_name: string;
  source: string;
  is_live: boolean;
  fetched_at: string;
  count: number;
  max_magnitude: number;
  events: LiveSeismicEvent[];
}

export interface LiveAirQualityResponse {
  city: string;
  city_name: string;
  source: string;
  is_live: boolean;
  observed_at: string;
  european_aqi: number;
  category_tr: string;
  tone: 'emerald' | 'amber' | 'rose' | string;
  pm2_5: number;
  pm10: number;
  nitrogen_dioxide: number;
  ozone: number;
  advisory_tr: string;
}

export interface LiveHydrologyResponse {
  city: string;
  city_name: string;
  basin_label: string;
  source: string;
  is_live: boolean;
  past_7d_rain_mm: number;
  next_7d_rain_mm: number;
  total_14d_et0_mm: number;
  net_balance_mm: number;
  outlook_tr: string;
  days: {
    date: string;
    precipitation_mm: number;
    et0_mm: number;
    is_forecast: boolean;
  }[];
}

export interface TimelineFrame {
  index: number;
  time: string;
  hour_label: string;
  date_label: string;
  metrics: {
    water_dam_pct: number;
    traffic_index: number;
    traffic_speed_kmh: number;
    energy_mw: number;
    health_er_pct: number;
    education_active_pct: number;
  };
  domain_scales: Record<string, number>;
}

export interface TelemetryTimelineResponse {
  city: string;
  city_name: string;
  hours: number;
  count: number;
  frames: TimelineFrame[];
}

export interface CopilotBriefingCard {
  title: string;
  value: string;
  detail: string;
  tone: 'cyan' | 'emerald' | 'amber' | 'rose' | 'purple' | string;
}

export interface CopilotCommandResponse {
  city: string;
  intent: string;
  reply: string;
  actions_executed: string[];
  focus_module: ModuleId | null;
  focus_camera: CameraTarget | null;
  briefing_cards: CopilotBriefingCard[];
  markdown_report: string | null;
  suggested_prompts: string[];
  timestamp: string;
}

export interface CopilotSuggestionsResponse {
  city: string;
  city_name: string;
  suggestions: string[];
}

export interface SimStatePayload {
  active?: boolean;
  scenario_id?: string | number | null;
  scenario_name?: string | null;
  domain?: string;
  step?: number;
  updated_at?: string;
  metrics?: Record<string, unknown>;
  [key: string]: unknown;
}

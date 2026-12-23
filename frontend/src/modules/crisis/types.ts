import type { DomainKey } from '../../types';

export type CrisisRiskLevel = 'normal' | 'elevated' | 'high' | 'critical';

export type CrisisSeverity = 'low' | 'medium' | 'high' | 'critical' | string;

export interface CascadeCamera {
  lng: number;
  lat: number;
  zoom: number;
  pitch: number;
  bearing: number;
}

export interface CascadePreset {
  id: string;
  name: string;
  short_title: string;
  description: string;
  severity: 'high' | 'critical' | string;
  district_focus: 'besiktas' | 'kadikoy' | 'fatih' | 'istanbul' | string;
  camera: CascadeCamera;
  domains_involved: string[];
}

export interface CascadePresetsResponse {
  presets: CascadePreset[];
}

export interface CascadeActivePreset {
  id: string;
  name: string;
  short_title?: string;
  description: string;
  severity: string;
  district_focus: string;
  camera?: CascadeCamera;
}

export interface DomainImpact {
  domain: DomainKey | string;
  label: string;
  risk_score: number; // 0..100
  status: CrisisRiskLevel | string;
  headline: string;
  primary_metric: string;
  affected_count: number;
}

export interface CascadeLink {
  id: string;
  step_order: number;
  time_offset_min: number;
  from_domain: string;
  to_domain: string;
  from_label: string;
  to_label: string;
  description: string;
  severity: CrisisSeverity;
  from_lng: number;
  from_lat: number;
  to_lng: number;
  to_lat: number;
}

export interface CascadeTimelineStep {
  step: number;
  time_label: string;
  domain: string;
  title: string;
  detail: string;
  severity: CrisisSeverity;
  lng: number;
  lat: number;
}

export interface AffectedHotspot {
  id: string;
  domain: string;
  label: string;
  detail: string;
  severity: CrisisSeverity;
  radius_m: number;
  lng: number;
  lat: number;
}

export interface CascadeTotals {
  total_affected_population: number;
  affected_hospitals: number;
  affected_schools: number;
  closed_valves: number;
  blocked_roads: number;
  faulted_substations: number;
  diverted_patients: number;
  total_shed_mw: number;
  diverted_vehicles_vph: number;
  active_shuttle_buses: number;
}

export interface CascadeStatusResponse {
  active_preset: CascadeActivePreset | null;
  overall_risk_score: number; // 0..100
  risk_level: CrisisRiskLevel;
  domain_impacts: Record<DomainKey, DomainImpact>;
  cascade_links: CascadeLink[];
  timeline: CascadeTimelineStep[];
  affected_hotspots: AffectedHotspot[];
  totals: CascadeTotals;
  timestamp: string;
}

export interface ScenarioCompareRef {
  id: string;
  name: string;
  domain: string;
  created_at?: string;
}

export interface ScenarioCompareMetric {
  key: string;
  label: string;
  unit: string;
  value_a: number;
  value_b: number;
  delta: number;
  better_direction?: 'lower' | 'higher';
}

export interface ScenarioCompareResponse {
  scenario_a: ScenarioCompareRef;
  scenario_b: ScenarioCompareRef;
  metrics: ScenarioCompareMetric[];
}

export type CrisisHoverTarget =
  | {
      kind: 'crisis-hotspot';
      hotspot: AffectedHotspot;
    }
  | {
      kind: 'crisis-cascade-arc';
      link: CascadeLink;
    };

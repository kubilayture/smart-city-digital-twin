import type { FeatureCollection } from 'geojson';

export type WaterDistrictFilter = string;

export interface DamItem {
  id: string;
  name: string;
  side: string;
  fill_pct: number;
  capacity_mcm: number;
  current_mcm: number;
  daily_supply_m3: number;
  status: string;
  lng: number;
  lat: number;
}

export interface WaterDamsResponse {
  weighted_fill_pct: number;
  total_capacity_mcm: number;
  current_volume_mcm: number;
  daily_supply_m3: number;
  dams: DamItem[];
}

export type WaterNodeType =
  | 'reservoir'
  | 'pump'
  | 'main_valve'
  | 'zone_valve'
  | 'junction';

export type WaterNodeStatus =
  | 'normal'
  | 'closed'
  | 'throttled'
  | 'no_water'
  | 'low_pressure';

export interface WaterNode {
  id: string;
  name: string;
  node_type: WaterNodeType;
  district_slug: string;
  neighborhood: string;
  open_ratio: number;
  pressure_bar: number;
  status: WaterNodeStatus;
  lng: number;
  lat: number;
  properties: Record<string, unknown>;
}

export type WaterEdgeType = 'transmission' | 'distribution' | 'street_feeder';

export type WaterEdgeStatus = 'normal' | 'low_pressure' | 'no_water' | 'burst';

export interface WaterEdge {
  id: string;
  name: string;
  street_name: string;
  edge_type: WaterEdgeType;
  diameter_mm: number;
  source_node_id: string;
  target_node_id: string;
  district_slug: string;
  neighborhood: string;
  flow_ls: number;
  base_flow_ls: number;
  pressure_bar: number;
  status: WaterEdgeStatus;
  coordinates: [number, number][];
}

export interface WaterNetworkSummary {
  total_nodes: number;
  total_pipes: number;
  total_valves: number;
  closed_valves: number;
  throttled_valves: number;
  burst_pipes: number;
  affected_pipes: number;
  affected_neighborhoods_count: number;
  affected_streets_count: number;
  affected_population: number;
  affected_hospitals_count: number;
  affected_schools_count: number;
  avg_pressure_bar: number;
  flow_loss_ls: number;
}

export interface AffectedNeighborhood {
  name: string;
  district_slug: string;
  impact_level: 'no_water' | 'low_pressure';
  affected_population: number;
  pressure_bar: number;
  affected_streets: string[];
}

export interface AffectedStreet {
  street_name: string;
  district_slug: string;
  neighborhood: string;
  status: string;
  pressure_bar: number;
  diameter_mm: number;
}

export interface AffectedFacility {
  id: string;
  name: string;
  facility_type: string;
  domain: string;
  district_slug: string;
  neighborhood: string;
  impact_level: 'no_water' | 'low_pressure';
  lng: number;
  lat: number;
}

export interface WaterNetworkResponse {
  district: string;
  nodes: WaterNode[];
  edges: WaterEdge[];
  summary: WaterNetworkSummary;
  affected_neighborhoods: AffectedNeighborhood[];
  affected_neighborhood_geojson: FeatureCollection;
  affected_streets: AffectedStreet[];
  affected_facilities: AffectedFacility[];
}

export interface SimulateValvePayload {
  valve_id: string;
  open_ratio: number;
  district?: WaterDistrictFilter;
}

export interface SimulateBurstPayload {
  edge_id: string;
  active: boolean;
  district?: WaterDistrictFilter;
}

export interface ResetWaterSimPayload {
  district?: WaterDistrictFilter;
}

export type WaterHoverTarget =
  | { kind: 'dam'; dam: DamItem }
  | { kind: 'valve'; node: WaterNode }
  | { kind: 'pipe'; edge: WaterEdge }
  | { kind: 'facility'; facility: AffectedFacility };

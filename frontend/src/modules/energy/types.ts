export type EnergyDistrictFilter = string;

export type EnergyNodeType = 'main_substation' | 'transformer';

export type EnergyNodeStatus =
  | 'normal'
  | 'fault'
  | 'blackout'
  | 'overload'
  | 'backup_powered';

export type EnergyEdgeType = 'hv_line' | 'mv_feeder' | 'backup_tie';

export type EnergyEdgeStatus =
  | 'normal'
  | 'overload'
  | 'de_energized'
  | 'backup_transfer'
  | 'standby';

export type EnergyNeighborhoodImpactLevel =
  | 'blackout'
  | 'overload'
  | 'backup_powered';

export type EnergyFacilityImpactLevel =
  | 'blackout'
  | 'overload'
  | 'backup_powered'
  | 'fault';

export interface GenerationMixItem {
  name: string;
  share_pct: number;
  mw: number;
  color: string;
}

export interface EnergyNode {
  id: string;
  name: string;
  node_type: EnergyNodeType;
  district_slug: string;
  neighborhood: string;
  voltage_kv: number;
  capacity_mva: number;
  base_load_mw: number;
  current_load_mw: number;
  utilization_pct: number;
  served_customers: number;
  status: EnergyNodeStatus;
  lng: number;
  lat: number;
}

export interface EnergyEdge {
  id: string;
  name: string;
  edge_type: EnergyEdgeType;
  voltage_kv: number;
  source_node_id: string;
  target_node_id: string;
  district_slug: string;
  neighborhood: string;
  capacity_mw: number;
  current_load_mw: number;
  status: EnergyEdgeStatus;
  coordinates: [number, number][];
}

export interface LoadTransferItem {
  from_node_id: string;
  from_name: string;
  to_node_id: string;
  to_name: string;
  transferred_mw: number;
  backup_utilization_pct: number;
  coordinates: [number, number][];
}

export interface AffectedEnergyNeighborhood {
  name: string;
  district_slug: string;
  impact_level: EnergyNeighborhoodImpactLevel;
  affected_population: number;
  shed_mw: number;
  lng: number;
  lat: number;
}

export interface AffectedEnergyFacility {
  id: string;
  name: string;
  facility_type: string;
  domain: string;
  district_slug: string;
  neighborhood: string;
  impact_level: EnergyFacilityImpactLevel;
  generator_active: boolean;
  lng: number;
  lat: number;
}

export interface EnergySummary {
  total_nodes: number;
  total_substations: number;
  total_transformers: number;
  faulted_count: number;
  overloaded_count: number;
  blackout_neighborhoods_count: number;
  backup_powered_count: number;
  affected_population: number;
  shed_mw: number;
  total_load_mw: number;
  total_capacity_mw: number;
  avg_utilization_pct: number;
  affected_hospitals_count: number;
  affected_schools_count: number;
  active_transfers_count: number;
}

export interface EnergyNetworkResponse {
  district: string;
  load_multiplier: number;
  auto_load_transfer: boolean;
  generation_mix: GenerationMixItem[];
  nodes: EnergyNode[];
  edges: EnergyEdge[];
  load_transfers: LoadTransferItem[];
  affected_neighborhoods: AffectedEnergyNeighborhood[];
  affected_neighborhood_geojson: GeoJSON.FeatureCollection;
  affected_facilities: AffectedEnergyFacility[];
  summary: EnergySummary;
}

export interface SimulateEnergyFaultPayload {
  node_id: string;
  faulted: boolean;
  district?: EnergyDistrictFilter;
}

export interface SimulateEnergyPeakLoadPayload {
  load_multiplier: number;
  auto_load_transfer?: boolean;
  district?: EnergyDistrictFilter;
}

export interface ResetEnergySimPayload {
  district?: EnergyDistrictFilter;
}

export type EnergyHoverTarget =
  | { kind: 'energy-node'; node: EnergyNode }
  | { kind: 'energy-edge'; edge: EnergyEdge }
  | { kind: 'energy-transfer'; transfer: LoadTransferItem }
  | { kind: 'energy-facility'; facility: AffectedEnergyFacility };

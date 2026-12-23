export type TrafficDistrictFilter = string;

export type TrafficRoadClass = 'highway' | 'arterial' | 'collector' | 'local';

export type TrafficIncidentType = 'roadwork' | 'closure' | 'accident';

export type TrafficIncidentAction = TrafficIncidentType | 'clear';

export type TrafficEdgeStatus =
  | 'free'
  | 'moderate'
  | 'congested'
  | 'gridlock'
  | 'closed'
  | 'roadwork'
  | 'accident';

export type TransitMode = 'metro' | 'metrobus' | 'marmaray' | 'tram' | 'ferry';

export interface TrafficNode {
  id: string;
  name: string;
  node_type: string;
  district_slug: string;
  neighborhood: string;
  lng: number;
  lat: number;
}

export interface TrafficEdge {
  id: string;
  name: string;
  road_name: string;
  road_class: TrafficRoadClass;
  lanes: number;
  source_node_id: string;
  target_node_id: string;
  district_slug: string;
  neighborhood: string;
  length_km: number;
  capacity_vph: number;
  base_flow_vph: number;
  current_flow_vph: number;
  diverted_added_vph: number;
  vc_ratio: number;
  free_flow_speed_kmh: number;
  current_speed_kmh: number;
  delay_min: number;
  incident_type: TrafficIncidentType | null;
  status: TrafficEdgeStatus;
  coordinates: [number, number][];
}

export interface TransitLine {
  id: string;
  code: string;
  name: string;
  mode: TransitMode;
  color: string;
  daily_riders: number;
  coordinates: [number, number][];
}

export interface ActiveTrafficIncident {
  edge_id: string;
  road_name: string;
  district_slug: string;
  neighborhood: string;
  incident_type: TrafficIncidentType;
  capacity_factor: number;
  displaced_vph: number;
  lng: number;
  lat: number;
}

export interface DiversionRoute {
  incident_edge_id: string;
  incident_road_name: string;
  route_rank: number;
  diverted_vph: number;
  extra_delay_min: number;
  streets: string[];
  coordinates: [number, number][];
}

export interface GridlockedStreet {
  edge_id: string;
  road_name: string;
  district_slug: string;
  neighborhood: string;
  vc_ratio: number;
  current_speed_kmh: number;
  diverted_added_vph: number;
  delay_min: number;
  lng: number;
  lat: number;
}

export interface TrafficSummary {
  total_roads: number;
  active_incidents_count: number;
  gridlocked_roads_count: number;
  congested_roads_count: number;
  diverted_vehicles_vph: number;
  avg_speed_kmh: number;
  baseline_avg_speed_kmh: number;
  congestion_index: number;
  total_delay_vehicle_hours: number;
  affected_neighborhoods_count: number;
}

export interface TrafficNetworkResponse {
  district: string;
  demand_multiplier: number;
  nodes: TrafficNode[];
  edges: TrafficEdge[];
  transit_lines: TransitLine[];
  active_incidents: ActiveTrafficIncident[];
  diversion_routes: DiversionRoute[];
  gridlocked_streets: GridlockedStreet[];
  summary: TrafficSummary;
}

export interface SimulateIncidentPayload {
  edge_id: string;
  incident_type: TrafficIncidentAction;
  capacity_factor?: number;
  district?: TrafficDistrictFilter;
}

export interface SimulateDemandPayload {
  demand_multiplier: number;
  district?: TrafficDistrictFilter;
}

export interface ResetTrafficSimPayload {
  district?: TrafficDistrictFilter;
}

export type TrafficHoverTarget =
  | { kind: 'traffic-road'; edge: TrafficEdge }
  | { kind: 'transit-line'; line: TransitLine }
  | { kind: 'traffic-incident'; incident: ActiveTrafficIncident }
  | { kind: 'traffic-gridlock'; street: GridlockedStreet };

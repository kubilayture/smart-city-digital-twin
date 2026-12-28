import { buildNetworkQueryString, requestJson } from '../../lib/httpClient';
import type {
  ResetTrafficSimPayload,
  SimulateDemandPayload,
  SimulateIncidentPayload,
  TrafficDistrictFilter,
  TrafficNetworkResponse,
} from './types';

export const fetchTrafficNetwork = (
  district: TrafficDistrictFilter = 'all',
  lod: 0 | 1 | 2 = 2,
  bbox?: string | null,
): Promise<TrafficNetworkResponse> =>
  requestJson<TrafficNetworkResponse>(
    `/traffic/network?${buildNetworkQueryString(district, lod, bbox)}`,
    undefined,
    'Traffic API',
  );

export const simulateTrafficIncident = (
  payload: SimulateIncidentPayload,
): Promise<TrafficNetworkResponse> =>
  requestJson<TrafficNetworkResponse>(
    '/traffic/simulate/incident',
    { method: 'POST', body: JSON.stringify(payload) },
    'Traffic API',
  );

export const simulateTrafficDemand = (
  payload: SimulateDemandPayload,
): Promise<TrafficNetworkResponse> =>
  requestJson<TrafficNetworkResponse>(
    '/traffic/simulate/demand',
    { method: 'POST', body: JSON.stringify(payload) },
    'Traffic API',
  );

export const resetTrafficSimulation = (
  payload: ResetTrafficSimPayload = { district: 'all' },
): Promise<TrafficNetworkResponse> =>
  requestJson<TrafficNetworkResponse>(
    '/traffic/simulate/reset',
    { method: 'POST', body: JSON.stringify(payload) },
    'Traffic API',
  );

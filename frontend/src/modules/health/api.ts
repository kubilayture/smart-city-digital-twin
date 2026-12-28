import { buildNetworkQueryString, requestJson } from '../../lib/httpClient';
import type {
  HealthApiDistrict,
  HealthNetworkResponse,
  ResetHealthSimPayload,
  SimulateIsochronePayload,
  SimulateSurgePayload,
} from './types';

export const fetchHealthNetwork = (
  district: HealthApiDistrict = 'all',
  lod: 0 | 1 | 2 = 2,
  bbox?: string | null,
): Promise<HealthNetworkResponse> =>
  requestJson<HealthNetworkResponse>(
    `/health/network?${buildNetworkQueryString(district, lod, bbox)}`,
    undefined,
    'Health API',
  );

export const simulateHealthIsochrone = (
  payload: SimulateIsochronePayload,
): Promise<HealthNetworkResponse> =>
  requestJson<HealthNetworkResponse>(
    '/health/simulate/isochrone',
    { method: 'POST', body: JSON.stringify(payload) },
    'Health API',
  );

export const simulateHealthSurge = (
  payload: SimulateSurgePayload,
): Promise<HealthNetworkResponse> =>
  requestJson<HealthNetworkResponse>(
    '/health/simulate/surge',
    { method: 'POST', body: JSON.stringify(payload) },
    'Health API',
  );

export const resetHealthSimulation = (
  payload: ResetHealthSimPayload = { district: 'all' },
): Promise<HealthNetworkResponse> =>
  requestJson<HealthNetworkResponse>(
    '/health/simulate/reset',
    { method: 'POST', body: JSON.stringify(payload) },
    'Health API',
  );

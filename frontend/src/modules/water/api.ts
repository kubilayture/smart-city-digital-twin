import { buildNetworkQueryString, requestJson } from '../../lib/httpClient';
import type {
  ResetWaterSimPayload,
  SimulateBurstPayload,
  SimulateValvePayload,
  WaterDamsResponse,
  WaterDistrictFilter,
  WaterNetworkResponse,
} from './types';

export const fetchWaterDams = (): Promise<WaterDamsResponse> =>
  requestJson<WaterDamsResponse>('/water/dams', undefined, 'Water API');

export const fetchWaterNetwork = (
  district: WaterDistrictFilter = 'all',
  lod: 0 | 1 | 2 = 2,
  bbox?: string | null,
): Promise<WaterNetworkResponse> =>
  requestJson<WaterNetworkResponse>(
    `/water/network?${buildNetworkQueryString(district, lod, bbox)}`,
    undefined,
    'Water API',
  );

export const simulateWaterValve = (payload: SimulateValvePayload): Promise<WaterNetworkResponse> =>
  requestJson<WaterNetworkResponse>(
    '/water/simulate/valve',
    { method: 'POST', body: JSON.stringify(payload) },
    'Water API',
  );

export const simulateWaterBurst = (payload: SimulateBurstPayload): Promise<WaterNetworkResponse> =>
  requestJson<WaterNetworkResponse>(
    '/water/simulate/burst',
    { method: 'POST', body: JSON.stringify(payload) },
    'Water API',
  );

export const resetWaterSimulation = (
  payload: ResetWaterSimPayload = { district: 'all' },
): Promise<WaterNetworkResponse> =>
  requestJson<WaterNetworkResponse>(
    '/water/simulate/reset',
    { method: 'POST', body: JSON.stringify(payload) },
    'Water API',
  );

import { buildNetworkQueryString, requestJson } from '../../lib/httpClient';
import type {
  EnergyDistrictFilter,
  EnergyNetworkResponse,
  ResetEnergySimPayload,
  SimulateEnergyFaultPayload,
  SimulateEnergyPeakLoadPayload,
} from './types';

export const fetchEnergyNetwork = (
  district: EnergyDistrictFilter = 'all',
  lod: 0 | 1 | 2 = 2,
  bbox?: string | null,
): Promise<EnergyNetworkResponse> =>
  requestJson<EnergyNetworkResponse>(
    `/energy/network?${buildNetworkQueryString(district, lod, bbox)}`,
    undefined,
    'Energy API',
  );

export const simulateEnergyFault = (
  payload: SimulateEnergyFaultPayload,
): Promise<EnergyNetworkResponse> =>
  requestJson<EnergyNetworkResponse>(
    '/energy/simulate/fault',
    { method: 'POST', body: JSON.stringify(payload) },
    'Energy API',
  );

export const simulateEnergyPeakLoad = (
  payload: SimulateEnergyPeakLoadPayload,
): Promise<EnergyNetworkResponse> =>
  requestJson<EnergyNetworkResponse>(
    '/energy/simulate/peak-load',
    { method: 'POST', body: JSON.stringify(payload) },
    'Energy API',
  );

export const resetEnergySimulation = (
  payload: ResetEnergySimPayload = { district: 'all' },
): Promise<EnergyNetworkResponse> =>
  requestJson<EnergyNetworkResponse>(
    '/energy/simulate/reset',
    { method: 'POST', body: JSON.stringify(payload) },
    'Energy API',
  );

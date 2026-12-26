import { API_BASE, withActiveCity } from '../../lib/api';
import type {
  EnergyDistrictFilter,
  EnergyNetworkResponse,
  ResetEnergySimPayload,
  SimulateEnergyFaultPayload,
  SimulateEnergyPeakLoadPayload,
} from './types';

async function requestEnergyJson<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${withActiveCity(path)}`, {
    headers: {
      'Content-Type': 'application/json',
      ...(init?.headers ?? {}),
    },
    ...init,
  });

  if (!res.ok) {
    const text = await res.text().catch(() => '');
    throw new Error(`Energy API ${res.status} (${path}): ${text || res.statusText}`);
  }

  return (await res.json()) as T;
}

export async function fetchEnergyNetwork(
  district: EnergyDistrictFilter = 'all',
  lod: 0 | 1 | 2 = 2,
  bbox?: string | null,
): Promise<EnergyNetworkResponse> {
  const params = new URLSearchParams({
    district,
    lod: String(lod),
  });
  if (bbox) {
    params.set('bbox', bbox);
  }
  return requestEnergyJson<EnergyNetworkResponse>(
    `/energy/network?${params.toString()}`,
  );
}

export async function simulateEnergyFault(
  payload: SimulateEnergyFaultPayload,
): Promise<EnergyNetworkResponse> {
  return requestEnergyJson<EnergyNetworkResponse>('/energy/simulate/fault', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function simulateEnergyPeakLoad(
  payload: SimulateEnergyPeakLoadPayload,
): Promise<EnergyNetworkResponse> {
  return requestEnergyJson<EnergyNetworkResponse>('/energy/simulate/peak-load', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function resetEnergySimulation(
  payload: ResetEnergySimPayload = { district: 'all' },
): Promise<EnergyNetworkResponse> {
  return requestEnergyJson<EnergyNetworkResponse>('/energy/simulate/reset', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

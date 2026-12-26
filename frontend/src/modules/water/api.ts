import { API_BASE, withActiveCity } from '../../lib/api';
import type {
  ResetWaterSimPayload,
  SimulateBurstPayload,
  SimulateValvePayload,
  WaterDamsResponse,
  WaterDistrictFilter,
  WaterNetworkResponse,
} from './types';

async function requestWaterJson<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${withActiveCity(path)}`, {
    headers: {
      'Content-Type': 'application/json',
      ...(init?.headers ?? {}),
    },
    ...init,
  });

  if (!res.ok) {
    const text = await res.text().catch(() => '');
    throw new Error(`Water API ${res.status} (${path}): ${text || res.statusText}`);
  }

  return (await res.json()) as T;
}

export async function fetchWaterDams(): Promise<WaterDamsResponse> {
  return requestWaterJson<WaterDamsResponse>('/water/dams');
}

export async function fetchWaterNetwork(
  district: WaterDistrictFilter = 'all',
  lod: 0 | 1 | 2 = 2,
  bbox?: string | null,
): Promise<WaterNetworkResponse> {
  const params = new URLSearchParams({
    district,
    lod: String(lod),
  });
  if (bbox) {
    params.set('bbox', bbox);
  }
  return requestWaterJson<WaterNetworkResponse>(
    `/water/network?${params.toString()}`,
  );
}

export async function simulateWaterValve(
  payload: SimulateValvePayload,
): Promise<WaterNetworkResponse> {
  return requestWaterJson<WaterNetworkResponse>('/water/simulate/valve', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function simulateWaterBurst(
  payload: SimulateBurstPayload,
): Promise<WaterNetworkResponse> {
  return requestWaterJson<WaterNetworkResponse>('/water/simulate/burst', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function resetWaterSimulation(
  payload: ResetWaterSimPayload = { district: 'all' },
): Promise<WaterNetworkResponse> {
  return requestWaterJson<WaterNetworkResponse>('/water/simulate/reset', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

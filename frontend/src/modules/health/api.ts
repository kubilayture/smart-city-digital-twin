import { API_BASE, withActiveCity } from '../../lib/api';
import type {
  HealthApiDistrict,
  HealthNetworkResponse,
  ResetHealthSimPayload,
  SimulateIsochronePayload,
  SimulateSurgePayload,
} from './types';

async function requestHealthJson<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${withActiveCity(path)}`, {
    headers: {
      'Content-Type': 'application/json',
      ...(init?.headers ?? {}),
    },
    ...init,
  });

  if (!res.ok) {
    const text = await res.text().catch(() => '');
    throw new Error(`Health API ${res.status} (${path}): ${text || res.statusText}`);
  }

  return (await res.json()) as T;
}

export async function fetchHealthNetwork(
  district: HealthApiDistrict = 'all',
  lod: 0 | 1 | 2 = 2,
  bbox?: string | null,
): Promise<HealthNetworkResponse> {
  const params = new URLSearchParams({
    district,
    lod: String(lod),
  });
  if (bbox) {
    params.set('bbox', bbox);
  }
  return requestHealthJson<HealthNetworkResponse>(
    `/health/network?${params.toString()}`,
  );
}

export async function simulateHealthIsochrone(
  payload: SimulateIsochronePayload,
): Promise<HealthNetworkResponse> {
  return requestHealthJson<HealthNetworkResponse>('/health/simulate/isochrone', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function simulateHealthSurge(
  payload: SimulateSurgePayload,
): Promise<HealthNetworkResponse> {
  return requestHealthJson<HealthNetworkResponse>('/health/simulate/surge', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function resetHealthSimulation(
  payload: ResetHealthSimPayload = { district: 'all' },
): Promise<HealthNetworkResponse> {
  return requestHealthJson<HealthNetworkResponse>('/health/simulate/reset', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

import { API_BASE, withActiveCity } from '../../lib/api';
import type {
  ResetTrafficSimPayload,
  SimulateDemandPayload,
  SimulateIncidentPayload,
  TrafficDistrictFilter,
  TrafficNetworkResponse,
} from './types';

async function requestTrafficJson<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${withActiveCity(path)}`, {
    headers: {
      'Content-Type': 'application/json',
      ...(init?.headers ?? {}),
    },
    ...init,
  });

  if (!res.ok) {
    const text = await res.text().catch(() => '');
    throw new Error(`Traffic API ${res.status} (${path}): ${text || res.statusText}`);
  }

  return (await res.json()) as T;
}

export async function fetchTrafficNetwork(
  district: TrafficDistrictFilter = 'all',
  lod: 0 | 1 | 2 = 2,
  bbox?: string | null,
): Promise<TrafficNetworkResponse> {
  const params = new URLSearchParams({
    district,
    lod: String(lod),
  });
  if (bbox) {
    params.set('bbox', bbox);
  }
  return requestTrafficJson<TrafficNetworkResponse>(
    `/traffic/network?${params.toString()}`,
  );
}

export async function simulateTrafficIncident(
  payload: SimulateIncidentPayload,
): Promise<TrafficNetworkResponse> {
  return requestTrafficJson<TrafficNetworkResponse>('/traffic/simulate/incident', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function simulateTrafficDemand(
  payload: SimulateDemandPayload,
): Promise<TrafficNetworkResponse> {
  return requestTrafficJson<TrafficNetworkResponse>('/traffic/simulate/demand', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function resetTrafficSimulation(
  payload: ResetTrafficSimPayload = { district: 'all' },
): Promise<TrafficNetworkResponse> {
  return requestTrafficJson<TrafficNetworkResponse>('/traffic/simulate/reset', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

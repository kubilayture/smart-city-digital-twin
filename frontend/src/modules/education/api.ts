import { API_BASE, withActiveCity } from '../../lib/api';
import type {
  EducationApiDistrict,
  EducationNetworkResponse,
  ResetEducationSimPayload,
  SimulatePlaceFacilityPayload,
  SimulateRushHourPayload,
} from './types';

async function requestEducationJson<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${withActiveCity(path)}`, {
    headers: {
      'Content-Type': 'application/json',
      ...(init?.headers ?? {}),
    },
    ...init,
  });

  if (!res.ok) {
    const text = await res.text().catch(() => '');
    throw new Error(`Education API ${res.status} (${path}): ${text || res.statusText}`);
  }

  return (await res.json()) as T;
}

export async function fetchEducationNetwork(
  district: EducationApiDistrict = 'all',
  lod: 0 | 1 | 2 = 2,
  bbox?: string | null,
): Promise<EducationNetworkResponse> {
  const params = new URLSearchParams({
    district,
    lod: String(lod),
  });
  if (bbox) {
    params.set('bbox', bbox);
  }
  return requestEducationJson<EducationNetworkResponse>(
    `/education/network?${params.toString()}`,
  );
}

export async function simulateEducationPlace(
  payload: SimulatePlaceFacilityPayload,
): Promise<EducationNetworkResponse> {
  return requestEducationJson<EducationNetworkResponse>('/education/simulate/place', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function simulateEducationRushHour(
  payload: SimulateRushHourPayload,
): Promise<EducationNetworkResponse> {
  return requestEducationJson<EducationNetworkResponse>('/education/simulate/rush-hour', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function resetEducationSimulation(
  payload: ResetEducationSimPayload = { district: 'all' },
): Promise<EducationNetworkResponse> {
  return requestEducationJson<EducationNetworkResponse>('/education/simulate/reset', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

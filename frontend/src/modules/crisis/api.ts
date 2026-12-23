import { API_BASE, withActiveCity } from '../../lib/api';
import type {
  CascadePresetsResponse,
  CascadeStatusResponse,
  ScenarioCompareResponse,
} from './types';

async function requestCascadeJson<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${withActiveCity(path)}`, {
    headers: {
      'Content-Type': 'application/json',
      ...(init?.headers ?? {}),
    },
    ...init,
  });

  if (!res.ok) {
    const text = await res.text().catch(() => '');
    throw new Error(`Cascade API ${res.status} (${path}): ${text || res.statusText}`);
  }

  return (await res.json()) as T;
}

export async function fetchCascadePresets(): Promise<CascadePresetsResponse> {
  return requestCascadeJson<CascadePresetsResponse>('/cascade/presets');
}

export async function fetchCascadeStatus(): Promise<CascadeStatusResponse> {
  return requestCascadeJson<CascadeStatusResponse>('/cascade/status');
}

export async function runCascadePreset(presetId: string): Promise<CascadeStatusResponse> {
  return requestCascadeJson<CascadeStatusResponse>('/cascade/run', {
    method: 'POST',
    body: JSON.stringify({ preset_id: presetId }),
  });
}

export async function resetCascadeSimulation(): Promise<CascadeStatusResponse> {
  return requestCascadeJson<CascadeStatusResponse>('/cascade/reset', {
    method: 'POST',
    body: JSON.stringify({}),
  });
}

export async function compareScenarios(
  scenarioAId: string,
  scenarioBId: string,
): Promise<ScenarioCompareResponse> {
  const params = new URLSearchParams({
    scenario_a_id: scenarioAId,
    scenario_b_id: scenarioBId,
  });
  return requestCascadeJson<ScenarioCompareResponse>(`/cascade/compare?${params.toString()}`);
}

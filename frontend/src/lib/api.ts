import type {
  AlertItem,
  CitiesResponse,
  CopilotCommandResponse,
  CopilotSuggestionsResponse,
  CreateScenarioPayload,
  DistrictFeatureCollection,
  IbbStatusResponse,
  LiveAirQualityResponse,
  LiveHydrologyResponse,
  LiveSeismicResponse,
  LiveWeatherResponse,
  OverviewKpisResponse,
  PilotFeatureCollection,
  PilotSlug,
  ScenarioItem,
  TelemetryPoint,
  TelemetryTimelineResponse,
} from '../types';
import { useCommandStore } from '../store/useCommandStore';
import { normalizeSeverity } from './utils';

export const API_BASE = (import.meta.env.VITE_API_BASE || '/api/v1').replace(/\/$/, '');

/** Append `?city=<activeCitySlug>` to any API path unless already specified. */
export function withActiveCity(path: string, explicitCity?: string): string {
  const city = explicitCity || useCommandStore.getState().activeCitySlug || 'istanbul';
  if (/[?&]city=/.test(path) || path.startsWith('/cities')) {
    return path;
  }
  const sep = path.includes('?') ? '&' : '?';
  return `${path}${sep}city=${encodeURIComponent(city)}`;
}

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${withActiveCity(path)}`, {
    headers: {
      'Content-Type': 'application/json',
      ...(init?.headers ?? {}),
    },
    ...init,
  });

  if (!res.ok) {
    const text = await res.text().catch(() => '');
    throw new Error(`API ${res.status} (${path}): ${text || res.statusText}`);
  }

  if (res.status === 204) {
    return undefined as T;
  }

  return (await res.json()) as T;
}

export async function fetchCities(): Promise<CitiesResponse> {
  return requestJson<CitiesResponse>('/cities');
}

export async function fetchOverviewKpis(): Promise<OverviewKpisResponse> {
  return requestJson<OverviewKpisResponse>('/overview/kpis');
}

export async function fetchDistrictsGeoJson(
  lod: 0 | 1 | 2 = 1,
  bbox?: string | null,
): Promise<DistrictFeatureCollection> {
  const params = new URLSearchParams({ lod: String(lod) });
  if (bbox) {
    params.set('bbox', bbox);
  }
  return requestJson<DistrictFeatureCollection>(`/geo/districts?${params.toString()}`);
}

export async function fetchNeighborhoodsGeoJson(
  district?: string | null,
  lod: 0 | 1 | 2 = 2,
  bbox?: string | null,
): Promise<PilotFeatureCollection> {
  const params = new URLSearchParams({ lod: String(lod) });
  if (district) {
    params.set('district', district);
  }
  if (bbox) {
    params.set('bbox', bbox);
  }
  return requestJson<PilotFeatureCollection>(`/geo/neighborhoods?${params.toString()}`);
}

export async function fetchPilotNeighborhoods(slug: PilotSlug): Promise<PilotFeatureCollection> {
  return requestJson<PilotFeatureCollection>(`/geo/pilot/${encodeURIComponent(slug)}`);
}

export async function fetchTelemetryHistory(
  domain: string,
  hours = 24,
): Promise<TelemetryPoint[]> {
  const raw = await requestJson<
    TelemetryPoint[] | { items?: TelemetryPoint[]; data?: TelemetryPoint[]; points?: TelemetryPoint[] }
  >(`/telemetry/history?domain=${encodeURIComponent(domain)}&hours=${hours}`);

  if (Array.isArray(raw)) return raw;
  return raw.items ?? raw.data ?? raw.points ?? [];
}

export async function fetchAlerts(limit = 30): Promise<AlertItem[]> {
  const raw = await requestJson<
    AlertItem[] | { items?: AlertItem[]; alerts?: AlertItem[]; data?: AlertItem[] }
  >(`/alerts?limit=${limit}`);
  const list = Array.isArray(raw) ? raw : raw.items ?? raw.alerts ?? raw.data ?? [];
  return list.map((a) => ({
    ...a,
    severity: normalizeSeverity(a.severity),
  }));
}

export async function acknowledgeAlert(id: string | number): Promise<AlertItem | void> {
  return requestJson<AlertItem | void>(`/alerts/${encodeURIComponent(String(id))}/acknowledge`, {
    method: 'POST',
  });
}

export async function fetchScenarios(): Promise<ScenarioItem[]> {
  const raw = await requestJson<
    ScenarioItem[] | { items?: ScenarioItem[]; scenarios?: ScenarioItem[]; data?: ScenarioItem[] }
  >('/scenarios');
  if (Array.isArray(raw)) return raw;
  return raw.items ?? raw.scenarios ?? raw.data ?? [];
}

export async function createScenario(payload: CreateScenarioPayload): Promise<ScenarioItem> {
  const city = useCommandStore.getState().activeCitySlug || 'istanbul';
  return requestJson<ScenarioItem>('/scenarios', {
    method: 'POST',
    body: JSON.stringify({ ...payload, city }),
  });
}

export async function applyScenario(id: string | number): Promise<{ status: string; replayed: boolean; scenario: ScenarioItem }> {
  return requestJson(`/scenarios/${encodeURIComponent(String(id))}/apply`, {
    method: 'POST',
  });
}

export async function deleteScenario(id: string | number): Promise<void> {
  await requestJson<void>(`/scenarios/${encodeURIComponent(String(id))}`, {
    method: 'DELETE',
  });
}

export async function fetchIbbStatus(): Promise<IbbStatusResponse> {
  return requestJson<IbbStatusResponse>('/ibb/status');
}

export async function fetchLiveWeather(): Promise<LiveWeatherResponse> {
  return requestJson<LiveWeatherResponse>('/live/weather');
}

export async function fetchLiveSeismic(): Promise<LiveSeismicResponse> {
  return requestJson<LiveSeismicResponse>('/live/seismic');
}

export async function fetchLiveAirQuality(): Promise<LiveAirQualityResponse> {
  return requestJson<LiveAirQualityResponse>('/live/air-quality');
}

export async function fetchLiveHydrology(): Promise<LiveHydrologyResponse> {
  return requestJson<LiveHydrologyResponse>('/live/hydrology');
}

export async function fetchTelemetryTimeline(hours = 24): Promise<TelemetryTimelineResponse> {
  return requestJson<TelemetryTimelineResponse>(`/telemetry/timeline?hours=${hours}`);
}

export async function fetchCopilotSuggestions(): Promise<CopilotSuggestionsResponse> {
  return requestJson<CopilotSuggestionsResponse>('/copilot/suggestions');
}

export async function sendCopilotCommand(prompt: string): Promise<CopilotCommandResponse> {
  const city = useCommandStore.getState().activeCitySlug || 'istanbul';
  return requestJson<CopilotCommandResponse>('/copilot/command', {
    method: 'POST',
    body: JSON.stringify({ prompt, city }),
  });
}

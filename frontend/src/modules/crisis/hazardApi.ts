import { requestJson } from '../../lib/httpClient';
import type {
  BudgetOptimizeResponse,
  EarthquakeStatusResponse,
  FloodStatusResponse,
} from './hazardTypes';

export const fetchEarthquakeStatus = (): Promise<EarthquakeStatusResponse> =>
  requestJson<EarthquakeStatusResponse>('/earthquake/status', undefined, 'Earthquake API');

export const runEarthquakeSim = (payload: {
  scenario_id?: string | null;
  magnitude?: number;
  depth_km?: number;
  lng?: number;
  lat?: number;
  couple_infrastructure?: boolean;
}): Promise<EarthquakeStatusResponse> =>
  requestJson<EarthquakeStatusResponse>(
    '/earthquake/simulate',
    { method: 'POST', body: JSON.stringify(payload) },
    'Earthquake API',
  );

export const resetEarthquakeSim = (resetCoupled = true): Promise<EarthquakeStatusResponse> =>
  requestJson<EarthquakeStatusResponse>(
    '/earthquake/reset',
    { method: 'POST', body: JSON.stringify({ reset_coupled: resetCoupled }) },
    'Earthquake API',
  );

export const fetchFloodStatus = (): Promise<FloodStatusResponse> =>
  requestJson<FloodStatusResponse>('/flood/status', undefined, 'Flood API');

export const runFloodSim = (payload: {
  rain_mm_per_hour?: number;
  duration_hours?: number;
  use_live_rain?: boolean;
  couple_infrastructure?: boolean;
}): Promise<FloodStatusResponse> =>
  requestJson<FloodStatusResponse>(
    '/flood/simulate',
    { method: 'POST', body: JSON.stringify(payload) },
    'Flood API',
  );

export const resetFloodSim = (resetCoupled = true): Promise<FloodStatusResponse> =>
  requestJson<FloodStatusResponse>(
    '/flood/reset',
    { method: 'POST', body: JSON.stringify({ reset_coupled: resetCoupled }) },
    'Flood API',
  );

export const optimizeMunicipalBudget = (payload: {
  budget_m_tl: number;
  focus: string;
}): Promise<BudgetOptimizeResponse> =>
  requestJson<BudgetOptimizeResponse>(
    '/cascade/optimize-budget',
    { method: 'POST', body: JSON.stringify(payload) },
    'Optimizer API',
  );

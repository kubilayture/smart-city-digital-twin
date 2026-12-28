import { requestJson } from '../../lib/httpClient';
import type {
  CascadePresetsResponse,
  CascadeStatusResponse,
  ScenarioCompareResponse,
} from './types';

export const fetchCascadePresets = (): Promise<CascadePresetsResponse> =>
  requestJson<CascadePresetsResponse>('/cascade/presets', undefined, 'Cascade API');

export const fetchCascadeStatus = (): Promise<CascadeStatusResponse> =>
  requestJson<CascadeStatusResponse>('/cascade/status', undefined, 'Cascade API');

export const runCascadePreset = (presetId: string): Promise<CascadeStatusResponse> =>
  requestJson<CascadeStatusResponse>(
    '/cascade/run',
    { method: 'POST', body: JSON.stringify({ preset_id: presetId }) },
    'Cascade API',
  );

export const resetCascadeSimulation = (): Promise<CascadeStatusResponse> =>
  requestJson<CascadeStatusResponse>(
    '/cascade/reset',
    { method: 'POST', body: JSON.stringify({}) },
    'Cascade API',
  );

export const compareScenarios = (
  scenarioAId: string,
  scenarioBId: string,
): Promise<ScenarioCompareResponse> => {
  const params = new URLSearchParams({
    scenario_a_id: scenarioAId,
    scenario_b_id: scenarioBId,
  });
  return requestJson<ScenarioCompareResponse>(
    `/cascade/compare?${params.toString()}`,
    undefined,
    'Cascade API',
  );
};

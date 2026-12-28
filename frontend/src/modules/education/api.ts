import { buildNetworkQueryString, requestJson } from '../../lib/httpClient';
import type {
  EducationApiDistrict,
  EducationNetworkResponse,
  ResetEducationSimPayload,
  SimulatePlaceFacilityPayload,
  SimulateRushHourPayload,
} from './types';

export const fetchEducationNetwork = (
  district: EducationApiDistrict = 'all',
  lod: 0 | 1 | 2 = 2,
  bbox?: string | null,
): Promise<EducationNetworkResponse> =>
  requestJson<EducationNetworkResponse>(
    `/education/network?${buildNetworkQueryString(district, lod, bbox)}`,
    undefined,
    'Education API',
  );

export const simulateEducationPlace = (
  payload: SimulatePlaceFacilityPayload,
): Promise<EducationNetworkResponse> =>
  requestJson<EducationNetworkResponse>(
    '/education/simulate/place',
    { method: 'POST', body: JSON.stringify(payload) },
    'Education API',
  );

export const simulateEducationRushHour = (
  payload: SimulateRushHourPayload,
): Promise<EducationNetworkResponse> =>
  requestJson<EducationNetworkResponse>(
    '/education/simulate/rush-hour',
    { method: 'POST', body: JSON.stringify(payload) },
    'Education API',
  );

export const resetEducationSimulation = (
  payload: ResetEducationSimPayload = { district: 'all' },
): Promise<EducationNetworkResponse> =>
  requestJson<EducationNetworkResponse>(
    '/education/simulate/reset',
    { method: 'POST', body: JSON.stringify(payload) },
    'Education API',
  );

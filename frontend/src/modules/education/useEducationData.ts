import { useMutation } from '@tanstack/react-query';
import {
  fetchEducationNetwork,
  resetEducationSimulation,
  simulateEducationPlace,
  simulateEducationRushHour,
} from './api';
import { useEducationStore } from './useEducationStore';
import {
  buildDomainNetworkKey,
  createDomainNetworkQueryHook,
  useDomainMutationHelpers,
} from '../../lib/createDomainNetworkHooks';
import type {
  EducationApiDistrict,
  EducationNetworkResponse,
  SimulatePlaceFacilityPayload,
  SimulateRushHourPayload,
} from './types';

export const EDUCATION_QUERY_KEYS = {
  network: (
    city = 'istanbul',
    district: EducationApiDistrict = 'all',
    lod: 0 | 1 | 2 = 2,
    bbox: string | null = null,
  ) => buildDomainNetworkKey('education-network', city, district, lod, bbox),
};

export const useEducationNetworkQuery = createDomainNetworkQueryHook<
  EducationNetworkResponse,
  EducationApiDistrict
>({
  domain: 'education',
  queryPrefix: 'education-network',
  errorTitle: 'Eğitim Simülasyonu Hatası',
  fetcher: fetchEducationNetwork,
});

export function useEducationSimMutations() {
  const setIsMutating = useEducationStore((s) => s.setIsMutating);
  const { reportError, applyUpdatedNetwork, markMutating } =
    useDomainMutationHelpers<EducationNetworkResponse>({
      domain: 'education',
      queryPrefix: 'education-network',
      errorTitle: 'Eğitim Simülasyonu Hatası',
    });

  const placeMutation = useMutation({
    mutationFn: (payload: SimulatePlaceFacilityPayload) =>
      simulateEducationPlace({ district: 'all', ...payload }),
    onMutate: () => {
      markMutating();
      setIsMutating(true);
    },
    onSuccess: applyUpdatedNetwork,
    onError: reportError,
    onSettled: () => setIsMutating(false),
  });

  const rushHourMutation = useMutation({
    mutationFn: (payload: SimulateRushHourPayload) =>
      simulateEducationRushHour({ district: 'all', ...payload }),
    onMutate: () => {
      markMutating();
      setIsMutating(true);
    },
    onSuccess: applyUpdatedNetwork,
    onError: reportError,
    onSettled: () => setIsMutating(false),
  });

  const resetMutation = useMutation({
    mutationFn: (district: EducationApiDistrict = 'all') =>
      resetEducationSimulation({ district }),
    onMutate: () => {
      markMutating();
      setIsMutating(true);
    },
    onSuccess: applyUpdatedNetwork,
    onError: reportError,
    onSettled: () => setIsMutating(false),
  });

  return {
    placeMutation,
    rushHourMutation,
    resetMutation,
    isPending:
      placeMutation.isPending ||
      rushHourMutation.isPending ||
      resetMutation.isPending,
  };
}

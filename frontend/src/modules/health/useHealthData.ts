import { useMutation } from '@tanstack/react-query';
import {
  fetchHealthNetwork,
  resetHealthSimulation,
  simulateHealthIsochrone,
  simulateHealthSurge,
} from './api';
import { useHealthStore } from './useHealthStore';
import {
  buildDomainNetworkKey,
  createDomainNetworkQueryHook,
  useDomainMutationHelpers,
} from '../../lib/createDomainNetworkHooks';
import type {
  HealthApiDistrict,
  HealthNetworkResponse,
  SimulateIsochronePayload,
  SimulateSurgePayload,
} from './types';

export const HEALTH_QUERY_KEYS = {
  network: (
    city = 'istanbul',
    district: HealthApiDistrict = 'all',
    lod: 0 | 1 | 2 = 2,
    bbox: string | null = null,
  ) => buildDomainNetworkKey('health-network', city, district, lod, bbox),
};

export const useHealthNetworkQuery = createDomainNetworkQueryHook<
  HealthNetworkResponse,
  HealthApiDistrict
>({
  domain: 'health',
  queryPrefix: 'health-network',
  errorTitle: 'Sağlık Simülasyonu Hatası',
  fetcher: fetchHealthNetwork,
});

export function useHealthSimMutations() {
  const setIsMutating = useHealthStore((s) => s.setIsMutating);
  const { reportError, applyUpdatedNetwork, markMutating } =
    useDomainMutationHelpers<HealthNetworkResponse>({
      domain: 'health',
      queryPrefix: 'health-network',
      errorTitle: 'Sağlık Simülasyonu Hatası',
    });

  const isochroneMutation = useMutation({
    mutationFn: (payload: SimulateIsochronePayload) =>
      simulateHealthIsochrone({ district: 'all', ...payload }),
    onMutate: () => {
      markMutating();
      setIsMutating(true);
    },
    onSuccess: applyUpdatedNetwork,
    onError: reportError,
    onSettled: () => setIsMutating(false),
  });

  const surgeMutation = useMutation({
    mutationFn: (payload: SimulateSurgePayload) =>
      simulateHealthSurge({ district: 'all', ...payload }),
    onMutate: () => {
      markMutating();
      setIsMutating(true);
    },
    onSuccess: applyUpdatedNetwork,
    onError: reportError,
    onSettled: () => setIsMutating(false),
  });

  const resetMutation = useMutation({
    mutationFn: (district: HealthApiDistrict = 'all') =>
      resetHealthSimulation({ district }),
    onMutate: () => {
      markMutating();
      setIsMutating(true);
    },
    onSuccess: applyUpdatedNetwork,
    onError: reportError,
    onSettled: () => setIsMutating(false),
  });

  return {
    isochroneMutation,
    surgeMutation,
    resetMutation,
    isPending:
      isochroneMutation.isPending ||
      surgeMutation.isPending ||
      resetMutation.isPending,
  };
}

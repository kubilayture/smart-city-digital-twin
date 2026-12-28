import { useMutation, useQuery } from '@tanstack/react-query';
import {
  fetchWaterDams,
  fetchWaterNetwork,
  resetWaterSimulation,
  simulateWaterBurst,
  simulateWaterValve,
} from './api';
import { useWaterStore } from './useWaterStore';
import { useCommandStore } from '../../store/useCommandStore';
import {
  buildDomainNetworkKey,
  createDomainNetworkQueryHook,
  useDomainMutationHelpers,
} from '../../lib/createDomainNetworkHooks';
import type {
  SimulateBurstPayload,
  SimulateValvePayload,
  WaterDistrictFilter,
  WaterNetworkResponse,
} from './types';

export const WATER_QUERY_KEYS = {
  dams: (city = 'istanbul') => ['water-dams', city] as const,
  network: (
    city = 'istanbul',
    district: WaterDistrictFilter = 'all',
    lod: 0 | 1 | 2 = 2,
    bbox: string | null = null,
  ) => buildDomainNetworkKey('water-network', city, district, lod, bbox),
};

export function useWaterDamsQuery(enabled = true) {
  const activeCitySlug = useCommandStore((s) => s.activeCitySlug);
  return useQuery({
    queryKey: WATER_QUERY_KEYS.dams(activeCitySlug),
    queryFn: fetchWaterDams,
    enabled,
    staleTime: 45_000,
    refetchInterval: enabled ? 60_000 : false,
    retry: 1,
  });
}

export const useWaterNetworkQuery = createDomainNetworkQueryHook<
  WaterNetworkResponse,
  WaterDistrictFilter
>({
  domain: 'water',
  queryPrefix: 'water-network',
  errorTitle: 'Su Simülasyonu Hatası',
  fetcher: fetchWaterNetwork,
});

export function useWaterSimMutations() {
  const setIsMutating = useWaterStore((s) => s.setIsMutating);
  const { reportError, applyUpdatedNetwork, markMutating } =
    useDomainMutationHelpers<WaterNetworkResponse>({
      domain: 'water',
      queryPrefix: 'water-network',
      errorTitle: 'Su Simülasyonu Hatası',
    });

  const valveMutation = useMutation({
    mutationFn: (payload: SimulateValvePayload) =>
      simulateWaterValve({ district: 'all', ...payload }),
    onMutate: () => {
      markMutating();
      setIsMutating(true);
    },
    onSuccess: applyUpdatedNetwork,
    onError: reportError,
    onSettled: () => setIsMutating(false),
  });

  const burstMutation = useMutation({
    mutationFn: (payload: SimulateBurstPayload) =>
      simulateWaterBurst({ district: 'all', ...payload }),
    onMutate: () => {
      markMutating();
      setIsMutating(true);
    },
    onSuccess: applyUpdatedNetwork,
    onError: reportError,
    onSettled: () => setIsMutating(false),
  });

  const resetMutation = useMutation({
    mutationFn: (district: WaterDistrictFilter = 'all') =>
      resetWaterSimulation({ district }),
    onMutate: () => {
      markMutating();
      setIsMutating(true);
    },
    onSuccess: applyUpdatedNetwork,
    onError: reportError,
    onSettled: () => setIsMutating(false),
  });

  return {
    valveMutation,
    burstMutation,
    resetMutation,
    isPending:
      valveMutation.isPending || burstMutation.isPending || resetMutation.isPending,
  };
}

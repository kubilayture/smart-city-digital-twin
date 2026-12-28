import { useMutation } from '@tanstack/react-query';
import {
  fetchEnergyNetwork,
  resetEnergySimulation,
  simulateEnergyFault,
  simulateEnergyPeakLoad,
} from './api';
import { useEnergyStore } from './useEnergyStore';
import {
  buildDomainNetworkKey,
  createDomainNetworkQueryHook,
  useDomainMutationHelpers,
} from '../../lib/createDomainNetworkHooks';
import type {
  EnergyDistrictFilter,
  EnergyNetworkResponse,
  SimulateEnergyFaultPayload,
  SimulateEnergyPeakLoadPayload,
} from './types';

export const ENERGY_QUERY_KEYS = {
  network: (
    city = 'istanbul',
    district: EnergyDistrictFilter = 'all',
    lod: 0 | 1 | 2 = 2,
    bbox: string | null = null,
  ) => buildDomainNetworkKey('energy-network', city, district, lod, bbox),
};

export const useEnergyNetworkQuery = createDomainNetworkQueryHook<
  EnergyNetworkResponse,
  EnergyDistrictFilter
>({
  domain: 'energy',
  queryPrefix: 'energy-network',
  errorTitle: 'Enerji Simülasyonu Hatası',
  fetcher: fetchEnergyNetwork,
});

export function useEnergySimMutations() {
  const setIsMutating = useEnergyStore((s) => s.setIsMutating);
  const { reportError, applyUpdatedNetwork, markMutating } =
    useDomainMutationHelpers<EnergyNetworkResponse>({
      domain: 'energy',
      queryPrefix: 'energy-network',
      errorTitle: 'Enerji Simülasyonu Hatası',
    });

  const faultMutation = useMutation({
    mutationFn: (payload: SimulateEnergyFaultPayload) =>
      simulateEnergyFault({ district: 'all', ...payload }),
    onMutate: () => {
      markMutating();
      setIsMutating(true);
    },
    onSuccess: applyUpdatedNetwork,
    onError: reportError,
    onSettled: () => setIsMutating(false),
  });

  const peakLoadMutation = useMutation({
    mutationFn: (payload: SimulateEnergyPeakLoadPayload) =>
      simulateEnergyPeakLoad({ district: 'all', ...payload }),
    onMutate: () => {
      markMutating();
      setIsMutating(true);
    },
    onSuccess: applyUpdatedNetwork,
    onError: reportError,
    onSettled: () => setIsMutating(false),
  });

  const resetMutation = useMutation({
    mutationFn: (district: EnergyDistrictFilter = 'all') =>
      resetEnergySimulation({ district }),
    onMutate: () => {
      markMutating();
      setIsMutating(true);
    },
    onSuccess: applyUpdatedNetwork,
    onError: reportError,
    onSettled: () => setIsMutating(false),
  });

  return {
    faultMutation,
    peakLoadMutation,
    resetMutation,
    isPending:
      faultMutation.isPending ||
      peakLoadMutation.isPending ||
      resetMutation.isPending,
  };
}

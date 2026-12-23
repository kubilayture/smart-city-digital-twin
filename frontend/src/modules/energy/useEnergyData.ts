import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  fetchEnergyNetwork,
  resetEnergySimulation,
  simulateEnergyFault,
  simulateEnergyPeakLoad,
} from './api';
import { useEnergyStore } from './useEnergyStore';
import { useCommandStore } from '../../store/useCommandStore';
import type {
  EnergyDistrictFilter,
  SimulateEnergyFaultPayload,
  SimulateEnergyPeakLoadPayload,
} from './types';

export const ENERGY_QUERY_KEYS = {
  network: (city = 'istanbul', district: EnergyDistrictFilter = 'all') =>
    ['energy-network', city, district] as const,
};

export function useEnergyNetworkQuery(
  enabled = true,
  district: EnergyDistrictFilter = 'all',
) {
  const activeCitySlug = useCommandStore((s) => s.activeCitySlug);
  return useQuery({
    queryKey: ENERGY_QUERY_KEYS.network(activeCitySlug, district),
    queryFn: () => fetchEnergyNetwork(district),
    enabled,
    staleTime: 15_000,
    retry: 1,
  });
}

export function useEnergySimMutations() {
  const queryClient = useQueryClient();
  const activeCitySlug = useCommandStore((s) => s.activeCitySlug);
  const addAlert = useCommandStore((s) => s.addAlert);
  const setIsMutating = useEnergyStore((s) => s.setIsMutating);

  const reportError = (err: unknown) => {
    addAlert(
      {
        id: `err-energy-${Date.now()}`,
        title: 'Enerji Simülasyonu Hatası',
        message: err instanceof Error ? err.message : 'İşlem tamamlanamadı.',
        domain: 'energy',
        severity: 'warning',
        created_at: new Date().toISOString(),
        acknowledged: true,
      },
      true,
    );
  };

  const faultMutation = useMutation({
    mutationFn: (payload: SimulateEnergyFaultPayload) =>
      simulateEnergyFault({ district: 'all', ...payload }),
    onMutate: () => setIsMutating(true),
    onSuccess: (updated) => {
      queryClient.setQueryData(ENERGY_QUERY_KEYS.network(activeCitySlug, 'all'), updated);
      queryClient.invalidateQueries({ queryKey: ['overview-kpis', activeCitySlug] });
    },
    onError: reportError,
    onSettled: () => setIsMutating(false),
  });

  const peakLoadMutation = useMutation({
    mutationFn: (payload: SimulateEnergyPeakLoadPayload) =>
      simulateEnergyPeakLoad({ district: 'all', ...payload }),
    onMutate: () => setIsMutating(true),
    onSuccess: (updated) => {
      queryClient.setQueryData(ENERGY_QUERY_KEYS.network(activeCitySlug, 'all'), updated);
      queryClient.invalidateQueries({ queryKey: ['overview-kpis', activeCitySlug] });
    },
    onError: reportError,
    onSettled: () => setIsMutating(false),
  });

  const resetMutation = useMutation({
    mutationFn: (district: EnergyDistrictFilter = 'all') =>
      resetEnergySimulation({ district }),
    onMutate: () => setIsMutating(true),
    onSuccess: (updated) => {
      queryClient.setQueryData(ENERGY_QUERY_KEYS.network(activeCitySlug, 'all'), updated);
      queryClient.invalidateQueries({ queryKey: ['overview-kpis', activeCitySlug] });
    },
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

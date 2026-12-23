import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  fetchWaterDams,
  fetchWaterNetwork,
  resetWaterSimulation,
  simulateWaterBurst,
  simulateWaterValve,
} from './api';
import { useWaterStore } from './useWaterStore';
import { useCommandStore } from '../../store/useCommandStore';
import type {
  SimulateBurstPayload,
  SimulateValvePayload,
  WaterDistrictFilter,
} from './types';

export const WATER_QUERY_KEYS = {
  dams: (city = 'istanbul') => ['water-dams', city] as const,
  network: (city = 'istanbul', district: WaterDistrictFilter = 'all') =>
    ['water-network', city, district] as const,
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

export function useWaterNetworkQuery(
  enabled = true,
  district: WaterDistrictFilter = 'all',
) {
  const activeCitySlug = useCommandStore((s) => s.activeCitySlug);
  return useQuery({
    queryKey: WATER_QUERY_KEYS.network(activeCitySlug, district),
    queryFn: () => fetchWaterNetwork(district),
    enabled,
    staleTime: 15_000,
    retry: 1,
  });
}

export function useWaterSimMutations() {
  const queryClient = useQueryClient();
  const activeCitySlug = useCommandStore((s) => s.activeCitySlug);
  const addAlert = useCommandStore((s) => s.addAlert);
  const setIsMutating = useWaterStore((s) => s.setIsMutating);

  const reportError = (err: unknown) => {
    addAlert(
      {
        id: `err-water-${Date.now()}`,
        title: 'Su Simülasyonu Hatası',
        message: err instanceof Error ? err.message : 'İşlem tamamlanamadı.',
        domain: 'water',
        severity: 'warning',
        created_at: new Date().toISOString(),
        acknowledged: true,
      },
      true,
    );
  };

  const valveMutation = useMutation({
    mutationFn: (payload: SimulateValvePayload) =>
      simulateWaterValve({ district: 'all', ...payload }),
    onMutate: () => setIsMutating(true),
    onSuccess: (updated) => {
      queryClient.setQueryData(WATER_QUERY_KEYS.network(activeCitySlug, 'all'), updated);
      queryClient.invalidateQueries({ queryKey: ['overview-kpis', activeCitySlug] });
    },
    onError: reportError,
    onSettled: () => setIsMutating(false),
  });

  const burstMutation = useMutation({
    mutationFn: (payload: SimulateBurstPayload) =>
      simulateWaterBurst({ district: 'all', ...payload }),
    onMutate: () => setIsMutating(true),
    onSuccess: (updated) => {
      queryClient.setQueryData(WATER_QUERY_KEYS.network(activeCitySlug, 'all'), updated);
      queryClient.invalidateQueries({ queryKey: ['overview-kpis', activeCitySlug] });
    },
    onError: reportError,
    onSettled: () => setIsMutating(false),
  });

  const resetMutation = useMutation({
    mutationFn: (district: WaterDistrictFilter = 'all') =>
      resetWaterSimulation({ district }),
    onMutate: () => setIsMutating(true),
    onSuccess: (updated) => {
      queryClient.setQueryData(WATER_QUERY_KEYS.network(activeCitySlug, 'all'), updated);
      queryClient.invalidateQueries({ queryKey: ['overview-kpis', activeCitySlug] });
    },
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

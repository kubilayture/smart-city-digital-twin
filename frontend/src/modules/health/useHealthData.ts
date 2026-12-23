import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  fetchHealthNetwork,
  resetHealthSimulation,
  simulateHealthIsochrone,
  simulateHealthSurge,
} from './api';
import { useHealthStore } from './useHealthStore';
import { useCommandStore } from '../../store/useCommandStore';
import type {
  HealthApiDistrict,
  SimulateIsochronePayload,
  SimulateSurgePayload,
} from './types';

export const HEALTH_QUERY_KEYS = {
  network: (city = 'istanbul', district: HealthApiDistrict = 'all') =>
    ['health-network', city, district] as const,
};

export function useHealthNetworkQuery(
  enabled = true,
  district: HealthApiDistrict = 'all',
) {
  const activeCitySlug = useCommandStore((s) => s.activeCitySlug);
  return useQuery({
    queryKey: HEALTH_QUERY_KEYS.network(activeCitySlug, district),
    queryFn: () => fetchHealthNetwork(district),
    enabled,
    staleTime: 15_000,
    retry: 1,
  });
}

export function useHealthSimMutations() {
  const queryClient = useQueryClient();
  const activeCitySlug = useCommandStore((s) => s.activeCitySlug);
  const addAlert = useCommandStore((s) => s.addAlert);
  const setIsMutating = useHealthStore((s) => s.setIsMutating);

  const reportError = (err: unknown) => {
    addAlert(
      {
        id: `err-health-${Date.now()}`,
        title: 'Sağlık Simülasyonu Hatası',
        message: err instanceof Error ? err.message : 'İşlem tamamlanamadı.',
        domain: 'health',
        severity: 'warning',
        created_at: new Date().toISOString(),
        acknowledged: true,
      },
      true,
    );
  };

  const isochroneMutation = useMutation({
    mutationFn: (payload: SimulateIsochronePayload) =>
      simulateHealthIsochrone({ district: 'all', ...payload }),
    onMutate: () => setIsMutating(true),
    onSuccess: (updated) => {
      queryClient.setQueryData(HEALTH_QUERY_KEYS.network(activeCitySlug, 'all'), updated);
      queryClient.invalidateQueries({ queryKey: ['overview-kpis', activeCitySlug] });
    },
    onError: reportError,
    onSettled: () => setIsMutating(false),
  });

  const surgeMutation = useMutation({
    mutationFn: (payload: SimulateSurgePayload) =>
      simulateHealthSurge({ district: 'all', ...payload }),
    onMutate: () => setIsMutating(true),
    onSuccess: (updated) => {
      queryClient.setQueryData(HEALTH_QUERY_KEYS.network(activeCitySlug, 'all'), updated);
      queryClient.invalidateQueries({ queryKey: ['overview-kpis', activeCitySlug] });
    },
    onError: reportError,
    onSettled: () => setIsMutating(false),
  });

  const resetMutation = useMutation({
    mutationFn: (district: HealthApiDistrict = 'all') =>
      resetHealthSimulation({ district }),
    onMutate: () => setIsMutating(true),
    onSuccess: (updated) => {
      queryClient.setQueryData(HEALTH_QUERY_KEYS.network(activeCitySlug, 'all'), updated);
      queryClient.invalidateQueries({ queryKey: ['overview-kpis', activeCitySlug] });
    },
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

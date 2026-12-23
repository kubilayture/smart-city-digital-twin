import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  fetchTrafficNetwork,
  resetTrafficSimulation,
  simulateTrafficDemand,
  simulateTrafficIncident,
} from './api';
import { useTrafficStore } from './useTrafficStore';
import { useCommandStore } from '../../store/useCommandStore';
import type {
  SimulateDemandPayload,
  SimulateIncidentPayload,
  TrafficDistrictFilter,
} from './types';

export const TRAFFIC_QUERY_KEYS = {
  network: (city = 'istanbul', district: TrafficDistrictFilter = 'all') =>
    ['traffic-network', city, district] as const,
};

export function useTrafficNetworkQuery(
  enabled = true,
  district: TrafficDistrictFilter = 'all',
) {
  const activeCitySlug = useCommandStore((s) => s.activeCitySlug);
  return useQuery({
    queryKey: TRAFFIC_QUERY_KEYS.network(activeCitySlug, district),
    queryFn: () => fetchTrafficNetwork(district),
    enabled,
    staleTime: 15_000,
    retry: 1,
  });
}

export function useTrafficSimMutations() {
  const queryClient = useQueryClient();
  const activeCitySlug = useCommandStore((s) => s.activeCitySlug);
  const addAlert = useCommandStore((s) => s.addAlert);
  const setIsMutating = useTrafficStore((s) => s.setIsMutating);

  const reportError = (err: unknown) => {
    addAlert(
      {
        id: `err-traffic-${Date.now()}`,
        title: 'Trafik Simülasyonu Hatası',
        message: err instanceof Error ? err.message : 'İşlem tamamlanamadı.',
        domain: 'traffic',
        severity: 'warning',
        created_at: new Date().toISOString(),
        acknowledged: true,
      },
      true,
    );
  };

  const incidentMutation = useMutation({
    mutationFn: (payload: SimulateIncidentPayload) =>
      simulateTrafficIncident({ district: 'all', ...payload }),
    onMutate: () => setIsMutating(true),
    onSuccess: (updated) => {
      queryClient.setQueryData(TRAFFIC_QUERY_KEYS.network(activeCitySlug, 'all'), updated);
      queryClient.invalidateQueries({ queryKey: ['overview-kpis', activeCitySlug] });
    },
    onError: reportError,
    onSettled: () => setIsMutating(false),
  });

  const demandMutation = useMutation({
    mutationFn: (payload: SimulateDemandPayload) =>
      simulateTrafficDemand({ district: 'all', ...payload }),
    onMutate: () => setIsMutating(true),
    onSuccess: (updated) => {
      queryClient.setQueryData(TRAFFIC_QUERY_KEYS.network(activeCitySlug, 'all'), updated);
      queryClient.invalidateQueries({ queryKey: ['overview-kpis', activeCitySlug] });
    },
    onError: reportError,
    onSettled: () => setIsMutating(false),
  });

  const resetMutation = useMutation({
    mutationFn: (district: TrafficDistrictFilter = 'all') =>
      resetTrafficSimulation({ district }),
    onMutate: () => setIsMutating(true),
    onSuccess: (updated) => {
      queryClient.setQueryData(TRAFFIC_QUERY_KEYS.network(activeCitySlug, 'all'), updated);
      queryClient.invalidateQueries({ queryKey: ['overview-kpis', activeCitySlug] });
    },
    onError: reportError,
    onSettled: () => setIsMutating(false),
  });

  return {
    incidentMutation,
    demandMutation,
    resetMutation,
    isPending:
      incidentMutation.isPending ||
      demandMutation.isPending ||
      resetMutation.isPending,
  };
}

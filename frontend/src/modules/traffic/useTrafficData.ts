import { useEffect } from 'react';
import {
  keepPreviousData,
  useMutation,
  useQuery,
  useQueryClient,
} from '@tanstack/react-query';
import {
  fetchTrafficNetwork,
  resetTrafficSimulation,
  simulateTrafficDemand,
  simulateTrafficIncident,
} from './api';
import { useTrafficStore } from './useTrafficStore';
import { useCommandStore } from '../../store/useCommandStore';
import { updatePerfMeta } from '../../lib/usePerfTelemetry';
import { markLocalSimMutation } from '../../lib/ws';
import type {
  SimulateDemandPayload,
  SimulateIncidentPayload,
  TrafficDistrictFilter,
  TrafficNetworkResponse,
} from './types';

type WithProjectionMeta<T> = T & {
  meta?: {
    culled_ratio_pct?: number;
  };
};

export const TRAFFIC_QUERY_KEYS = {
  network: (
    city = 'istanbul',
    district: TrafficDistrictFilter = 'all',
    lod: 0 | 1 | 2 = 2,
    bbox: string | null = null,
  ) => ['traffic-network', city, district, lod, bbox] as const,
};

export function useTrafficNetworkQuery(
  enabled = true,
  district: TrafficDistrictFilter = 'all',
) {
  const activeCitySlug = useCommandStore((s) => s.activeCitySlug);
  const viewportLod = useCommandStore((s) => s.viewportLod);
  const viewportBbox = useCommandStore((s) => s.viewportBbox);
  const effectiveBbox = viewportLod === 0 ? null : viewportBbox;

  const query = useQuery({
    queryKey: TRAFFIC_QUERY_KEYS.network(
      activeCitySlug,
      district,
      viewportLod,
      effectiveBbox,
    ),
    queryFn: async () => {
      const data = (await fetchTrafficNetwork(
        district,
        viewportLod,
        effectiveBbox,
      )) as WithProjectionMeta<TrafficNetworkResponse>;
      if (typeof data?.meta?.culled_ratio_pct === 'number') {
        updatePerfMeta({ culledRatioPct: data.meta.culled_ratio_pct });
      }
      return data;
    },
    enabled,
    placeholderData: keepPreviousData,
    staleTime: 15_000,
    retry: 1,
  });

  useEffect(() => {
    if (!enabled) return;
    const meta = (query.data as WithProjectionMeta<TrafficNetworkResponse> | undefined)?.meta;
    if (typeof meta?.culled_ratio_pct === 'number') {
      updatePerfMeta({ culledRatioPct: meta.culled_ratio_pct });
    }
  }, [enabled, query.data]);

  return query;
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

  const applyUpdatedNetwork = (updated: TrafficNetworkResponse) => {
    markLocalSimMutation('traffic');
    const { viewportLod, viewportBbox } = useCommandStore.getState();
    const effectiveBbox = viewportLod === 0 ? null : viewportBbox;
    const activeKey = TRAFFIC_QUERY_KEYS.network(
      activeCitySlug,
      'all',
      viewportLod,
      effectiveBbox,
    );
    queryClient.setQueryData(activeKey, updated);
    queryClient.invalidateQueries({
      queryKey: ['traffic-network', activeCitySlug],
      predicate: (q) =>
        q.queryKey[2] !== activeKey[2] ||
        q.queryKey[3] !== activeKey[3] ||
        q.queryKey[4] !== activeKey[4],
    });
    queryClient.invalidateQueries({ queryKey: ['overview-kpis', activeCitySlug] });
  };

  const incidentMutation = useMutation({
    mutationFn: (payload: SimulateIncidentPayload) =>
      simulateTrafficIncident({ district: 'all', ...payload }),
    onMutate: () => {
      markLocalSimMutation('traffic');
      setIsMutating(true);
    },
    onSuccess: applyUpdatedNetwork,
    onError: reportError,
    onSettled: () => setIsMutating(false),
  });

  const demandMutation = useMutation({
    mutationFn: (payload: SimulateDemandPayload) =>
      simulateTrafficDemand({ district: 'all', ...payload }),
    onMutate: () => {
      markLocalSimMutation('traffic');
      setIsMutating(true);
    },
    onSuccess: applyUpdatedNetwork,
    onError: reportError,
    onSettled: () => setIsMutating(false),
  });

  const resetMutation = useMutation({
    mutationFn: (district: TrafficDistrictFilter = 'all') =>
      resetTrafficSimulation({ district }),
    onMutate: () => {
      markLocalSimMutation('traffic');
      setIsMutating(true);
    },
    onSuccess: applyUpdatedNetwork,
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

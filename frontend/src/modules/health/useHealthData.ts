import { useEffect } from 'react';
import {
  keepPreviousData,
  useMutation,
  useQuery,
  useQueryClient,
} from '@tanstack/react-query';
import {
  fetchHealthNetwork,
  resetHealthSimulation,
  simulateHealthIsochrone,
  simulateHealthSurge,
} from './api';
import { useHealthStore } from './useHealthStore';
import { useCommandStore } from '../../store/useCommandStore';
import { updatePerfMeta } from '../../lib/usePerfTelemetry';
import { markLocalSimMutation } from '../../lib/ws';
import type {
  HealthApiDistrict,
  HealthNetworkResponse,
  SimulateIsochronePayload,
  SimulateSurgePayload,
} from './types';

type WithProjectionMeta<T> = T & {
  meta?: {
    culled_ratio_pct?: number;
  };
};

export const HEALTH_QUERY_KEYS = {
  network: (
    city = 'istanbul',
    district: HealthApiDistrict = 'all',
    lod: 0 | 1 | 2 = 2,
    bbox: string | null = null,
  ) => ['health-network', city, district, lod, bbox] as const,
};

export function useHealthNetworkQuery(
  enabled = true,
  district: HealthApiDistrict = 'all',
) {
  const activeCitySlug = useCommandStore((s) => s.activeCitySlug);
  const viewportLod = useCommandStore((s) => s.viewportLod);
  const viewportBbox = useCommandStore((s) => s.viewportBbox);
  const effectiveBbox = viewportLod === 0 ? null : viewportBbox;

  const query = useQuery({
    queryKey: HEALTH_QUERY_KEYS.network(
      activeCitySlug,
      district,
      viewportLod,
      effectiveBbox,
    ),
    queryFn: async () => {
      const data = (await fetchHealthNetwork(
        district,
        viewportLod,
        effectiveBbox,
      )) as WithProjectionMeta<HealthNetworkResponse>;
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
    const meta = (query.data as WithProjectionMeta<HealthNetworkResponse> | undefined)?.meta;
    if (typeof meta?.culled_ratio_pct === 'number') {
      updatePerfMeta({ culledRatioPct: meta.culled_ratio_pct });
    }
  }, [enabled, query.data]);

  return query;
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

  const applyUpdatedNetwork = (updated: HealthNetworkResponse) => {
    markLocalSimMutation('health');
    const { viewportLod, viewportBbox } = useCommandStore.getState();
    const effectiveBbox = viewportLod === 0 ? null : viewportBbox;
    const activeKey = HEALTH_QUERY_KEYS.network(
      activeCitySlug,
      'all',
      viewportLod,
      effectiveBbox,
    );
    queryClient.setQueryData(activeKey, updated);
    queryClient.invalidateQueries({
      queryKey: ['health-network', activeCitySlug],
      predicate: (q) =>
        q.queryKey[2] !== activeKey[2] ||
        q.queryKey[3] !== activeKey[3] ||
        q.queryKey[4] !== activeKey[4],
    });
    queryClient.invalidateQueries({ queryKey: ['overview-kpis', activeCitySlug] });
  };

  const isochroneMutation = useMutation({
    mutationFn: (payload: SimulateIsochronePayload) =>
      simulateHealthIsochrone({ district: 'all', ...payload }),
    onMutate: () => {
      markLocalSimMutation('health');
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
      markLocalSimMutation('health');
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
      markLocalSimMutation('health');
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

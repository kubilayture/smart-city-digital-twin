import { useEffect } from 'react';
import {
  keepPreviousData,
  useMutation,
  useQuery,
  useQueryClient,
} from '@tanstack/react-query';
import {
  fetchWaterDams,
  fetchWaterNetwork,
  resetWaterSimulation,
  simulateWaterBurst,
  simulateWaterValve,
} from './api';
import { useWaterStore } from './useWaterStore';
import { useCommandStore } from '../../store/useCommandStore';
import { updatePerfMeta } from '../../lib/usePerfTelemetry';
import { markLocalSimMutation } from '../../lib/ws';
import type {
  SimulateBurstPayload,
  SimulateValvePayload,
  WaterDistrictFilter,
  WaterNetworkResponse,
} from './types';

type WithProjectionMeta<T> = T & {
  meta?: {
    culled_ratio_pct?: number;
  };
};

export const WATER_QUERY_KEYS = {
  dams: (city = 'istanbul') => ['water-dams', city] as const,
  network: (
    city = 'istanbul',
    district: WaterDistrictFilter = 'all',
    lod: 0 | 1 | 2 = 2,
    bbox: string | null = null,
  ) => ['water-network', city, district, lod, bbox] as const,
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
  const viewportLod = useCommandStore((s) => s.viewportLod);
  const viewportBbox = useCommandStore((s) => s.viewportBbox);
  const effectiveBbox = viewportLod === 0 ? null : viewportBbox;

  const query = useQuery({
    queryKey: WATER_QUERY_KEYS.network(
      activeCitySlug,
      district,
      viewportLod,
      effectiveBbox,
    ),
    queryFn: async () => {
      const data = (await fetchWaterNetwork(
        district,
        viewportLod,
        effectiveBbox,
      )) as WithProjectionMeta<WaterNetworkResponse>;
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
    const meta = (query.data as WithProjectionMeta<WaterNetworkResponse> | undefined)?.meta;
    if (typeof meta?.culled_ratio_pct === 'number') {
      updatePerfMeta({ culledRatioPct: meta.culled_ratio_pct });
    }
  }, [enabled, query.data]);

  return query;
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

  const applyUpdatedNetwork = (updated: WaterNetworkResponse) => {
    markLocalSimMutation('water');
    const { viewportLod, viewportBbox } = useCommandStore.getState();
    const effectiveBbox = viewportLod === 0 ? null : viewportBbox;
    const activeKey = WATER_QUERY_KEYS.network(
      activeCitySlug,
      'all',
      viewportLod,
      effectiveBbox,
    );
    queryClient.setQueryData(activeKey, updated);
    queryClient.invalidateQueries({
      queryKey: ['water-network', activeCitySlug],
      predicate: (q) =>
        q.queryKey[2] !== activeKey[2] ||
        q.queryKey[3] !== activeKey[3] ||
        q.queryKey[4] !== activeKey[4],
    });
    queryClient.invalidateQueries({ queryKey: ['overview-kpis', activeCitySlug] });
  };

  const valveMutation = useMutation({
    mutationFn: (payload: SimulateValvePayload) =>
      simulateWaterValve({ district: 'all', ...payload }),
    onMutate: () => {
      markLocalSimMutation('water');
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
      markLocalSimMutation('water');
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
      markLocalSimMutation('water');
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

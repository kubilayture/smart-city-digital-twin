import { useEffect } from 'react';
import {
  keepPreviousData,
  useMutation,
  useQuery,
  useQueryClient,
} from '@tanstack/react-query';
import {
  fetchEnergyNetwork,
  resetEnergySimulation,
  simulateEnergyFault,
  simulateEnergyPeakLoad,
} from './api';
import { useEnergyStore } from './useEnergyStore';
import { useCommandStore } from '../../store/useCommandStore';
import { updatePerfMeta } from '../../lib/usePerfTelemetry';
import { markLocalSimMutation } from '../../lib/ws';
import type {
  EnergyDistrictFilter,
  EnergyNetworkResponse,
  SimulateEnergyFaultPayload,
  SimulateEnergyPeakLoadPayload,
} from './types';

type WithProjectionMeta<T> = T & {
  meta?: {
    culled_ratio_pct?: number;
  };
};

export const ENERGY_QUERY_KEYS = {
  network: (
    city = 'istanbul',
    district: EnergyDistrictFilter = 'all',
    lod: 0 | 1 | 2 = 2,
    bbox: string | null = null,
  ) => ['energy-network', city, district, lod, bbox] as const,
};

export function useEnergyNetworkQuery(
  enabled = true,
  district: EnergyDistrictFilter = 'all',
) {
  const activeCitySlug = useCommandStore((s) => s.activeCitySlug);
  const viewportLod = useCommandStore((s) => s.viewportLod);
  const viewportBbox = useCommandStore((s) => s.viewportBbox);
  const effectiveBbox = viewportLod === 0 ? null : viewportBbox;

  const query = useQuery({
    queryKey: ENERGY_QUERY_KEYS.network(
      activeCitySlug,
      district,
      viewportLod,
      effectiveBbox,
    ),
    queryFn: async () => {
      const data = (await fetchEnergyNetwork(
        district,
        viewportLod,
        effectiveBbox,
      )) as WithProjectionMeta<EnergyNetworkResponse>;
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
    const meta = (query.data as WithProjectionMeta<EnergyNetworkResponse> | undefined)?.meta;
    if (typeof meta?.culled_ratio_pct === 'number') {
      updatePerfMeta({ culledRatioPct: meta.culled_ratio_pct });
    }
  }, [enabled, query.data]);

  return query;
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

  const applyUpdatedNetwork = (updated: EnergyNetworkResponse) => {
    markLocalSimMutation('energy');
    const { viewportLod, viewportBbox } = useCommandStore.getState();
    const effectiveBbox = viewportLod === 0 ? null : viewportBbox;
    const activeKey = ENERGY_QUERY_KEYS.network(
      activeCitySlug,
      'all',
      viewportLod,
      effectiveBbox,
    );
    queryClient.setQueryData(activeKey, updated);
    queryClient.invalidateQueries({
      queryKey: ['energy-network', activeCitySlug],
      predicate: (q) =>
        q.queryKey[2] !== activeKey[2] ||
        q.queryKey[3] !== activeKey[3] ||
        q.queryKey[4] !== activeKey[4],
    });
    queryClient.invalidateQueries({ queryKey: ['overview-kpis', activeCitySlug] });
  };

  const faultMutation = useMutation({
    mutationFn: (payload: SimulateEnergyFaultPayload) =>
      simulateEnergyFault({ district: 'all', ...payload }),
    onMutate: () => {
      markLocalSimMutation('energy');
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
      markLocalSimMutation('energy');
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
      markLocalSimMutation('energy');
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

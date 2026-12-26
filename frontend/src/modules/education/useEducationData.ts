import { useEffect } from 'react';
import {
  keepPreviousData,
  useMutation,
  useQuery,
  useQueryClient,
} from '@tanstack/react-query';
import {
  fetchEducationNetwork,
  resetEducationSimulation,
  simulateEducationPlace,
  simulateEducationRushHour,
} from './api';
import { useEducationStore } from './useEducationStore';
import { useCommandStore } from '../../store/useCommandStore';
import { updatePerfMeta } from '../../lib/usePerfTelemetry';
import { markLocalSimMutation } from '../../lib/ws';
import type {
  EducationApiDistrict,
  EducationNetworkResponse,
  SimulatePlaceFacilityPayload,
  SimulateRushHourPayload,
} from './types';

type WithProjectionMeta<T> = T & {
  meta?: {
    culled_ratio_pct?: number;
  };
};

export const EDUCATION_QUERY_KEYS = {
  network: (
    city = 'istanbul',
    district: EducationApiDistrict = 'all',
    lod: 0 | 1 | 2 = 2,
    bbox: string | null = null,
  ) => ['education-network', city, district, lod, bbox] as const,
};

export function useEducationNetworkQuery(
  enabled = true,
  district: EducationApiDistrict = 'all',
) {
  const activeCitySlug = useCommandStore((s) => s.activeCitySlug);
  const viewportLod = useCommandStore((s) => s.viewportLod);
  const viewportBbox = useCommandStore((s) => s.viewportBbox);
  const effectiveBbox = viewportLod === 0 ? null : viewportBbox;

  const query = useQuery({
    queryKey: EDUCATION_QUERY_KEYS.network(
      activeCitySlug,
      district,
      viewportLod,
      effectiveBbox,
    ),
    queryFn: async () => {
      const data = (await fetchEducationNetwork(
        district,
        viewportLod,
        effectiveBbox,
      )) as WithProjectionMeta<EducationNetworkResponse>;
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
    const meta = (query.data as WithProjectionMeta<EducationNetworkResponse> | undefined)?.meta;
    if (typeof meta?.culled_ratio_pct === 'number') {
      updatePerfMeta({ culledRatioPct: meta.culled_ratio_pct });
    }
  }, [enabled, query.data]);

  return query;
}

export function useEducationSimMutations() {
  const queryClient = useQueryClient();
  const activeCitySlug = useCommandStore((s) => s.activeCitySlug);
  const addAlert = useCommandStore((s) => s.addAlert);
  const setIsMutating = useEducationStore((s) => s.setIsMutating);

  const reportError = (err: unknown) => {
    addAlert(
      {
        id: `err-edu-${Date.now()}`,
        title: 'Eğitim Simülasyonu Hatası',
        message: err instanceof Error ? err.message : 'İşlem tamamlanamadı.',
        domain: 'education',
        severity: 'warning',
        created_at: new Date().toISOString(),
        acknowledged: true,
      },
      true,
    );
  };

  const applyUpdatedNetwork = (updated: EducationNetworkResponse) => {
    markLocalSimMutation('education');
    const { viewportLod, viewportBbox } = useCommandStore.getState();
    const effectiveBbox = viewportLod === 0 ? null : viewportBbox;
    const activeKey = EDUCATION_QUERY_KEYS.network(
      activeCitySlug,
      'all',
      viewportLod,
      effectiveBbox,
    );
    queryClient.setQueryData(activeKey, updated);
    queryClient.invalidateQueries({
      queryKey: ['education-network', activeCitySlug],
      predicate: (q) =>
        q.queryKey[2] !== activeKey[2] ||
        q.queryKey[3] !== activeKey[3] ||
        q.queryKey[4] !== activeKey[4],
    });
    queryClient.invalidateQueries({ queryKey: ['overview-kpis', activeCitySlug] });
  };

  const placeMutation = useMutation({
    mutationFn: (payload: SimulatePlaceFacilityPayload) =>
      simulateEducationPlace({ district: 'all', ...payload }),
    onMutate: () => {
      markLocalSimMutation('education');
      setIsMutating(true);
    },
    onSuccess: applyUpdatedNetwork,
    onError: reportError,
    onSettled: () => setIsMutating(false),
  });

  const rushHourMutation = useMutation({
    mutationFn: (payload: SimulateRushHourPayload) =>
      simulateEducationRushHour({ district: 'all', ...payload }),
    onMutate: () => {
      markLocalSimMutation('education');
      setIsMutating(true);
    },
    onSuccess: applyUpdatedNetwork,
    onError: reportError,
    onSettled: () => setIsMutating(false),
  });

  const resetMutation = useMutation({
    mutationFn: (district: EducationApiDistrict = 'all') =>
      resetEducationSimulation({ district }),
    onMutate: () => {
      markLocalSimMutation('education');
      setIsMutating(true);
    },
    onSuccess: applyUpdatedNetwork,
    onError: reportError,
    onSettled: () => setIsMutating(false),
  });

  return {
    placeMutation,
    rushHourMutation,
    resetMutation,
    isPending:
      placeMutation.isPending ||
      rushHourMutation.isPending ||
      resetMutation.isPending,
  };
}

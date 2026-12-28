import { useEffect } from 'react';
import {
  keepPreviousData,
  useQuery,
  useQueryClient,
  type UseQueryResult,
} from '@tanstack/react-query';
import { useCommandStore } from '../store/useCommandStore';
import { updatePerfMeta } from './usePerfTelemetry';
import { markLocalSimMutation } from './ws';

export type WithProjectionMeta<T> = T & {
  meta?: {
    culled_ratio_pct?: number;
  };
};

export type NetworkQueryKey = readonly [string, string, string, 0 | 1 | 2, string | null];

export interface DomainNetworkConfig<TResponse, TDistrict extends string = string> {
  domain: string;
  queryPrefix: string;
  errorTitle: string;
  fetcher: (district: TDistrict, lod: 0 | 1 | 2, bbox: string | null) => Promise<TResponse>;
  staleTime?: number;
}

export function buildDomainNetworkKey(
  queryPrefix: string,
  city = 'istanbul',
  district = 'all',
  lod: 0 | 1 | 2 = 2,
  bbox: string | null = null,
): NetworkQueryKey {
  return [queryPrefix, city, district, lod, bbox] as const;
}

/**
 * Shared LOD- & BBox-aware TanStack Query hook factory for all 5 domain simulation networks.
 * Eliminates 5x duplicated query/perf-meta/keepPreviousData boilerplate while preserving exact cache keys.
 */
export function createDomainNetworkQueryHook<TResponse, TDistrict extends string = string>(
  config: DomainNetworkConfig<TResponse, TDistrict>,
) {
  return function useDomainNetworkQuery(
    enabled = true,
    district = 'all' as TDistrict,
  ): UseQueryResult<WithProjectionMeta<TResponse>, Error> {
    const activeCitySlug = useCommandStore((s) => s.activeCitySlug);
    const viewportLod = useCommandStore((s) => s.viewportLod);
    const viewportBbox = useCommandStore((s) => s.viewportBbox);
    const effectiveBbox = viewportLod === 0 ? null : viewportBbox;

    const query = useQuery({
      queryKey: buildDomainNetworkKey(
        config.queryPrefix,
        activeCitySlug,
        district,
        viewportLod,
        effectiveBbox,
      ),
      queryFn: async () => {
        const data = (await config.fetcher(
          district,
          viewportLod,
          effectiveBbox,
        )) as WithProjectionMeta<TResponse>;
        if (typeof data?.meta?.culled_ratio_pct === 'number') {
          updatePerfMeta({ culledRatioPct: data.meta.culled_ratio_pct });
        }
        return data;
      },
      enabled,
      placeholderData: keepPreviousData,
      staleTime: config.staleTime ?? 15_000,
      retry: 1,
    });

    useEffect(() => {
      if (!enabled) return;
      const meta = query.data?.meta;
      if (typeof meta?.culled_ratio_pct === 'number') {
        updatePerfMeta({ culledRatioPct: meta.culled_ratio_pct });
      }
    }, [enabled, query.data]);

    return query;
  };
}

/**
 * Shared mutation lifecycle helpers (`reportError`, `applyUpdatedNetwork`, `onMutateMark`)
 * eliminating 5x duplicated cache-update + WS-echo suppression boilerplate across domain hooks.
 */
export function useDomainMutationHelpers<TResponse>(params: {
  domain: string;
  queryPrefix: string;
  errorTitle: string;
  extraInvalidatePrefixes?: readonly string[];
}) {
  const queryClient = useQueryClient();
  const activeCitySlug = useCommandStore((s) => s.activeCitySlug);
  const addAlert = useCommandStore((s) => s.addAlert);

  const reportError = (err: unknown) => {
    addAlert(
      {
        id: `err-${params.domain}-${Date.now()}`,
        title: params.errorTitle,
        message: err instanceof Error ? err.message : 'İşlem tamamlanamadı.',
        domain: params.domain,
        severity: 'warning',
        created_at: new Date().toISOString(),
        acknowledged: true,
      },
      true,
    );
  };

  const applyUpdatedNetwork = (updated: TResponse) => {
    markLocalSimMutation(params.domain);
    const { viewportLod, viewportBbox } = useCommandStore.getState();
    const effectiveBbox = viewportLod === 0 ? null : viewportBbox;
    const activeKey = buildDomainNetworkKey(
      params.queryPrefix,
      activeCitySlug,
      'all',
      viewportLod,
      effectiveBbox,
    );
    queryClient.setQueryData(activeKey, updated);
    queryClient.invalidateQueries({
      queryKey: [params.queryPrefix, activeCitySlug],
      predicate: (q) =>
        q.queryKey[2] !== activeKey[2] ||
        q.queryKey[3] !== activeKey[3] ||
        q.queryKey[4] !== activeKey[4],
    });
    queryClient.invalidateQueries({ queryKey: ['overview-kpis', activeCitySlug] });
    for (const extra of params.extraInvalidatePrefixes ?? []) {
      queryClient.invalidateQueries({ queryKey: [extra, activeCitySlug] });
    }
  };

  return {
    activeCitySlug,
    reportError,
    applyUpdatedNetwork,
    markMutating: () => markLocalSimMutation(params.domain),
  };
}

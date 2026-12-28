import { useMutation } from '@tanstack/react-query';
import {
  fetchTrafficNetwork,
  resetTrafficSimulation,
  simulateTrafficDemand,
  simulateTrafficIncident,
} from './api';
import { useTrafficStore } from './useTrafficStore';
import {
  buildDomainNetworkKey,
  createDomainNetworkQueryHook,
  useDomainMutationHelpers,
} from '../../lib/createDomainNetworkHooks';
import type {
  SimulateDemandPayload,
  SimulateIncidentPayload,
  TrafficDistrictFilter,
  TrafficNetworkResponse,
} from './types';

export const TRAFFIC_QUERY_KEYS = {
  network: (
    city = 'istanbul',
    district: TrafficDistrictFilter = 'all',
    lod: 0 | 1 | 2 = 2,
    bbox: string | null = null,
  ) => buildDomainNetworkKey('traffic-network', city, district, lod, bbox),
};

export const useTrafficNetworkQuery = createDomainNetworkQueryHook<
  TrafficNetworkResponse,
  TrafficDistrictFilter
>({
  domain: 'traffic',
  queryPrefix: 'traffic-network',
  errorTitle: 'Trafik Simülasyonu Hatası',
  fetcher: fetchTrafficNetwork,
});

export function useTrafficSimMutations() {
  const setIsMutating = useTrafficStore((s) => s.setIsMutating);
  const { reportError, applyUpdatedNetwork, markMutating } =
    useDomainMutationHelpers<TrafficNetworkResponse>({
      domain: 'traffic',
      queryPrefix: 'traffic-network',
      errorTitle: 'Trafik Simülasyonu Hatası',
    });

  const incidentMutation = useMutation({
    mutationFn: (payload: SimulateIncidentPayload) =>
      simulateTrafficIncident({ district: 'all', ...payload }),
    onMutate: () => {
      markMutating();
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
      markMutating();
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
      markMutating();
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

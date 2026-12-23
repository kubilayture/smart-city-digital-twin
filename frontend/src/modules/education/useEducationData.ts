import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  fetchEducationNetwork,
  resetEducationSimulation,
  simulateEducationPlace,
  simulateEducationRushHour,
} from './api';
import { useEducationStore } from './useEducationStore';
import { useCommandStore } from '../../store/useCommandStore';
import type {
  EducationApiDistrict,
  SimulatePlaceFacilityPayload,
  SimulateRushHourPayload,
} from './types';

export const EDUCATION_QUERY_KEYS = {
  network: (city = 'istanbul', district: EducationApiDistrict = 'all') =>
    ['education-network', city, district] as const,
};

export function useEducationNetworkQuery(
  enabled = true,
  district: EducationApiDistrict = 'all',
) {
  const activeCitySlug = useCommandStore((s) => s.activeCitySlug);
  return useQuery({
    queryKey: EDUCATION_QUERY_KEYS.network(activeCitySlug, district),
    queryFn: () => fetchEducationNetwork(district),
    enabled,
    staleTime: 15_000,
    retry: 1,
  });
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

  const placeMutation = useMutation({
    mutationFn: (payload: SimulatePlaceFacilityPayload) =>
      simulateEducationPlace({ district: 'all', ...payload }),
    onMutate: () => setIsMutating(true),
    onSuccess: (updated) => {
      queryClient.setQueryData(EDUCATION_QUERY_KEYS.network(activeCitySlug, 'all'), updated);
      queryClient.invalidateQueries({ queryKey: ['overview-kpis', activeCitySlug] });
    },
    onError: reportError,
    onSettled: () => setIsMutating(false),
  });

  const rushHourMutation = useMutation({
    mutationFn: (payload: SimulateRushHourPayload) =>
      simulateEducationRushHour({ district: 'all', ...payload }),
    onMutate: () => setIsMutating(true),
    onSuccess: (updated) => {
      queryClient.setQueryData(EDUCATION_QUERY_KEYS.network(activeCitySlug, 'all'), updated);
      queryClient.invalidateQueries({ queryKey: ['overview-kpis', activeCitySlug] });
    },
    onError: reportError,
    onSettled: () => setIsMutating(false),
  });

  const resetMutation = useMutation({
    mutationFn: (district: EducationApiDistrict = 'all') =>
      resetEducationSimulation({ district }),
    onMutate: () => setIsMutating(true),
    onSuccess: (updated) => {
      queryClient.setQueryData(EDUCATION_QUERY_KEYS.network(activeCitySlug, 'all'), updated);
      queryClient.invalidateQueries({ queryKey: ['overview-kpis', activeCitySlug] });
    },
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

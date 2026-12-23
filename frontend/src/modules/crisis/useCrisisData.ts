import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  compareScenarios,
  fetchCascadePresets,
  fetchCascadeStatus,
  resetCascadeSimulation,
  runCascadePreset,
} from './api';
import { useCrisisStore } from './useCrisisStore';
import { useCommandStore } from '../../store/useCommandStore';

export const CRISIS_QUERY_KEYS = {
  presets: (city = 'istanbul') => ['cascade-presets', city] as const,
  status: (city = 'istanbul') => ['cascade-status', city] as const,
  compare: (city: string, aId: string, bId: string) =>
    ['cascade-compare', city, aId, bId] as const,
};

function invalidateAllModules(queryClient: ReturnType<typeof useQueryClient>, city: string) {
  queryClient.invalidateQueries({ queryKey: ['cascade-status', city] });
  queryClient.invalidateQueries({ queryKey: ['water-network', city] });
  queryClient.invalidateQueries({ queryKey: ['water-dams', city] });
  queryClient.invalidateQueries({ queryKey: ['traffic-network', city] });
  queryClient.invalidateQueries({ queryKey: ['energy-network', city] });
  queryClient.invalidateQueries({ queryKey: ['health-network', city] });
  queryClient.invalidateQueries({ queryKey: ['education-network', city] });
  queryClient.invalidateQueries({ queryKey: ['overview-kpis', city] });
}

export function useCascadePresetsQuery(enabled = true) {
  const activeCitySlug = useCommandStore((s) => s.activeCitySlug);
  return useQuery({
    queryKey: CRISIS_QUERY_KEYS.presets(activeCitySlug),
    queryFn: fetchCascadePresets,
    enabled,
    staleTime: 5 * 60_000,
    retry: 1,
  });
}

export function useCascadeStatusQuery(enabled = true) {
  const activeCitySlug = useCommandStore((s) => s.activeCitySlug);
  return useQuery({
    queryKey: CRISIS_QUERY_KEYS.status(activeCitySlug),
    queryFn: fetchCascadeStatus,
    enabled,
    staleTime: 10_000,
    retry: 1,
  });
}

export function useCascadeCompareQuery(
  scenarioAId: string | null,
  scenarioBId: string | null,
  enabled = true,
) {
  const activeCitySlug = useCommandStore((s) => s.activeCitySlug);
  const valid = Boolean(enabled && scenarioAId && scenarioBId && scenarioAId !== scenarioBId);
  return useQuery({
    queryKey: CRISIS_QUERY_KEYS.compare(activeCitySlug, scenarioAId ?? '', scenarioBId ?? ''),
    queryFn: () => compareScenarios(scenarioAId!, scenarioBId!),
    enabled: valid,
    staleTime: 10_000,
    retry: 1,
  });
}

export function useCascadeSimMutations() {
  const queryClient = useQueryClient();
  const activeCitySlug = useCommandStore((s) => s.activeCitySlug);
  const addAlert = useCommandStore((s) => s.addAlert);
  const setIsMutating = useCrisisStore((s) => s.setIsMutating);
  const setSelectedStepIndex = useCrisisStore((s) => s.setSelectedStepIndex);
  const setSimState = useCommandStore((s) => s.setSimState);

  const reportError = (err: unknown) => {
    addAlert(
      {
        id: `err-crisis-${Date.now()}`,
        title: 'Kriz Tatbikatı Hatası',
        message: err instanceof Error ? err.message : 'İşlem tamamlanamadı.',
        domain: 'crisis',
        severity: 'warning',
        created_at: new Date().toISOString(),
        acknowledged: true,
      },
      true,
    );
  };

  const runMutation = useMutation({
    mutationFn: (presetId: string) => runCascadePreset(presetId),
    onMutate: () => setIsMutating(true),
    onSuccess: (updated) => {
      queryClient.setQueryData(CRISIS_QUERY_KEYS.status(activeCitySlug), updated);
      setSelectedStepIndex(null);
      if (updated.active_preset) {
        setSimState({
          active: true,
          scenario_id: updated.active_preset.id,
          scenario_name: updated.active_preset.short_title || updated.active_preset.name,
          domain: 'crisis',
          updated_at: updated.timestamp || new Date().toISOString(),
        });
      }
      invalidateAllModules(queryClient, activeCitySlug);
    },
    onError: reportError,
    onSettled: () => setIsMutating(false),
  });

  const resetMutation = useMutation({
    mutationFn: () => resetCascadeSimulation(),
    onMutate: () => setIsMutating(true),
    onSuccess: (updated) => {
      queryClient.setQueryData(CRISIS_QUERY_KEYS.status(activeCitySlug), updated);
      setSelectedStepIndex(null);
      setSimState(null);
      invalidateAllModules(queryClient, activeCitySlug);
    },
    onError: reportError,
    onSettled: () => setIsMutating(false),
  });

  return {
    runMutation,
    resetMutation,
    isPending: runMutation.isPending || resetMutation.isPending,
  };
}

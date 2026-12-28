import { useState } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { createScenario } from '../lib/api';
import { useCommandStore } from '../store/useCommandStore';
import type { CreateScenarioPayload } from '../types';

/**
 * Reusable mutation hook for saving a simulation snapshot into PostgreSQL `/api/v1/scenarios`
 * with automatic city-scoped cache invalidation, `simState` badge sync, and 3s confirmation toast.
 */
export function useSaveScenarioAction(
  domain: string,
  buildPayload: () => CreateScenarioPayload,
) {
  const queryClient = useQueryClient();
  const activeCitySlug = useCommandStore((s) => s.activeCitySlug);
  const setSimState = useCommandStore((s) => s.setSimState);
  const [savedToast, setSavedToast] = useState(false);

  const mutation = useMutation({
    mutationFn: () => createScenario(buildPayload()),
    onSuccess: (created) => {
      queryClient.invalidateQueries({ queryKey: ['scenarios', activeCitySlug] });
      queryClient.invalidateQueries({ queryKey: ['scenarios'] });
      setSimState({
        active: true,
        scenario_id: created.id,
        scenario_name: created.name,
        domain,
        updated_at: new Date().toISOString(),
      });
      setSavedToast(true);
      window.setTimeout(() => setSavedToast(false), 3000);
    },
  });

  return {
    saveScenario: () => mutation.mutate(),
    isSaving: mutation.isPending,
    savedToast,
  };
}

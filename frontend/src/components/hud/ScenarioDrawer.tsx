import { useState, type FormEvent } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { FlaskConical, GitCompareArrows, Play, Plus, Trash2, X } from 'lucide-react';
import { applyScenario, createScenario, deleteScenario } from '../../lib/api';
import { invalidateAllCityModules } from '../../lib/queryInvalidation';
import { cn, DOMAIN_LABELS, formatTimeShort, MODULE_CONFIGS } from '../../lib/utils';
import { useCommandStore } from '../../store/useCommandStore';
import { useCrisisStore } from '../../modules/crisis/useCrisisStore';
import { useCascadeStatusQuery } from '../../modules/crisis/useCrisisData';
import { safeNum as safeCrisisNum } from '../../modules/crisis/utils';
import type { ScenarioItem } from '../../types';

interface ScenarioDrawerProps {
  scenarios: ScenarioItem[];
  isLoading: boolean;
}

export function ScenarioDrawer({ scenarios, isLoading }: ScenarioDrawerProps) {
  const queryClient = useQueryClient();
  const activeCitySlug = useCommandStore((s) => s.activeCitySlug);
  const cities = useCommandStore((s) => s.cities);
  const activeModule = useCommandStore((s) => s.activeModule);
  const simState = useCommandStore((s) => s.simState);
  const setScenariosDrawerOpen = useCommandStore((s) => s.setScenariosDrawerOpen);
  const setSimState = useCommandStore((s) => s.setSimState);
  const openCompareModal = useCrisisStore((s) => s.openCompareModal);

  const activeCity = cities.find((c) => c.slug === activeCitySlug) ?? cities[0];
  const firstPilot = activeCity?.pilots?.[0];
  const modCfg = MODULE_CONFIGS[activeModule];

  const { data: cascadeStatus } = useCascadeStatusQuery(true);

  const [name, setName] = useState('');
  const [description, setDescription] = useState('');
  const [formError, setFormError] = useState<string | null>(null);

  const createMutation = useMutation({
    mutationFn: createScenario,
    onSuccess: (created) => {
      queryClient.invalidateQueries({ queryKey: ['scenarios', activeCitySlug] });
      setName('');
      setDescription('');
      setFormError(null);
      setSimState({
        active: true,
        scenario_id: created.id,
        scenario_name: created.name,
        domain: created.domain ?? modCfg.domain,
        updated_at: new Date().toISOString(),
      });
    },
    onError: (err: Error) => {
      setFormError(err.message || 'Senaryo kaydedilemedi.');
    },
  });

  const applyMutation = useMutation({
    mutationFn: applyScenario,
    onSuccess: (res) => {
      queryClient.invalidateQueries({ queryKey: ['scenarios', activeCitySlug] });
      invalidateAllCityModules(queryClient, activeCitySlug);
      setSimState({
        active: true,
        scenario_id: res.scenario.id,
        scenario_name: res.scenario.name,
        domain: res.scenario.domain,
        updated_at: new Date().toISOString(),
      });
    },
  });

  const deleteMutation = useMutation({
    mutationFn: deleteScenario,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['scenarios', activeCitySlug] });
    },
  });

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    const trimmed = name.trim();
    if (!trimmed) {
      setFormError('Lütfen bir senaryo adı girin.');
      return;
    }
    const snapshotParameters: Record<string, unknown> = {
      module: activeModule,
      captured_at: new Date().toISOString(),
    };
    if (cascadeStatus) {
      snapshotParameters.preset_id = cascadeStatus.active_preset?.id ?? null;
      snapshotParameters.overall_risk_score = Math.round(
        safeCrisisNum(cascadeStatus.overall_risk_score, 0),
      );
      snapshotParameters.totals = cascadeStatus.totals ?? {};
    }
    createMutation.mutate({
      name: trimmed,
      description: description.trim() || `${modCfg.label} modülü What-If anlık görüntüsü`,
      domain: activeModule === 'crisis' ? 'crisis' : modCfg.domain,
      parameters: snapshotParameters,
    });
  };

  return (
    <div className="hud-glass pointer-events-auto mb-2.5 w-full max-w-full rounded-2xl p-4 shadow-2xl xl:max-w-[660px]">
      <div className="flex items-center justify-between border-b border-cyan-500/15 pb-2.5">
        <div className="flex items-center gap-2">
          <FlaskConical className="h-4 w-4 text-cyan-300" />
          <h3 className="text-sm font-semibold text-slate-50">What-If Senaryo Yönetimi</h3>
          <span className="rounded bg-cyan-500/15 px-1.5 py-0.5 font-mono text-[10px] text-cyan-300">
            {scenarios.length} kayıt
          </span>
        </div>
        <div className="flex items-center gap-1.5">
          <button
            type="button"
            onClick={() => {
              setScenariosDrawerOpen(false);
              openCompareModal();
            }}
            className="inline-flex items-center gap-1 whitespace-nowrap rounded-lg border border-purple-400/50 bg-purple-500/20 px-2.5 py-1 text-[11px] font-semibold text-purple-100 transition hover:bg-purple-500/35 cursor-pointer"
            title="Kayıtlı senaryoları yan yana karşılaştır"
          >
            <GitCompareArrows className="h-3.5 w-3.5 text-purple-300" />
            <span>Karşılaştır</span>
          </button>
          <button
            type="button"
            onClick={() => setScenariosDrawerOpen(false)}
            className="rounded-lg p-1 text-slate-400 hover:bg-slate-800 hover:text-white cursor-pointer"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
      </div>

      <div className="mt-3 grid grid-cols-1 gap-3 md:grid-cols-[1.05fr_1.2fr]">
        <form onSubmit={handleSubmit} className="hud-card space-y-2.5 rounded-xl p-3">
          <div className="text-xs font-semibold text-slate-200">
            Yeni Senaryo Anlık Görüntüsü
          </div>
          <input
            type="text"
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder={`Örn. ${firstPilot?.name ?? 'Merkez'} Pik Saat +20% Yük`}
            className="w-full rounded-lg border border-cyan-500/20 bg-slate-950/75 px-2.5 py-1.5 text-xs text-slate-100 placeholder:text-slate-500 focus:border-cyan-400/50 focus:outline-none"
          />
          <textarea
            rows={2}
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            placeholder="Kısa açıklama veya varsayımlar..."
            className="w-full resize-none rounded-lg border border-cyan-500/20 bg-slate-950/75 px-2.5 py-1.5 text-xs text-slate-100 placeholder:text-slate-500 focus:border-cyan-400/50 focus:outline-none"
          />
          {formError && <p className="text-[11px] text-rose-400">{formError}</p>}
          <button
            type="submit"
            disabled={createMutation.isPending}
            className="flex w-full items-center justify-center gap-1.5 rounded-lg border border-cyan-400/40 bg-cyan-500/25 px-3 py-1.5 text-xs font-semibold text-cyan-100 transition hover:bg-cyan-500/35 disabled:opacity-50 cursor-pointer"
          >
            <Plus className="h-3.5 w-3.5" />
            {createMutation.isPending ? 'Kaydediliyor...' : 'Senaryoyu Kaydet'}
          </button>
        </form>

        <div className="hud-scroll max-h-[195px] space-y-2 overflow-y-auto pr-1">
          {isLoading ? (
            <div className="py-8 text-center text-xs text-slate-400">
              Senaryolar yükleniyor...
            </div>
          ) : scenarios.length === 0 ? (
            <div className="rounded-xl border border-dashed border-slate-700/80 py-8 text-center text-xs text-slate-500">
              Henüz kayıtlı senaryo bulunmuyor.
            </div>
          ) : (
            scenarios.map((sc) => {
              const isActive =
                simState?.scenario_id !== undefined &&
                String(simState.scenario_id) === String(sc.id);
              return (
                <div
                  key={String(sc.id)}
                  className={cn(
                    'hud-card flex items-start justify-between gap-2 rounded-xl p-2.5 transition-colors',
                    isActive && 'border-cyan-400/50 bg-cyan-500/12',
                  )}
                >
                  <div className="min-w-0">
                    <div className="flex items-center gap-1.5">
                      <span className="truncate text-xs font-semibold text-slate-100">
                        {sc.name}
                      </span>
                      {sc.domain && (
                        <span className="shrink-0 rounded bg-slate-800 px-1.5 py-0.5 text-[10px] text-cyan-300">
                          {DOMAIN_LABELS[sc.domain] ?? sc.domain}
                        </span>
                      )}
                    </div>
                    {sc.description && (
                      <p className="mt-0.5 line-clamp-1 text-[11px] text-slate-400">
                        {sc.description}
                      </p>
                    )}
                    {sc.created_at && (
                      <span className="mt-1 inline-block font-mono text-[10px] text-slate-500">
                        {formatTimeShort(sc.created_at)}
                      </span>
                    )}
                  </div>
                  <div className="flex shrink-0 items-center gap-1">
                    <button
                      type="button"
                      onClick={() => applyMutation.mutate(sc.id)}
                      title="Senaryoyu Yükle"
                      className="rounded-lg border border-cyan-500/25 bg-cyan-500/15 p-1.5 text-cyan-300 hover:bg-cyan-500/30 cursor-pointer"
                    >
                      <Play className="h-3 w-3" />
                    </button>
                    <button
                      type="button"
                      onClick={() => deleteMutation.mutate(sc.id)}
                      disabled={deleteMutation.isPending}
                      title="Senaryoyu Sil"
                      className="rounded-lg border border-rose-500/25 bg-rose-500/10 p-1.5 text-rose-300 hover:bg-rose-500/25 cursor-pointer"
                    >
                      <Trash2 className="h-3 w-3" />
                    </button>
                  </div>
                </div>
              );
            })
          )}
        </div>
      </div>
    </div>
  );
}

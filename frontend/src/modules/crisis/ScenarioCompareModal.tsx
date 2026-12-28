import { useEffect, useMemo, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import {
  AlertCircle,
  ArrowDownRight,
  ArrowUpRight,
  GitCompareArrows,
  Minus,
  Sparkles,
  X,
} from 'lucide-react';
import { fetchScenarios } from '../../lib/api';
import { cn, DOMAIN_LABELS } from '../../lib/utils';
import { EChartBox } from '../../components/charts/EChartBox';
import { useCommandStore } from '../../store/useCommandStore';
import { useCrisisStore } from './useCrisisStore';
import { useCascadeCompareQuery } from './useCrisisData';
import { safeNum } from './utils';
import {
  buildCompareBarChartOption,
  formatMetricValue,
  getDeltaTone,
  mergeComparisonMetrics,
  type ExtendedScenarioItem,
} from './scenarioCompareUtils';

export function ScenarioCompareModal() {
  const activeCitySlug = useCommandStore((s) => s.activeCitySlug);
  const compareModalOpen = useCrisisStore((s) => s.compareModalOpen);
  const closeCompareModal = useCrisisStore((s) => s.closeCompareModal);

  const { data: scenarios = [], isLoading: isLoadingScenarios } = useQuery({
    queryKey: ['scenarios', activeCitySlug],
    queryFn: fetchScenarios,
    enabled: compareModalOpen,
    staleTime: 20_000,
    retry: 1,
  });

  const [scenarioAId, setScenarioAId] = useState<string>('');
  const [scenarioBId, setScenarioBId] = useState<string>('live');

  useEffect(() => {
    if (!compareModalOpen || scenarios.length === 0) return;

    const validIds = new Set(scenarios.map((s) => String(s.id)));
    if (!scenarioAId || !validIds.has(scenarioAId)) {
      setScenarioAId(String(scenarios[0].id));
    }
    if (scenarioBId !== 'live' && (!validIds.has(scenarioBId) || scenarioBId === scenarioAId)) {
      const alt = scenarios.find((s) => String(s.id) !== String(scenarios[0].id));
      setScenarioBId(alt ? String(alt.id) : 'live');
    }
  }, [compareModalOpen, scenarios, scenarioAId, scenarioBId]);

  useEffect(() => {
    if (!compareModalOpen) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') closeCompareModal();
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [compareModalOpen, closeCompareModal]);

  const {
    data: comparison,
    isLoading: isComparing,
    isError,
    error,
  } = useCascadeCompareQuery(
    scenarioAId || null,
    scenarioBId || null,
    compareModalOpen && Boolean(scenarioAId) && Boolean(scenarioBId),
  );

  const metrics = useMemo(
    () =>
      mergeComparisonMetrics(
        comparison?.metrics ?? [],
        scenarios as ExtendedScenarioItem[],
        scenarioAId,
        scenarioBId,
      ),
    [comparison?.metrics, scenarios, scenarioAId, scenarioBId],
  );

  const labelA = comparison?.scenario_a?.name || 'Senaryo A';
  const labelB = comparison?.scenario_b?.name || 'Senaryo B';

  const barChartOption = useMemo(
    () => buildCompareBarChartOption(metrics, labelA, labelB),
    [metrics, labelA, labelB],
  );

  if (!compareModalOpen) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-[#020612]/78 p-4 backdrop-blur-md"
      onClick={closeCompareModal}
    >
      <div
        className="hud-glass flex max-h-[88vh] w-full max-w-[820px] flex-col overflow-hidden rounded-2xl border border-purple-400/35 shadow-[0_0_50px_rgba(168,85,247,0.22)]"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="flex shrink-0 items-center justify-between border-b border-cyan-500/15 px-5 py-3.5">
          <div className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-xl border border-purple-400/45 bg-purple-500/20 text-purple-200">
              <GitCompareArrows className="h-4 w-4" />
            </div>
            <div>
              <h2 className="text-sm font-bold text-slate-50">
                Yan Yana What-If Senaryo Karşılaştırma
              </h2>
              <p className="text-[11px] text-slate-400">
                Kayıtlı PostgreSQL senaryoları ve canlı dijital ikiz durumu arasında metrik analizi
              </p>
            </div>
          </div>

          <button
            type="button"
            onClick={closeCompareModal}
            className="rounded-lg p-1.5 text-slate-400 transition hover:bg-slate-800 hover:text-white cursor-pointer"
            title="Kapat"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Selector Row */}
        <div className="grid shrink-0 grid-cols-1 gap-3 border-b border-slate-800/80 bg-slate-950/55 px-5 py-3 sm:grid-cols-2">
          <div>
            <label className="mb-1 flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-wider text-sky-300">
              <span className="h-2 w-2 rounded-full bg-sky-400" />
              Senaryo A (Referans)
            </label>
            <select
              value={scenarioAId}
              onChange={(e) => setScenarioAId(e.target.value)}
              disabled={scenarios.length === 0}
              className="w-full rounded-xl border border-sky-500/35 bg-slate-950/90 px-3 py-2 text-xs text-slate-100 focus:border-sky-400 focus:outline-none"
            >
              {scenarios.length === 0 ? (
                <option value="">Kayıtlı senaryo bulunamadı</option>
              ) : (
                scenarios.map((sc) => (
                  <option key={String(sc.id)} value={String(sc.id)}>
                    {sc.name} ({DOMAIN_LABELS[sc.domain ?? ''] ?? sc.domain ?? 'Genel'})
                  </option>
                ))
              )}
            </select>
          </div>

          <div>
            <label className="mb-1 flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-wider text-rose-300">
              <span className="h-2 w-2 rounded-full bg-rose-400" />
              Senaryo B (Karşılaştırılan)
            </label>
            <select
              value={scenarioBId}
              onChange={(e) => setScenarioBId(e.target.value)}
              className="w-full rounded-xl border border-rose-500/35 bg-slate-950/90 px-3 py-2 text-xs text-slate-100 focus:border-rose-400 focus:outline-none"
            >
              <option value="live">Canlı Mevcut Durum (Live)</option>
              {scenarios
                .filter((sc) => String(sc.id) !== scenarioAId)
                .map((sc) => (
                  <option key={String(sc.id)} value={String(sc.id)}>
                    {sc.name} ({DOMAIN_LABELS[sc.domain ?? ''] ?? sc.domain ?? 'Genel'})
                  </option>
                ))}
            </select>
          </div>
        </div>

        {/* Body */}
        <div className="hud-scroll min-h-0 flex-1 space-y-4 overflow-y-auto p-5">
          {isLoadingScenarios ? (
            <div className="py-12 text-center text-xs text-slate-400">
              Kayıtlı senaryolar yükleniyor...
            </div>
          ) : scenarios.length === 0 ? (
            <div className="rounded-xl border border-dashed border-slate-700/80 bg-slate-950/50 px-6 py-10 text-center">
              <Sparkles className="mx-auto mb-2 h-6 w-6 text-cyan-400" />
              <div className="text-sm font-semibold text-slate-200">
                Karşılaştırma için en az 1 kayıtlı senaryo gerekli
              </div>
              <p className="mt-1 text-xs text-slate-400">
                Herhangi bir modülde simülasyon çalıştırıp &ldquo;Senaryo Kaydet&rdquo; veya alt bardaki
                &ldquo;Senaryolar&rdquo; çekmecesinden bir anlık görüntü kaydedin; ardından canlı durumla
                veya başka senaryolarla yan yana kıyaslayabilirsiniz.
              </p>
            </div>
          ) : isComparing ? (
            <div className="space-y-3 py-6">
              <div className="h-44 animate-pulse rounded-xl bg-slate-900/70" />
              <div className="h-36 animate-pulse rounded-xl bg-slate-900/70" />
            </div>
          ) : isError ? (
            <div className="flex items-start gap-2.5 rounded-xl border border-rose-500/40 bg-rose-950/35 p-4 text-xs text-rose-200">
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-400" />
              <div>
                <div className="font-semibold">Karşılaştırma verisi alınamadı</div>
                <p className="mt-0.5 text-rose-300/80">
                  {error instanceof Error ? error.message : 'Bilinmeyen API hatası'}
                </p>
              </div>
            </div>
          ) : metrics.length > 0 ? (
            <>
              <div className="hud-card rounded-xl p-3.5">
                <div className="flex items-center justify-between gap-2">
                  <div>
                    <h3 className="text-xs font-semibold text-slate-100">
                      Metrik Karşılaştırma Grafiği (Normalize %0–%100)
                    </h3>
                    <p className="text-[10px] text-slate-400">
                      {labelA} vs {labelB} • Gerçek ham değerler araç ipucunda
                    </p>
                  </div>
                  <span className="shrink-0 whitespace-nowrap rounded bg-purple-500/15 px-2 py-0.5 font-mono text-[10px] text-purple-200">
                    {metrics.length} metrik
                  </span>
                </div>
                <div className="mt-2 h-[238px] w-full">
                  <EChartBox option={barChartOption} notMerge />
                </div>
              </div>

              <div className="hud-card overflow-hidden rounded-xl">
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead>
                      <tr className="border-b border-slate-800/90 bg-slate-950/75 text-[10px] uppercase tracking-wider text-slate-400">
                        <th className="px-3.5 py-2.5 font-semibold">Metrik</th>
                        <th className="px-3.5 py-2.5 text-right font-semibold text-sky-300">
                          {labelA}
                        </th>
                        <th className="px-3.5 py-2.5 text-right font-semibold text-rose-300">
                          {labelB}
                        </th>
                        <th className="px-3.5 py-2.5 text-right font-semibold">Fark (Δ)</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800/65">
                      {metrics.map((m) => {
                        const valA = safeNum(m.value_a, 0);
                        const valB = safeNum(m.value_b, 0);
                        const delta = safeNum(m.delta, valB - valA);
                        const { tone, pctText } = getDeltaTone(m);
                        const sign = delta > 0 ? '+' : '';

                        return (
                          <tr key={m.key} className="transition-colors hover:bg-slate-900/55">
                            <td className="px-3.5 py-2.5 font-medium text-slate-200">
                              <div>{m.label}</div>
                              {m.better_direction && (
                                <div className="text-[9.5px] text-slate-500">
                                  {m.better_direction === 'lower'
                                    ? 'Düşük daha iyi'
                                    : 'Yüksek daha iyi'}
                                </div>
                              )}
                            </td>
                            <td className="whitespace-nowrap px-3.5 py-2.5 text-right font-mono text-sky-200 tabular-nums">
                              {formatMetricValue(valA, m.unit)}
                            </td>
                            <td className="whitespace-nowrap px-3.5 py-2.5 text-right font-mono text-rose-200 tabular-nums">
                              {formatMetricValue(valB, m.unit)}
                            </td>
                            <td className="px-3.5 py-2.5 text-right">
                              <span
                                className={cn(
                                  'inline-flex items-center gap-1 whitespace-nowrap rounded-md border px-2 py-0.5 font-mono text-[11px] font-semibold tabular-nums',
                                  tone === 'good'
                                    ? 'border-emerald-400/50 bg-emerald-500/18 text-emerald-200'
                                    : tone === 'bad'
                                      ? 'border-rose-400/55 bg-rose-500/20 text-rose-200'
                                      : 'border-slate-700 bg-slate-900/80 text-slate-300',
                                )}
                              >
                                {delta > 0.0001 ? (
                                  <ArrowUpRight className="h-3 w-3" />
                                ) : delta < -0.0001 ? (
                                  <ArrowDownRight className="h-3 w-3" />
                                ) : (
                                  <Minus className="h-3 w-3" />
                                )}
                                <span>
                                  {sign}
                                  {formatMetricValue(delta, m.unit)}
                                </span>
                                {pctText && <span className="opacity-80">({pctText})</span>}
                              </span>
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </div>
            </>
          ) : (
            <div className="py-10 text-center text-xs text-slate-400">
              Karşılaştırma için metrik bulunamadı.
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

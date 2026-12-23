import { useEffect, useMemo, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import type { EChartsCoreOption } from 'echarts';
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
import { cn, DOMAIN_LABELS, formatNumber } from '../../lib/utils';
import { EChartBox } from '../../components/charts/EChartBox';
import { useCommandStore } from '../../store/useCommandStore';
import { useCrisisStore } from './useCrisisStore';
import { useCascadeCompareQuery } from './useCrisisData';
import { safeFixed, safeNum } from './utils';
import type { ScenarioCompareMetric } from './types';

function formatMetricValue(value: number, unit: string): string {
  const n = safeNum(value, 0);
  const decimals = Math.abs(n) < 100 && !Number.isInteger(n) ? 1 : 0;
  const formatted = formatNumber(n, decimals);
  return unit ? `${formatted} ${unit}` : formatted;
}

function getDeltaTone(metric: ScenarioCompareMetric): {
  tone: 'good' | 'bad' | 'neutral';
  pctText: string | null;
} {
  const a = safeNum(metric.value_a, 0);
  const delta = safeNum(metric.delta, safeNum(metric.value_b, 0) - a);

  let pctText: string | null = null;
  if (Math.abs(a) > 0.0001) {
    const pct = (delta / Math.abs(a)) * 100;
    if (Number.isFinite(pct)) {
      pctText = `${pct > 0 ? '+' : ''}${safeFixed(pct, 1)}%`;
    }
  }

  if (Math.abs(delta) < 0.0001) {
    return { tone: 'neutral', pctText: '0.0%' };
  }

  if (metric.better_direction === 'lower') {
    return { tone: delta < 0 ? 'good' : 'bad', pctText };
  }
  if (metric.better_direction === 'higher') {
    return { tone: delta > 0 ? 'good' : 'bad', pctText };
  }
  return { tone: 'neutral', pctText };
}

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

  // Auto-pick sensible defaults whenever modal opens or scenarios load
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

  // Close on Escape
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

  const metrics = comparison?.metrics ?? [];

  // Grouped ECharts Bar Chart comparing Scenario A vs Scenario B
  const barChartOption = useMemo<EChartsCoreOption>(() => {
    const labelA = comparison?.scenario_a?.name || 'Senaryo A';
    const labelB = comparison?.scenario_b?.name || 'Senaryo B';

    const shortLabel = (str: string) => (str.length > 15 ? `${str.slice(0, 14)}…` : str);

    // Normalize values to 0..100 scale per metric if ranges differ wildly so every metric is legible,
    // while keeping exact raw values in tooltips
    const maxPerMetric = metrics.map((m) =>
      Math.max(1, Math.abs(safeNum(m.value_a, 0)), Math.abs(safeNum(m.value_b, 0))),
    );

    const hasWideSpread =
      metrics.length > 1 &&
      Math.max(...maxPerMetric) / Math.max(1, Math.min(...maxPerMetric)) > 12;

    return {
      backgroundColor: 'transparent',
      animationDuration: 420,
      legend: {
        top: 0,
        right: 8,
        itemWidth: 10,
        itemHeight: 8,
        textStyle: { color: '#cbd5e1', fontSize: 10.5, fontFamily: 'Inter, sans-serif' },
        data: [labelA, labelB],
      },
      grid: {
        top: 32,
        right: 16,
        bottom: 42,
        left: 46,
      },
      tooltip: {
        trigger: 'axis',
        axisPointer: { type: 'shadow' },
        backgroundColor: 'rgba(5, 13, 29, 0.96)',
        borderColor: 'rgba(168, 85, 247, 0.45)',
        borderWidth: 1,
        textStyle: { color: '#e2e8f0', fontSize: 11 },
        formatter: (params: unknown) => {
          const arr = Array.isArray(params) ? params : [params];
          const first = arr[0] as { dataIndex?: number };
          const idx = first?.dataIndex;
          const m = idx !== undefined ? metrics[idx] : undefined;
          if (!m) return '';
          const deltaVal = safeNum(m.delta, safeNum(m.value_b, 0) - safeNum(m.value_a, 0));
          const deltaSign = deltaVal > 0 ? '+' : '';
          return `
            <div style="font-family:Inter,sans-serif">
              <div style="font-weight:700;color:#f8fafc;margin-bottom:4px">${m.label}</div>
              <div><span style="color:#38bdf8">●</span> ${labelA}: <b>${formatMetricValue(m.value_a, m.unit)}</b></div>
              <div><span style="color:#f43f5e">●</span> ${labelB}: <b>${formatMetricValue(m.value_b, m.unit)}</b></div>
              <div style="margin-top:3px;border-top:1px solid rgba(148,163,184,0.2);padding-top:3px">
                Fark: <b style="color:#fbbf24">${deltaSign}${formatMetricValue(deltaVal, m.unit)}</b>
              </div>
            </div>
          `;
        },
      },
      xAxis: {
        type: 'category',
        data: metrics.map((m) => shortLabel(m.label)),
        axisLine: { lineStyle: { color: 'rgba(148, 163, 184, 0.2)' } },
        axisTick: { show: false },
        axisLabel: {
          color: '#cbd5e1',
          fontSize: 9.5,
          interval: 0,
          rotate: metrics.length > 5 ? 16 : 0,
          fontFamily: 'Inter, sans-serif',
        },
      },
      yAxis: {
        type: 'value',
        splitNumber: 4,
        axisLine: { show: false },
        axisTick: { show: false },
        splitLine: { lineStyle: { color: 'rgba(148, 163, 184, 0.12)', type: 'dashed' } },
        axisLabel: {
          color: '#64748b',
          fontSize: 9.5,
          fontFamily: 'JetBrains Mono, monospace',
          formatter: hasWideSpread ? '%{value}' : '{value}',
        },
      },
      series: [
        {
          name: labelA,
          type: 'bar',
          barMaxWidth: 18,
          data: metrics.map((m, i) => {
            const raw = safeNum(m.value_a, 0);
            return hasWideSpread ? Number(((raw / maxPerMetric[i]) * 100).toFixed(1)) : raw;
          }),
          itemStyle: {
            color: '#38bdf8',
            borderRadius: [4, 4, 0, 0],
          },
        },
        {
          name: labelB,
          type: 'bar',
          barMaxWidth: 18,
          data: metrics.map((m, i) => {
            const raw = safeNum(m.value_b, 0);
            return hasWideSpread ? Number(((raw / maxPerMetric[i]) * 100).toFixed(1)) : raw;
          }),
          itemStyle: {
            color: '#f43f5e',
            borderRadius: [4, 4, 0, 0],
          },
        },
      ],
    };
  }, [comparison, metrics]);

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
        {/* Modal Header */}
        <div className="flex items-center justify-between border-b border-cyan-500/15 px-5 py-3.5">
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
        <div className="grid grid-cols-1 gap-3 border-b border-slate-800/80 bg-slate-950/55 px-5 py-3 sm:grid-cols-2">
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

        {/* Modal Body */}
        <div className="hud-scroll flex-1 space-y-4 overflow-y-auto p-5">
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
          ) : comparison && metrics.length > 0 ? (
            <>
              {/* Grouped ECharts Bar Chart */}
              <div className="hud-card rounded-xl p-3.5">
                <div className="flex items-center justify-between gap-2">
                  <div>
                    <h3 className="text-xs font-semibold text-slate-100">
                      Metrik Karşılaştırma Grafiği
                    </h3>
                    <p className="text-[10px] text-slate-400">
                      {comparison.scenario_a?.name} vs {comparison.scenario_b?.name}
                    </p>
                  </div>
                  <span className="rounded bg-purple-500/15 px-2 py-0.5 font-mono text-[10px] text-purple-200">
                    {metrics.length} metrik
                  </span>
                </div>
                <div className="mt-2 h-[215px] w-full">
                  <EChartBox option={barChartOption} notMerge />
                </div>
              </div>

              {/* Side-by-Side Comparison Table */}
              <div className="hud-card overflow-hidden rounded-xl">
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead>
                      <tr className="border-b border-slate-800/90 bg-slate-950/75 text-[10px] uppercase tracking-wider text-slate-400">
                        <th className="px-3.5 py-2.5 font-semibold">Metrik</th>
                        <th className="px-3.5 py-2.5 text-right font-semibold text-sky-300">
                          {comparison.scenario_a?.name || 'Senaryo A'}
                        </th>
                        <th className="px-3.5 py-2.5 text-right font-semibold text-rose-300">
                          {comparison.scenario_b?.name || 'Senaryo B'}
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
                          <tr
                            key={m.key}
                            className="transition-colors hover:bg-slate-900/55"
                          >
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
                            <td className="px-3.5 py-2.5 text-right font-mono text-sky-200 tabular-nums">
                              {formatMetricValue(valA, m.unit)}
                            </td>
                            <td className="px-3.5 py-2.5 text-right font-mono text-rose-200 tabular-nums">
                              {formatMetricValue(valB, m.unit)}
                            </td>
                            <td className="px-3.5 py-2.5 text-right">
                              <span
                                className={cn(
                                  'inline-flex items-center gap-1 rounded-md border px-2 py-0.5 font-mono text-[11px] font-semibold tabular-nums',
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
                                {pctText && (
                                  <span className="opacity-80">({pctText})</span>
                                )}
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

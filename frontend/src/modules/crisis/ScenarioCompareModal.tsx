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
import type { ScenarioItem } from '../../types';
import type { ScenarioCompareMetric } from './types';

interface ExtendedScenarioItem extends ScenarioItem {
  result_summary?: Record<string, unknown>;
}

const METRIC_SHORT_AXIS_LABELS: Record<string, string> = {
  affected_population: 'Etkilenen Nüfus',
  risk_score: 'Risk Skoru',
  shed_mw: 'Enerji Kesintisi',
  diverted_vehicles_vph: 'Yönl. Trafik',
  diverted_patients: 'Sevk Hasta',
  affected_hospitals: 'Riskli Hastane',
  affected_schools: 'Riskli Okul',
};

const DEFAULT_METRIC_SPECS: {
  key: string;
  label: string;
  unit: string;
  better_direction: 'lower' | 'higher';
}[] = [
  { key: 'affected_population', label: 'Etkilenen Nüfus', unit: 'kişi', better_direction: 'lower' },
  { key: 'risk_score', label: 'Genel Risk Skoru', unit: '/100', better_direction: 'lower' },
  { key: 'shed_mw', label: 'Enerji Kesintisi', unit: 'MW', better_direction: 'lower' },
  { key: 'diverted_vehicles_vph', label: 'Yönlendirilen Trafik', unit: 'araç/s', better_direction: 'lower' },
  { key: 'diverted_patients', label: 'Sevk Edilen Acil Hasta', unit: 'hasta', better_direction: 'lower' },
  { key: 'affected_hospitals', label: 'Etkilenen Hastane', unit: 'hastane', better_direction: 'lower' },
  { key: 'affected_schools', label: 'Etkilenen Okul', unit: 'okul', better_direction: 'lower' },
];

function asRecord(val: unknown): Record<string, unknown> {
  return val && typeof val === 'object' && !Array.isArray(val)
    ? (val as Record<string, unknown>)
    : {};
}

function toFiniteNumber(val: unknown): number | null {
  if (typeof val === 'number' && Number.isFinite(val)) return val;
  if (typeof val === 'string' && val.trim() !== '') {
    const parsed = Number(val);
    if (Number.isFinite(parsed)) return parsed;
  }
  return null;
}

/**
 * Safely extract comparable numeric KPIs from both `result_summary` and `parameters`
 * (including nested `totals` and `summary` blobs) so saved crisis & domain scenarios
 * never collapse to 0 when comparing.
 */
function extractScenarioMetricsMap(sc?: ExtendedScenarioItem): Record<string, number> {
  if (!sc) return {};
  const rs = asRecord(sc.result_summary);
  const params = asRecord(sc.parameters);
  const sources = [
    rs,
    asRecord(rs.totals),
    asRecord(rs.summary),
    params,
    asRecord(params.totals),
    asRecord(params.summary),
  ];

  const pick = (...keys: string[]): number | null => {
    for (const src of sources) {
      for (const k of keys) {
        if (k in src && src[k] !== undefined && src[k] !== null) {
          const num = toFiniteNumber(src[k]);
          if (num !== null) return num;
        }
      }
    }
    return null;
  };

  const out: Record<string, number> = {};
  const affectedPop = pick(
    'total_affected_population',
    'affected_population',
    'population_affected',
  );
  if (affectedPop !== null) out.affected_population = Math.round(affectedPop);

  const shedMw = pick('total_shed_mw', 'shed_mw', 'energy_shed_mw');
  if (shedMw !== null) out.shed_mw = Number(shedMw.toFixed(1));

  const divertedVph = pick('diverted_vehicles_vph', 'displaced_vph');
  if (divertedVph !== null) out.diverted_vehicles_vph = Math.round(divertedVph);

  const divertedPatients = pick('diverted_patients', 'total_diverted_patients');
  if (divertedPatients !== null) out.diverted_patients = Math.round(divertedPatients);

  const affectedHospitals = pick(
    'affected_hospitals',
    'affected_hospitals_count',
    'diverting_hospitals_count',
  );
  if (affectedHospitals !== null) out.affected_hospitals = Math.round(affectedHospitals);

  const affectedSchools = pick(
    'affected_schools',
    'affected_schools_count',
    'overloaded_schools_count',
  );
  if (affectedSchools !== null) out.affected_schools = Math.round(affectedSchools);

  const explicitRisk = pick('overall_risk_score', 'risk_score');
  if (explicitRisk !== null) {
    out.risk_score = Number(Math.max(0, Math.min(100, explicitRisk)).toFixed(1));
  }

  return out;
}

function formatMetricValue(value: number, unit: string): string {
  const n = safeNum(value, 0);
  const decimals = Math.abs(n) < 100 && !Number.isInteger(n) ? 1 : 0;
  const formatted = formatNumber(n, decimals);
  if (!unit) return formatted;
  if (unit.startsWith('/')) return `${formatted}${unit}`;
  return `${formatted} ${unit}`;
}

function getAxisLabel(m: ScenarioCompareMetric): string {
  return METRIC_SHORT_AXIS_LABELS[m.key] ?? m.label;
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

  // Merge API metrics with safe client-side fallbacks from result_summary & parameters
  const metrics = useMemo<ScenarioCompareMetric[]>(() => {
    const extScenarios = scenarios as ExtendedScenarioItem[];
    const scA = extScenarios.find((s) => String(s.id) === scenarioAId);
    const scB =
      scenarioBId !== 'live'
        ? extScenarios.find((s) => String(s.id) === scenarioBId)
        : undefined;

    const fallbackA = extractScenarioMetricsMap(scA);
    const fallbackB = extractScenarioMetricsMap(scB);

    const apiMetrics = comparison?.metrics ?? [];
    if (apiMetrics.length > 0) {
      return apiMetrics.map((m) => {
        const rawA = safeNum(m.value_a, 0);
        const rawB = safeNum(m.value_b, 0);
        const valA =
          rawA === 0 && typeof fallbackA[m.key] === 'number' && fallbackA[m.key] > 0
            ? fallbackA[m.key]
            : rawA;
        const valB =
          scenarioBId !== 'live' &&
          rawB === 0 &&
          typeof fallbackB[m.key] === 'number' &&
          fallbackB[m.key] > 0
            ? fallbackB[m.key]
            : rawB;
        return {
          ...m,
          value_a: valA,
          value_b: valB,
          delta: Number((valB - valA).toFixed(2)),
        };
      });
    }

    if (Object.keys(fallbackA).length > 0 || Object.keys(fallbackB).length > 0) {
      return DEFAULT_METRIC_SPECS.map((spec) => {
        const valA = fallbackA[spec.key] ?? 0;
        const valB = fallbackB[spec.key] ?? 0;
        return {
          ...spec,
          value_a: valA,
          value_b: valB,
          delta: Number((valB - valA).toFixed(2)),
        };
      });
    }

    return [];
  }, [comparison?.metrics, scenarios, scenarioAId, scenarioBId]);

  // Grouped ECharts Bar Chart: Always normalize multi-unit metrics to 0–100% of each metric's max
  // while showing exact raw values + Turkish units in tooltip.formatter.
  const barChartOption = useMemo<EChartsCoreOption>(() => {
    const labelA = comparison?.scenario_a?.name || 'Senaryo A';
    const labelB = comparison?.scenario_b?.name || 'Senaryo B';

    const maxPerMetric = metrics.map((m) =>
      Math.max(Math.abs(safeNum(m.value_a, 0)), Math.abs(safeNum(m.value_b, 0))),
    );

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
        top: 34,
        right: 18,
        bottom: 62,
        left: 48,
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
          const valA = safeNum(m.value_a, 0);
          const valB = safeNum(m.value_b, 0);
          const deltaVal = safeNum(m.delta, valB - valA);
          const deltaSign = deltaVal > 0 ? '+' : '';
          return `
            <div style="font-family:Inter,sans-serif">
              <div style="font-weight:700;color:#f8fafc;margin-bottom:4px">${m.label}</div>
              <div><span style="color:#38bdf8">●</span> ${labelA}: <b>${formatMetricValue(valA, m.unit)}</b></div>
              <div><span style="color:#f43f5e">●</span> ${labelB}: <b>${formatMetricValue(valB, m.unit)}</b></div>
              <div style="margin-top:4px;border-top:1px solid rgba(148,163,184,0.22);padding-top:4px">
                Fark (Δ): <b style="color:#fbbf24">${deltaSign}${formatMetricValue(deltaVal, m.unit)}</b>
              </div>
            </div>
          `;
        },
      },
      xAxis: {
        type: 'category',
        data: metrics.map((m) => getAxisLabel(m)),
        axisLine: { lineStyle: { color: 'rgba(148, 163, 184, 0.2)' } },
        axisTick: { show: false },
        axisLabel: {
          color: '#cbd5e1',
          fontSize: 10,
          interval: 0,
          rotate: 18,
          margin: 10,
          fontFamily: 'Inter, sans-serif',
        },
      },
      yAxis: {
        type: 'value',
        min: 0,
        max: 100,
        splitNumber: 4,
        axisLine: { show: false },
        axisTick: { show: false },
        splitLine: { lineStyle: { color: 'rgba(148, 163, 184, 0.12)', type: 'dashed' } },
        axisLabel: {
          color: '#64748b',
          fontSize: 9.5,
          fontFamily: 'JetBrains Mono, monospace',
          formatter: '%{value}',
        },
      },
      series: [
        {
          name: labelA,
          type: 'bar',
          barMaxWidth: 18,
          data: metrics.map((m, i) => {
            const raw = Math.abs(safeNum(m.value_a, 0));
            const maxVal = maxPerMetric[i];
            return maxVal > 0 ? Number(((raw / maxVal) * 100).toFixed(1)) : 0;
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
            const raw = Math.abs(safeNum(m.value_b, 0));
            const maxVal = maxPerMetric[i];
            return maxVal > 0 ? Number(((raw / maxVal) * 100).toFixed(1)) : 0;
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

        {/* Modal Body */}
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
              {/* Grouped ECharts Bar Chart */}
              <div className="hud-card rounded-xl p-3.5">
                <div className="flex items-center justify-between gap-2">
                  <div>
                    <h3 className="text-xs font-semibold text-slate-100">
                      Metrik Karşılaştırma Grafiği (Normalize %0–%100)
                    </h3>
                    <p className="text-[10px] text-slate-400">
                      {comparison?.scenario_a?.name ?? 'Senaryo A'} vs{' '}
                      {comparison?.scenario_b?.name ?? 'Senaryo B'} • Gerçek ham değerler araç
                      ipucunda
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

              {/* Side-by-Side Comparison Table */}
              <div className="hud-card overflow-hidden rounded-xl">
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead>
                      <tr className="border-b border-slate-800/90 bg-slate-950/75 text-[10px] uppercase tracking-wider text-slate-400">
                        <th className="px-3.5 py-2.5 font-semibold">Metrik</th>
                        <th className="px-3.5 py-2.5 text-right font-semibold text-sky-300">
                          {comparison?.scenario_a?.name || 'Senaryo A'}
                        </th>
                        <th className="px-3.5 py-2.5 text-right font-semibold text-rose-300">
                          {comparison?.scenario_b?.name || 'Senaryo B'}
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
                            <td className="px-3.5 py-2.5 text-right font-mono text-sky-200 tabular-nums whitespace-nowrap">
                              {formatMetricValue(valA, m.unit)}
                            </td>
                            <td className="px-3.5 py-2.5 text-right font-mono text-rose-200 tabular-nums whitespace-nowrap">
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

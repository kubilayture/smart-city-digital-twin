import { useMemo, useState } from 'react';
import { useMutation } from '@tanstack/react-query';
import type { EChartsCoreOption } from 'echarts';
import { Coins, MapPin, Sparkles, TrendingDown } from 'lucide-react';
import { cn, formatCompact } from '../../lib/utils';
import { EChartBox } from '../../components/charts/EChartBox';
import { useSafeFlyTo } from '../../hooks/useSafeFlyTo';
import { useCrisisStore } from './useCrisisStore';
import { optimizeMunicipalBudget } from './hazardApi';

const FOCUS_OPTIONS = [
  { id: 'balanced', label: 'Karma' },
  { id: 'water', label: 'Su' },
  { id: 'energy', label: 'Enerji' },
  { id: 'health', label: 'Sağlık' },
  { id: 'disaster', label: 'Afet' },
] as const;

export function CrisisOptimizerPanel() {
  const result = useCrisisStore((s) => s.optimizerResult);
  const setOptimizerResult = useCrisisStore((s) => s.setOptimizerResult);
  const safeFlyTo = useSafeFlyTo();

  const [budgetMTl, setBudgetMTl] = useState<number>(150);
  const [focus, setFocus] = useState<string>('balanced');

  const optMutation = useMutation({
    mutationFn: () => optimizeMunicipalBudget({ budget_m_tl: budgetMTl, focus }),
    onSuccess: (res) => {
      setOptimizerResult(res);
      if (res.selected_projects[0]) {
        safeFlyTo(res.selected_projects[0].lng, res.selected_projects[0].lat, {
          zoom: 11.8,
          pitch: 52,
        });
      }
    },
  });

  const chartOption = useMemo<EChartsCoreOption>(() => {
    const keys = ['water', 'traffic', 'energy', 'health', 'education'];
    const labels = ['Su', 'Ulaşım', 'Enerji', 'Sağlık', 'Eğitim'];
    return {
      backgroundColor: 'transparent',
      legend: {
        top: 0,
        right: 4,
        itemWidth: 10,
        itemHeight: 6,
        textStyle: { color: '#cbd5e1', fontSize: 9.5 },
        data: ['Öncesi', 'Yatırım Sonrası'],
      },
      grid: { top: 24, right: 12, bottom: 22, left: 30 },
      tooltip: {
        trigger: 'axis',
        backgroundColor: 'rgba(5,13,29,0.95)',
        borderColor: 'rgba(16,185,129,0.45)',
        textStyle: { color: '#e2e8f0', fontSize: 11 },
      },
      xAxis: {
        type: 'category',
        data: labels,
        axisLine: { lineStyle: { color: 'rgba(148,163,184,0.2)' } },
        axisLabel: { color: '#cbd5e1', fontSize: 9.5 },
      },
      yAxis: {
        type: 'value',
        min: 0,
        max: 100,
        splitNumber: 4,
        splitLine: { lineStyle: { color: 'rgba(148,163,184,0.12)', type: 'dashed' } },
        axisLabel: { color: '#64748b', fontSize: 9 },
      },
      series: [
        {
          name: 'Öncesi',
          type: 'bar',
          barMaxWidth: 12,
          data: keys.map((k) => result?.before_scores?.[k] ?? 0),
          itemStyle: { color: '#f43f5e', borderRadius: [3, 3, 0, 0] },
        },
        {
          name: 'Yatırım Sonrası',
          type: 'bar',
          barMaxWidth: 12,
          data: keys.map((k) => result?.after_scores?.[k] ?? 0),
          itemStyle: { color: '#10b981', borderRadius: [3, 3, 0, 0] },
        },
      ],
    };
  }, [result]);

  return (
    <div className="space-y-3">
      <div className="hud-card rounded-xl p-3">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-1.5">
            <Coins className="h-4 w-4 text-amber-400" />
            <h3 className="text-xs font-bold text-slate-100">
              Bütçe &amp; Yatırım ROI Optimizatörü
            </h3>
          </div>
          <span className="rounded border border-amber-400/45 bg-amber-500/18 px-1.5 py-0.5 font-mono text-[10px] font-bold text-amber-200">
            {budgetMTl}M TL
          </span>
        </div>

        <p className="mt-1 text-[10.5px] text-slate-400">
          Canlı darboğazlara göre aynı bütçeyle en fazla vatandaşı koruyan ve riski en çok düşüren
          yatırım paketini hesaplar.
        </p>

        <div className="mt-2.5">
          <input
            type="range"
            min={50}
            max={400}
            step={10}
            value={budgetMTl}
            onChange={(e) => setBudgetMTl(Number(e.target.value))}
            className="h-1.5 w-full cursor-pointer appearance-none rounded-lg bg-slate-800 accent-amber-400"
          />
          <div className="mt-0.5 flex justify-between font-mono text-[9px] text-slate-500">
            <span>50M TL</span>
            <span>200M TL</span>
            <span>400M TL</span>
          </div>
        </div>

        <div className="mt-2.5 grid grid-cols-5 gap-1">
          {FOCUS_OPTIONS.map((opt) => (
            <button
              key={opt.id}
              type="button"
              onClick={() => setFocus(opt.id)}
              className={cn(
                'rounded-md border py-1 text-[9.5px] font-semibold transition cursor-pointer',
                focus === opt.id
                  ? 'border-amber-400/65 bg-amber-500/22 text-amber-100'
                  : 'border-slate-800 bg-slate-950/65 text-slate-400 hover:text-slate-200',
              )}
            >
              {opt.label}
            </button>
          ))}
        </div>

        <button
          type="button"
          disabled={optMutation.isPending}
          onClick={() => optMutation.mutate()}
          className="mt-2.5 flex w-full items-center justify-center gap-1.5 rounded-lg border border-emerald-400/55 bg-emerald-500/22 px-3 py-1.5 text-[11px] font-semibold text-emerald-100 hover:bg-emerald-500/35 disabled:opacity-50 cursor-pointer"
        >
          <Sparkles className="h-3.5 w-3.5" />
          <span>Optimal Yatırım Paketini Hesapla</span>
        </button>
      </div>

      {result && (
        <>
          <div className="hud-card rounded-xl p-3 space-y-2.5">
            <div className="grid grid-cols-2 gap-1.5">
              <div className="rounded-lg border border-slate-800 bg-slate-950/65 px-2.5 py-1.5">
                <div className="text-[9px] text-slate-400">Korunan Nüfus</div>
                <div className="font-mono text-xs font-bold text-emerald-300 tabular-nums">
                  {formatCompact(result.summary.total_protected_population)} kişi
                </div>
              </div>
              <div className="rounded-lg border border-slate-800 bg-slate-950/65 px-2.5 py-1.5">
                <div className="text-[9px] text-slate-400">Risk Düşüşü</div>
                <div className="flex items-center gap-1 font-mono text-xs font-bold text-amber-300 tabular-nums">
                  <TrendingDown className="h-3 w-3" />
                  {result.summary.before_overall_risk} → {result.summary.after_overall_risk}
                </div>
              </div>
            </div>

            <div className="h-[160px] w-full">
              <EChartBox option={chartOption} notMerge />
            </div>

            <div className="space-y-1.5">
              <div className="flex items-center justify-between text-[10px] font-semibold uppercase text-emerald-200">
                <span>Seçilen Yatırımlar ({result.summary.budget_used_m_tl}M TL)</span>
                <span className="font-mono">{result.selected_projects.length} proje</span>
              </div>
              {result.selected_projects.map((p, idx) => (
                <button
                  key={p.id}
                  type="button"
                  onClick={() => safeFlyTo(p.lng, p.lat, { zoom: 14.5, pitch: 56 })}
                  className="w-full rounded-lg border border-emerald-400/35 bg-emerald-950/30 p-2 text-left transition hover:border-amber-300/65 cursor-pointer"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="flex min-w-0 items-center gap-1 text-[10.5px] font-bold text-slate-100">
                      <MapPin className="h-3 w-3 shrink-0 text-amber-300" />
                      <span className="truncate">#{idx + 1} {p.title}</span>
                    </span>
                    <span className="shrink-0 rounded bg-amber-500/20 px-1.5 py-0.5 font-mono text-[9.5px] font-bold text-amber-200">
                      {p.cost_m_tl}M TL
                    </span>
                  </div>
                  <p className="mt-0.5 text-[9.5px] text-slate-400">{p.action_detail}</p>
                  <div className="mt-1 flex items-center justify-between font-mono text-[9.5px] text-emerald-300">
                    <span>+{formatCompact(p.protected_population)} kişi güvende</span>
                    <span>ROI {p.roi_score}</span>
                  </div>
                </button>
              ))}
            </div>
          </div>
        </>
      )}
    </div>
  );
}

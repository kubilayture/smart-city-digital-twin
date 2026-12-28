import { useEffect, useMemo, useState } from 'react';
import { useMutation } from '@tanstack/react-query';
import type { EChartsCoreOption } from 'echarts';
import { CalendarClock, Droplets, ShieldCheck, ThermometerSun } from 'lucide-react';
import { requestJson } from '../../lib/httpClient';
import { cn } from '../../lib/utils';
import { useCommandStore } from '../../store/useCommandStore';
import { EChartBox } from '../../components/charts/EChartBox';

interface DroughtSeriesPoint {
  day: number;
  label: string;
  baseline_fill_pct: number;
  mitigated_fill_pct: number;
  baseline_volume_hm3: number;
  mitigated_volume_hm3: number;
}

interface DroughtResponse {
  city: string;
  city_name: string;
  horizon_days: number;
  critical_threshold_pct: number;
  hydrology_seed: {
    past_7d_rain_mm: number;
    next_7d_rain_mm: number;
    total_14d_et0_mm: number;
    net_balance_mm: number;
  };
  summary: {
    initial_fill_pct: number;
    total_capacity_hm3: number;
    final_baseline_pct: number;
    final_mitigated_pct: number;
    baseline_day_zero: number | null;
    mitigated_day_zero: number | null;
    days_gained: number;
    policy_savings_pct: number;
    saved_water_hm3: number;
    daily_demand_hm3: number;
  };
  series: DroughtSeriesPoint[];
}

export function WaterDroughtPanel() {
  const activeCitySlug = useCommandStore((s) => s.activeCitySlug);

  const [horizonDays, setHorizonDays] = useState<number>(180);
  const [rainAnom, setRainAnom] = useState<number>(-35);
  const [tempAnom, setTempAnom] = useState<number>(2.0);
  const [leakReduction, setLeakReduction] = useState<boolean>(true);
  const [nightPrv, setNightPrv] = useState<boolean>(true);
  const [irrigationBan, setIrrigationBan] = useState<boolean>(false);
  const [tieredTariff, setTieredTariff] = useState<boolean>(false);

  const droughtMutation = useMutation({
    mutationFn: () =>
      requestJson<DroughtResponse>(
        '/water/simulate/drought',
        {
          method: 'POST',
          body: JSON.stringify({
            horizon_days: horizonDays,
            rainfall_anomaly_pct: rainAnom,
            temp_anomaly_c: tempAnom,
            leak_reduction_enabled: leakReduction,
            night_prv_enabled: nightPrv,
            irrigation_ban_enabled: irrigationBan,
            tiered_tariff_enabled: tieredTariff,
          }),
        },
        'Drought API',
      ),
  });

  // Auto-run projection whenever parameters or city change
  useEffect(() => {
    droughtMutation.mutate();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeCitySlug, horizonDays, rainAnom, tempAnom, leakReduction, nightPrv, irrigationBan, tieredTariff]);

  const data = droughtMutation.data;
  const summary = data?.summary;

  const chartOption = useMemo<EChartsCoreOption>(() => {
    const pts = data?.series ?? [];
    return {
      backgroundColor: 'transparent',
      legend: {
        top: 0,
        right: 4,
        itemWidth: 10,
        itemHeight: 6,
        textStyle: { color: '#cbd5e1', fontSize: 9.5 },
        data: ['Mevcut Gidişat', 'Önlemlerle'],
      },
      grid: { top: 26, right: 12, bottom: 22, left: 36 },
      tooltip: {
        trigger: 'axis',
        backgroundColor: 'rgba(5,13,29,0.95)',
        borderColor: 'rgba(6,182,212,0.45)',
        textStyle: { color: '#e2e8f0', fontSize: 11 },
      },
      xAxis: {
        type: 'category',
        data: pts.map((p) => `${p.day}g`),
        axisLine: { lineStyle: { color: 'rgba(148,163,184,0.2)' } },
        axisLabel: { color: '#94a3b8', fontSize: 9 },
      },
      yAxis: {
        type: 'value',
        min: 0,
        max: 100,
        splitLine: { lineStyle: { color: 'rgba(6,182,212,0.1)', type: 'dashed' } },
        axisLabel: { color: '#64748b', fontSize: 9, formatter: '%{value}' },
      },
      series: [
        {
          name: 'Mevcut Gidişat',
          type: 'line',
          smooth: 0.3,
          showSymbol: false,
          data: pts.map((p) => p.baseline_fill_pct),
          lineStyle: { color: '#f43f5e', width: 2, type: 'dashed' },
          markLine: {
            silent: true,
            symbol: 'none',
            lineStyle: { color: '#ef4444', type: 'dotted', width: 1.4 },
            label: { formatter: 'Kritik %15', color: '#fca5a5', fontSize: 9, position: 'insideEndTop' },
            data: [{ yAxis: 15 }],
          },
        },
        {
          name: 'Önlemlerle',
          type: 'line',
          smooth: 0.3,
          showSymbol: false,
          data: pts.map((p) => p.mitigated_fill_pct),
          lineStyle: { color: '#10b981', width: 2.4 },
          areaStyle: { color: 'rgba(16,185,129,0.16)' },
        },
      ],
    };
  }, [data]);

  const policies = [
    { label: 'Kayıp-Kaçak Azaltma (%22→%14)', tag: '-%8.5', checked: leakReduction, toggle: () => setLeakReduction((v) => !v) },
    { label: 'Gece PRV Basınç Yönetimi', tag: '-%4.5', checked: nightPrv, toggle: () => setNightPrv((v) => !v) },
    { label: 'Park & Bahçe Sulama Kısıtı', tag: '-%5.0', checked: irrigationBan, toggle: () => setIrrigationBan((v) => !v) },
    { label: 'Kademeli Tasarruf Tarifesi', tag: '-%6.0', checked: tieredTariff, toggle: () => setTieredTariff((v) => !v) },
  ];

  return (
    <div className="space-y-3">
      <div className="hud-card rounded-xl p-3">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-1.5">
            <CalendarClock className="h-4 w-4 text-cyan-400" />
            <h3 className="text-xs font-bold text-slate-100">
              Kuraklık &amp; Baraj &ldquo;Sıfır Günü&rdquo; Projeksiyonu
            </h3>
          </div>
          <span className="rounded border border-cyan-400/40 bg-cyan-500/15 px-1.5 py-0.5 font-mono text-[9.5px] font-bold text-cyan-200">
            {horizonDays} GÜN
          </span>
        </div>

        {/* Horizon Pills */}
        <div className="mt-2 grid grid-cols-3 gap-1">
          {[90, 180, 365].map((d) => (
            <button
              key={d}
              type="button"
              onClick={() => setHorizonDays(d)}
              className={cn(
                'rounded-lg border py-1 text-[10px] font-semibold transition cursor-pointer',
                horizonDays === d
                  ? 'border-cyan-400/60 bg-cyan-500/22 text-cyan-100'
                  : 'border-slate-800 bg-slate-950/65 text-slate-400 hover:text-slate-200',
              )}
            >
              {d} Gün
            </button>
          ))}
        </div>

        {/* Sliders */}
        <div className="mt-2.5 space-y-2">
          <div>
            <div className="flex justify-between text-[10px]">
              <span className="flex items-center gap-1 text-slate-400">
                <Droplets className="h-3 w-3 text-sky-400" /> Yağış Sapması
              </span>
              <span className="font-mono font-bold text-sky-300 tabular-nums">
                {rainAnom > 0 ? `+${rainAnom}%` : `${rainAnom}%`}
              </span>
            </div>
            <input
              type="range"
              min={-60}
              max={30}
              step={5}
              value={rainAnom}
              onChange={(e) => setRainAnom(Number(e.target.value))}
              className="mt-1 h-1.5 w-full cursor-pointer appearance-none rounded-lg bg-slate-800 accent-sky-400"
            />
          </div>

          <div>
            <div className="flex justify-between text-[10px]">
              <span className="flex items-center gap-1 text-slate-400">
                <ThermometerSun className="h-3 w-3 text-amber-400" /> Sıcaklık Artışı
              </span>
              <span className="font-mono font-bold text-amber-300 tabular-nums">
                +{tempAnom.toFixed(1)}°C
              </span>
            </div>
            <input
              type="range"
              min={0}
              max={4}
              step={0.5}
              value={tempAnom}
              onChange={(e) => setTempAnom(Number(e.target.value))}
              className="mt-1 h-1.5 w-full cursor-pointer appearance-none rounded-lg bg-slate-800 accent-amber-400"
            />
          </div>
        </div>

        {/* Municipal Conservation Policy Switches */}
        <div className="mt-3 space-y-1.5 border-t border-slate-800 pt-2.5">
          <div className="flex items-center justify-between text-[10px] font-semibold uppercase text-emerald-200">
            <span className="flex items-center gap-1">
              <ShieldCheck className="h-3.5 w-3.5 text-emerald-400" />
              Belediye Tasarruf Politikaları
            </span>
            <span className="font-mono">-{summary?.policy_savings_pct ?? 0}% talep</span>
          </div>
          {policies.map((pol) => (
            <label
              key={pol.label}
              className={cn(
                'flex cursor-pointer items-center justify-between gap-2 rounded-lg border px-2 py-1.5 text-[10.5px] transition',
                pol.checked
                  ? 'border-emerald-400/45 bg-emerald-950/35 text-emerald-100'
                  : 'border-slate-800 bg-slate-950/60 text-slate-400',
              )}
            >
              <span className="truncate">{pol.label}</span>
              <div className="flex shrink-0 items-center gap-1.5">
                <span className="font-mono text-[9.5px] text-emerald-300">{pol.tag}</span>
                <input
                  type="checkbox"
                  checked={pol.checked}
                  onChange={pol.toggle}
                  className="h-3.5 w-3.5 accent-emerald-400"
                />
              </div>
            </label>
          ))}
        </div>
      </div>

      {/* Results + ECharts */}
      {summary && (
        <div className="hud-card rounded-xl p-3 space-y-2.5">
          <div className="grid grid-cols-2 gap-1.5">
            <div className="rounded-lg border border-slate-800 bg-slate-950/65 px-2.5 py-1.5">
              <div className="text-[9px] text-slate-400">Önlemsiz Sıfır Günü (%15)</div>
              <div className="font-mono text-xs font-bold text-rose-300 tabular-nums">
                {summary.baseline_day_zero !== null ? `${summary.baseline_day_zero}. Gün` : `>${horizonDays} Gün`}
              </div>
            </div>
            <div className="rounded-lg border border-slate-800 bg-slate-950/65 px-2.5 py-1.5">
              <div className="text-[9px] text-slate-400">Kazanılan Süre</div>
              <div className="font-mono text-xs font-bold text-emerald-300 tabular-nums">
                +{summary.days_gained} gün
              </div>
            </div>
            <div className="rounded-lg border border-slate-800 bg-slate-950/65 px-2.5 py-1.5">
              <div className="text-[9px] text-slate-400">Dönem Sonu Doluluk</div>
              <div className="font-mono text-xs font-bold text-cyan-200 tabular-nums">
                %{summary.final_baseline_pct} → %{summary.final_mitigated_pct}
              </div>
            </div>
            <div className="rounded-lg border border-slate-800 bg-slate-950/65 px-2.5 py-1.5">
              <div className="text-[9px] text-slate-400">Tasarruf Edilen Su</div>
              <div className="font-mono text-xs font-bold text-emerald-200 tabular-nums">
                +{summary.saved_water_hm3} hm³
              </div>
            </div>
          </div>

          <div className="h-[188px] w-full">
            <EChartBox option={chartOption} notMerge />
          </div>
        </div>
      )}
    </div>
  );
}

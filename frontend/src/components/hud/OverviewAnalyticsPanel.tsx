import { useMemo } from 'react';
import { useQuery } from '@tanstack/react-query';
import { CloudSun, TrendingDown, TrendingUp } from 'lucide-react';
import type { EChartsCoreOption } from 'echarts';
import { fetchLiveAirQuality, fetchLiveWeather } from '../../lib/api';
import { fmtTr, getDistrictNameTr } from '../../lib/districts';
import { useCommandStore } from '../../store/useCommandStore';
import {
  clamp01,
  cn,
  formatCompact,
  formatNumber,
  formatTimeShort,
  MODULE_CONFIGS,
} from '../../lib/utils';
import { HoloCoreWidget } from '../three/HoloCoreWidget';
import { EChartBox } from '../charts/EChartBox';
import { DistrictTable } from './DistrictTable';
import type { DistrictFeature, DomainKey, ModuleKpi } from '../../types';

interface OverviewAnalyticsPanelProps {
  districts: DistrictFeature[];
}

const DOMAIN_ORDER: DomainKey[] = ['water', 'traffic', 'energy', 'health', 'education'];

function computeHoloLevel(domain: DomainKey, kpi?: ModuleKpi): number {
  if (!kpi || !Number.isFinite(kpi.primary_metric)) return 0.62;
  const val = kpi.primary_metric;
  switch (domain) {
    case 'water':
      return clamp01(val <= 100 ? val / 100 : val / 4_000_000);
    case 'traffic':
      return clamp01(val / 100);
    case 'energy':
      return clamp01(val <= 100 ? val / 100 : val / 7500);
    case 'health':
      return clamp01(val <= 100 ? val / 100 : val / 300);
    case 'education':
      return clamp01(val <= 100 ? val / 100 : val / 6500);
    default:
      return 0.64;
  }
}

function formatTrend(trend: number | string | undefined): {
  text: string;
  positive: boolean;
  neutral: boolean;
} {
  if (trend === undefined || trend === null || trend === '') {
    return { text: '0.0%', positive: true, neutral: true };
  }
  if (typeof trend === 'number') {
    const sign = trend > 0 ? '+' : '';
    return {
      text: `${sign}${trend.toFixed(1)}%`,
      positive: trend >= 0,
      neutral: trend === 0,
    };
  }
  const str = String(trend);
  return {
    text: str,
    positive: !str.trim().startsWith('-'),
    neutral: str === '0' || str === '0%' || str === 'stabil',
  };
}

export function OverviewAnalyticsPanel({ districts }: OverviewAnalyticsPanelProps) {
  const activeCitySlug = useCommandStore((s) => s.activeCitySlug);
  const activeModule = useCommandStore((s) => s.activeModule);
  const selectedDistrictSlug = useCommandStore((s) => s.selectedDistrictSlug);
  const selectedDistrictName = useCommandStore((s) => s.selectedDistrictName);
  const liveKpis = useCommandStore((s) => s.liveKpis);
  const liveTelemetryByDomain = useCommandStore((s) => s.liveTelemetryByDomain);

  const { data: liveWeather } = useQuery({
    queryKey: ['live-weather', activeCitySlug],
    queryFn: fetchLiveWeather,
    staleTime: 5 * 60_000,
    retry: 1,
  });

  const { data: liveAqi } = useQuery({
    queryKey: ['live-air-quality', activeCitySlug],
    queryFn: fetchLiveAirQuality,
    staleTime: 10 * 60_000,
    retry: 1,
  });

  const modCfg = MODULE_CONFIGS[activeModule];
  const primaryDomain = modCfg.domain;
  const activeDomainKpi = liveKpis?.modules?.[primaryDomain];
  const rawSeriesPoints = liveTelemetryByDomain[primaryDomain] ?? [];

  const orderedSeriesPoints = useMemo(() => {
    const withTs = rawSeriesPoints
      .map((p, idx) => {
        const ms = new Date(p.time).getTime();
        return {
          point: p,
          ms: Number.isFinite(ms) ? ms : idx,
          label: formatTimeShort(p.time),
        };
      })
      .sort((a, b) => a.ms - b.ms);

    const deduped = new Map<string, (typeof withTs)[number]>();
    for (const entry of withTs) {
      deduped.set(entry.label, entry);
    }
    return Array.from(deduped.values()).sort((a, b) => a.ms - b.ms);
  }, [rawSeriesPoints]);

  const selectedDistrictFeature = useMemo(() => {
    if (!selectedDistrictSlug) return null;
    return districts.find((d) => d.properties.slug === selectedDistrictSlug) ?? null;
  }, [districts, selectedDistrictSlug]);

  const holoLevel = useMemo(
    () => computeHoloLevel(primaryDomain, activeDomainKpi),
    [primaryDomain, activeDomainKpi],
  );

  const chartOption = useMemo<EChartsCoreOption>(() => {
    const labels = orderedSeriesPoints.map((entry) => entry.label);
    const values = orderedSeriesPoints.map((entry) => Number(entry.point.value.toFixed(2)));
    const accent = modCfg.colorHex;

    return {
      backgroundColor: 'transparent',
      animationDuration: 350,
      grid: { top: 16, right: 10, bottom: 24, left: 38 },
      tooltip: {
        trigger: 'axis',
        backgroundColor: 'rgba(5, 13, 29, 0.94)',
        borderColor: 'rgba(56, 189, 248, 0.35)',
        borderWidth: 1,
        textStyle: { color: '#e2e8f0', fontSize: 11, fontFamily: 'JetBrains Mono, monospace' },
      },
      xAxis: {
        type: 'category',
        data: labels.length > 0 ? labels : ['--:--'],
        boundaryGap: false,
        axisLine: { lineStyle: { color: 'rgba(148, 163, 184, 0.2)' } },
        axisTick: { show: false },
        axisLabel: { color: '#64748b', fontSize: 10, fontFamily: 'JetBrains Mono, monospace', interval: 'auto' },
      },
      yAxis: {
        type: 'value',
        splitNumber: 3,
        scale: true,
        axisLine: { show: false },
        axisTick: { show: false },
        splitLine: { lineStyle: { color: 'rgba(56, 189, 248, 0.08)', type: 'dashed' } },
        axisLabel: { color: '#64748b', fontSize: 10, fontFamily: 'JetBrains Mono, monospace' },
      },
      series: [
        {
          name: activeDomainKpi?.label ?? modCfg.label,
          type: 'line',
          smooth: 0.35,
          showSymbol: false,
          symbolSize: 6,
          data: values.length > 0 ? values : [0],
          lineStyle: { width: 2.2, color: accent, shadowColor: `${accent}88`, shadowBlur: 10 },
          itemStyle: { color: accent },
          areaStyle: {
            color: {
              type: 'linear',
              x: 0,
              y: 0,
              x2: 0,
              y2: 1,
              colorStops: [
                { offset: 0, color: `${accent}55` },
                { offset: 1, color: `${accent}02` },
              ],
            },
          },
        },
      ],
    };
  }, [orderedSeriesPoints, modCfg.colorHex, modCfg.label, activeDomainKpi?.label]);

  const kpiCardsToShow = useMemo(() => {
    if (!liveKpis?.modules) return [];
    return DOMAIN_ORDER.map((dk) => ({ key: dk, kpi: liveKpis.modules[dk] })).filter((item) =>
      Boolean(item.kpi),
    );
  }, [liveKpis]);

  const aqiDotColor =
    liveAqi?.tone === 'rose'
      ? 'bg-rose-400'
      : liveAqi?.tone === 'amber'
        ? 'bg-amber-400'
        : 'bg-emerald-400';

  const resolvedDistrictDisplayName = selectedDistrictSlug
    ? selectedDistrictName && selectedDistrictName !== selectedDistrictSlug
      ? selectedDistrictName
      : getDistrictNameTr(selectedDistrictSlug)
    : null;

  return (
    <>
      {selectedDistrictFeature && (
        <div className="rounded-xl border border-cyan-400/30 bg-cyan-950/35 p-2.5">
          <div className="flex items-center justify-between gap-2">
            <span className="text-[10px] font-semibold uppercase tracking-[0.12em] text-cyan-300">
              Seçili İlçe Özet Şeridi
            </span>
            <span className="truncate font-mono text-[10px] font-semibold text-slate-200">
              {selectedDistrictFeature.properties.name || resolvedDistrictDisplayName}
            </span>
          </div>

          <div className="mt-2 grid grid-cols-3 gap-1.5 text-center">
            <div className="rounded-lg border border-slate-800/80 bg-slate-950/70 px-1.5 py-1">
              <div className="text-[9px] text-slate-400">Nüfus</div>
              <div className="font-mono text-[11px] font-bold text-slate-100 tabular-nums">
                {formatCompact(selectedDistrictFeature.properties.population)}
              </div>
            </div>
            <div className="rounded-lg border border-slate-800/80 bg-slate-950/70 px-1.5 py-1">
              <div className="text-[9px] text-slate-400">Trafik</div>
              <div className="font-mono text-[11px] font-bold text-amber-300 tabular-nums">
                %{Math.round(selectedDistrictFeature.properties.metrics?.traffic_index ?? 0)}
              </div>
            </div>
            <div className="rounded-lg border border-slate-800/80 bg-slate-950/70 px-1.5 py-1">
              <div className="text-[9px] text-slate-400">Enerji</div>
              <div className="font-mono text-[11px] font-bold text-purple-300 tabular-nums">
                {fmtTr(selectedDistrictFeature.properties.metrics?.energy_mw ?? 0, 1)} MW
              </div>
            </div>
          </div>

          <div className="mt-1.5 grid grid-cols-2 gap-1.5 text-center">
            <div className="flex items-center justify-between rounded-lg border border-slate-800/80 bg-slate-950/70 px-2.5 py-1">
              <span className="text-[9.5px] text-slate-400">Hastane</span>
              <span className="font-mono text-[11px] font-bold text-emerald-300 tabular-nums">
                {fmtTr(selectedDistrictFeature.properties.metrics?.hospital_count ?? 0)}
              </span>
            </div>
            <div className="flex items-center justify-between rounded-lg border border-slate-800/80 bg-slate-950/70 px-2.5 py-1">
              <span className="text-[9.5px] text-slate-400">Okul</span>
              <span className="font-mono text-[11px] font-bold text-indigo-300 tabular-nums">
                {fmtTr(selectedDistrictFeature.properties.metrics?.school_count ?? 0)}
              </span>
            </div>
          </div>
        </div>
      )}

      {/* Balanced 3x2 Symmetrical KPI Summary Grid */}
      <div className="grid grid-cols-2 gap-2">
        {kpiCardsToShow.length === 0 ? (
          <>
            <div className="hud-card h-20 animate-pulse rounded-xl" />
            <div className="hud-card h-20 animate-pulse rounded-xl" />
          </>
        ) : (
          <>
            {kpiCardsToShow.map(({ key, kpi }) => {
              const cardMeta = MODULE_CONFIGS[key];
              const trendInfo = formatTrend(kpi.trend);
              const statusColor =
                kpi.status === 'critical'
                  ? 'bg-rose-400'
                  : kpi.status === 'warning'
                    ? 'bg-amber-400'
                    : 'bg-emerald-400';

              return (
                <div
                  key={key}
                  className="hud-card flex flex-col justify-between rounded-xl p-2.5 transition-colors hover:border-cyan-400/30"
                >
                  <div className="flex items-center justify-between gap-1">
                    <span className="truncate text-[11px] font-medium text-slate-300">
                      {kpi.label || cardMeta.label}
                    </span>
                    <span className={cn('h-1.5 w-1.5 shrink-0 rounded-full', statusColor)} />
                  </div>

                  <div className="mt-1.5 flex items-baseline gap-1">
                    <span
                      className="font-mono text-lg font-bold leading-none tabular-nums"
                      style={{ color: cardMeta.colorHex }}
                    >
                      {formatNumber(
                        kpi.primary_metric,
                        Number.isInteger(kpi.primary_metric) ? 0 : 1,
                      )}
                    </span>
                    <span className="truncate text-[10px] text-slate-400">{kpi.unit}</span>
                  </div>

                  <div className="mt-1.5 flex items-center justify-between gap-1 text-[10px]">
                    <span className="truncate text-slate-400" title={kpi.secondary}>
                      {kpi.secondary}
                    </span>
                    <span
                      className={cn(
                        'inline-flex shrink-0 items-center gap-0.5 font-mono font-medium tabular-nums',
                        trendInfo.neutral
                          ? 'text-slate-400'
                          : trendInfo.positive
                            ? 'text-emerald-400'
                            : 'text-rose-400',
                      )}
                    >
                      {trendInfo.positive ? (
                        <TrendingUp className="h-2.5 w-2.5" />
                      ) : (
                        <TrendingDown className="h-2.5 w-2.5" />
                      )}
                      {trendInfo.text}
                    </span>
                  </div>
                </div>
              );
            })}

            {/* 6th Symmetrical Card: Hava & Kalite (Canlı) */}
            <div
              className="hud-card flex flex-col justify-between rounded-xl p-2.5 transition-colors hover:border-cyan-400/30"
              title={
                liveAqi?.advisory_tr ||
                liveWeather?.infra_coupling?.stress_note ||
                'Open-Meteo Canlı Hava Durumu & Avrupa Hava Kalitesi İndeksi'
              }
            >
              <div className="flex items-center justify-between gap-1">
                <span className="flex min-w-0 items-center gap-1 truncate text-[11px] font-medium text-slate-300">
                  <CloudSun className="h-3 w-3 shrink-0 text-amber-300" />
                  <span className="truncate">Hava &amp; Kalite</span>
                </span>
                <span className={cn('h-1.5 w-1.5 shrink-0 rounded-full', aqiDotColor)} />
              </div>

              <div className="mt-1.5 flex items-baseline gap-1.5">
                <span className="font-mono text-lg font-bold leading-none text-sky-300 tabular-nums">
                  {liveWeather ? `${liveWeather.temperature_c.toFixed(1)}°C` : '—'}
                </span>
                <span className="truncate font-mono text-[10px] text-cyan-200/90 tabular-nums">
                  · EAQI {liveAqi ? Math.round(liveAqi.european_aqi) : '—'}
                </span>
              </div>

              <div className="mt-1.5 flex items-center justify-between gap-1 text-[10px]">
                <span className="truncate text-slate-400">
                  {liveAqi?.category_tr || liveWeather?.weather_label_tr || 'Canlı Sensör'}
                </span>
                <span className="shrink-0 rounded bg-emerald-500/15 px-1 py-0.5 font-mono text-[9px] font-semibold text-emerald-300">
                  Canlı
                </span>
              </div>
            </div>
          </>
        )}
      </div>

      {/* 3D Holographic KPI Core Widget */}
      <HoloCoreWidget
        title={activeDomainKpi?.label ?? modCfg.metricLabel}
        valueText={
          activeDomainKpi
            ? formatNumber(
                activeDomainKpi.primary_metric,
                Number.isInteger(activeDomainKpi.primary_metric) ? 0 : 1,
              )
            : '—'
        }
        unit={activeDomainKpi?.unit ?? modCfg.unit}
        subtitle={
          activeDomainKpi?.secondary ||
          'Canlı sensör akışına göre anlık kapasite ve yoğunluk göstergesi'
        }
        colorHex={modCfg.colorHex}
        level={holoLevel}
      />

      {/* Live 24h + WebSocket ECharts Time-Series */}
      <div className="hud-card rounded-xl p-3">
        <div className="flex items-center justify-between">
          <div>
            <h3 className="text-xs font-semibold text-slate-100">24 Saatlik Canlı Telemetri</h3>
            <p className="text-[10px] text-slate-400">
              {modCfg.label} — WebSocket anlık akış senkronlu
            </p>
          </div>
          <span className="rounded border border-cyan-500/25 bg-cyan-500/10 px-1.5 py-0.5 font-mono text-[10px] text-cyan-300 tabular-nums">
            {orderedSeriesPoints.length} nokta
          </span>
        </div>
        <div className="mt-2 h-[156px] w-full">
          <EChartBox option={chartOption} />
        </div>
      </div>

      <DistrictTable features={districts} />
    </>
  );
}

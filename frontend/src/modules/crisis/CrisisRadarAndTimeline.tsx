import { useMemo } from 'react';
import type { EChartsCoreOption } from 'echarts';
import { Activity, ArrowUpRight, Clock, Layers, MapPin, Radar, ShieldAlert } from 'lucide-react';
import { cn } from '../../lib/utils';
import { EChartBox } from '../../components/charts/EChartBox';
import {
  CRISIS_DOMAIN_META,
  CRISIS_DOMAIN_ORDER,
  getCrisisDomainMeta,
  getCrisisRiskMeta,
  getRiskScoreColorHex,
  getSeverityBadgeMeta,
  isFiniteCoord,
  safeNum,
} from './utils';
import type { CascadeStatusResponse, CascadeTimelineStep } from './types';
import type { ModuleId } from '../../types';

interface CrisisRadarAndTimelineProps {
  overallRisk: number;
  activePresetShortTitle?: string;
  domainImpacts?: CascadeStatusResponse['domain_impacts'];
  timeline: CascadeTimelineStep[];
  selectedStepIndex: number | null;
  onSelectTimelineStep: (step: CascadeTimelineStep, idx: number) => void;
  onJumpToModule: (moduleId: ModuleId) => void;
}

export function CrisisRadarAndTimeline({
  overallRisk,
  activePresetShortTitle,
  domainImpacts,
  timeline,
  selectedStepIndex,
  onSelectTimelineStep,
  onJumpToModule,
}: CrisisRadarAndTimelineProps) {
  const radarOption = useMemo<EChartsCoreOption>(() => {
    const scores = CRISIS_DOMAIN_ORDER.map((dk) =>
      Math.round(safeNum(domainImpacts?.[dk]?.risk_score, 0)),
    );
    const maxScore = Math.max(0, ...scores);
    const radarHex = getRiskScoreColorHex(Math.max(overallRisk, maxScore));

    return {
      backgroundColor: 'transparent',
      animationDuration: 450,
      tooltip: {
        trigger: 'item',
        backgroundColor: 'rgba(5, 13, 29, 0.95)',
        borderColor: 'rgba(244, 63, 94, 0.45)',
        borderWidth: 1,
        textStyle: { color: '#e2e8f0', fontSize: 11, fontFamily: 'Inter, sans-serif' },
      },
      radar: {
        center: ['50%', '54%'],
        radius: '66%',
        splitNumber: 4,
        indicator: CRISIS_DOMAIN_ORDER.map((dk) => ({
          name: CRISIS_DOMAIN_META[dk].shortLabel,
          max: 100,
        })),
        axisName: {
          color: '#cbd5e1',
          fontSize: 10,
          fontWeight: 600,
          fontFamily: 'Inter, sans-serif',
        },
        axisLine: { lineStyle: { color: 'rgba(148, 163, 184, 0.22)' } },
        splitLine: { lineStyle: { color: 'rgba(148, 163, 184, 0.16)' } },
        splitArea: {
          areaStyle: { color: ['rgba(15, 23, 42, 0.35)', 'rgba(15, 23, 42, 0.14)'] },
        },
      },
      series: [
        {
          name: 'Kriz Risk Skoru',
          type: 'radar',
          symbol: 'circle',
          symbolSize: 5.5,
          data: [
            {
              value: scores,
              name: activePresetShortTitle || 'Canlı 5-Modül Riski',
              lineStyle: {
                color: radarHex,
                width: 2.2,
                shadowColor: `${radarHex}99`,
                shadowBlur: 10,
              },
              itemStyle: { color: radarHex, borderColor: '#ffffff', borderWidth: 1.2 },
              areaStyle: { color: `${radarHex}44` },
            },
          ],
        },
      ],
    };
  }, [domainImpacts, overallRisk, activePresetShortTitle]);

  return (
    <>
      {/* 5-Axis Risk Radar */}
      <div className="hud-card rounded-xl p-3">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-1.5">
            <Radar className="h-3.5 w-3.5 text-rose-400" />
            <div>
              <h3 className="text-xs font-semibold text-slate-100">5 Eksenli Kriz Risk Radarı</h3>
              <p className="text-[10px] text-slate-400">
                Su • Ulaşım • Enerji • Sağlık • Eğitim (0–100)
              </p>
            </div>
          </div>
          <span
            className="rounded border px-1.5 py-0.5 font-mono text-[10px] font-bold tabular-nums"
            style={{
              borderColor: `${getRiskScoreColorHex(overallRisk)}55`,
              backgroundColor: `${getRiskScoreColorHex(overallRisk)}1c`,
              color: getRiskScoreColorHex(overallRisk),
            }}
          >
            {overallRisk}/100
          </span>
        </div>
        <div className="mt-1 h-[196px] w-full">
          <EChartBox option={radarOption} />
        </div>
      </div>

      {/* Cascading Impact Timeline */}
      <div className="hud-card rounded-xl p-3">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-1.5">
            <Clock className="h-3.5 w-3.5 text-amber-400" />
            <h3 className="text-xs font-semibold text-slate-100">
              Zincirleme Etki Zaman Çizelgesi
            </h3>
          </div>
          <span className="rounded bg-slate-900 px-1.5 py-0.5 font-mono text-[9.5px] text-slate-300">
            {timeline.length} adım
          </span>
        </div>

        {timeline.length === 0 ? (
          <div className="mt-2.5 rounded-lg border border-dashed border-slate-700/80 px-3 py-5 text-center text-[11px] text-slate-400">
            <ShieldAlert className="mx-auto mb-1.5 h-4 w-4 text-emerald-400" />
            Aktif kaskad zinciri bulunmuyor. Yukarıdan bir tatbikat başlatın.
          </div>
        ) : (
          <div className="relative mt-2.5 space-y-2 pl-3">
            <div className="pointer-events-none absolute top-2 bottom-2 left-[5px] w-0.5 rounded-full bg-gradient-to-b from-purple-500/80 via-rose-500/80 to-amber-500/70" />
            {timeline.map((step, idx) => {
              const dm = getCrisisDomainMeta(step.domain);
              const sevMeta = getSeverityBadgeMeta(step.severity);
              const isSelected = selectedStepIndex === idx;
              return (
                <button
                  key={`${step.step}-${idx}`}
                  type="button"
                  onClick={() => onSelectTimelineStep(step, idx)}
                  className={cn(
                    'relative w-full rounded-lg border px-2.5 py-2 text-left transition cursor-pointer',
                    isSelected
                      ? 'border-rose-300/75 bg-rose-500/20 shadow-[0_0_16px_rgba(244,63,94,0.22)]'
                      : 'border-slate-800/85 bg-slate-950/70 hover:border-cyan-400/45 hover:bg-slate-900/85',
                  )}
                >
                  <span
                    className="absolute -left-[12px] top-3 h-2.5 w-2.5 rounded-full border border-slate-950"
                    style={{ backgroundColor: dm.hex, boxShadow: `0 0 10px ${dm.hex}` }}
                  />
                  <div className="flex items-center justify-between gap-1.5">
                    <div className="flex items-center gap-1.5">
                      <span className="rounded bg-slate-900 px-1.5 py-0.5 font-mono text-[9.5px] font-bold text-cyan-300">
                        {step.time_label}
                      </span>
                      <span
                        className={cn(
                          'rounded border px-1.5 py-0.5 text-[9px] font-semibold',
                          dm.badgeClass,
                        )}
                      >
                        {dm.shortLabel}
                      </span>
                    </div>
                    <div className="flex items-center gap-1">
                      <span
                        className={cn(
                          'rounded border px-1 py-0.5 font-mono text-[8.5px] font-bold',
                          sevMeta.badgeClass,
                        )}
                      >
                        {sevMeta.label}
                      </span>
                      {isFiniteCoord(step.lng, step.lat) && (
                        <MapPin className="h-3 w-3 text-slate-400" />
                      )}
                    </div>
                  </div>
                  <div className="mt-1 text-[11px] font-semibold text-slate-100">{step.title}</div>
                  <p className="mt-0.5 text-[10px] leading-snug text-slate-400">{step.detail}</p>
                </button>
              );
            })}
          </div>
        )}
      </div>

      {/* 5-Module Quick Jump Cards */}
      <div className="hud-card rounded-xl p-3">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-1.5">
            <Layers className="h-3.5 w-3.5 text-cyan-400" />
            <h3 className="text-xs font-semibold text-slate-100">
              5-Modül Hızlı İnceleme Geçişi
            </h3>
          </div>
          <span className="text-[9.5px] text-slate-400">Canlı 3B katmana geç →</span>
        </div>

        <div className="mt-2 space-y-1.5">
          {CRISIS_DOMAIN_ORDER.map((dk) => {
            const meta = CRISIS_DOMAIN_META[dk];
            const impact = domainImpacts?.[dk];
            const dScore = Math.round(safeNum(impact?.risk_score, 0));
            const dRiskMeta = getCrisisRiskMeta(impact?.status);
            const scoreHex = getRiskScoreColorHex(dScore);

            return (
              <button
                key={dk}
                type="button"
                onClick={() => onJumpToModule(dk)}
                className="group flex w-full items-center justify-between gap-2 rounded-xl border border-slate-800/90 bg-slate-950/65 px-2.5 py-2 text-left transition hover:border-cyan-400/50 hover:bg-slate-900/85 cursor-pointer"
              >
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-1.5">
                    <span
                      className="h-2 w-2 shrink-0 rounded-full"
                      style={{ backgroundColor: meta.hex, boxShadow: `0 0 8px ${meta.hex}` }}
                    />
                    <span className="text-[11.5px] font-semibold text-slate-100">
                      {impact?.label || meta.label}
                    </span>
                    <span
                      className={cn(
                        'rounded border px-1 py-0.5 font-mono text-[8.5px] font-bold',
                        dRiskMeta.badgeClass,
                      )}
                    >
                      {dRiskMeta.shortTag}
                    </span>
                  </div>
                  <div className="mt-0.5 truncate text-[10px] text-slate-400">
                    {impact?.headline || 'Altyapı normal çalışma aralığında'}
                  </div>
                  {impact?.primary_metric && (
                    <div className="mt-0.5 flex items-center gap-1 font-mono text-[9.5px] text-slate-300">
                      <Activity className="h-2.5 w-2.5" style={{ color: meta.hex }} />
                      <span className="truncate">{impact.primary_metric}</span>
                    </div>
                  )}
                </div>

                <div className="flex shrink-0 items-center gap-2">
                  <div className="text-right">
                    <div
                      className="font-mono text-sm font-bold leading-none tabular-nums"
                      style={{ color: scoreHex }}
                    >
                      {dScore}
                    </div>
                    <div className="text-[8.5px] uppercase text-slate-500">Risk</div>
                  </div>
                  <ArrowUpRight className="h-4 w-4 text-slate-500 transition group-hover:translate-x-0.5 group-hover:-translate-y-0.5 group-hover:text-cyan-300" />
                </div>
              </button>
            );
          })}
        </div>
      </div>
    </>
  );
}

import { Flame, GitCompareArrows, Users, Zap } from 'lucide-react';
import { cn, formatCompact, formatNumber } from '../../lib/utils';
import { ScenarioActionRow } from '../../components/analytics/ScenarioActionRow';
import { getDistrictFocusLabelTr, safeFixed, safeNum } from './utils';
import type { CascadeStatusResponse } from './types';

interface CrisisSummaryCardProps {
  status?: CascadeStatusResponse;
  overallRisk: number;
  hasActiveCrisis: boolean;
  showCascadeArcs: boolean;
  showHotspots: boolean;
  isMutating: boolean;
  isSaving: boolean;
  savedToast: boolean;
  onToggleCascadeArcs: () => void;
  onToggleHotspots: () => void;
  onResetAll: () => void;
  onSaveScenario: () => void;
  onOpenCompareModal: () => void;
}

export function CrisisSummaryCard({
  status,
  overallRisk,
  hasActiveCrisis,
  showCascadeArcs,
  showHotspots,
  isMutating,
  isSaving,
  savedToast,
  onToggleCascadeArcs,
  onToggleHotspots,
  onResetAll,
  onSaveScenario,
  onOpenCompareModal,
}: CrisisSummaryCardProps) {
  const activePreset = status?.active_preset ?? null;
  const totals = status?.totals;

  const affectedPop = safeNum(totals?.total_affected_population, 0);
  const shedMw = safeNum(totals?.total_shed_mw, 0);
  const divertedVph = safeNum(totals?.diverted_vehicles_vph, 0);
  const divertedPatients = safeNum(totals?.diverted_patients, 0);
  const affectedHospitals = safeNum(totals?.affected_hospitals, 0);
  const affectedSchools = safeNum(totals?.affected_schools, 0);
  const closedValves = safeNum(totals?.closed_valves, 0);
  const blockedRoads = safeNum(totals?.blocked_roads, 0);
  const faultedSubs = safeNum(totals?.faulted_substations, 0);
  const activeShuttles = safeNum(totals?.active_shuttle_buses, 0);

  return (
    <div
      className={cn(
        'rounded-xl border p-3 transition-all',
        overallRisk >= 65
          ? 'border-rose-400/55 bg-gradient-to-br from-rose-950/55 via-[#0e0c1f]/94 to-amber-950/40 shadow-[0_0_24px_rgba(244,63,94,0.2)]'
          : overallRisk >= 30
            ? 'border-amber-400/50 bg-gradient-to-br from-amber-950/45 via-[#0b1326]/92 to-rose-950/35 shadow-[0_0_18px_rgba(245,158,11,0.16)]'
            : 'hud-card',
      )}
    >
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-1.5">
          <Flame className="h-4 w-4 text-rose-400" />
          <h3 className="text-xs font-bold tracking-wide text-slate-100">
            Çapraz Kriz Komuta Özeti
          </h3>
        </div>
        <div className="flex items-center gap-1">
          <button
            type="button"
            onClick={onToggleCascadeArcs}
            className={cn(
              'rounded border px-1.5 py-0.5 text-[9.5px] font-semibold transition cursor-pointer',
              showCascadeArcs
                ? 'border-rose-400/55 bg-rose-500/20 text-rose-200'
                : 'border-slate-700 bg-slate-900 text-slate-500',
            )}
          >
            Arklar
          </button>
          <button
            type="button"
            onClick={onToggleHotspots}
            className={cn(
              'rounded border px-1.5 py-0.5 text-[9.5px] font-semibold transition cursor-pointer',
              showHotspots
                ? 'border-amber-400/55 bg-amber-500/20 text-amber-200'
                : 'border-slate-700 bg-slate-900 text-slate-500',
            )}
          >
            Odaklar
          </button>
        </div>
      </div>

      {activePreset && (
        <div className="mt-2 rounded-lg border border-rose-400/35 bg-rose-950/40 px-2.5 py-1.5">
          <div className="flex items-center justify-between gap-1.5">
            <span className="truncate text-[11px] font-bold text-rose-100">
              Aktif Tatbikat: {activePreset.name}
            </span>
            <span className="shrink-0 rounded bg-rose-500/25 px-1.5 py-0.5 font-mono text-[9px] font-semibold text-rose-200">
              {getDistrictFocusLabelTr(activePreset.district_focus)}
            </span>
          </div>
          <p className="mt-0.5 text-[10px] leading-relaxed text-slate-300">
            {activePreset.description}
          </p>
        </div>
      )}

      {/* Key Cross-Module Totals */}
      <div className="mt-2.5 grid grid-cols-2 gap-1.5">
        <div className="rounded-lg border border-slate-800/80 bg-slate-950/65 px-2.5 py-1.5">
          <div className="flex items-center gap-1 text-[9px] text-slate-400">
            <Users className="h-2.5 w-2.5 text-rose-400" />
            Etkilenen Nüfus
          </div>
          <div className="font-mono text-xs font-bold text-rose-200 tabular-nums">
            {formatCompact(affectedPop)}{' '}
            <span className="text-[9px] font-normal text-slate-400">kişi</span>
          </div>
        </div>

        <div className="rounded-lg border border-slate-800/80 bg-slate-950/65 px-2.5 py-1.5">
          <div className="flex items-center gap-1 text-[9px] text-slate-400">
            <Zap className="h-2.5 w-2.5 text-purple-400" />
            Kesilen Enerji (MW)
          </div>
          <div className="font-mono text-xs font-bold text-purple-200 tabular-nums">
            {safeFixed(shedMw, 1)}{' '}
            <span className="text-[9px] font-normal text-slate-400">MW</span>
          </div>
        </div>

        <div className="rounded-lg border border-slate-800/80 bg-slate-950/65 px-2.5 py-1.5">
          <div className="text-[9px] text-slate-400">Yönlendirilen Araç/s</div>
          <div className="font-mono text-xs font-bold text-amber-300 tabular-nums">
            {formatNumber(divertedVph)}{' '}
            <span className="text-[9px] font-normal text-slate-400">araç/s</span>
          </div>
        </div>

        <div className="rounded-lg border border-slate-800/80 bg-slate-950/65 px-2.5 py-1.5">
          <div className="text-[9px] text-slate-400">Sevk Edilen Hasta</div>
          <div className="font-mono text-xs font-bold text-emerald-300 tabular-nums">
            {formatNumber(divertedPatients)}{' '}
            <span className="text-[9px] font-normal text-slate-400">hasta</span>
          </div>
        </div>

        <div className="col-span-2 flex items-center justify-between rounded-lg border border-slate-800/80 bg-slate-950/65 px-2.5 py-1.5">
          <span className="text-[9.5px] text-slate-400">Riskli Hastane &amp; Okul</span>
          <div className="flex items-center gap-2 font-mono text-[11px] font-bold tabular-nums">
            <span className={affectedHospitals > 0 ? 'text-rose-300' : 'text-emerald-300'}>
              {formatNumber(affectedHospitals)} Hastane
            </span>
            <span className="text-slate-600">•</span>
            <span className={affectedSchools > 0 ? 'text-indigo-300' : 'text-emerald-300'}>
              {formatNumber(affectedSchools)} Okul
            </span>
          </div>
        </div>
      </div>

      {/* Compact Active Fault Counters */}
      {(closedValves > 0 || blockedRoads > 0 || faultedSubs > 0 || activeShuttles > 0) && (
        <div className="mt-2 flex flex-wrap gap-1 font-mono text-[9.5px]">
          {faultedSubs > 0 && (
            <span className="rounded border border-purple-400/40 bg-purple-500/15 px-1.5 py-0.5 text-purple-200">
              {faultedSubs} Arızalı Trafo
            </span>
          )}
          {closedValves > 0 && (
            <span className="rounded border border-cyan-400/40 bg-cyan-500/15 px-1.5 py-0.5 text-cyan-200">
              {closedValves} Kapalı Vana
            </span>
          )}
          {blockedRoads > 0 && (
            <span className="rounded border border-amber-400/40 bg-amber-500/15 px-1.5 py-0.5 text-amber-200">
              {blockedRoads} Kapalı Yol
            </span>
          )}
          {activeShuttles > 0 && (
            <span className="rounded border border-indigo-400/40 bg-indigo-500/15 px-1.5 py-0.5 text-indigo-200">
              {formatNumber(activeShuttles)} Servis
            </span>
          )}
        </div>
      )}

      {/* Action Buttons */}
      <div className="mt-3 space-y-1.5">
        <ScenarioActionRow
          resetLabel="Tüm 5 Modülü Sıfırla"
          saveLabel="Kriz Senaryosu Kaydet"
          saveTone="cyan"
          resetToneClass={
            hasActiveCrisis
              ? 'border-rose-400/55 bg-rose-500/20 text-rose-100 hover:bg-rose-500/32'
              : 'border-slate-700/80 bg-slate-900/70 text-slate-400'
          }
          resetDisabled={isMutating || !hasActiveCrisis}
          saveDisabled={isSaving}
          savedToast={savedToast}
          onReset={onResetAll}
          onSave={onSaveScenario}
        />

        <button
          type="button"
          onClick={onOpenCompareModal}
          className="flex w-full items-center justify-center gap-1.5 rounded-lg border border-purple-400/50 bg-purple-500/20 px-2.5 py-1.5 text-[11px] font-semibold text-purple-100 transition hover:bg-purple-500/32 cursor-pointer"
        >
          <GitCompareArrows className="h-3.5 w-3.5 text-purple-300" />
          <span>Senaryo Karşılaştır (Yan Yana What-If)</span>
        </button>
      </div>
    </div>
  );
}

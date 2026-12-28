import {
  ArrowRight,
  BookOpen,
  Crosshair,
  GraduationCap,
  MapPin,
  PlusCircle,
  School,
  Sparkles,
} from 'lucide-react';
import { cn, formatCompact, formatNumber } from '../../lib/utils';
import { ScenarioActionRow } from '../../components/analytics/ScenarioActionRow';
import {
  getClassSizeColorHex,
  getEducationDistrictLabelTr,
  getEducationTypeLabelTr,
  PLACEMENT_TYPE_META,
  safeFixed,
  safeNum,
  type EducationPlacementPreset,
} from './utils';
import type {
  EducationSummary,
  PlacedEducationFacility,
  PlacementFacilityType,
  ReliefArc,
  RushHourMode,
} from './types';

const PLACEMENT_TYPES: PlacementFacilityType[] = ['primary_school', 'high_school', 'library'];

interface EducationImpactReportProps {
  summary?: EducationSummary;
  totalFacilitiesFallback: number;
  rushHourMode: RushHourMode;
  placementMode: boolean;
  placementType: PlacementFacilityType;
  deficitPresets: EducationPlacementPreset[];
  placedFacilities: PlacedEducationFacility[];
  reliefArcs: ReliefArc[];
  selectedFacilityId: string | null;
  hasAnySimulation: boolean;
  isMutating: boolean;
  isSaving: boolean;
  savedToast: boolean;
  onSetPlacementType: (type: PlacementFacilityType) => void;
  onTogglePlacementMode: () => void;
  onPresetPlace: (preset: EducationPlacementPreset) => void;
  onSelectPlaced: (p: PlacedEducationFacility) => void;
  onFlyToReliefArc: (arc: ReliefArc) => void;
  onReset: () => void;
  onSave: () => void;
}

export function EducationImpactReport({
  summary,
  totalFacilitiesFallback,
  rushHourMode,
  placementMode,
  placementType,
  deficitPresets,
  placedFacilities,
  reliefArcs,
  selectedFacilityId,
  hasAnySimulation,
  isMutating,
  isSaving,
  savedToast,
  onSetPlacementType,
  onTogglePlacementMode,
  onPresetPlace,
  onSelectPlaced,
  onFlyToReliefArc,
  onReset,
  onSave,
}: EducationImpactReportProps) {
  const avgClassSize = safeNum(summary?.avg_students_per_classroom, 0);
  const overloadedCount = safeNum(summary?.overloaded_schools_count, 0);
  const activeShuttles = safeNum(summary?.active_shuttle_buses, 0);
  const totalRelieved = safeNum(summary?.total_relieved_students, 0);

  return (
    <div
      className={cn(
        'rounded-xl border p-3 transition-all',
        placedFacilities.length > 0
          ? 'border-emerald-400/50 bg-gradient-to-br from-emerald-950/50 via-[#0a1428]/92 to-indigo-950/45 shadow-[0_0_22px_rgba(16,185,129,0.18)]'
          : rushHourMode !== 'normal'
            ? 'border-amber-400/50 bg-gradient-to-br from-amber-950/45 via-[#0b1326]/92 to-indigo-950/40 shadow-[0_0_20px_rgba(245,158,11,0.16)]'
            : 'hud-card',
      )}
    >
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-1.5">
          <School className="h-4 w-4 text-indigo-400" />
          <h3 className="text-xs font-bold tracking-wide text-slate-100">
            Eğitim Kapasitesi &amp; Planlama Raporu
          </h3>
        </div>
        <span
          className={cn(
            'shrink-0 rounded-md border px-1.5 py-0.5 font-mono text-[10px] font-semibold',
            placedFacilities.length > 0
              ? 'border-emerald-400/55 bg-emerald-500/20 text-emerald-200'
              : 'border-indigo-400/40 bg-indigo-500/18 text-indigo-200',
          )}
        >
          {placedFacilities.length > 0
            ? `+${placedFacilities.length} YENİ`
            : `${safeNum(summary?.total_facilities, totalFacilitiesFallback)} KURUM`}
        </span>
      </div>

      {/* 4 Summary KPIs */}
      <div className="mt-2.5 grid grid-cols-2 gap-1.5">
        <div className="rounded-lg border border-slate-800/80 bg-slate-950/65 px-2.5 py-1.5">
          <div className="text-[9px] text-slate-400">Ort. Derslik Yoğunluğu</div>
          <div
            className="font-mono text-xs font-bold tabular-nums"
            style={{ color: getClassSizeColorHex(avgClassSize, placedFacilities.length) }}
          >
            {safeFixed(avgClassSize, 1)}{' '}
            <span className="text-[9px] font-normal text-slate-400">öğr/derslik</span>
          </div>
        </div>

        <div className="rounded-lg border border-slate-800/80 bg-slate-950/65 px-2.5 py-1.5">
          <div className="text-[9px] text-slate-400">Aşırı Yoğun Okul</div>
          <div
            className={cn(
              'font-mono text-xs font-bold tabular-nums',
              overloadedCount > 0 ? 'text-rose-300' : 'text-emerald-300',
            )}
          >
            {formatNumber(overloadedCount)}{' '}
            <span className="text-[9px] font-normal text-slate-400">
              / {formatNumber(safeNum(summary?.schools_count, 0))}
            </span>
          </div>
        </div>

        <div className="rounded-lg border border-slate-800/80 bg-slate-950/65 px-2.5 py-1.5">
          <div className="text-[9px] text-slate-400">Aktif Okul Servisi</div>
          <div className="font-mono text-xs font-bold text-amber-300 tabular-nums">
            {formatNumber(activeShuttles)}{' '}
            <span className="text-[9px] font-normal text-slate-400">araç</span>
          </div>
        </div>

        <div className="rounded-lg border border-slate-800/80 bg-slate-950/65 px-2.5 py-1.5">
          <div className="text-[9px] text-slate-400">Rahatlatılan Öğrenci</div>
          <div
            className={cn(
              'font-mono text-xs font-bold tabular-nums',
              totalRelieved > 0 ? 'text-emerald-300' : 'text-slate-300',
            )}
          >
            {formatNumber(totalRelieved)}{' '}
            <span className="text-[9px] font-normal text-slate-400">öğrenci</span>
          </div>
        </div>
      </div>

      {/* Placement Tool */}
      <div className="mt-3 space-y-2 border-t border-indigo-500/20 pt-2.5">
        <div className="flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-wider text-indigo-200">
          <PlusCircle className="h-3.5 w-3.5 text-emerald-400" />
          <span>Yeni Okul / Kütüphane Yerleştirme Aracı</span>
        </div>

        <div className="grid grid-cols-3 gap-1">
          {PLACEMENT_TYPES.map((typeKey) => {
            const meta = PLACEMENT_TYPE_META[typeKey];
            const active = placementType === typeKey;
            return (
              <button
                key={typeKey}
                type="button"
                onClick={() => onSetPlacementType(typeKey)}
                className={cn(
                  'flex items-center justify-center gap-1 rounded-lg border px-2 py-1.5 text-[10.5px] font-semibold transition cursor-pointer',
                  active
                    ? 'border-indigo-400/70 bg-indigo-500/28 text-indigo-50 shadow-[0_0_12px_rgba(99,102,241,0.3)]'
                    : 'border-slate-800 bg-slate-950/65 text-slate-400 hover:border-indigo-500/35 hover:text-slate-200',
                )}
              >
                {typeKey === 'library' ? (
                  <BookOpen className="h-3 w-3 shrink-0 text-teal-300" />
                ) : (
                  <GraduationCap className="h-3 w-3 shrink-0 text-indigo-300" />
                )}
                <span>{meta.label}</span>
              </button>
            );
          })}
        </div>

        <button
          type="button"
          onClick={onTogglePlacementMode}
          className={cn(
            'flex w-full items-center justify-center gap-1.5 rounded-xl border px-3 py-2 text-[11px] font-semibold transition cursor-pointer',
            placementMode
              ? 'border-emerald-300/80 bg-emerald-500/28 text-emerald-50 shadow-[0_0_16px_rgba(16,185,129,0.4)]'
              : 'border-emerald-400/50 bg-emerald-500/16 text-emerald-100 hover:bg-emerald-500/26',
          )}
        >
          <Crosshair className={cn('h-3.5 w-3.5', placementMode && 'animate-pulse')} />
          <span>
            {placementMode
              ? `Yerleştirme Aktif (${PLACEMENT_TYPE_META[placementType].newLabel}) — Haritaya Tıklayın`
              : `Haritadan Yerleştir (${PLACEMENT_TYPE_META[placementType].newLabel})`}
          </span>
        </button>

        {/* City-Aware Deficit Presets */}
        <div>
          <div className="mb-1 text-[9.5px] font-semibold uppercase tracking-wider text-slate-400">
            Hızlı Açık Bölgesi Önerileri
          </div>
          <div className="grid grid-cols-3 gap-1">
            {deficitPresets.map((preset) => (
              <button
                key={preset.id}
                type="button"
                disabled={isMutating}
                onClick={() => onPresetPlace(preset)}
                title={`${preset.label} bölgesine ${PLACEMENT_TYPE_META[placementType].newLabel} yerleştir`}
                className="flex flex-col items-center justify-center rounded-lg border border-slate-800 bg-slate-950/75 px-1.5 py-1.5 text-center transition hover:border-emerald-400/55 hover:bg-emerald-500/15 hover:text-emerald-100 disabled:opacity-50 cursor-pointer"
              >
                <span className="inline-flex items-center gap-0.5 whitespace-nowrap text-[10px] font-semibold text-slate-100">
                  <MapPin className="h-2.5 w-2.5 shrink-0 text-emerald-400" />
                  {preset.neighborhood}
                </span>
                <span className="mt-0.5 whitespace-nowrap text-[8.5px] text-slate-400">
                  {getEducationDistrictLabelTr(preset.district_slug)}
                </span>
              </button>
            ))}
          </div>
        </div>
      </div>

      {/* Planned Facilities */}
      {placedFacilities.length > 0 && (
        <div className="mt-3 space-y-1.5 border-t border-emerald-500/25 pt-2.5">
          <div className="flex items-center justify-between text-[10px] font-semibold uppercase tracking-wider text-emerald-200">
            <span className="flex items-center gap-1">
              <Sparkles className="h-3.5 w-3.5 text-emerald-400" />
              Planlanan Yeni Tesisler
            </span>
            <span className="font-mono tabular-nums">{placedFacilities.length} tesis</span>
          </div>
          <div className="hud-scroll max-h-[132px] space-y-1.5 overflow-y-auto pr-0.5">
            {placedFacilities.map((p) => (
              <button
                key={p.id}
                type="button"
                onClick={() => onSelectPlaced(p)}
                className={cn(
                  'w-full rounded-lg border px-2.5 py-1.5 text-left transition cursor-pointer',
                  selectedFacilityId === p.id
                    ? 'border-emerald-300/80 bg-emerald-500/22'
                    : 'border-emerald-400/35 bg-emerald-950/38 hover:border-emerald-300/65',
                )}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="truncate text-[11px] font-semibold text-emerald-100">
                    {p.name}
                  </span>
                  <span className="shrink-0 rounded bg-emerald-500/25 px-1.5 py-0.5 font-mono text-[9px] font-bold text-emerald-200">
                    {getEducationTypeLabelTr(p.facility_type)}
                  </span>
                </div>
                <div className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-0.5 font-mono text-[9.5px] text-slate-300 tabular-nums">
                  <span>
                    Nüfus:{' '}
                    <strong className="text-emerald-200">
                      {formatCompact(safeNum(p.covered_population, 0))}
                    </strong>
                  </span>
                  <span>•</span>
                  <span>
                    <strong className="text-indigo-200">
                      {formatNumber(safeNum(p.relieved_schools_count, 0))}
                    </strong>{' '}
                    okul rahatladı
                  </span>
                  <span>•</span>
                  <span className="text-emerald-300">
                    -{safeFixed(p.avg_class_size_drop, 1)} öğr/snf
                  </span>
                </div>
              </button>
            ))}
          </div>
        </div>
      )}

      {/* Relief Arcs */}
      {reliefArcs.length > 0 && (
        <div className="mt-3 space-y-1.5 border-t border-indigo-500/25 pt-2.5">
          <div className="flex items-center justify-between text-[10px] font-semibold uppercase tracking-wider text-indigo-200">
            <span>Yoğunluk Rahatlama Arkları</span>
            <span className="font-mono tabular-nums">{reliefArcs.length} aktarım</span>
          </div>
          <div className="hud-scroll max-h-[124px] space-y-1.5 overflow-y-auto pr-0.5">
            {reliefArcs.map((arc, idx) => (
              <button
                key={arc.id ?? `${arc.from_school_id}-${arc.to_placed_id}-${idx}`}
                type="button"
                onClick={() => onFlyToReliefArc(arc)}
                className="w-full rounded-lg border border-indigo-400/35 bg-slate-950/65 px-2.5 py-1.5 text-left transition hover:border-emerald-400/60 cursor-pointer"
              >
                <div className="flex items-center justify-between gap-2 text-[10px]">
                  <span className="font-mono font-bold text-emerald-300 tabular-nums">
                    -{formatNumber(safeNum(arc.relieved_students, 0))} öğrenci
                  </span>
                  {typeof arc.old_class_size === 'number' &&
                    typeof arc.new_class_size === 'number' && (
                      <span className="rounded bg-indigo-500/20 px-1.5 py-0.5 font-mono text-[9px] font-semibold text-indigo-200 tabular-nums">
                        {safeFixed(arc.old_class_size, 1)} → {safeFixed(arc.new_class_size, 1)} /snf
                      </span>
                    )}
                </div>
                <div className="mt-1 flex items-center gap-1 text-[10px] text-slate-200">
                  <span className="truncate font-medium text-rose-200">{arc.from_name}</span>
                  <ArrowRight className="h-3 w-3 shrink-0 text-emerald-400" />
                  <span className="truncate font-semibold text-emerald-200">{arc.to_name}</span>
                </div>
              </button>
            ))}
          </div>
        </div>
      )}

      <div className="mt-3">
        <ScenarioActionRow
          saveTone="indigo"
          resetDisabled={isMutating || !hasAnySimulation}
          saveDisabled={isSaving}
          savedToast={savedToast}
          onReset={onReset}
          onSave={onSave}
        />
      </div>
    </div>
  );
}

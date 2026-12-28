import { cn, formatCompact, formatNumber } from '../../lib/utils';
import {
  EDUCATION_STATUS_META,
  getEducationDistrictLabelTr,
  getEducationTypeLabelTr,
  getFacilityColorMeta,
  safeFixed,
  safeNum,
} from './utils';
import type { EducationHoverTarget } from './types';

export function EducationTooltip({ target }: { target: EducationHoverTarget }) {
  if (target.kind === 'education-facility') {
    const meta = EDUCATION_STATUS_META[target.facility.status];
    return (
      <div>
        <div className="flex items-center justify-between gap-2">
          <span className="text-sm font-semibold leading-tight text-slate-50">
            {target.facility.name}
          </span>
          {target.facility.is_planned ? (
            <span className="shrink-0 rounded border border-emerald-400/60 bg-emerald-500/24 px-1.5 py-0.5 text-[10px] font-bold text-emerald-100">
              YENİ TESİS
            </span>
          ) : (
            <span
              className={cn(
                'shrink-0 rounded border px-1.5 py-0.5 text-[10px] font-semibold',
                meta?.badgeClass,
              )}
            >
              {meta?.shortTag ?? target.facility.status}
            </span>
          )}
        </div>
        <div className="mt-1 text-[10px] text-slate-400">
          {getEducationTypeLabelTr(target.facility.facility_type)} •{' '}
          {getEducationDistrictLabelTr(target.facility.district_slug)}
          {target.facility.neighborhood ? ` / ${target.facility.neighborhood}` : ''}
        </div>
        <div className="mt-2 grid grid-cols-3 gap-1.5 border-t border-indigo-500/20 pt-1.5 text-[11px]">
          <div>
            <div className="text-[9px] text-slate-400">Doluluk</div>
            <div
              className="font-mono font-bold tabular-nums"
              style={{ color: getFacilityColorMeta(target.facility).hex }}
            >
              %{safeFixed(target.facility.occupancy_pct, 0)}
            </div>
          </div>
          <div>
            <div className="text-[9px] text-slate-400">Derslik</div>
            <div className="font-mono font-bold text-indigo-200 tabular-nums">
              {safeFixed(target.facility.students_per_classroom, 1)}
            </div>
          </div>
          <div>
            <div className="text-[9px] text-slate-400">Servis</div>
            <div className="font-mono font-bold text-amber-300 tabular-nums">
              {formatNumber(safeNum(target.facility.shuttle_buses, 0))}
            </div>
          </div>
        </div>
        {target.placed ? (
          <div className="mt-1.5 rounded bg-emerald-500/15 px-1.5 py-0.5 font-mono text-[10px] text-emerald-200">
            Kapsam: {formatCompact(safeNum(target.placed.covered_population, 0))} nüfus • -
            {safeFixed(target.placed.avg_class_size_drop, 1)} öğr/snf
          </div>
        ) : safeNum(target.facility.relieved_students, 0) > 0 ? (
          <div className="mt-1.5 rounded bg-emerald-500/15 px-1.5 py-0.5 font-mono text-[10px] text-emerald-200">
            Rahatlatılan: -{formatNumber(safeNum(target.facility.relieved_students, 0))} öğrenci
          </div>
        ) : null}
        <div className="mt-2 text-[10px] font-medium text-indigo-300">
          Kurum detayları için tıklayın →
        </div>
      </div>
    );
  }

  if (target.kind === 'education-relief-arc') {
    return (
      <div>
        <div className="flex items-center justify-between gap-2">
          <span className="text-sm font-semibold leading-tight text-emerald-100">
            Yoğunluk Rahatlama Aktarımı
          </span>
          <span className="shrink-0 rounded border border-emerald-400/55 bg-emerald-500/22 px-1.5 py-0.5 font-mono text-[10px] font-bold text-emerald-200 tabular-nums">
            -{formatNumber(safeNum(target.arc.relieved_students, 0))} öğr
          </span>
        </div>
        <div className="mt-1.5 text-[11px] text-slate-200">
          <span className="text-rose-200">{target.arc.from_name}</span> →{' '}
          <strong className="text-emerald-200">{target.arc.to_name}</strong>
        </div>
        {typeof target.arc.old_class_size === 'number' &&
          typeof target.arc.new_class_size === 'number' && (
            <div className="mt-1.5 flex items-center justify-between border-t border-emerald-500/20 pt-1.5 text-[11px]">
              <span className="text-slate-400">Derslik Mevcudu</span>
              <span className="font-mono font-bold text-indigo-200 tabular-nums">
                {safeFixed(target.arc.old_class_size, 1)} →{' '}
                {safeFixed(target.arc.new_class_size, 1)} öğr/snf
              </span>
            </div>
          )}
      </div>
    );
  }

  return (
    <div>
      <div className="flex items-center justify-between gap-2">
        <span className="text-sm font-semibold leading-tight text-amber-100">
          {target.zone.name}
        </span>
        <span className="shrink-0 rounded border border-amber-400/60 bg-amber-500/24 px-1.5 py-0.5 font-mono text-[10px] font-bold text-amber-100 tabular-nums">
          +{safeFixed(target.zone.congestion_added_pct, 1)}%
        </span>
      </div>
      <div className="mt-1 text-[10px] text-slate-400">
        Okul Servis Trafiği Zonu • {getEducationDistrictLabelTr(target.zone.district_slug)}
        {target.zone.neighborhood ? ` / ${target.zone.neighborhood}` : ''}
      </div>
      <div className="mt-1.5 flex items-center justify-between border-t border-amber-500/20 pt-1.5 text-[11px]">
        <span className="text-slate-400">Aktif Servis Aracı</span>
        <span className="font-mono font-bold text-amber-300 tabular-nums">
          {formatNumber(safeNum(target.zone.shuttle_buses, 0))} servis (
          {Math.round(safeNum(target.zone.radius_m, 0))}m)
        </span>
      </div>
    </div>
  );
}

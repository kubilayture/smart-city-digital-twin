import { cn, formatNumber } from '../../lib/utils';
import {
  getDistrictLabelTr,
  getFacilityTypeLabelTr,
  getTraumaLevelBadge,
  HOSPITAL_STATUS_META,
  safeFixed,
  safeNum,
} from './utils';
import type { HealthHoverTarget } from './types';

export function HealthTooltip({ target }: { target: HealthHoverTarget }) {
  if (target.kind === 'health-facility') {
    const meta = HOSPITAL_STATUS_META[target.facility.status];
    return (
      <div>
        <div className="flex items-center justify-between gap-2">
          <span className="text-sm font-semibold leading-tight text-slate-50">
            {target.facility.name}
          </span>
          <span
            className={cn(
              'shrink-0 rounded border px-1.5 py-0.5 text-[10px] font-semibold',
              meta?.badgeClass,
            )}
          >
            {meta?.shortTag ?? target.facility.status}
          </span>
        </div>
        <div className="mt-1 text-[10px] text-slate-400">
          {getFacilityTypeLabelTr(target.facility.facility_type)} •{' '}
          {getTraumaLevelBadge(target.facility.trauma_level)} •{' '}
          {getDistrictLabelTr(target.facility.district_slug)}
        </div>
        <div className="mt-2 grid grid-cols-3 gap-1.5 border-t border-emerald-500/20 pt-1.5 text-[11px]">
          <div>
            <div className="text-[9px] text-slate-400">Acil Doluluk</div>
            <div className="font-mono font-bold tabular-nums" style={{ color: meta?.hex ?? '#10b981' }}>
              %{safeFixed(target.facility.er_occupancy_pct, 0)}
            </div>
          </div>
          <div>
            <div className="text-[9px] text-slate-400">Boş Acil</div>
            <div className="font-mono font-bold text-emerald-300 tabular-nums">
              {formatNumber(safeNum(target.facility.er_free_beds, 0))}
            </div>
          </div>
          <div>
            <div className="text-[9px] text-slate-400">Yoğun Bakım</div>
            <div className="font-mono font-bold text-cyan-300 tabular-nums">
              %{safeFixed(target.facility.icu_occupancy_pct, 0)}
            </div>
          </div>
        </div>
        <div className="mt-2 text-[10px] font-medium text-emerald-300">
          Acil yoğunluk / sevk kontrolü için tıklayın →
        </div>
      </div>
    );
  }

  if (target.kind === 'health-isochrone-origin') {
    return (
      <div>
        <div className="flex items-center justify-between gap-2">
          <span className="text-sm font-semibold leading-tight text-emerald-100">
            {target.isochrone.origin_name || '112 Olay Noktası'}
          </span>
          <span className="shrink-0 rounded border border-emerald-400/55 bg-emerald-500/22 px-1.5 py-0.5 font-mono text-[10px] font-bold text-emerald-200">
            112 OLAY
          </span>
        </div>
        <div className="mt-1 text-[10px] text-slate-400">
          {getDistrictLabelTr(target.isochrone.district_slug)} • Trafik Yoğunluğu %
          {Math.round(safeNum(target.isochrone.traffic_congestion_pct, 0))}
        </div>
        <div className="mt-2 grid grid-cols-3 gap-1.5 border-t border-emerald-500/20 pt-1.5 text-[10px]">
          {(target.isochrone.bands ?? []).map((b) => (
            <div key={b.minutes}>
              <div className="font-mono font-bold text-cyan-300">{b.minutes} dk</div>
              <div className="text-slate-200">
                {formatNumber(safeNum(b.reachable_hospitals_count, 0))} hast.
              </div>
            </div>
          ))}
        </div>
      </div>
    );
  }

  if (target.kind === 'health-dispatch-arc') {
    return (
      <div>
        <div className="flex items-center justify-between gap-2">
          <span className="text-sm font-semibold leading-tight text-cyan-100">
            112 Ambulans Rotası #{target.dispatch.priority_rank}
          </span>
          <span className="shrink-0 rounded border border-cyan-400/55 bg-cyan-500/20 px-1.5 py-0.5 font-mono text-[10px] font-bold text-cyan-200 tabular-nums">
            {safeFixed(target.dispatch.eta_min, 1)} dk
          </span>
        </div>
        <div className="mt-1.5 text-[11px] text-slate-200">
          {target.dispatch.origin_name} →{' '}
          <strong className="text-emerald-200">{target.dispatch.hospital_name}</strong>
        </div>
        <div className="mt-1.5 flex items-center justify-between border-t border-cyan-500/20 pt-1.5 text-[11px]">
          <span className="text-slate-400">
            Mesafe: {safeFixed(target.dispatch.distance_km, 1)} km
          </span>
          <span className="font-mono font-bold text-emerald-300 tabular-nums">
            {formatNumber(safeNum(target.dispatch.er_free_beds, 0))} boş yatak
          </span>
        </div>
      </div>
    );
  }

  return (
    <div>
      <div className="flex items-center justify-between gap-2">
        <span className="text-sm font-semibold leading-tight text-red-100">
          Otomatik Hasta Sevki
        </span>
        <span className="shrink-0 rounded border border-red-400/55 bg-red-500/22 px-1.5 py-0.5 font-mono text-[10px] font-bold text-red-200 tabular-nums">
          {formatNumber(safeNum(target.diversion.diverted_patients, 0))} hasta
        </span>
      </div>
      <div className="mt-1.5 text-[11px] text-slate-200">
        {target.diversion.from_name} →{' '}
        <strong className="text-emerald-200">{target.diversion.to_name}</strong>
      </div>
      <div className="mt-1.5 flex items-center justify-between border-t border-red-500/20 pt-1.5 text-[11px]">
        <span className="text-slate-400">Tahmini Transfer</span>
        <span className="font-mono font-bold text-emerald-300 tabular-nums">
          {safeFixed(target.diversion.eta_min, 1)} dk
        </span>
      </div>
    </div>
  );
}

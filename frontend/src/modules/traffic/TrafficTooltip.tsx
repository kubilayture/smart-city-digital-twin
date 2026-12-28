import { cn, formatNumber } from '../../lib/utils';
import {
  INCIDENT_LABELS_TR,
  ROAD_CLASS_LABELS_TR,
  TRAFFIC_DISTRICT_LABELS_TR,
  TRAFFIC_STATUS_META,
  TRANSIT_MODE_LABELS_TR,
} from './utils';
import type { TrafficHoverTarget } from './types';

export function TrafficTooltip({ target }: { target: TrafficHoverTarget }) {
  if (target.kind === 'traffic-road') {
    const meta = TRAFFIC_STATUS_META[target.edge.status];
    return (
      <div>
        <div className="flex items-center justify-between gap-2">
          <span className="text-sm font-semibold leading-tight text-slate-50">
            {target.edge.road_name || target.edge.name}
          </span>
          <span
            className={cn(
              'shrink-0 rounded border px-1.5 py-0.5 text-[10px] font-semibold',
              meta?.badgeClass,
            )}
          >
            {meta?.label ?? target.edge.status}
          </span>
        </div>
        <div className="mt-1 text-[10px] text-slate-400">
          {ROAD_CLASS_LABELS_TR[target.edge.road_class]} ({target.edge.lanes} şerit) •{' '}
          {TRAFFIC_DISTRICT_LABELS_TR[target.edge.district_slug] ?? target.edge.district_slug}
          {target.edge.neighborhood ? ` / ${target.edge.neighborhood}` : ''}
        </div>
        <div className="mt-2 grid grid-cols-3 gap-1.5 border-t border-amber-500/15 pt-1.5 text-[11px]">
          <div>
            <div className="text-[9px] text-slate-400">Hız</div>
            <div className="font-mono font-bold tabular-nums" style={{ color: meta?.hex ?? '#f59e0b' }}>
              {target.edge.current_speed_kmh.toFixed(0)} km/s
            </div>
          </div>
          <div>
            <div className="text-[9px] text-slate-400">v/C</div>
            <div className="font-mono font-bold text-slate-100 tabular-nums">
              %{Math.round(target.edge.vc_ratio * 100)}
            </div>
          </div>
          <div>
            <div className="text-[9px] text-slate-400">Gecikme</div>
            <div className="font-mono font-bold text-amber-300 tabular-nums">
              +{target.edge.delay_min.toFixed(1)} dk
            </div>
          </div>
        </div>
        {target.edge.diverted_added_vph > 0 && (
          <div className="mt-1.5 rounded bg-sky-500/15 px-1.5 py-0.5 font-mono text-[10px] text-sky-300">
            Yönlendirilen Ek Yük: +{formatNumber(target.edge.diverted_added_vph)} araç/saat
          </div>
        )}
        <div className="mt-2 text-[10px] font-medium text-amber-300">
          Yol çalışması / kapatma için tıklayın →
        </div>
      </div>
    );
  }

  if (target.kind === 'transit-line') {
    return (
      <div>
        <div className="flex items-center justify-between gap-2">
          <div className="flex min-w-0 items-center gap-1.5">
            <span
              className="h-2.5 w-2.5 shrink-0 rounded-full"
              style={{ backgroundColor: target.line.color }}
            />
            <span className="truncate text-sm font-semibold text-slate-50">
              {target.line.code} {target.line.name}
            </span>
          </div>
          <span className="shrink-0 rounded bg-slate-800 px-1.5 py-0.5 text-[10px] text-sky-300">
            {TRANSIT_MODE_LABELS_TR[target.line.mode] ?? target.line.mode}
          </span>
        </div>
        <div className="mt-1.5 flex items-center justify-between border-t border-cyan-500/15 pt-1.5 text-[11px]">
          <span className="text-slate-400">Günlük Yolcu</span>
          <span className="font-mono font-bold text-sky-300 tabular-nums">
            {formatNumber(target.line.daily_riders)} yolcu/gün
          </span>
        </div>
      </div>
    );
  }

  if (target.kind === 'traffic-incident') {
    return (
      <div>
        <div className="flex items-center justify-between gap-2">
          <span className="text-sm font-semibold leading-tight text-rose-100">
            {target.incident.road_name}
          </span>
          <span className="shrink-0 rounded border border-rose-400/55 bg-rose-500/25 px-1.5 py-0.5 text-[10px] font-bold text-rose-100">
            {INCIDENT_LABELS_TR[target.incident.incident_type]}
          </span>
        </div>
        <div className="mt-1 text-[10px] text-slate-300">
          {TRAFFIC_DISTRICT_LABELS_TR[target.incident.district_slug] ??
            target.incident.district_slug}{' '}
          • {target.incident.neighborhood}
        </div>
        <div className="mt-1.5 flex items-center justify-between border-t border-rose-500/20 pt-1.5 text-[11px]">
          <span className="text-slate-400">Yönlendirilen Trafik</span>
          <span className="font-mono font-bold text-sky-300 tabular-nums">
            {formatNumber(target.incident.displaced_vph)} araç/saat
          </span>
        </div>
        <div className="mt-1.5 text-[10px] font-medium text-rose-300">
          Kontrol panelini açmak için tıklayın →
        </div>
      </div>
    );
  }

  return (
    <div>
      <div className="flex items-center justify-between gap-2">
        <span className="text-sm font-semibold leading-tight text-red-100">
          {target.street.road_name}
        </span>
        <span className="shrink-0 rounded border border-red-400/55 bg-red-500/25 px-1.5 py-0.5 text-[10px] font-bold text-red-100">
          KİLİTLENDİ
        </span>
      </div>
      <div className="mt-1 text-[10px] text-slate-300">
        {TRAFFIC_DISTRICT_LABELS_TR[target.street.district_slug] ?? target.street.district_slug} •{' '}
        {target.street.neighborhood}
      </div>
      <div className="mt-1.5 grid grid-cols-2 gap-2 border-t border-red-500/20 pt-1.5 text-[11px]">
        <div>
          <div className="text-[9px] text-slate-400">Doygunluk / Hız</div>
          <div className="font-mono font-bold text-red-300 tabular-nums">
            %{Math.round(target.street.vc_ratio * 100)} •{' '}
            {target.street.current_speed_kmh.toFixed(0)} km/s
          </div>
        </div>
        <div>
          <div className="text-[9px] text-slate-400">Ek Yönlendirme</div>
          <div className="font-mono font-bold text-sky-300 tabular-nums">
            +{formatNumber(target.street.diverted_added_vph)} a/s
          </div>
        </div>
      </div>
    </div>
  );
}

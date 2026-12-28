import { cn, formatCompact } from '../../lib/utils';
import {
  DISTRICT_LABELS_TR,
  EDGE_STATUS_META,
  EDGE_TYPE_LABELS_TR,
  getDamFillColorHex,
  getFacilityLabelTr,
  isControllableValve,
  NODE_STATUS_META,
  NODE_TYPE_LABELS_TR,
} from './utils';
import type { WaterHoverTarget } from './types';

export function WaterTooltip({ target }: { target: WaterHoverTarget }) {
  if (target.kind === 'dam') {
    const colorHex = getDamFillColorHex(target.dam.fill_pct);
    return (
      <div>
        <div className="flex items-center justify-between gap-2">
          <span className="text-sm font-semibold text-slate-50">
            {target.dam.name.toLowerCase().includes('baraj')
              ? target.dam.name
              : `${target.dam.name} Barajı`}
          </span>
          <span
            className="rounded border px-1.5 py-0.5 font-mono text-[10px] font-bold"
            style={{
              color: colorHex,
              borderColor: `${colorHex}55`,
              backgroundColor: `${colorHex}1a`,
            }}
          >
            %{target.dam.fill_pct.toFixed(1)}
          </span>
        </div>
        <div className="mt-2 space-y-1 border-t border-cyan-500/15 pt-1.5 text-[11px]">
          <div className="flex justify-between text-slate-400">
            <span>Mevcut / Kapasite</span>
            <span className="font-mono text-slate-100">
              {target.dam.current_mcm.toFixed(1)} / {target.dam.capacity_mcm.toFixed(1)} hm³
            </span>
          </div>
          <div className="flex justify-between text-slate-400">
            <span>Günlük Su Arzı</span>
            <span className="font-mono text-cyan-300">
              {formatCompact(target.dam.daily_supply_m3)} m³
            </span>
          </div>
        </div>
        <div className="mt-2 text-[10px] text-cyan-300/80">
          3B silindirde incelemek için tıklayın →
        </div>
      </div>
    );
  }

  if (target.kind === 'valve') {
    return (
      <div>
        <div className="flex items-center justify-between gap-2">
          <span className="text-sm font-semibold leading-tight text-slate-50">
            {target.node.name}
          </span>
          <span
            className={cn(
              'shrink-0 rounded border px-1.5 py-0.5 text-[10px] font-semibold',
              NODE_STATUS_META[target.node.status]?.badgeClass,
            )}
          >
            {NODE_STATUS_META[target.node.status]?.label ?? target.node.status}
          </span>
        </div>
        <div className="mt-1 text-[10px] text-slate-400">
          {NODE_TYPE_LABELS_TR[target.node.node_type]} •{' '}
          {DISTRICT_LABELS_TR[target.node.district_slug] ?? target.node.district_slug}
          {target.node.neighborhood ? ` / ${target.node.neighborhood}` : ''}
        </div>
        <div className="mt-2 grid grid-cols-2 gap-2 border-t border-cyan-500/15 pt-1.5 text-[11px]">
          <div>
            <div className="text-[10px] text-slate-400">Açıklık</div>
            <div className="font-mono font-bold text-cyan-300">
              %{Math.round(target.node.open_ratio * 100)}
            </div>
          </div>
          <div>
            <div className="text-[10px] text-slate-400">Basınç</div>
            <div className="font-mono font-bold text-slate-100">
              {target.node.pressure_bar.toFixed(2)} bar
            </div>
          </div>
        </div>
        <div className="mt-2 text-[10px] font-medium text-cyan-300">
          {isControllableValve(target.node)
            ? 'Kontrol için tıklayın →'
            : 'Detay için tıklayın →'}
        </div>
      </div>
    );
  }

  if (target.kind === 'pipe') {
    return (
      <div>
        <div className="flex items-center justify-between gap-2">
          <span className="text-sm font-semibold leading-tight text-slate-50">
            {target.edge.street_name || target.edge.name}
          </span>
          <span
            className={cn(
              'shrink-0 rounded border px-1.5 py-0.5 text-[10px] font-semibold',
              EDGE_STATUS_META[target.edge.status]?.badgeClass,
            )}
          >
            {EDGE_STATUS_META[target.edge.status]?.label ?? target.edge.status}
          </span>
        </div>
        <div className="mt-1 text-[10px] text-slate-400">
          {EDGE_TYPE_LABELS_TR[target.edge.edge_type]} • Ø{target.edge.diameter_mm} mm
        </div>
        <div className="mt-2 grid grid-cols-2 gap-2 border-t border-cyan-500/15 pt-1.5 text-[11px]">
          <div>
            <div className="text-[10px] text-slate-400">Anlık Debi</div>
            <div className="font-mono font-bold text-cyan-300">
              {target.edge.flow_ls.toFixed(1)} L/s
            </div>
          </div>
          <div>
            <div className="text-[10px] text-slate-400">Basınç</div>
            <div className="font-mono font-bold text-amber-300">
              {target.edge.pressure_bar.toFixed(2)} bar
            </div>
          </div>
        </div>
        <div className="mt-2 text-[10px] font-medium text-cyan-300">
          Boru patlağı / detay için tıklayın →
        </div>
      </div>
    );
  }

  return (
    <div>
      <div className="flex items-center justify-between gap-2">
        <span className="text-sm font-semibold leading-tight text-red-100">
          {target.facility.name}
        </span>
        <span
          className={cn(
            'shrink-0 rounded border px-1.5 py-0.5 text-[10px] font-bold',
            target.facility.impact_level === 'no_water'
              ? 'border-red-400/55 bg-red-500/25 text-red-200'
              : 'border-amber-400/55 bg-amber-500/20 text-amber-200',
          )}
        >
          {getFacilityLabelTr(target.facility.facility_type, target.facility.domain)}
        </span>
      </div>
      <div className="mt-1.5 text-[11px] text-slate-300">
        {DISTRICT_LABELS_TR[target.facility.district_slug] ?? target.facility.district_slug} •{' '}
        {target.facility.neighborhood}
      </div>
      <div className="mt-1.5 text-[10px] font-semibold text-red-300">
        {target.facility.impact_level === 'no_water'
          ? 'KRİTİK: Tesiste su kesintisi!'
          : 'UYARI: Tesiste düşük su basıncı'}
      </div>
    </div>
  );
}

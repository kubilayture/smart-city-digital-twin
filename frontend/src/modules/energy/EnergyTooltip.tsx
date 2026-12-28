import { cn, formatCompact } from '../../lib/utils';
import {
  ENERGY_DISTRICT_LABELS_TR,
  ENERGY_EDGE_STATUS_META,
  ENERGY_EDGE_TYPE_LABELS_TR,
  ENERGY_IMPACT_META,
  ENERGY_NODE_STATUS_META,
  ENERGY_NODE_TYPE_LABELS_TR,
  getEnergyFacilityLabelTr,
} from './utils';
import type { EnergyHoverTarget } from './types';

export function EnergyTooltip({ target }: { target: EnergyHoverTarget }) {
  if (target.kind === 'energy-node') {
    const meta = ENERGY_NODE_STATUS_META[target.node.status];
    return (
      <div>
        <div className="flex items-center justify-between gap-2">
          <span className="text-sm font-semibold leading-tight text-slate-50">
            {target.node.name}
          </span>
          <span
            className={cn(
              'shrink-0 rounded border px-1.5 py-0.5 text-[10px] font-semibold',
              meta?.badgeClass,
            )}
          >
            {meta?.label ?? target.node.status}
          </span>
        </div>
        <div className="mt-1 text-[10px] text-slate-400">
          {target.node.voltage_kv} kV •{' '}
          {ENERGY_NODE_TYPE_LABELS_TR[target.node.node_type] ?? target.node.node_type} •{' '}
          {ENERGY_DISTRICT_LABELS_TR[target.node.district_slug] ?? target.node.district_slug}
        </div>
        <div className="mt-2 grid grid-cols-3 gap-1.5 border-t border-purple-500/20 pt-1.5 text-[11px]">
          <div>
            <div className="text-[9px] text-slate-400">Yük</div>
            <div className="font-mono font-bold text-purple-200 tabular-nums">
              {target.node.current_load_mw.toFixed(1)} MW
            </div>
          </div>
          <div>
            <div className="text-[9px] text-slate-400">Kullanım</div>
            <div className="font-mono font-bold tabular-nums" style={{ color: meta?.hex ?? '#a855f7' }}>
              %{Math.round(target.node.utilization_pct)}
            </div>
          </div>
          <div>
            <div className="text-[9px] text-slate-400">Abone</div>
            <div className="font-mono font-bold text-slate-100 tabular-nums">
              {formatCompact(target.node.served_customers)}
            </div>
          </div>
        </div>
        <div className="mt-2 text-[10px] font-medium text-purple-300">
          Trafo arıza / enerji kontrolü için tıklayın →
        </div>
      </div>
    );
  }

  if (target.kind === 'energy-edge') {
    const meta = ENERGY_EDGE_STATUS_META[target.edge.status];
    return (
      <div>
        <div className="flex items-center justify-between gap-2">
          <span className="text-sm font-semibold leading-tight text-slate-50">
            {target.edge.name}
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
          {ENERGY_EDGE_TYPE_LABELS_TR[target.edge.edge_type]} • {target.edge.voltage_kv} kV
        </div>
        <div className="mt-2 grid grid-cols-2 gap-2 border-t border-purple-500/20 pt-1.5 text-[11px]">
          <div>
            <div className="text-[9px] text-slate-400">Anlık Akım</div>
            <div className="font-mono font-bold text-purple-200 tabular-nums">
              {target.edge.current_load_mw.toFixed(1)} MW
            </div>
          </div>
          <div>
            <div className="text-[9px] text-slate-400">Kapasite</div>
            <div className="font-mono font-bold text-slate-200 tabular-nums">
              {target.edge.capacity_mw.toFixed(0)} MW
            </div>
          </div>
        </div>
      </div>
    );
  }

  if (target.kind === 'energy-transfer') {
    return (
      <div>
        <div className="flex items-center justify-between gap-2">
          <span className="text-sm font-semibold leading-tight text-cyan-100">
            Yedek Fider Yük Aktarımı
          </span>
          <span className="shrink-0 rounded border border-cyan-400/55 bg-cyan-500/20 px-1.5 py-0.5 font-mono text-[10px] font-bold text-cyan-200">
            +{target.transfer.transferred_mw.toFixed(1)} MW
          </span>
        </div>
        <div className="mt-1.5 text-[11px] text-slate-200">
          {target.transfer.from_name} →{' '}
          <strong className="text-cyan-200">{target.transfer.to_name}</strong>
        </div>
        <div className="mt-1.5 flex items-center justify-between border-t border-cyan-500/20 pt-1.5 text-[11px]">
          <span className="text-slate-400">Yedek Trafo Kullanımı</span>
          <span className="font-mono font-bold text-amber-300 tabular-nums">
            %{Math.round(target.transfer.backup_utilization_pct)}
          </span>
        </div>
      </div>
    );
  }

  return (
    <div>
      <div className="flex items-center justify-between gap-2">
        <span className="text-sm font-semibold leading-tight text-slate-50">
          {target.facility.name}
        </span>
        {target.facility.generator_active ? (
          <span className="shrink-0 rounded border border-emerald-400/55 bg-emerald-500/22 px-1.5 py-0.5 font-mono text-[9.5px] font-bold text-emerald-200">
            JENERATÖR
          </span>
        ) : (
          <span
            className={cn(
              'shrink-0 rounded border px-1.5 py-0.5 text-[10px] font-bold',
              ENERGY_IMPACT_META[target.facility.impact_level]?.badgeClass,
            )}
          >
            {getEnergyFacilityLabelTr(target.facility.facility_type, target.facility.domain)}
          </span>
        )}
      </div>
      <div className="mt-1 text-[11px] text-slate-300">
        {ENERGY_DISTRICT_LABELS_TR[target.facility.district_slug] ??
          target.facility.district_slug}{' '}
        • {target.facility.neighborhood}
      </div>
      <div
        className={cn(
          'mt-1.5 text-[10px] font-semibold',
          target.facility.generator_active ? 'text-emerald-300' : 'text-red-300',
        )}
      >
        {target.facility.generator_active
          ? 'Şebeke kesik — Hastane acil jeneratörü devrede'
          : target.facility.impact_level === 'backup_powered'
            ? 'Yedek fider üzerinden besleniyor'
            : 'KRİTİK: Tesiste şebeke enerjisi kesildi!'}
      </div>
    </div>
  );
}

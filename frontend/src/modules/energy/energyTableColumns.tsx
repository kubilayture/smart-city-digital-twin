import type { ColumnDef } from '@tanstack/react-table';
import { cn } from '../../lib/utils';
import {
  ENERGY_EDGE_STATUS_META,
  ENERGY_EDGE_TYPE_LABELS_TR,
  ENERGY_NODE_STATUS_META,
  getEnergyDistrictLabelTr,
  hasVoltageInName,
} from './utils';
import type { EnergyEdge, EnergyNode } from './types';

export const ENERGY_NODE_COLUMNS: ColumnDef<EnergyNode>[] = [
  {
    accessorKey: 'name',
    header: 'Trafo / Merkez',
    cell: ({ row }) => {
      const n = row.original;
      const meta = ENERGY_NODE_STATUS_META[n.status];
      return (
        <div className="min-w-0 max-w-[126px]">
          <div className="flex items-center gap-1">
            <span
              className="h-1.5 w-1.5 shrink-0 rounded-full"
              style={{ backgroundColor: meta?.hex ?? '#a855f7' }}
            />
            <span className="truncate font-medium text-slate-200">{n.name}</span>
          </div>
          <div className="truncate text-[9px] text-slate-400">
            {hasVoltageInName(n.name)
              ? `${getEnergyDistrictLabelTr(n.district_slug)} • ${n.neighborhood}`
              : `${n.voltage_kv} kV • ${n.neighborhood}`}
          </div>
        </div>
      );
    },
  },
  {
    accessorKey: 'current_load_mw',
    header: 'Yük',
    cell: ({ row }) => (
      <span className="font-mono text-[10px] text-slate-200 tabular-nums">
        {row.original.current_load_mw.toFixed(1)}
        <span className="text-[8px] text-slate-500"> MW</span>
      </span>
    ),
  },
  {
    accessorKey: 'utilization_pct',
    header: 'Kull.',
    cell: ({ row }) => {
      const hex = ENERGY_NODE_STATUS_META[row.original.status]?.hex ?? '#a855f7';
      return (
        <span className="font-mono text-[10px] font-semibold tabular-nums" style={{ color: hex }}>
          %{Math.round(row.original.utilization_pct)}
        </span>
      );
    },
  },
  {
    accessorKey: 'status',
    header: 'Durum',
    cell: ({ row }) => {
      const meta = ENERGY_NODE_STATUS_META[row.original.status];
      return (
        <span
          className={cn(
            'inline-block rounded border px-1 py-0.5 text-[8.5px] font-semibold',
            meta?.badgeClass,
          )}
        >
          {meta?.shortTag ?? row.original.status}
        </span>
      );
    },
  },
];

export const ENERGY_EDGE_COLUMNS: ColumnDef<EnergyEdge>[] = [
  {
    accessorKey: 'name',
    header: 'Fider / Hat',
    cell: ({ row }) => {
      const e = row.original;
      const meta = ENERGY_EDGE_STATUS_META[e.status];
      return (
        <div className="min-w-0 max-w-[132px]">
          <div className="flex items-center gap-1">
            <span
              className="h-1.5 w-1.5 shrink-0 rounded-full"
              style={{ backgroundColor: meta?.hex ?? '#a855f7' }}
            />
            <span className="truncate font-medium text-slate-200">{e.name}</span>
          </div>
          <div className="truncate text-[9px] text-slate-400">
            {ENERGY_EDGE_TYPE_LABELS_TR[e.edge_type]} • {e.neighborhood}
          </div>
        </div>
      );
    },
  },
  {
    accessorKey: 'current_load_mw',
    header: 'Akım',
    cell: ({ row }) => (
      <span className="font-mono text-[10px] text-slate-200 tabular-nums">
        {row.original.current_load_mw.toFixed(1)}
        <span className="text-[8px] text-slate-500">/{row.original.capacity_mw.toFixed(0)}</span>
      </span>
    ),
  },
  {
    accessorKey: 'status',
    header: 'Durum',
    cell: ({ row }) => {
      const meta = ENERGY_EDGE_STATUS_META[row.original.status];
      return (
        <span
          className={cn(
            'inline-block rounded border px-1 py-0.5 text-[8.5px] font-semibold',
            meta?.badgeClass,
          )}
        >
          {meta?.label ?? row.original.status}
        </span>
      );
    },
  },
];

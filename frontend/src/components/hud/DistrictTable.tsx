import { useMemo, useState } from 'react';
import {
  flexRender,
  getCoreRowModel,
  getFilteredRowModel,
  getSortedRowModel,
  useReactTable,
  type ColumnDef,
  type SortingState,
} from '@tanstack/react-table';
import { ArrowUpDown, Search } from 'lucide-react';
import { useCommandStore } from '../../store/useCommandStore';
import { cn, formatCompact, getDistrictMetricValue, MODULE_CONFIGS } from '../../lib/utils';
import type { DistrictFeature, DistrictProperties } from '../../types';

interface DistrictTableProps {
  features: DistrictFeature[];
}

interface DistrictRow {
  slug: string;
  name: string;
  side: string;
  population: number;
  isPilot: boolean;
  center: [number, number];
  metricValue: number;
  metricFormatted: string;
  raw: DistrictProperties;
}

export function DistrictTable({ features }: DistrictTableProps) {
  const [globalFilter, setGlobalFilter] = useState('');
  const [sorting, setSorting] = useState<SortingState>([{ id: 'metricValue', desc: true }]);

  const activeModule = useCommandStore((s) => s.activeModule);
  const selectedDistrictSlug = useCommandStore((s) => s.selectedDistrictSlug);
  const selectDistrict = useCommandStore((s) => s.selectDistrict);

  const modCfg = MODULE_CONFIGS[activeModule];

  const data = useMemo<DistrictRow[]>(() => {
    return features.map((f) => {
      const p = f.properties;
      const mv = getDistrictMetricValue(p, activeModule);
      return {
        slug: p.slug,
        name: p.name,
        side:
          p.side === 'europe' || p.side === 'Avrupa'
            ? 'Avrupa'
            : p.side === 'asia' || p.side === 'Anadolu'
              ? 'Anadolu'
              : p.side,
        population: p.population,
        isPilot: Boolean(p.is_pilot),
        center: p.center,
        metricValue: mv.value,
        metricFormatted: mv.formatted,
        raw: p,
      };
    });
  }, [features, activeModule]);

  const columns = useMemo<ColumnDef<DistrictRow>[]>(
    () => [
      {
        accessorKey: 'name',
        header: 'İlçe',
        cell: ({ row }) => (
          <div className="flex items-center gap-1.5">
            <span className="truncate font-medium text-slate-200">{row.original.name}</span>
            {row.original.isPilot && (
              <span className="rounded bg-cyan-500/20 px-1 py-0.5 text-[9px] font-semibold text-cyan-300">
                P
              </span>
            )}
          </div>
        ),
      },
      {
        accessorKey: 'population',
        header: 'Nüfus',
        cell: ({ row }) => (
          <span className="font-mono text-[11px] text-slate-400">
            {formatCompact(row.original.population)}
          </span>
        ),
      },
      {
        accessorKey: 'metricValue',
        header: modCfg.shortLabel,
        cell: ({ row }) => (
          <span
            className="font-mono text-[11px] font-semibold"
            style={{ color: modCfg.colorHex }}
          >
            {row.original.metricFormatted}
          </span>
        ),
      },
    ],
    [modCfg.colorHex, modCfg.shortLabel],
  );

  const table = useReactTable({
    data,
    columns,
    state: {
      sorting,
      globalFilter,
    },
    onSortingChange: setSorting,
    onGlobalFilterChange: setGlobalFilter,
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
    getFilteredRowModel: getFilteredRowModel(),
  });

  return (
    <div className="hud-card flex flex-col rounded-xl p-3">
      <div className="flex items-center justify-between gap-2">
        <div>
          <h3 className="text-xs font-semibold text-slate-100">
            {data.length > 0 ? `${data.length} İlçe Canlı Sıralaması` : 'İlçe Canlı Sıralaması'}
          </h3>
          <p className="text-[10px] text-slate-400">Kamerayı uçurmak için ilçeye tıklayın</p>
        </div>
        <span className="rounded bg-slate-900/90 px-1.5 py-0.5 font-mono text-[10px] text-slate-400">
          {table.getFilteredRowModel().rows.length}/{data.length}
        </span>
      </div>

      {/* Search */}
      <div className="relative mt-2">
        <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-500" />
        <input
          type="text"
          value={globalFilter}
          onChange={(e) => setGlobalFilter(e.target.value)}
          placeholder="İlçe ara..."
          className="w-full rounded-lg border border-cyan-500/15 bg-slate-950/70 py-1.5 pl-8 pr-3 text-xs text-slate-100 placeholder:text-slate-500 focus:border-cyan-400/45 focus:outline-none"
        />
      </div>

      {/* Scrollable Table */}
      <div className="hud-scroll mt-2 max-h-[240px] overflow-y-auto rounded-lg border border-slate-800/70">
        <table className="w-full border-collapse text-left text-xs">
          <thead className="sticky top-0 z-10 bg-[#071123]/95 text-[10px] uppercase tracking-wider text-slate-400 backdrop-blur-sm">
            {table.getHeaderGroups().map((hg) => (
              <tr key={hg.id} className="border-b border-cyan-500/15">
                {hg.headers.map((header) => (
                  <th key={header.id} className="px-2.5 py-2 font-semibold">
                    <button
                      type="button"
                      onClick={header.column.getToggleSortingHandler()}
                      className="flex items-center gap-1 hover:text-cyan-300 cursor-pointer"
                    >
                      {flexRender(header.column.columnDef.header, header.getContext())}
                      <ArrowUpDown className="h-2.5 w-2.5 opacity-60" />
                    </button>
                  </th>
                ))}
              </tr>
            ))}
          </thead>
          <tbody className="divide-y divide-slate-800/50">
            {table.getRowModel().rows.length === 0 ? (
              <tr>
                <td colSpan={3} className="px-3 py-6 text-center text-[11px] text-slate-500">
                  {data.length === 0 ? 'İlçe verileri yükleniyor...' : 'Eşleşen ilçe bulunamadı'}
                </td>
              </tr>
            ) : (
              table.getRowModel().rows.map((row) => {
                const selected = row.original.slug === selectedDistrictSlug;
                return (
                  <tr
                    key={row.id}
                    onClick={() =>
                      selectDistrict(row.original.slug, row.original.name, row.original.center)
                    }
                    className={cn(
                      'cursor-pointer transition-colors',
                      selected
                        ? 'bg-cyan-500/18 text-white'
                        : 'hover:bg-slate-800/55',
                    )}
                  >
                    {row.getVisibleCells().map((cell) => (
                      <td key={cell.id} className="px-2.5 py-1.5">
                        {flexRender(cell.column.columnDef.cell, cell.getContext())}
                      </td>
                    ))}
                  </tr>
                );
              })
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}

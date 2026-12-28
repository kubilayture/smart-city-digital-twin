import { useState, type ReactNode } from 'react';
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
import { cn } from '../../lib/utils';

type TableAccent = 'cyan' | 'amber' | 'purple' | 'emerald' | 'indigo';

const TABLE_ACCENTS: Record<
  TableAccent,
  { input: string; headerHover: string; rowHover: string; rowSelected: string }
> = {
  cyan: {
    input: 'border-cyan-500/15 focus:border-cyan-400/45',
    headerHover: 'hover:text-cyan-300',
    rowHover: 'hover:bg-slate-800/55',
    rowSelected: 'bg-cyan-500/20 text-white',
  },
  amber: {
    input: 'border-amber-500/15 focus:border-amber-400/45',
    headerHover: 'hover:text-amber-300',
    rowHover: 'hover:bg-slate-800/55',
    rowSelected: 'bg-amber-500/20 text-white',
  },
  purple: {
    input: 'border-slate-800 focus:border-purple-400/50',
    headerHover: 'hover:text-purple-300',
    rowHover: 'hover:bg-purple-500/12',
    rowSelected: 'bg-purple-500/20',
  },
  emerald: {
    input: 'border-emerald-500/20 focus:border-emerald-400/50',
    headerHover: 'hover:text-emerald-300',
    rowHover: 'hover:bg-emerald-500/10',
    rowSelected: 'bg-emerald-500/18',
  },
  indigo: {
    input: 'border-indigo-500/25 focus:border-indigo-400/55',
    headerHover: 'hover:text-indigo-300',
    rowHover: 'hover:bg-indigo-500/12',
    rowSelected: 'bg-indigo-500/20',
  },
};

export interface EntityDataTableProps<T> {
  accent: TableAccent;
  data: T[];
  columns: ColumnDef<T>[];
  initialSorting?: SortingState;
  searchPlaceholder: string;
  emptyText: string;
  matchesSearch: (row: T, query: string) => boolean;
  getRowId?: (row: T) => string;
  selectedRowId?: string | null;
  onRowClick?: (row: T) => void;
  searchRightSlot?: ReactNode;
  maxHeightClass?: string;
}

export function EntityDataTable<T>({
  accent,
  data,
  columns,
  initialSorting = [],
  searchPlaceholder,
  emptyText,
  matchesSearch,
  getRowId,
  selectedRowId,
  onRowClick,
  searchRightSlot,
  maxHeightClass = 'max-h-[225px]',
}: EntityDataTableProps<T>) {
  const [sorting, setSorting] = useState<SortingState>(initialSorting);
  const [search, setSearch] = useState('');
  const styles = TABLE_ACCENTS[accent];

  const table = useReactTable({
    data,
    columns,
    state: { sorting, globalFilter: search },
    onSortingChange: setSorting,
    onGlobalFilterChange: setSearch,
    globalFilterFn: (row, _colId, filterValue) => {
      const q = String(filterValue).toLowerCase().trim();
      return !q || matchesSearch(row.original, q);
    },
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
    getFilteredRowModel: getFilteredRowModel(),
  });

  return (
    <>
      <div className="mt-2 flex items-center gap-1.5">
        <div className="relative flex-1">
          <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-500" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder={searchPlaceholder}
            className={cn(
              'w-full rounded-lg border bg-slate-950/75 py-1.5 pl-8 pr-2.5 text-[11px] text-slate-100 placeholder:text-slate-500 focus:outline-none',
              styles.input,
            )}
          />
        </div>
        {searchRightSlot}
      </div>

      <div
        className={cn(
          'hud-scroll mt-2 overflow-auto rounded-lg border border-slate-800/80',
          maxHeightClass,
        )}
      >
        <table className="w-full border-collapse text-left text-[11px]">
          <thead className="sticky top-0 z-10 bg-[#071123]/95 text-[9.5px] uppercase tracking-wider text-slate-400 backdrop-blur-sm">
            {table.getHeaderGroups().map((hg) => (
              <tr key={hg.id} className="border-b border-slate-800">
                {hg.headers.map((header) => (
                  <th
                    key={header.id}
                    onClick={header.column.getToggleSortingHandler()}
                    className={cn(
                      'cursor-pointer select-none px-2 py-1.5 font-semibold',
                      styles.headerHover,
                    )}
                  >
                    <div className="inline-flex items-center gap-0.5">
                      {flexRender(header.column.columnDef.header, header.getContext())}
                      <ArrowUpDown className="h-2.5 w-2.5 opacity-60" />
                    </div>
                  </th>
                ))}
              </tr>
            ))}
          </thead>
          <tbody className="divide-y divide-slate-800/60">
            {table.getRowModel().rows.length === 0 ? (
              <tr>
                <td
                  colSpan={columns.length}
                  className="px-3 py-6 text-center text-[11px] text-slate-500"
                >
                  {emptyText}
                </td>
              </tr>
            ) : (
              table.getRowModel().rows.map((row) => {
                const isSelected = Boolean(
                  selectedRowId && getRowId && getRowId(row.original) === selectedRowId,
                );
                return (
                  <tr
                    key={row.id}
                    onClick={() => onRowClick?.(row.original)}
                    className={cn(
                      'cursor-pointer transition-colors',
                      isSelected ? styles.rowSelected : styles.rowHover,
                    )}
                  >
                    {row.getVisibleCells().map((cell) => (
                      <td key={cell.id} className="px-2 py-1.5 align-middle">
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
    </>
  );
}

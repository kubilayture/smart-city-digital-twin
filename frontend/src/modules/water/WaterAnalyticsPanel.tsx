import { useEffect, useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  flexRender,
  getCoreRowModel,
  getFilteredRowModel,
  getSortedRowModel,
  useReactTable,
  type ColumnDef,
  type SortingState,
} from '@tanstack/react-table';
import type { EChartsCoreOption } from 'echarts';
import {
  Activity,
  AlertTriangle,
  ArrowUpDown,
  BookmarkPlus,
  Building2,
  Check,
  CloudRain,
  GraduationCap,
  Lock,
  RotateCcw,
  Search,
  Unlock,
  Waves,
} from 'lucide-react';
import { createScenario, fetchLiveHydrology } from '../../lib/api';
import { getDistrictNameTr } from '../../lib/districts';
import { cn, formatCompact, formatNumber } from '../../lib/utils';
import { useCommandStore } from '../../store/useCommandStore';
import { EChartBox } from '../../components/charts/EChartBox';
import {
  DistrictFilterSelect,
  findDistrictCenterInCache,
} from '../../components/hud/DistrictFilterSelect';
import { DamCylinder3D } from './DamCylinder3D';
import { useWaterStore } from './useWaterStore';
import {
  useWaterDamsQuery,
  useWaterNetworkQuery,
  useWaterSimMutations,
} from './useWaterData';
import {
  EDGE_STATUS_META,
  getDamFillColorHex,
  getEdgeMidpoint,
  getFacilityLabelTr,
  getWaterDistrictLabelTr,
  isControllableValve,
  NODE_STATUS_META,
} from './utils';
import type {
  AffectedFacility,
  AffectedNeighborhood,
  WaterDistrictFilter,
  WaterEdge,
  WaterNode,
} from './types';

export function WaterAnalyticsPanel() {
  const queryClient = useQueryClient();
  const activeCitySlug = useCommandStore((s) => s.activeCitySlug);
  const selectedDistrictSlug = useCommandStore((s) => s.selectedDistrictSlug);
  const selectDistrict = useCommandStore((s) => s.selectDistrict);
  const flyToTarget = useCommandStore((s) => s.flyToTarget);
  const setScenariosDrawerOpen = useCommandStore((s) => s.setScenariosDrawerOpen);
  const setSimState = useCommandStore((s) => s.setSimState);

  const selectedValveId = useWaterStore((s) => s.selectedValveId);
  const selectedEdgeId = useWaterStore((s) => s.selectedEdgeId);
  const selectValve = useWaterStore((s) => s.selectValve);
  const selectEdge = useWaterStore((s) => s.selectEdge);
  const isMutating = useWaterStore((s) => s.isMutating);

  const { data: damsData } = useWaterDamsQuery(true);
  const { data: network } = useWaterNetworkQuery(true, 'all');
  const { data: hydrology } = useQuery({
    queryKey: ['live-hydrology', activeCitySlug],
    queryFn: fetchLiveHydrology,
    staleTime: 15 * 60_000,
    retry: 1,
  });
  const { valveMutation, resetMutation } = useWaterSimMutations();

  const [valveFilter, setValveFilter] = useState<WaterDistrictFilter>(
    () => selectedDistrictSlug ?? 'all',
  );
  const [pipeSearch, setPipeSearch] = useState('');
  const [onlyAffectedPipes, setOnlyAffectedPipes] = useState(false);
  const [pipeSorting, setPipeSorting] = useState<SortingState>([
    { id: 'pressure_bar', desc: false },
  ]);
  const [savedToast, setSavedToast] = useState(false);

  // Sync local district filter with global selectedDistrictSlug
  useEffect(() => {
    setValveFilter(selectedDistrictSlug ?? 'all');
  }, [selectedDistrictSlug]);

  const handleDistrictFilterChange = (slug: string) => {
    setValveFilter(slug);
    if (slug === 'all' || slug === 'citywide') {
      selectDistrict(null);
    } else {
      const center = findDistrictCenterInCache(queryClient, activeCitySlug, slug);
      selectDistrict(slug, getDistrictNameTr(slug), center);
    }
  };

  const availableDistricts = useMemo(() => {
    const slugs = new Set<string>();
    for (const n of network?.nodes ?? []) {
      if (n.district_slug) slugs.add(n.district_slug);
    }
    for (const e of network?.edges ?? []) {
      if (e.district_slug) slugs.add(e.district_slug);
    }
    return Array.from(slugs);
  }, [network?.nodes, network?.edges]);

  const summary = network?.summary;
  const hasImpact =
    Boolean(summary) &&
    ((summary?.closed_valves ?? 0) > 0 ||
      (summary?.throttled_valves ?? 0) > 0 ||
      (summary?.burst_pipes ?? 0) > 0 ||
      (summary?.affected_population ?? 0) > 0);

  // Save current water impact simulation as a scenario (/api/v1/scenarios)
  const saveScenarioMutation = useMutation({
    mutationFn: () => {
      const closedList = (network?.nodes ?? [])
        .filter((n) => isControllableValve(n) && n.open_ratio < 0.99)
        .map((n) => ({ id: n.id, name: n.name, open_ratio: n.open_ratio }));
      const burstList = (network?.edges ?? [])
        .filter((e) => e.status === 'burst')
        .map((e) => ({ id: e.id, street: e.street_name }));

      const stamp = new Date().toLocaleTimeString('tr-TR', {
        hour: '2-digit',
        minute: '2-digit',
      });
      return createScenario({
        name: `Su Kesinti Senaryosu (${stamp})`,
        description: `${formatNumber(summary?.affected_population ?? 0)} etkilenen kişi, ${summary?.closed_valves ?? 0} kapalı vana, ${summary?.burst_pipes ?? 0} boru patlağı`,
        domain: 'water',
        parameters: {
          valves: closedList,
          bursts: burstList,
          affected_population: summary?.affected_population ?? 0,
          affected_neighborhoods: summary?.affected_neighborhoods_count ?? 0,
          flow_loss_ls: summary?.flow_loss_ls ?? 0,
        },
      });
    },
    onSuccess: (created) => {
      queryClient.invalidateQueries({ queryKey: ['scenarios'] });
      setSimState({
        active: true,
        scenario_id: created.id,
        scenario_name: created.name,
        domain: 'water',
        updated_at: new Date().toISOString(),
      });
      setSavedToast(true);
      window.setTimeout(() => setSavedToast(false), 3000);
    },
  });

  // Controllable valves list filtered by active 39-district selector
  const effectiveValveFilter: WaterDistrictFilter = valveFilter;

  const controllableValves = useMemo(() => {
    const nodes = network?.nodes ?? [];
    return nodes
      .filter((n) => isControllableValve(n))
      .filter((n) =>
        effectiveValveFilter === 'all' ? true : n.district_slug === effectiveValveFilter,
      )
      .sort((a, b) => {
        // Put modified valves first, then main_valve before zone_valve
        const aMod = a.open_ratio < 1 ? 0 : 1;
        const bMod = b.open_ratio < 1 ? 0 : 1;
        if (aMod !== bMod) return aMod - bMod;
        if (a.node_type !== b.node_type) {
          return a.node_type === 'main_valve' ? -1 : 1;
        }
        return a.name.localeCompare(b.name, 'tr');
      });
  }, [network?.nodes, effectiveValveFilter]);

  const handleFlyToValve = (node: WaterNode) => {
    setScenariosDrawerOpen(false);
    selectValve(node.id);
    flyToTarget({
      lng: node.lng,
      lat: node.lat,
      zoom: 15.4,
      pitch: 58,
      bearing: 16,
      duration: 1100,
      presetId: 'custom',
    });
  };

  const handleQuickToggleValve = (node: WaterNode) => {
    const nextRatio = node.open_ratio > 0.05 ? 0 : 1;
    valveMutation.mutate({
      valve_id: node.id,
      open_ratio: nextRatio,
      district: 'all',
    });
  };

  const handleFlyToEdge = (edge: WaterEdge) => {
    setScenariosDrawerOpen(false);
    selectEdge(edge.id);
    const mid = getEdgeMidpoint(edge);
    if (mid) {
      flyToTarget({
        lng: mid[0],
        lat: mid[1],
        zoom: 15.5,
        pitch: 58,
        bearing: 14,
        duration: 1100,
        presetId: 'custom',
      });
    }
  };

  const handleFlyToNeighborhood = (nb: AffectedNeighborhood) => {
    const matchEdge = (network?.edges ?? []).find(
      (e) =>
        e.district_slug === nb.district_slug &&
        e.neighborhood.toLowerCase() === nb.name.toLowerCase(),
    );
    if (matchEdge) {
      handleFlyToEdge(matchEdge);
      return;
    }
    const matchNode = (network?.nodes ?? []).find(
      (n) =>
        n.district_slug === nb.district_slug &&
        n.neighborhood.toLowerCase() === nb.name.toLowerCase(),
    );
    if (matchNode) {
      flyToTarget({
        lng: matchNode.lng,
        lat: matchNode.lat,
        zoom: 15.2,
        pitch: 56,
        bearing: 10,
        duration: 1100,
        presetId: 'custom',
      });
    }
  };

  const handleFlyToFacility = (fac: AffectedFacility) => {
    flyToTarget({
      lng: fac.lng,
      lat: fac.lat,
      zoom: 16.0,
      pitch: 60,
      bearing: 20,
      duration: 1000,
      presetId: 'custom',
    });
  };

  // ECharts 7-Dam Horizontal Bar Chart Option
  const damsChartOption = useMemo<EChartsCoreOption>(() => {
    const dams = [...(damsData?.dams ?? [])].sort((a, b) => a.fill_pct - b.fill_pct);
    return {
      backgroundColor: 'transparent',
      animationDuration: 400,
      grid: {
        top: 12,
        right: 36,
        bottom: 18,
        left: 78,
      },
      tooltip: {
        trigger: 'axis',
        axisPointer: { type: 'shadow' },
        backgroundColor: 'rgba(5, 13, 29, 0.95)',
        borderColor: 'rgba(6, 182, 212, 0.4)',
        borderWidth: 1,
        textStyle: { color: '#e2e8f0', fontSize: 11 },
        formatter: (params: unknown) => {
          const arr = Array.isArray(params) ? params : [params];
          const p = arr[0] as { dataIndex?: number };
          const dam = p?.dataIndex !== undefined ? dams[p.dataIndex] : undefined;
          if (!dam) return '';
          return `
            <div style="font-family:Inter,sans-serif">
              <div style="font-weight:700;color:#f8fafc;margin-bottom:4px">${dam.name.toLowerCase().includes('baraj') ? dam.name : `${dam.name} Barajı`}</div>
              <div>Doluluk: <b style="color:${getDamFillColorHex(dam.fill_pct)}">%${dam.fill_pct.toFixed(1)}</b></div>
              <div>Hacim: <b>${dam.current_mcm.toFixed(1)} / ${dam.capacity_mcm.toFixed(1)} hm³</b></div>
              <div>Günlük Arz: <b>${formatCompact(dam.daily_supply_m3)} m³</b></div>
            </div>
          `;
        },
      },
      xAxis: {
        type: 'value',
        min: 0,
        max: 100,
        splitNumber: 4,
        axisLine: { show: false },
        axisTick: { show: false },
        splitLine: { lineStyle: { color: 'rgba(56, 189, 248, 0.08)', type: 'dashed' } },
        axisLabel: {
          color: '#64748b',
          fontSize: 9,
          fontFamily: 'JetBrains Mono, monospace',
          formatter: '%{value}',
        },
      },
      yAxis: {
        type: 'category',
        data: dams.map((d) => d.name),
        axisLine: { lineStyle: { color: 'rgba(148, 163, 184, 0.2)' } },
        axisTick: { show: false },
        axisLabel: {
          color: '#cbd5e1',
          fontSize: 10,
          fontFamily: 'Inter, sans-serif',
        },
      },
      series: [
        {
          type: 'bar',
          barWidth: 11,
          data: dams.map((d) => {
            const hex = getDamFillColorHex(d.fill_pct);
            return {
              value: Number(d.fill_pct.toFixed(1)),
              itemStyle: {
                borderRadius: [0, 4, 4, 0],
                color: {
                  type: 'linear',
                  x: 0,
                  y: 0,
                  x2: 1,
                  y2: 0,
                  colorStops: [
                    { offset: 0, color: `${hex}88` },
                    { offset: 1, color: hex },
                  ],
                },
              },
            };
          }),
          label: {
            show: true,
            position: 'right',
            color: '#e2e8f0',
            fontSize: 10,
            fontFamily: 'JetBrains Mono, monospace',
            formatter: '%{c}',
          },
          markLine: {
            symbol: 'none',
            silent: true,
            lineStyle: { type: 'dashed', width: 1 },
            label: { show: false },
            data: [
              { xAxis: 35, lineStyle: { color: 'rgba(239, 68, 68, 0.55)' } },
              { xAxis: 60, lineStyle: { color: 'rgba(16, 185, 129, 0.45)' } },
            ],
          },
        },
      ],
    };
  }, [damsData?.dams]);

  // TanStack Pipe & Street Table
  const filteredEdges = useMemo(() => {
    const all = network?.edges ?? [];
    const byDistrict =
      effectiveValveFilter === 'all'
        ? all
        : all.filter((e) => e.district_slug === effectiveValveFilter);
    if (!onlyAffectedPipes) return byDistrict;
    return byDistrict.filter((e) => e.status !== 'normal');
  }, [network?.edges, effectiveValveFilter, onlyAffectedPipes]);

  const pipeColumns = useMemo<ColumnDef<WaterEdge>[]>(
    () => [
      {
        accessorKey: 'street_name',
        header: 'Sokak / Hat',
        cell: ({ row }) => (
          <div className="min-w-0 max-w-[130px]">
            <div className="truncate font-medium text-slate-200">
              {row.original.street_name || row.original.name}
            </div>
            <div className="truncate text-[9px] text-slate-400">
              {row.original.neighborhood} • Ø{row.original.diameter_mm}
            </div>
          </div>
        ),
      },
      {
        accessorKey: 'flow_ls',
        header: 'Debi',
        cell: ({ row }) => (
          <span className="font-mono text-[10px] text-cyan-300 tabular-nums">
            {row.original.flow_ls.toFixed(0)}
            <span className="text-[9px] text-slate-500"> L/s</span>
          </span>
        ),
      },
      {
        accessorKey: 'pressure_bar',
        header: 'Basınç',
        cell: ({ row }) => {
          const st = row.original.status;
          const colorCls =
            st === 'no_water' || st === 'burst'
              ? 'text-red-400'
              : st === 'low_pressure'
                ? 'text-amber-300'
                : 'text-emerald-300';
          return (
            <span className={cn('font-mono text-[10px] font-semibold tabular-nums', colorCls)}>
              {row.original.pressure_bar.toFixed(1)}
            </span>
          );
        },
      },
      {
        accessorKey: 'status',
        header: 'Durum',
        cell: ({ row }) => {
          const meta = EDGE_STATUS_META[row.original.status];
          return (
            <span
              className={cn(
                'inline-block rounded border px-1 py-0.5 text-[9px] font-semibold whitespace-nowrap',
                meta?.badgeClass,
              )}
            >
              {row.original.status === 'normal'
                ? 'Normal'
                : row.original.status === 'low_pressure'
                  ? 'Düşük'
                  : row.original.status === 'burst'
                    ? 'Patlak'
                    : 'Kesik'}
            </span>
          );
        },
      },
    ],
    [],
  );

  const pipeTable = useReactTable({
    data: filteredEdges,
    columns: pipeColumns,
    state: {
      sorting: pipeSorting,
      globalFilter: pipeSearch,
    },
    onSortingChange: setPipeSorting,
    onGlobalFilterChange: setPipeSearch,
    globalFilterFn: (row, _columnId, filterValue) => {
      const q = String(filterValue).toLowerCase().trim();
      if (!q) return true;
      const e = row.original;
      return (
        e.street_name.toLowerCase().includes(q) ||
        e.name.toLowerCase().includes(q) ||
        e.neighborhood.toLowerCase().includes(q) ||
        e.district_slug.toLowerCase().includes(q) ||
        getWaterDistrictLabelTr(e.district_slug).toLowerCase().includes(q)
      );
    },
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
    getFilteredRowModel: getFilteredRowModel(),
  });

  const openValvesCount = summary
    ? Math.max(0, summary.total_valves - summary.closed_valves - summary.throttled_valves)
    : 0;

  return (
    <div className="space-y-3">
      {/* 1. 3D Interactive Dam Reservoir Cylinder */}
      <DamCylinder3D damsData={damsData} />

      {/* 1b. Canlı 14 Günlük Havza Yağış & Buharlaşma Dengesi (Open-Meteo) */}
      {hydrology && (
        <div className="hud-card rounded-xl p-3">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-1.5 min-w-0">
              <CloudRain className="h-3.5 w-3.5 shrink-0 text-sky-400" />
              <h3 className="truncate text-xs font-semibold text-slate-100">
                Havza Hidrolojisi (14 Gün)
              </h3>
            </div>
            <span className="shrink-0 rounded border border-emerald-400/40 bg-emerald-500/15 px-1.5 py-0.5 font-mono text-[9px] font-bold text-emerald-300">
              GERÇEK VERİ
            </span>
          </div>
          <p className="mt-0.5 truncate text-[10px] text-slate-400">
            {hydrology.basin_label} · Open-Meteo
          </p>
          <div className="mt-2 grid grid-cols-3 gap-1.5 text-center">
            <div className="rounded-lg border border-slate-800/80 bg-slate-950/65 px-2 py-1.5">
              <div className="text-[9px] text-slate-400">Geçmiş 7g Yağış</div>
              <div className="font-mono text-xs font-bold text-sky-300 tabular-nums">
                {hydrology.past_7d_rain_mm.toFixed(1)} mm
              </div>
            </div>
            <div className="rounded-lg border border-slate-800/80 bg-slate-950/65 px-2 py-1.5">
              <div className="text-[9px] text-slate-400">Tahmin 7g Yağış</div>
              <div className="font-mono text-xs font-bold text-cyan-300 tabular-nums">
                {hydrology.next_7d_rain_mm.toFixed(1)} mm
              </div>
            </div>
            <div className="rounded-lg border border-slate-800/80 bg-slate-950/65 px-2 py-1.5">
              <div className="text-[9px] text-slate-400">Net Denge</div>
              <div
                className={cn(
                  'font-mono text-xs font-bold tabular-nums',
                  hydrology.net_balance_mm >= 0 ? 'text-emerald-300' : 'text-amber-300',
                )}
              >
                {hydrology.net_balance_mm >= 0 ? '+' : ''}
                {hydrology.net_balance_mm.toFixed(1)} mm
              </div>
            </div>
          </div>
          <div className="mt-1.5 text-[10px] text-slate-300">{hydrology.outlook_tr}</div>
        </div>
      )}

      {/* 2. Live Impact Report Card ("Anlık Kesinti & Etki Raporu") */}
      <div
        className={cn(
          'rounded-xl border p-3 transition-all',
          hasImpact
            ? 'border-red-500/55 bg-gradient-to-br from-red-950/65 via-[#180a16]/85 to-amber-950/40 shadow-[0_0_24px_rgba(239,68,68,0.18)]'
            : 'hud-card',
        )}
      >
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-1.5">
            {hasImpact ? (
              <AlertTriangle className="h-4 w-4 animate-pulse text-red-400" />
            ) : (
              <Activity className="h-4 w-4 text-cyan-400" />
            )}
            <h3
              className={cn(
                'text-xs font-bold tracking-wide',
                hasImpact ? 'text-red-200 uppercase' : 'text-slate-100',
              )}
            >
              {hasImpact ? 'KRİTİK ETKİ RAPORU' : 'Anlık Şebeke Sağlığı'}
            </h3>
          </div>

          <span
            className={cn(
              'rounded-md border px-1.5 py-0.5 font-mono text-[10px] font-semibold',
              hasImpact
                ? 'border-red-400/50 bg-red-500/20 text-red-200'
                : 'border-emerald-500/35 bg-emerald-500/15 text-emerald-300',
            )}
          >
            {hasImpact ? 'KESİNTİ AKTİF' : 'STABİL'}
          </span>
        </div>

        {/* Network Health Metrics */}
        <div className="mt-2.5 grid grid-cols-3 gap-1.5">
          <div className="rounded-lg border border-slate-800/80 bg-slate-950/65 px-2 py-1.5">
            <div className="text-[9px] text-slate-400">Açık Vana</div>
            <div className="font-mono text-xs font-bold text-cyan-300 tabular-nums">
              {openValvesCount}/{summary?.total_valves ?? 0}
            </div>
          </div>
          <div className="rounded-lg border border-slate-800/80 bg-slate-950/65 px-2 py-1.5">
            <div className="text-[9px] text-slate-400">Ort. Basınç</div>
            <div className="font-mono text-xs font-bold text-slate-100 tabular-nums">
              {(summary?.avg_pressure_bar ?? 0).toFixed(2)}{' '}
              <span className="text-[9px] font-normal text-slate-400">bar</span>
            </div>
          </div>
          <div className="rounded-lg border border-slate-800/80 bg-slate-950/65 px-2 py-1.5">
            <div className="text-[9px] text-slate-400">Debi Kaybı</div>
            <div
              className={cn(
                'font-mono text-xs font-bold tabular-nums',
                (summary?.flow_loss_ls ?? 0) > 0 ? 'text-amber-300' : 'text-emerald-300',
              )}
            >
              {(summary?.flow_loss_ls ?? 0).toFixed(0)}{' '}
              <span className="text-[9px] font-normal text-slate-400">L/s</span>
            </div>
          </div>
        </div>

        {!hasImpact ? (
          <p className="mt-2 text-[11px] leading-snug text-slate-400">
            Tüm pilot şebekelerde ({summary?.total_pipes ?? 0} hat) su akışı normal. Haritada
            herhangi bir vanaya veya boruya tıklayarak anlık kesinti simülasyonu başlatın.
          </p>
        ) : (
          <div className="mt-3 space-y-2.5">
            {/* Hero Affected Population Counter */}
            <div className="flex items-center justify-between rounded-xl border border-red-400/35 bg-red-950/55 px-3 py-2">
              <div>
                <div className="text-[10px] font-medium uppercase tracking-wider text-red-200/80">
                  Etkilenen Nüfus
                </div>
                <div className="font-mono text-2xl font-extrabold leading-tight text-white tabular-nums">
                  {formatNumber(summary?.affected_population ?? 0)}
                </div>
              </div>
              <div className="space-y-1 text-right font-mono text-[10px] tabular-nums">
                <div className="text-red-300">
                  {summary?.closed_valves ?? 0} Kapalı • {summary?.throttled_valves ?? 0} Kısık
                </div>
                {(summary?.burst_pipes ?? 0) > 0 && (
                  <div className="text-rose-300 font-semibold">
                    {summary?.burst_pipes} Boru Patlağı
                  </div>
                )}
                <div className="text-amber-200">
                  {summary?.affected_neighborhoods_count ?? 0} Mahalle •{' '}
                  {summary?.affected_streets_count ?? 0} Sokak
                </div>
              </div>
            </div>

            {/* Affected Neighborhoods */}
            {(network?.affected_neighborhoods?.length ?? 0) > 0 && (
              <div>
                <div className="mb-1 text-[10px] font-semibold uppercase tracking-wider text-slate-300">
                  Etkilenen Mahalleler
                </div>
                <div className="flex flex-wrap gap-1">
                  {network!.affected_neighborhoods.map((nb) => (
                    <button
                      key={`${nb.district_slug}-${nb.name}`}
                      type="button"
                      onClick={() => handleFlyToNeighborhood(nb)}
                      title={`${nb.name} — ${formatNumber(nb.affected_population)} kişi (${nb.pressure_bar.toFixed(1)} bar)`}
                      className={cn(
                        'inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-[10px] font-medium transition cursor-pointer hover:brightness-125',
                        nb.impact_level === 'no_water'
                          ? 'border-red-400/50 bg-red-500/20 text-red-100'
                          : 'border-amber-400/45 bg-amber-500/18 text-amber-100',
                      )}
                    >
                      <span>{nb.name}</span>
                      <span className="font-mono text-[9px] opacity-80 tabular-nums">
                        ({formatCompact(nb.affected_population)})
                      </span>
                    </button>
                  ))}
                </div>
              </div>
            )}

            {/* Critical Facilities at Risk (Hospitals & Schools) */}
            {(network?.affected_facilities?.length ?? 0) > 0 && (
              <div>
                <div className="mb-1 flex items-center justify-between text-[10px] font-semibold uppercase tracking-wider text-red-200">
                  <span>Risk Altındaki Kritik Tesisler</span>
                  <span className="font-mono tabular-nums">
                    {summary?.affected_hospitals_count ?? 0} Hastane •{' '}
                    {summary?.affected_schools_count ?? 0} Okul
                  </span>
                </div>
                <div className="hud-scroll max-h-[115px] space-y-1 overflow-y-auto pr-0.5">
                  {network!.affected_facilities.map((fac) => {
                    const labelTr = getFacilityLabelTr(fac.facility_type, fac.domain);
                    const isHospital = labelTr === 'Hastane';
                    return (
                      <button
                        key={fac.id}
                        type="button"
                        onClick={() => handleFlyToFacility(fac)}
                        className="flex w-full items-center justify-between gap-2 rounded-lg border border-red-500/30 bg-slate-950/75 px-2 py-1.5 text-left transition hover:border-red-400/60 hover:bg-red-950/40 cursor-pointer"
                      >
                        <div className="flex min-w-0 items-center gap-1.5">
                          {isHospital ? (
                            <Building2 className="h-3.5 w-3.5 shrink-0 text-red-400" />
                          ) : (
                            <GraduationCap className="h-3.5 w-3.5 shrink-0 text-amber-400" />
                          )}
                          <div className="min-w-0">
                            <div className="truncate text-[11px] font-semibold text-slate-100">
                              {fac.name}
                            </div>
                            <div className="truncate text-[9px] text-slate-400">
                              {getWaterDistrictLabelTr(fac.district_slug)} •{' '}
                              {fac.neighborhood}
                            </div>
                          </div>
                        </div>
                        <span
                          className={cn(
                            'shrink-0 rounded border px-1.5 py-0.5 text-[9px] font-bold',
                            fac.impact_level === 'no_water'
                              ? 'border-red-400/50 bg-red-500/25 text-red-200'
                              : 'border-amber-400/50 bg-amber-500/20 text-amber-200',
                          )}
                        >
                          {labelTr}
                        </span>
                      </button>
                    );
                  })}
                </div>
              </div>
            )}

            {/* Affected Streets Scrollable List */}
            {(network?.affected_streets?.length ?? 0) > 0 && (
              <div>
                <div className="mb-1 text-[10px] font-semibold uppercase tracking-wider text-slate-300">
                  Etkilenen Sokaklar ({network!.affected_streets.length})
                </div>
                <div className="hud-scroll max-h-[104px] space-y-1 overflow-y-auto rounded-lg border border-slate-800/80 bg-slate-950/55 p-1.5">
                  {network!.affected_streets.map((st, idx) => (
                    <div
                      key={`${st.district_slug}-${st.street_name}-${idx}`}
                      className="flex items-center justify-between gap-2 rounded px-1.5 py-0.5 text-[10px] hover:bg-slate-800/50"
                    >
                      <div className="min-w-0">
                        <span className="font-medium text-slate-200">{st.street_name}</span>
                        <span className="ml-1.5 text-[9px] text-slate-400">
                          {st.neighborhood}
                        </span>
                      </div>
                      <span
                        className={cn(
                          'shrink-0 font-mono font-semibold tabular-nums',
                          st.status === 'no_water' || st.status === 'burst'
                            ? 'text-red-400'
                            : 'text-amber-300',
                        )}
                      >
                        {st.pressure_bar.toFixed(1)} bar
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {/* Reset & Save Scenario Buttons */}
            <div className="grid grid-cols-2 gap-2 pt-1">
              <button
                type="button"
                disabled={isMutating}
                onClick={() => resetMutation.mutate('all')}
                className="flex items-center justify-center gap-1.5 rounded-lg border border-cyan-400/40 bg-cyan-500/18 px-2.5 py-1.5 text-[11px] font-semibold text-cyan-100 transition hover:bg-cyan-500/30 disabled:opacity-50 cursor-pointer"
              >
                <RotateCcw className="h-3.5 w-3.5" />
                <span>Tüm Vanaları Sıfırla</span>
              </button>

              <button
                type="button"
                disabled={saveScenarioMutation.isPending}
                onClick={() => saveScenarioMutation.mutate()}
                className="flex items-center justify-center gap-1.5 rounded-lg border border-amber-400/45 bg-amber-500/18 px-2.5 py-1.5 text-[11px] font-semibold text-amber-100 transition hover:bg-amber-500/30 disabled:opacity-50 cursor-pointer"
              >
                {savedToast ? (
                  <>
                    <Check className="h-3.5 w-3.5 text-emerald-300" />
                    <span className="text-emerald-200">Kaydedildi</span>
                  </>
                ) : (
                  <>
                    <BookmarkPlus className="h-3.5 w-3.5" />
                    <span>Senaryo Kaydet</span>
                  </>
                )}
              </button>
            </div>
          </div>
        )}
      </div>

      {/* 3. Quick 39-District Valve Control List */}
      <div className="hud-card rounded-xl p-3">
        <div className="flex items-center justify-between gap-2">
          <div>
            <h3 className="text-xs font-semibold text-slate-100">
              Hızlı İlçe &amp; Vana Kontrolü
            </h3>
            <p className="text-[10px] text-slate-400">
              Odaklamak için satıra, kesmek için düğmeye tıklayın
            </p>
          </div>
          <span className="shrink-0 whitespace-nowrap rounded bg-slate-900/90 px-1.5 py-0.5 font-mono text-[10px] text-cyan-300 tabular-nums">
            {controllableValves.length} vana
          </span>
        </div>

        {/* Full 39-District Filter Pills + Dropdown */}
        <div className="mt-2">
          <DistrictFilterSelect
            value={effectiveValveFilter}
            onChange={handleDistrictFilterChange}
            availableDistricts={availableDistricts}
            accentClass="border-cyan-400/55 bg-cyan-500/20 text-cyan-100"
          />
        </div>

        {/* Scrollable Valve Rows */}
        <div className="hud-scroll mt-2 max-h-[190px] space-y-1.5 overflow-y-auto pr-0.5">
          {controllableValves.length === 0 ? (
            <div className="space-y-1.5 py-5 text-center text-[11px] text-slate-500">
              <div>
                {effectiveValveFilter === 'all'
                  ? 'Vana verileri yükleniyor...'
                  : `${getWaterDistrictLabelTr(effectiveValveFilter)} için aktif vana kaydı bulunamadı.`}
              </div>
              {effectiveValveFilter !== 'all' && (
                <button
                  type="button"
                  onClick={() => handleDistrictFilterChange('all')}
                  className="rounded-md border border-cyan-500/35 bg-cyan-500/15 px-2 py-0.5 text-[10px] font-semibold text-cyan-200 hover:bg-cyan-500/25 cursor-pointer"
                >
                  Tüm İlçeleri Göster
                </button>
              )}
            </div>
          ) : (
            controllableValves.map((v) => {
              const isSelected = selectedValveId === v.id;
              const isClosedOrThrottled = v.open_ratio < 0.99;
              const pct = Math.round(v.open_ratio * 100);
              return (
                <div
                  key={v.id}
                  onClick={() => handleFlyToValve(v)}
                  className={cn(
                    'flex cursor-pointer items-center justify-between gap-2 rounded-lg border px-2 py-1.5 transition',
                    isSelected
                      ? 'border-cyan-400/60 bg-cyan-500/18'
                      : isClosedOrThrottled
                        ? 'border-red-500/35 bg-red-950/25 hover:border-red-400/55'
                        : 'border-slate-800/80 bg-slate-950/55 hover:border-cyan-500/30 hover:bg-slate-900/80',
                  )}
                >
                  <div className="min-w-0">
                    <div className="flex items-center gap-1.5">
                      <span
                        className="h-2 w-2 shrink-0 rounded-full"
                        style={{
                          backgroundColor: NODE_STATUS_META[v.status]?.hex ?? '#22d3ee',
                        }}
                      />
                      <span className="truncate text-[11px] font-semibold text-slate-100">
                        {v.name}
                      </span>
                      {v.node_type === 'main_valve' && (
                        <span className="shrink-0 rounded bg-cyan-500/20 px-1 py-0.5 text-[8px] font-bold text-cyan-300">
                          ANA
                        </span>
                      )}
                    </div>
                    <div className="mt-0.5 flex items-center gap-1.5 text-[10px] text-slate-400">
                      <span className="truncate">
                        {getWaterDistrictLabelTr(v.district_slug)} •{' '}
                        {v.neighborhood}
                      </span>
                      <span className="font-mono text-cyan-300/90 tabular-nums">
                        {v.pressure_bar.toFixed(1)}b
                      </span>
                    </div>
                  </div>

                  <button
                    type="button"
                    disabled={isMutating}
                    onClick={(e) => {
                      e.stopPropagation();
                      handleQuickToggleValve(v);
                    }}
                    title={pct > 5 ? 'Vanayı Kapat (%0)' : 'Vanayı Tam Aç (%100)'}
                    className={cn(
                      'flex shrink-0 items-center gap-1 rounded-lg border px-2 py-1 font-mono text-[10px] font-semibold transition cursor-pointer disabled:opacity-50',
                      pct <= 5
                        ? 'border-emerald-400/45 bg-emerald-500/20 text-emerald-200 hover:bg-emerald-500/30'
                        : 'border-red-400/40 bg-red-500/15 text-red-200 hover:bg-red-500/30',
                    )}
                  >
                    {pct <= 5 ? (
                      <>
                        <Unlock className="h-3 w-3" />
                        <span>Aç</span>
                      </>
                    ) : (
                      <>
                        <Lock className="h-3 w-3" />
                        <span>Kapat</span>
                      </>
                    )}
                  </button>
                </div>
              );
            })
          )}
        </div>
      </div>

      {/* 4. ECharts 7-Dam Fill Level Bar Chart */}
      <div className="hud-card rounded-xl p-3">
        <div className="flex items-center justify-between">
          <div>
            <h3 className="flex items-center gap-1.5 text-xs font-semibold text-slate-100">
              <Waves className="h-3.5 w-3.5 text-cyan-400" />
              Baraj Doluluk Oranları ({damsData?.dams.length ?? 0} Baraj)
            </h3>
            <p className="text-[10px] text-slate-400">
              Eşikler: %35 Kritik (kırmızı) • %60 İdeal (yeşil)
            </p>
          </div>
          <span className="rounded border border-cyan-500/25 bg-cyan-500/10 px-1.5 py-0.5 font-mono text-[10px] text-cyan-300 tabular-nums">
            %{damsData?.weighted_fill_pct?.toFixed(1) ?? '—'}
          </span>
        </div>
        <div className="mt-2 h-[185px] w-full">
          <EChartBox option={damsChartOption} />
        </div>
      </div>

      {/* 5. TanStack Pipe & Street Table */}
      <div className="hud-card flex flex-col rounded-xl p-3">
        <div className="flex items-center justify-between gap-2">
          <div>
            <h3 className="text-xs font-semibold text-slate-100">
              Şebeke Boru & Sokak Tablosu
            </h3>
            <p className="text-[10px] text-slate-400">
              Sokağa uçmak ve boru patlağı test etmek için tıklayın
            </p>
          </div>
          <button
            type="button"
            onClick={() => setOnlyAffectedPipes((prev) => !prev)}
            className={cn(
              'rounded-md border px-2 py-0.5 text-[10px] font-medium transition cursor-pointer',
              onlyAffectedPipes
                ? 'border-red-400/55 bg-red-500/20 text-red-200'
                : 'border-slate-700 bg-slate-900/70 text-slate-400 hover:text-slate-200',
            )}
          >
            {onlyAffectedPipes ? 'Sadece Etkilenen' : 'Tüm Hatlar'}
          </button>
        </div>

        {/* Search Input */}
        <div className="relative mt-2">
          <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-500" />
          <input
            type="text"
            value={pipeSearch}
            onChange={(e) => setPipeSearch(e.target.value)}
            placeholder="Sokak, mahalle veya ilçe ara..."
            className="w-full rounded-lg border border-cyan-500/15 bg-slate-950/70 py-1.5 pl-8 pr-3 text-xs text-slate-100 placeholder:text-slate-500 focus:border-cyan-400/45 focus:outline-none"
          />
        </div>

        {/* Scrollable TanStack Table */}
        <div className="hud-scroll mt-2 max-h-[230px] overflow-y-auto rounded-lg border border-slate-800/70">
          <table className="w-full border-collapse text-left text-xs">
            <thead className="sticky top-0 z-10 bg-[#071123]/95 text-[9px] uppercase tracking-wider text-slate-400 backdrop-blur-sm">
              {pipeTable.getHeaderGroups().map((hg) => (
                <tr key={hg.id} className="border-b border-cyan-500/15">
                  {hg.headers.map((header) => (
                    <th key={header.id} className="px-2 py-2 font-semibold">
                      <button
                        type="button"
                        onClick={header.column.getToggleSortingHandler()}
                        className="flex items-center gap-0.5 hover:text-cyan-300 cursor-pointer"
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
              {pipeTable.getRowModel().rows.length === 0 ? (
                <tr>
                  <td colSpan={4} className="px-3 py-6 text-center text-[11px] text-slate-500">
                    {filteredEdges.length === 0
                      ? onlyAffectedPipes
                        ? 'Şu anda etkilenen boru hattı yok'
                        : 'Şebeke hatları yükleniyor...'
                      : 'Eşleşen sokak/hat bulunamadı'}
                  </td>
                </tr>
              ) : (
                pipeTable.getRowModel().rows.map((row) => {
                  const selected = row.original.id === selectedEdgeId;
                  return (
                    <tr
                      key={row.id}
                      onClick={() => handleFlyToEdge(row.original)}
                      className={cn(
                        'cursor-pointer transition-colors',
                        selected ? 'bg-cyan-500/20 text-white' : 'hover:bg-slate-800/55',
                      )}
                    >
                      {row.getVisibleCells().map((cell) => (
                        <td key={cell.id} className="px-2 py-1.5">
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
    </div>
  );
}

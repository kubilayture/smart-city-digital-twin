import { useEffect, useMemo, useState } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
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
  ArrowRight,
  ArrowUpDown,
  BookmarkPlus,
  Building2,
  Check,
  Flame,
  GraduationCap,
  Power,
  RefreshCw,
  RotateCcw,
  Search,
  ShieldCheck,
  Zap,
  ZapOff,
} from 'lucide-react';
import { createScenario } from '../../lib/api';
import { getDistrictNameTr } from '../../lib/districts';
import { cn, formatNumber } from '../../lib/utils';
import { useCommandStore } from '../../store/useCommandStore';
import { EChartBox } from '../../components/charts/EChartBox';
import {
  DistrictFilterSelect,
  findDistrictCenterInCache,
} from '../../components/hud/DistrictFilterSelect';
import { EnergyCore3D } from './EnergyCore3D';
import { useEnergyStore } from './useEnergyStore';
import { useEnergyNetworkQuery, useEnergySimMutations } from './useEnergyData';
import {
  ENERGY_EDGE_STATUS_META,
  ENERGY_EDGE_TYPE_LABELS_TR,
  ENERGY_IMPACT_META,
  ENERGY_NODE_STATUS_META,
  formatEnergyNodeTitle,
  getEnergyDistrictLabelTr,
  getEnergyFacilityLabelTr,
  getEnergyPolylineMidpoint,
  getUtilizationColorHex,
  hasVoltageInName,
  isFiniteCoord,
  isHospitalFacility,
} from './utils';
import type {
  AffectedEnergyFacility,
  AffectedEnergyNeighborhood,
  EnergyDistrictFilter,
  EnergyEdge,
  EnergyNode,
  LoadTransferItem,
} from './types';

const LOAD_PRESETS: { value: number; label: string }[] = [
  { value: 0.85, label: '%85 Gece' },
  { value: 1.0, label: '%100 Normal' },
  { value: 1.25, label: '%125 Klima Piki' },
  { value: 1.45, label: '%145 Ekstrem Sıcak' },
];

export function EnergyAnalyticsPanel() {
  const queryClient = useQueryClient();
  const activeCitySlug = useCommandStore((s) => s.activeCitySlug);
  const selectedDistrictSlug = useCommandStore((s) => s.selectedDistrictSlug);
  const selectDistrict = useCommandStore((s) => s.selectDistrict);
  const flyToTarget = useCommandStore((s) => s.flyToTarget);
  const setScenariosDrawerOpen = useCommandStore((s) => s.setScenariosDrawerOpen);
  const setSimState = useCommandStore((s) => s.setSimState);

  const selectedNodeId = useEnergyStore((s) => s.selectedNodeId);
  const selectNode = useEnergyStore((s) => s.selectNode);
  const isMutating = useEnergyStore((s) => s.isMutating);

  const { data: network } = useEnergyNetworkQuery(true, 'all');
  const { faultMutation, peakLoadMutation, resetMutation } = useEnergySimMutations();

  const [nodeFilter, setNodeFilter] = useState<EnergyDistrictFilter>(
    () => selectedDistrictSlug ?? 'all',
  );
  const [tableTab, setTableTab] = useState<'nodes' | 'edges'>('nodes');
  const [tableSearch, setTableSearch] = useState('');
  const [onlyProblemRows, setOnlyProblemRows] = useState(false);
  const [nodeSorting, setNodeSorting] = useState<SortingState>([
    { id: 'utilization_pct', desc: true },
  ]);
  const [edgeSorting, setEdgeSorting] = useState<SortingState>([
    { id: 'current_load_mw', desc: true },
  ]);
  const [loadSliderPct, setLoadSliderPct] = useState<number>(100);
  const [savedToast, setSavedToast] = useState(false);

  useEffect(() => {
    setNodeFilter(selectedDistrictSlug ?? 'all');
  }, [selectedDistrictSlug]);

  const handleDistrictFilterChange = (slug: string) => {
    setNodeFilter(slug);
    if (slug === 'all' || slug === 'citywide') {
      selectDistrict(null);
    } else {
      const center = findDistrictCenterInCache(queryClient, activeCitySlug, slug);
      selectDistrict(slug, getDistrictNameTr(slug), center);
    }
  };

  const loadMultiplier = network?.load_multiplier ?? 1.0;
  const autoLoadTransfer = network?.auto_load_transfer ?? true;

  useEffect(() => {
    setLoadSliderPct(Math.round(loadMultiplier * 100));
  }, [loadMultiplier]);

  const summary = network?.summary;
  const nodes = network?.nodes ?? [];
  const edges = network?.edges ?? [];
  const generationMix = network?.generation_mix ?? [];
  const loadTransfers = network?.load_transfers ?? [];
  const affectedNeighborhoods = network?.affected_neighborhoods ?? [];
  const affectedFacilities = network?.affected_facilities ?? [];

  const faultedNodes = useMemo(
    () => nodes.filter((n) => n.status === 'fault'),
    [nodes],
  );

  const hasActiveOutageOrStress =
    (summary?.faulted_count ?? 0) > 0 ||
    (summary?.overloaded_count ?? 0) > 0 ||
    (summary?.blackout_neighborhoods_count ?? 0) > 0 ||
    (summary?.active_transfers_count ?? 0) > 0;

  const hasAnySimChange =
    hasActiveOutageOrStress ||
    Math.abs(loadMultiplier - 1.0) > 0.01 ||
    !autoLoadTransfer;

  const safeFlyTo = (lng: number, lat: number, zoom = 15.6) => {
    if (!isFiniteCoord(lng, lat)) return;
    flyToTarget({
      lng,
      lat,
      zoom,
      pitch: 58,
      bearing: 16,
      duration: 1050,
      presetId: 'custom',
    });
  };

  // Save current energy grid & outage scenario to /api/v1/scenarios
  const saveScenarioMutation = useMutation({
    mutationFn: () => {
      const stamp = new Date().toLocaleTimeString('tr-TR', {
        hour: '2-digit',
        minute: '2-digit',
      });
      return createScenario({
        name: `Enerji Şebekesi Senaryosu (${stamp})`,
        description: `${summary?.faulted_count ?? 0} arızalı trafo, ${summary?.shed_mw?.toFixed(1) ?? 0} MW kesinti, ${formatNumber(summary?.affected_population ?? 0)} etkilenen kişi, ${summary?.active_transfers_count ?? 0} yedek aktarım`,
        domain: 'energy',
        parameters: {
          load_multiplier: loadMultiplier,
          auto_load_transfer: autoLoadTransfer,
          faulted_nodes: faultedNodes.map((n) => ({ id: n.id, name: n.name })),
          shed_mw: summary?.shed_mw ?? 0,
          affected_population: summary?.affected_population ?? 0,
          active_transfers_count: summary?.active_transfers_count ?? 0,
          avg_utilization_pct: summary?.avg_utilization_pct ?? 0,
        },
      });
    },
    onSuccess: (created) => {
      queryClient.invalidateQueries({ queryKey: ['scenarios'] });
      setSimState({
        active: true,
        scenario_id: created.id,
        scenario_name: created.name,
        domain: 'energy',
        updated_at: new Date().toISOString(),
      });
      setSavedToast(true);
      window.setTimeout(() => setSavedToast(false), 3000);
    },
  });

  const applyPeakLoad = (mult: number, nextAutoTransfer = autoLoadTransfer) => {
    const clamped = Math.max(0.7, Math.min(1.6, Number(mult.toFixed(2))));
    setLoadSliderPct(Math.round(clamped * 100));
    peakLoadMutation.mutate({
      load_multiplier: clamped,
      auto_load_transfer: nextAutoTransfer,
      district: 'all',
    });
  };

  const handleToggleAutoTransfer = () => {
    applyPeakLoad(loadMultiplier, !autoLoadTransfer);
  };

  const handleFlyToNode = (node: EnergyNode) => {
    setScenariosDrawerOpen(false);
    selectNode(node.id);
    safeFlyTo(node.lng, node.lat, 15.6);
  };

  const handleFlyToTransfer = (tr: LoadTransferItem) => {
    setScenariosDrawerOpen(false);
    const mid = getEnergyPolylineMidpoint(tr.coordinates);
    if (mid) {
      safeFlyTo(mid[0], mid[1], 15.2);
    }
  };

  const handleFlyToNeighborhood = (nb: AffectedEnergyNeighborhood) => {
    setScenariosDrawerOpen(false);
    safeFlyTo(nb.lng, nb.lat, 15.3);
  };

  const handleFlyToFacility = (fac: AffectedEnergyFacility) => {
    setScenariosDrawerOpen(false);
    safeFlyTo(fac.lng, fac.lat, 16.0);
  };

  const availableDistricts = useMemo(() => {
    const slugs = new Set<string>();
    for (const n of nodes) {
      if (n.district_slug) slugs.add(n.district_slug);
    }
    for (const e of edges) {
      if (e.district_slug) slugs.add(e.district_slug);
    }
    return Array.from(slugs);
  }, [nodes, edges]);

  // Filtered quick substation/transformer control list
  const effectiveNodeFilter: EnergyDistrictFilter = nodeFilter;

  const quickNodes = useMemo(() => {
    const statusPriority: Record<string, number> = {
      fault: 0,
      blackout: 1,
      overload: 2,
      backup_powered: 3,
      normal: 4,
    };
    return nodes
      .filter((n) =>
        effectiveNodeFilter === 'all' ? true : n.district_slug === effectiveNodeFilter,
      )
      .sort((a, b) => {
        const pDiff = (statusPriority[a.status] ?? 4) - (statusPriority[b.status] ?? 4);
        if (pDiff !== 0) return pDiff;
        if (a.node_type !== b.node_type) {
          return a.node_type === 'main_substation' ? -1 : 1;
        }
        return b.utilization_pct - a.utilization_pct;
      });
  }, [nodes, effectiveNodeFilter]);

  // ECharts 1: Generation Mix Donut Chart
  const generationMixChartOption = useMemo<EChartsCoreOption>(() => {
    const baseMw = activeCitySlug === 'ankara' ? 2420 : 6420;
    const cityLoadBase = Math.max(baseMw * (network?.load_multiplier ?? 1), summary?.total_load_mw ?? baseMw);
    const items = (generationMix.length > 0
      ? generationMix
      : [{ name: 'Veri Yükleniyor', share_pct: 100, mw: 0, color: '#a855f7' }]
    ).map((item) => {
      const share = Number.isFinite(item.share_pct) ? item.share_pct : 0;
      const mw = Number.isFinite(item.mw) ? item.mw : Number(((cityLoadBase * share) / 100).toFixed(1));
      return { ...item, share_pct: share, mw };
    });

    return {
      backgroundColor: 'transparent',
      animationDuration: 420,
      tooltip: {
        trigger: 'item',
        backgroundColor: 'rgba(5, 13, 29, 0.95)',
        borderColor: 'rgba(168, 85, 247, 0.45)',
        borderWidth: 1,
        textStyle: { color: '#e2e8f0', fontSize: 11 },
        formatter: (params: unknown) => {
          const p = params as { dataIndex?: number };
          const item = p?.dataIndex !== undefined ? items[p.dataIndex] : undefined;
          if (!item) return '';
          return `
            <div style="font-family:Inter,sans-serif">
              <div style="font-weight:700;color:#f8fafc;margin-bottom:3px">${item.name}</div>
              <div>Pay: <b style="color:${item.color}">%${item.share_pct.toFixed(1)}</b></div>
              <div>Üretim: <b>${formatNumber(item.mw, 0)} MW</b></div>
            </div>
          `;
        },
      },
      legend: {
        orient: 'vertical',
        right: 2,
        top: 'middle',
        itemWidth: 8,
        itemHeight: 8,
        itemGap: 6,
        textStyle: {
          color: '#cbd5e1',
          fontSize: 9.5,
          fontFamily: 'Inter, sans-serif',
        },
      },
      series: [
        {
          name: 'Üretim Kaynağı',
          type: 'pie',
          radius: ['46%', '74%'],
          center: ['28%', '50%'],
          avoidLabelOverlap: true,
          itemStyle: {
            borderColor: '#050d1d',
            borderWidth: 2,
            borderRadius: 4,
          },
          label: { show: false },
          emphasis: {
            scale: true,
            scaleSize: 4,
          },
          data: items.map((item) => ({
            value: Number(item.mw.toFixed(1)),
            name: `${item.name} (%${Math.round(item.share_pct)})`,
            itemStyle: { color: item.color },
          })),
        },
      ],
    };
  }, [generationMix, network?.load_multiplier, summary?.total_load_mw]);

  // ECharts 2: Top Substation & Transformer Utilization Bar Chart
  const utilizationChartOption = useMemo<EChartsCoreOption>(() => {
    const topNodes = [...nodes]
      .sort((a, b) => {
        const aScore = (a.status === 'fault' || a.status === 'blackout' ? 200 : 0) + a.utilization_pct;
        const bScore = (b.status === 'fault' || b.status === 'blackout' ? 200 : 0) + b.utilization_pct;
        return bScore - aScore;
      })
      .slice(0, 8)
      .reverse();

    const shortName = (s: string) => (s.length > 16 ? `${s.slice(0, 15)}…` : s);

    return {
      backgroundColor: 'transparent',
      animationDuration: 380,
      grid: {
        top: 10,
        right: 36,
        bottom: 18,
        left: 98,
      },
      tooltip: {
        trigger: 'axis',
        axisPointer: { type: 'shadow' },
        backgroundColor: 'rgba(5, 13, 29, 0.95)',
        borderColor: 'rgba(168, 85, 247, 0.45)',
        borderWidth: 1,
        textStyle: { color: '#e2e8f0', fontSize: 11 },
        formatter: (params: unknown) => {
          const arr = Array.isArray(params) ? params : [params];
          const p = arr[0] as { dataIndex?: number };
          const node = p?.dataIndex !== undefined ? topNodes[p.dataIndex] : undefined;
          if (!node) return '';
          const meta = ENERGY_NODE_STATUS_META[node.status];
          return `
            <div style="font-family:Inter,sans-serif">
              <div style="font-weight:700;color:#f8fafc;margin-bottom:3px">${formatEnergyNodeTitle(node.name, node.voltage_kv)}</div>
              <div>İlçe: <b>${getEnergyDistrictLabelTr(node.district_slug)}</b></div>
              <div>Durum: <b style="color:${meta?.hex ?? '#a855f7'}">${meta?.label ?? node.status}</b></div>
              <div>Kullanım: <b>%${node.utilization_pct.toFixed(1)}</b></div>
              <div>Yük: <b>${node.current_load_mw.toFixed(1)} MW</b> / ${node.capacity_mva.toFixed(0)} MVA</div>
              <div>Abone: <b>${formatNumber(node.served_customers)}</b></div>
            </div>
          `;
        },
      },
      xAxis: {
        type: 'value',
        min: 0,
        max: 120,
        splitNumber: 3,
        axisLine: { show: false },
        axisTick: { show: false },
        splitLine: { lineStyle: { color: 'rgba(168, 85, 247, 0.1)', type: 'dashed' } },
        axisLabel: {
          color: '#64748b',
          fontSize: 9,
          fontFamily: 'JetBrains Mono, monospace',
          formatter: '%{value}',
        },
      },
      yAxis: {
        type: 'category',
        data: topNodes.map((n) => shortName(n.name)),
        axisLine: { lineStyle: { color: 'rgba(148, 163, 184, 0.2)' } },
        axisTick: { show: false },
        axisLabel: {
          color: '#cbd5e1',
          fontSize: 9.5,
          fontFamily: 'Inter, sans-serif',
        },
      },
      series: [
        {
          name: 'Kullanım',
          type: 'bar',
          barWidth: 10,
          data: topNodes.map((n) => {
            const hex = ENERGY_NODE_STATUS_META[n.status]?.hex ?? '#a855f7';
            return {
              value: Number(n.utilization_pct.toFixed(1)),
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
            fontSize: 9,
            fontFamily: 'JetBrains Mono, monospace',
            formatter: '%{c}',
          },
        },
      ],
    };
  }, [nodes]);

  // TanStack Table 1: Substations & Transformers
  const filteredNodes = useMemo(() => {
    const byDistrict =
      effectiveNodeFilter === 'all'
        ? nodes
        : nodes.filter((n) => n.district_slug === effectiveNodeFilter);
    if (!onlyProblemRows) return byDistrict;
    return byDistrict.filter((n) => n.status !== 'normal' || n.utilization_pct >= 85);
  }, [nodes, effectiveNodeFilter, onlyProblemRows]);

  const nodeColumns = useMemo<ColumnDef<EnergyNode>[]>(
    () => [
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
          const pct = Math.round(row.original.utilization_pct);
          const hex = ENERGY_NODE_STATUS_META[row.original.status]?.hex ?? '#a855f7';
          return (
            <span
              className="font-mono text-[10px] font-semibold tabular-nums"
              style={{ color: hex }}
            >
              %{pct}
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
    ],
    [],
  );

  const nodeTable = useReactTable({
    data: filteredNodes,
    columns: nodeColumns,
    state: {
      sorting: nodeSorting,
      globalFilter: tableSearch,
    },
    onSortingChange: setNodeSorting,
    onGlobalFilterChange: setTableSearch,
    globalFilterFn: (row, _columnId, filterValue) => {
      const q = String(filterValue).toLowerCase().trim();
      if (!q) return true;
      const n = row.original;
      return (
        n.name.toLowerCase().includes(q) ||
        n.neighborhood.toLowerCase().includes(q) ||
        n.district_slug.toLowerCase().includes(q) ||
        getEnergyDistrictLabelTr(n.district_slug).toLowerCase().includes(q) ||
        `${n.voltage_kv}`.includes(q)
      );
    },
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
    getFilteredRowModel: getFilteredRowModel(),
  });

  // TanStack Table 2: Feeders & Lines
  const filteredEdges = useMemo(() => {
    const byDistrict =
      effectiveNodeFilter === 'all'
        ? edges
        : edges.filter((e) => e.district_slug === effectiveNodeFilter);
    if (!onlyProblemRows) return byDistrict;
    return byDistrict.filter(
      (e) =>
        e.status === 'overload' ||
        e.status === 'de_energized' ||
        e.status === 'backup_transfer',
    );
  }, [edges, effectiveNodeFilter, onlyProblemRows]);

  const edgeColumns = useMemo<ColumnDef<EnergyEdge>[]>(
    () => [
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
    ],
    [],
  );

  const edgeTable = useReactTable({
    data: filteredEdges,
    columns: edgeColumns,
    state: {
      sorting: edgeSorting,
      globalFilter: tableSearch,
    },
    onSortingChange: setEdgeSorting,
    onGlobalFilterChange: setTableSearch,
    globalFilterFn: (row, _columnId, filterValue) => {
      const q = String(filterValue).toLowerCase().trim();
      if (!q) return true;
      const e = row.original;
      return (
        e.name.toLowerCase().includes(q) ||
        e.neighborhood.toLowerCase().includes(q) ||
        e.district_slug.toLowerCase().includes(q) ||
        getEnergyDistrictLabelTr(e.district_slug).toLowerCase().includes(q) ||
        e.edge_type.toLowerCase().includes(q)
      );
    },
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
    getFilteredRowModel: getFilteredRowModel(),
  });

  const avgUtil = summary?.avg_utilization_pct ?? 0;
  const hasBlackout = (summary?.blackout_neighborhoods_count ?? 0) > 0;

  return (
    <div className="space-y-3">
      {/* 1. 3D Interactive Transformer Plasma Core */}
      <EnergyCore3D
        summary={summary}
        loadMultiplier={loadMultiplier}
        autoLoadTransfer={autoLoadTransfer}
      />

      {/* 2. Canlı Şebeke & Kesinti Raporu Card */}
      <div
        className={cn(
          'rounded-xl border p-3 transition-all',
          hasActiveOutageOrStress
            ? hasBlackout || (summary?.faulted_count ?? 0) > 0
              ? 'border-red-500/55 bg-gradient-to-br from-red-950/70 via-[#1a0a1e]/90 to-cyan-950/40 shadow-[0_0_24px_rgba(239,68,68,0.22)]'
              : 'border-amber-500/55 bg-gradient-to-br from-amber-950/60 via-[#1a1024]/88 to-purple-950/40 shadow-[0_0_20px_rgba(245,158,11,0.18)]'
            : 'hud-card',
        )}
      >
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-1.5">
            {hasActiveOutageOrStress ? (
              <AlertTriangle className="h-4 w-4 animate-pulse text-red-400" />
            ) : (
              <Activity className="h-4 w-4 text-purple-400" />
            )}
            <h3
              className={cn(
                'text-xs font-bold tracking-wide',
                hasActiveOutageOrStress ? 'text-red-200 uppercase' : 'text-slate-100',
              )}
            >
              {hasActiveOutageOrStress
                ? 'ENERJİ KESİNTİSİ & YÜK AKTARIM RAPORU'
                : 'Canlı Şebeke & Kesinti Raporu'}
            </h3>
          </div>

          <span
            className={cn(
              'shrink-0 rounded-md border px-1.5 py-0.5 font-mono text-[10px] font-semibold',
              hasActiveOutageOrStress
                ? 'border-red-400/55 bg-red-500/20 text-red-200'
                : 'border-emerald-500/35 bg-emerald-500/15 text-emerald-300',
            )}
          >
            {hasActiveOutageOrStress
              ? `${summary?.faulted_count ?? 0} ARIZA`
              : 'DENGELİ ŞEBEKE'}
          </span>
        </div>

        {/* 4 Summary KPIs */}
        <div className="mt-2.5 grid grid-cols-2 gap-1.5">
          <div className="rounded-lg border border-slate-800/80 bg-slate-950/65 px-2.5 py-1.5">
            <div className="text-[9px] text-slate-400">Toplam Yük</div>
            <div className="font-mono text-xs font-bold text-purple-300 tabular-nums">
              {formatNumber(summary?.total_load_mw ?? 0, 1)}{' '}
              <span className="text-[9px] font-normal text-slate-400">MW</span>
            </div>
          </div>

          <div className="rounded-lg border border-slate-800/80 bg-slate-950/65 px-2.5 py-1.5">
            <div className="text-[9px] text-slate-400">Ort. Kullanım</div>
            <div
              className="font-mono text-xs font-bold tabular-nums"
              style={{ color: getUtilizationColorHex(avgUtil, hasBlackout) }}
            >
              %{avgUtil.toFixed(1)}
            </div>
          </div>

          <div className="rounded-lg border border-slate-800/80 bg-slate-950/65 px-2.5 py-1.5">
            <div className="text-[9px] text-slate-400">Kesilen Yük</div>
            <div
              className={cn(
                'font-mono text-xs font-bold tabular-nums',
                (summary?.shed_mw ?? 0) > 0 ? 'text-red-300' : 'text-slate-300',
              )}
            >
              {(summary?.shed_mw ?? 0).toFixed(1)}{' '}
              <span className="text-[9px] font-normal text-slate-400">MW</span>
            </div>
          </div>

          <div className="rounded-lg border border-slate-800/80 bg-slate-950/65 px-2.5 py-1.5">
            <div className="text-[9px] text-slate-400">Etkilenen Nüfus</div>
            <div
              className={cn(
                'font-mono text-xs font-bold tabular-nums',
                (summary?.affected_population ?? 0) > 0
                  ? 'text-amber-300'
                  : 'text-emerald-300',
              )}
            >
              {formatNumber(summary?.affected_population ?? 0)}{' '}
              <span className="text-[9px] font-normal text-slate-400">kişi</span>
            </div>
          </div>
        </div>

        {!hasActiveOutageOrStress ? (
          <p className="mt-2 text-[11px] leading-snug text-slate-400">
            {summary?.total_substations ?? 0} ana trafo merkezi ve{' '}
            {summary?.total_transformers ?? 0} dağıtım trafosu normal çalışma aralığında. Haritada
            herhangi bir 3B trafo kulesine tıklayarak arıza veya yedek fider aktarımı simüle edin.
          </p>
        ) : (
          <div className="mt-3 space-y-2.5">
            {/* Active Faulted Substations Pills */}
            {faultedNodes.length > 0 && (
              <div>
                <div className="mb-1 text-[10px] font-semibold uppercase tracking-wider text-red-200">
                  Aktif Trafo Arızaları
                </div>
                <div className="flex flex-wrap gap-1">
                  {faultedNodes.map((n) => (
                    <button
                      key={n.id}
                      type="button"
                      onClick={() => handleFlyToNode(n)}
                      className="inline-flex items-center gap-1 rounded-md border border-red-400/55 bg-red-500/22 px-2 py-0.5 text-[10px] font-semibold text-red-100 transition hover:bg-red-500/35 cursor-pointer"
                    >
                      <ZapOff className="h-2.5 w-2.5 text-red-300" />
                      <span>{n.name}</span>
                      {!hasVoltageInName(n.name) && (
                        <span className="font-mono text-[9px] text-red-200/90">
                          ({n.voltage_kv}kV)
                        </span>
                      )}
                    </button>
                  ))}
                </div>
              </div>
            )}

            {/* Yedek Fider Yük Aktarımları */}
            {loadTransfers.length > 0 && (
              <div>
                <div className="mb-1 flex items-center justify-between text-[10px] font-semibold uppercase tracking-wider text-cyan-200">
                  <span className="flex items-center gap-1">
                    <RefreshCw className="h-3 w-3 text-cyan-400" />
                    Yedek Fider Yük Aktarımları
                  </span>
                  <span className="font-mono tabular-nums">
                    {loadTransfers.length} aktarım
                  </span>
                </div>
                <div className="hud-scroll max-h-[120px] space-y-1.5 overflow-y-auto pr-0.5">
                  {loadTransfers.map((tr, idx) => (
                    <button
                      key={`${tr.from_node_id}-${tr.to_node_id}-${idx}`}
                      type="button"
                      onClick={() => handleFlyToTransfer(tr)}
                      className="w-full rounded-lg border border-cyan-400/45 bg-cyan-950/45 px-2.5 py-1.5 text-left transition hover:border-cyan-300/75 cursor-pointer"
                    >
                      <div className="flex items-center justify-between gap-2 text-[10px]">
                        <span className="font-mono font-bold text-cyan-200 tabular-nums">
                          +{tr.transferred_mw.toFixed(1)} MW
                        </span>
                        <span
                          className={cn(
                            'rounded px-1.5 py-0.5 font-mono text-[9px] font-semibold tabular-nums',
                            tr.backup_utilization_pct >= 95
                              ? 'bg-amber-500/25 text-amber-200'
                              : 'bg-cyan-500/20 text-cyan-200',
                          )}
                        >
                          Yedek Kull. %{Math.round(tr.backup_utilization_pct)}
                        </span>
                      </div>
                      <div className="mt-1 flex items-center gap-1 text-[10px] text-slate-200">
                        <span className="truncate font-medium">{tr.from_name}</span>
                        <ArrowRight className="h-3 w-3 shrink-0 text-cyan-400" />
                        <span className="truncate font-semibold text-cyan-100">{tr.to_name}</span>
                      </div>
                    </button>
                  ))}
                </div>
              </div>
            )}

            {/* Etkilenen Mahalleler */}
            {affectedNeighborhoods.length > 0 && (
              <div>
                <div className="mb-1 flex items-center justify-between text-[10px] font-semibold uppercase tracking-wider text-amber-200">
                  <span>Etkilenen Mahalleler</span>
                  <span className="font-mono tabular-nums">
                    {affectedNeighborhoods.length} mahalle
                  </span>
                </div>
                <div className="hud-scroll max-h-[120px] space-y-1 overflow-y-auto pr-0.5">
                  {affectedNeighborhoods.map((nb, idx) => {
                    const meta = ENERGY_IMPACT_META[nb.impact_level];
                    return (
                      <button
                        key={`${nb.district_slug}-${nb.name}-${idx}`}
                        type="button"
                        onClick={() => handleFlyToNeighborhood(nb)}
                        className="flex w-full items-center justify-between gap-2 rounded-lg border border-slate-800/90 bg-slate-950/60 px-2 py-1.5 text-left transition hover:border-purple-400/50 cursor-pointer"
                      >
                        <div className="min-w-0">
                          <div className="flex items-center gap-1.5">
                            <span className="truncate text-[11px] font-semibold text-slate-100">
                              {nb.name}
                            </span>
                            <span
                              className={cn(
                                'shrink-0 rounded border px-1 py-0.2 text-[8.5px] font-semibold',
                                meta?.badgeClass,
                              )}
                            >
                              {meta?.label ?? nb.impact_level}
                            </span>
                          </div>
                          <div className="text-[9px] text-slate-400">
                            {getEnergyDistrictLabelTr(nb.district_slug)} •{' '}
                            {formatNumber(nb.affected_population)} kişi
                          </div>
                        </div>
                        <div className="shrink-0 font-mono text-[10px] font-bold text-amber-300 tabular-nums">
                          {nb.shed_mw > 0 ? `-${nb.shed_mw.toFixed(1)} MW` : 'Aktif'}
                        </div>
                      </button>
                    );
                  })}
                </div>
              </div>
            )}

            {/* Kritik Tesisler (Hospitals on Generator & Schools) */}
            {affectedFacilities.length > 0 && (
              <div>
                <div className="mb-1 flex items-center justify-between text-[10px] font-semibold uppercase tracking-wider text-rose-200">
                  <span>Kritik Tesisler</span>
                  <span className="font-mono tabular-nums">
                    {summary?.affected_hospitals_count ?? 0} Hastane •{' '}
                    {summary?.affected_schools_count ?? 0} Okul
                  </span>
                </div>
                <div className="hud-scroll max-h-[126px] space-y-1 overflow-y-auto pr-0.5">
                  {affectedFacilities.map((fac) => {
                    const isHosp = isHospitalFacility(fac.facility_type, fac.domain);
                    return (
                      <button
                        key={fac.id}
                        type="button"
                        onClick={() => handleFlyToFacility(fac)}
                        className={cn(
                          'flex w-full items-center justify-between gap-2 rounded-lg border px-2 py-1.5 text-left transition cursor-pointer',
                          fac.generator_active
                            ? 'border-emerald-400/45 bg-emerald-950/35 hover:border-emerald-300/70'
                            : 'border-red-500/40 bg-red-950/35 hover:border-red-400/70',
                        )}
                      >
                        <div className="flex min-w-0 items-center gap-1.5">
                          {isHosp ? (
                            <Building2 className="h-3.5 w-3.5 shrink-0 text-emerald-300" />
                          ) : (
                            <GraduationCap className="h-3.5 w-3.5 shrink-0 text-amber-300" />
                          )}
                          <div className="min-w-0">
                            <div className="truncate text-[11px] font-semibold text-slate-100">
                              {fac.name}
                            </div>
                            <div className="truncate text-[9px] text-slate-400">
                              {getEnergyFacilityLabelTr(fac.facility_type, fac.domain)} •{' '}
                              {fac.neighborhood}
                            </div>
                          </div>
                        </div>

                        {fac.generator_active ? (
                          <span className="shrink-0 rounded border border-emerald-400/55 bg-emerald-500/22 px-1.5 py-0.5 font-mono text-[8.5px] font-bold text-emerald-200">
                            [JENERATÖR AKTİF]
                          </span>
                        ) : (
                          <span
                            className={cn(
                              'shrink-0 rounded border px-1.5 py-0.5 text-[8.5px] font-bold',
                              ENERGY_IMPACT_META[fac.impact_level]?.badgeClass,
                            )}
                          >
                            {ENERGY_IMPACT_META[fac.impact_level]?.label ?? fac.impact_level}
                          </span>
                        )}
                      </button>
                    );
                  })}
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
                <span>Tümünü Sıfırla</span>
              </button>

              <button
                type="button"
                disabled={saveScenarioMutation.isPending}
                onClick={() => saveScenarioMutation.mutate()}
                className="flex items-center justify-center gap-1.5 rounded-lg border border-purple-400/45 bg-purple-500/18 px-2.5 py-1.5 text-[11px] font-semibold text-purple-100 transition hover:bg-purple-500/30 disabled:opacity-50 cursor-pointer"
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

      {/* 3. Pik Saat / Sıcak Hava Dalgası Kontrolü + Otomatik Yedek Fider Switch */}
      <div className="hud-card rounded-xl p-3">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-1.5">
            <Flame className="h-3.5 w-3.5 text-purple-400" />
            <h3 className="text-xs font-semibold text-slate-100">
              Pik Saat & Sıcak Hava Yükü
            </h3>
          </div>
          <span className="rounded border border-purple-400/35 bg-purple-500/15 px-1.5 py-0.5 font-mono text-[10px] font-bold text-purple-200 tabular-nums">
            %{loadSliderPct}
          </span>
        </div>

        {/* 4 Quick Load Presets */}
        <div className="mt-2 grid grid-cols-2 gap-1.5">
          {LOAD_PRESETS.map((preset) => {
            const active = Math.abs(loadMultiplier - preset.value) < 0.03;
            return (
              <button
                key={preset.value}
                type="button"
                disabled={isMutating}
                onClick={() => applyPeakLoad(preset.value)}
                className={cn(
                  'rounded-lg border px-2 py-1.5 text-[10px] font-semibold transition cursor-pointer disabled:opacity-50',
                  active
                    ? 'border-purple-400/65 bg-purple-500/24 text-purple-100 shadow-[0_0_12px_rgba(168,85,247,0.26)]'
                    : 'border-slate-800 bg-slate-950/65 text-slate-400 hover:border-purple-500/35 hover:text-slate-100',
                )}
              >
                {preset.label}
              </button>
            );
          })}
        </div>

        {/* Smooth Peak Load Slider (70% - 160%) */}
        <div className="mt-2.5 space-y-1">
          <input
            type="range"
            min={70}
            max={160}
            step={5}
            value={loadSliderPct}
            disabled={isMutating}
            onChange={(e) => setLoadSliderPct(Number(e.target.value))}
            onPointerUp={() => applyPeakLoad(loadSliderPct / 100)}
            onKeyUp={() => applyPeakLoad(loadSliderPct / 100)}
            className="h-1.5 w-full cursor-pointer appearance-none rounded-lg bg-slate-800 accent-purple-400"
          />
          <div className="flex justify-between font-mono text-[9px] text-slate-500">
            <span>%70 Gece</span>
            <span>%100 Normal</span>
            <span>%160 Ekstrem</span>
          </div>
        </div>

        {/* Prominent Interactive Switch: Otomatik Yedek Fider Aktarımı */}
        <button
          type="button"
          role="switch"
          aria-checked={autoLoadTransfer}
          disabled={isMutating}
          onClick={handleToggleAutoTransfer}
          className={cn(
            'mt-2.5 flex w-full items-center justify-between gap-2 rounded-xl border px-2.5 py-2 text-left transition cursor-pointer disabled:opacity-50',
            autoLoadTransfer
              ? 'border-cyan-400/50 bg-cyan-500/14 hover:bg-cyan-500/22'
              : 'border-slate-700/80 bg-slate-950/70 hover:border-slate-600',
          )}
        >
          <div className="flex min-w-0 items-center gap-2">
            <ShieldCheck
              className={cn(
                'h-4 w-4 shrink-0',
                autoLoadTransfer ? 'text-cyan-300' : 'text-slate-500',
              )}
            />
            <div className="min-w-0">
              <div className="text-[11px] font-semibold text-slate-100">
                Otomatik Yedek Fider Aktarımı
              </div>
              <div className="text-[9.5px] text-slate-400">
                {autoLoadTransfer
                  ? 'Açık — Arızada komşu ring trafoya otomatik aktarır'
                  : 'Kapalı — Yedek aktarım devre dışı (doğrudan kesinti)'}
              </div>
            </div>
          </div>

          <div className="flex shrink-0 items-center gap-1.5">
            <span
              className={cn(
                'font-mono text-[9.5px] font-bold',
                autoLoadTransfer ? 'text-cyan-300' : 'text-slate-500',
              )}
            >
              {autoLoadTransfer ? 'AÇIK' : 'KAPALI'}
            </span>
            <span
              className={cn(
                'relative inline-flex h-5 w-9 items-center rounded-full transition-colors',
                autoLoadTransfer ? 'bg-cyan-400/80' : 'bg-slate-700',
              )}
            >
              <span
                className={cn(
                  'inline-block h-3.5 w-3.5 transform rounded-full bg-white shadow transition-transform',
                  autoLoadTransfer ? 'translate-x-4.5' : 'translate-x-1',
                )}
              />
            </span>
          </div>
        </button>

        {hasAnySimChange && !hasActiveOutageOrStress && (
          <button
            type="button"
            disabled={isMutating}
            onClick={() => resetMutation.mutate('all')}
            className="mt-2 flex w-full items-center justify-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900/70 py-1 text-[10px] font-medium text-slate-300 transition hover:border-purple-400/40 hover:text-white cursor-pointer"
          >
            <RotateCcw className="h-3 w-3" />
            <span>Şebeke Ayarlarını Varsayılana Sıfırla</span>
          </button>
        )}
      </div>

      {/* 4. Hızlı Trafo Kontrol Listesi */}
      <div className="hud-card rounded-xl p-3">
        <div className="flex items-center justify-between gap-2">
          <div>
            <h3 className="text-xs font-semibold text-slate-100">
              Hızlı Trafo Kontrol Listesi
            </h3>
            <p className="text-[10px] text-slate-400">
              Satıra tıklayıp odaklayın, tek tıkla arıza tetikleyin
            </p>
          </div>
          <span className="rounded bg-slate-900/90 px-1.5 py-0.5 font-mono text-[10px] text-purple-300 tabular-nums">
            {quickNodes.length} düğüm
          </span>
        </div>

        {/* Full 39-District Filter Pills + Dropdown */}
        <div className="mt-2">
          <DistrictFilterSelect
            value={effectiveNodeFilter}
            onChange={handleDistrictFilterChange}
            availableDistricts={availableDistricts}
            accentClass="border-purple-400/55 bg-purple-500/20 text-purple-100"
          />
        </div>

        {/* Scrollable Substations/Transformers List */}
        <div className="hud-scroll mt-2 max-h-[205px] space-y-1.5 overflow-y-auto pr-0.5">
          {quickNodes.length === 0 ? (
            <div className="space-y-1.5 py-5 text-center text-[11px] text-slate-500">
              <div>
                {effectiveNodeFilter === 'all'
                  ? 'Enerji şebekesi verileri yükleniyor...'
                  : `${getEnergyDistrictLabelTr(effectiveNodeFilter)} için kayıtlı trafo bulunamadı.`}
              </div>
              {effectiveNodeFilter !== 'all' && (
                <button
                  type="button"
                  onClick={() => handleDistrictFilterChange('all')}
                  className="rounded-md border border-purple-500/35 bg-purple-500/15 px-2 py-0.5 text-[10px] font-semibold text-purple-200 hover:bg-purple-500/25 cursor-pointer"
                >
                  Tüm İlçeleri Göster
                </button>
              )}
            </div>
          ) : (
            quickNodes.map((n) => {
              const isSelected = selectedNodeId === n.id;
              const isFaulted = n.status === 'fault';
              const meta = ENERGY_NODE_STATUS_META[n.status];
              return (
                <div
                  key={n.id}
                  onClick={() => handleFlyToNode(n)}
                  className={cn(
                    'flex cursor-pointer items-center justify-between gap-2 rounded-lg border px-2 py-1.5 transition',
                    isSelected
                      ? 'border-purple-400/65 bg-purple-500/18'
                      : isFaulted
                        ? 'border-red-500/45 bg-red-950/30 hover:border-red-400/70'
                        : 'border-slate-800/80 bg-slate-950/55 hover:border-purple-500/35 hover:bg-slate-900/80',
                  )}
                >
                  <div className="min-w-0">
                    <div className="flex items-center gap-1.5">
                      <span
                        className="h-2 w-2 shrink-0 rounded-full"
                        style={{ backgroundColor: meta?.hex ?? '#a855f7' }}
                      />
                      <span className="truncate text-[11px] font-semibold text-slate-100">
                        {n.name}
                      </span>
                      {!hasVoltageInName(n.name) && (
                        <span className="shrink-0 rounded bg-slate-800/90 px-1 py-0.2 font-mono text-[8.5px] text-purple-300">
                          {n.voltage_kv}kV
                        </span>
                      )}
                    </div>
                    <div className="mt-0.5 flex items-center gap-1.5 text-[10px] text-slate-400">
                      <span className="truncate">
                        {getEnergyDistrictLabelTr(n.district_slug)} •{' '}
                        {n.neighborhood}
                      </span>
                      <span className="font-mono text-purple-300/90 tabular-nums">
                        %{Math.round(n.utilization_pct)}
                      </span>
                    </div>
                  </div>

                  {/* 1-Click Arıza / Geri Ver Button */}
                  <button
                    type="button"
                    disabled={isMutating}
                    onClick={(ev) => {
                      ev.stopPropagation();
                      faultMutation.mutate({
                        node_id: n.id,
                        faulted: !isFaulted,
                        district: 'all',
                      });
                    }}
                    className={cn(
                      'inline-flex shrink-0 items-center gap-1 rounded-md border px-2 py-1 text-[10px] font-semibold transition disabled:opacity-50 cursor-pointer',
                      isFaulted
                        ? 'border-emerald-400/55 bg-emerald-500/20 text-emerald-200 hover:bg-emerald-500/32'
                        : 'border-red-400/45 bg-red-500/15 text-red-200 hover:bg-red-500/28',
                    )}
                  >
                    {isFaulted ? (
                      <>
                        <Power className="h-3 w-3" />
                        <span>Geri Ver</span>
                      </>
                    ) : (
                      <>
                        <ZapOff className="h-3 w-3" />
                        <span>Arıza</span>
                      </>
                    )}
                  </button>
                </div>
              );
            })
          )}
        </div>
      </div>

      {/* 5A. ECharts Üretim Kaynak Dağılımı */}
      <div className="hud-card rounded-xl p-3">
        <div className="flex items-center justify-between gap-2">
          <div>
            <h3 className="text-xs font-semibold text-slate-100">
              Üretim Kaynak Dağılımı
            </h3>
            <p className="text-[10px] text-slate-400">
              Anlık şebeke besleme karması (MW & %)
            </p>
          </div>
          <span className="rounded border border-purple-500/30 bg-purple-500/12 px-1.5 py-0.5 font-mono text-[10px] text-purple-300 tabular-nums">
            {formatNumber(summary?.total_load_mw ?? 0, 0)} MW
          </span>
        </div>
        <div className="mt-1.5 h-[148px] w-full">
          <EChartBox option={generationMixChartOption} />
        </div>
      </div>

      {/* 5B. ECharts Trafo Kullanım Grafiği */}
      <div className="hud-card rounded-xl p-3">
        <div className="flex items-center justify-between gap-2">
          <div>
            <h3 className="text-xs font-semibold text-slate-100">
              Trafo Kullanım Oranı (%)
            </h3>
            <p className="text-[10px] text-slate-400">
              En yoğun ve kritik 8 trafo merkezi / dağıtım trafosu
            </p>
          </div>
          <span className="inline-flex items-center gap-1 rounded border border-purple-500/30 bg-purple-500/12 px-1.5 py-0.5 font-mono text-[10px] text-purple-300">
            <Zap className="h-2.5 w-2.5" />
            Canlı
          </span>
        </div>
        <div className="mt-1.5 h-[182px] w-full">
          <EChartBox option={utilizationChartOption} />
        </div>
      </div>

      {/* 6. TanStack Trafo / Fider Tablosu */}
      <div className="hud-card rounded-xl p-3">
        <div className="flex items-center justify-between gap-2">
          <h3 className="text-xs font-semibold text-slate-100">
            Trafo & Fider Tablosu
          </h3>
          <div className="flex items-center gap-1 rounded-lg border border-slate-800 bg-slate-950/75 p-0.5">
            <button
              type="button"
              onClick={() => setTableTab('nodes')}
              className={cn(
                'rounded px-2 py-0.5 text-[10px] font-semibold transition cursor-pointer',
                tableTab === 'nodes'
                  ? 'bg-purple-500/25 text-purple-100'
                  : 'text-slate-400 hover:text-slate-200',
              )}
            >
              Trafolar ({nodes.length})
            </button>
            <button
              type="button"
              onClick={() => setTableTab('edges')}
              className={cn(
                'rounded px-2 py-0.5 text-[10px] font-semibold transition cursor-pointer',
                tableTab === 'edges'
                  ? 'bg-purple-500/25 text-purple-100'
                  : 'text-slate-400 hover:text-slate-200',
              )}
            >
              Fiderler ({edges.length})
            </button>
          </div>
        </div>

        {/* Search + Problem Filter */}
        <div className="mt-2 flex items-center gap-1.5">
          <div className="relative flex-1">
            <Search className="pointer-events-none absolute left-2 top-1/2 h-3 w-3 -translate-y-1/2 text-slate-500" />
            <input
              type="text"
              value={tableSearch}
              onChange={(e) => setTableSearch(e.target.value)}
              placeholder={tableTab === 'nodes' ? 'Trafo veya mahalle ara...' : 'Fider veya hat ara...'}
              className="w-full rounded-lg border border-slate-800 bg-slate-950/75 py-1 pl-6.5 pr-2 text-[11px] text-slate-100 placeholder:text-slate-500 focus:border-purple-400/50 focus:outline-none"
            />
          </div>
          <button
            type="button"
            onClick={() => setOnlyProblemRows((v) => !v)}
            className={cn(
              'shrink-0 rounded-lg border px-2 py-1 text-[10px] font-semibold transition cursor-pointer',
              onlyProblemRows
                ? 'border-red-400/55 bg-red-500/20 text-red-200'
                : 'border-slate-800 bg-slate-950/60 text-slate-400 hover:text-slate-200',
            )}
          >
            Kritik
          </button>
        </div>

        {/* Scrollable TanStack Data Table */}
        <div className="hud-scroll mt-2 max-h-[210px] overflow-auto rounded-lg border border-slate-800/80">
          {tableTab === 'nodes' ? (
            <table className="w-full border-collapse text-left text-[11px]">
              <thead className="sticky top-0 z-10 bg-slate-950/95 text-[9.5px] uppercase tracking-wider text-slate-400">
                {nodeTable.getHeaderGroups().map((hg) => (
                  <tr key={hg.id} className="border-b border-slate-800">
                    {hg.headers.map((header) => (
                      <th
                        key={header.id}
                        onClick={header.column.getToggleSortingHandler()}
                        className="cursor-pointer select-none px-2 py-1.5 font-semibold hover:text-purple-300"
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
                {nodeTable.getRowModel().rows.length === 0 ? (
                  <tr>
                    <td colSpan={4} className="py-5 text-center text-[11px] text-slate-500">
                      Kayıt bulunamadı.
                    </td>
                  </tr>
                ) : (
                  nodeTable.getRowModel().rows.map((row) => {
                    const n = row.original;
                    const isSelected = n.id === selectedNodeId;
                    return (
                      <tr
                        key={row.id}
                        onClick={() => handleFlyToNode(n)}
                        className={cn(
                          'cursor-pointer transition-colors hover:bg-purple-500/12',
                          isSelected && 'bg-purple-500/20',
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
          ) : (
            <table className="w-full border-collapse text-left text-[11px]">
              <thead className="sticky top-0 z-10 bg-slate-950/95 text-[9.5px] uppercase tracking-wider text-slate-400">
                {edgeTable.getHeaderGroups().map((hg) => (
                  <tr key={hg.id} className="border-b border-slate-800">
                    {hg.headers.map((header) => (
                      <th
                        key={header.id}
                        onClick={header.column.getToggleSortingHandler()}
                        className="cursor-pointer select-none px-2 py-1.5 font-semibold hover:text-purple-300"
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
                {edgeTable.getRowModel().rows.length === 0 ? (
                  <tr>
                    <td colSpan={3} className="py-5 text-center text-[11px] text-slate-500">
                      Kayıt bulunamadı.
                    </td>
                  </tr>
                ) : (
                  edgeTable.getRowModel().rows.map((row) => {
                    const e = row.original;
                    return (
                      <tr
                        key={row.id}
                        onClick={() => {
                          const mid = getEnergyPolylineMidpoint(e.coordinates);
                          if (mid) safeFlyTo(mid[0], mid[1], 15.2);
                        }}
                        className="cursor-pointer transition-colors hover:bg-purple-500/12"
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
          )}
        </div>
      </div>
    </div>
  );
}

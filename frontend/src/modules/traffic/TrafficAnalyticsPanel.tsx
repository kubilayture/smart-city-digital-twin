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
  Ban,
  BookmarkPlus,
  Check,
  CheckCircle2,
  Construction,
  Gauge,
  GitFork,
  RotateCcw,
  Search,
  SlidersHorizontal,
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
import { TrafficCore3D } from './TrafficCore3D';
import { useTrafficStore } from './useTrafficStore';
import { useTrafficNetworkQuery, useTrafficSimMutations } from './useTrafficData';
import {
  getCongestionColorHex,
  getPolylineMidpoint,
  getTrafficDistrictLabelTr,
  getTrafficEdgeMidpoint,
  INCIDENT_BADGE_TAG_TR,
  isIncidentEdge,
  ROAD_CLASS_LABELS_TR,
  TRAFFIC_STATUS_META,
} from './utils';
import type {
  DiversionRoute,
  GridlockedStreet,
  TrafficDistrictFilter,
  TrafficEdge,
} from './types';

const DEMAND_PRESETS: { value: number; label: string }[] = [
  { value: 0.8, label: '%80 Gece' },
  { value: 1.0, label: '%100 Normal' },
  { value: 1.25, label: '%125 Sabah Pik' },
  { value: 1.45, label: '%145 Akşam Pik' },
];

export function TrafficAnalyticsPanel() {
  const queryClient = useQueryClient();
  const activeCitySlug = useCommandStore((s) => s.activeCitySlug);
  const selectedDistrictSlug = useCommandStore((s) => s.selectedDistrictSlug);
  const selectDistrict = useCommandStore((s) => s.selectDistrict);
  const flyToTarget = useCommandStore((s) => s.flyToTarget);
  const setScenariosDrawerOpen = useCommandStore((s) => s.setScenariosDrawerOpen);
  const setSimState = useCommandStore((s) => s.setSimState);

  const selectedEdgeId = useTrafficStore((s) => s.selectedEdgeId);
  const selectEdge = useTrafficStore((s) => s.selectEdge);
  const isMutating = useTrafficStore((s) => s.isMutating);

  const { data: network } = useTrafficNetworkQuery(true, 'all');
  const { incidentMutation, demandMutation, resetMutation } = useTrafficSimMutations();

  const [arteryFilter, setArteryFilter] = useState<TrafficDistrictFilter>(
    () => selectedDistrictSlug ?? 'all',
  );
  const [roadSearch, setRoadSearch] = useState('');
  const [onlyProblemRoads, setOnlyProblemRoads] = useState(false);
  const [roadSorting, setRoadSorting] = useState<SortingState>([
    { id: 'vc_ratio', desc: true },
  ]);
  const [demandSliderPct, setDemandSliderPct] = useState<number>(100);
  const [savedToast, setSavedToast] = useState(false);

  useEffect(() => {
    setArteryFilter(selectedDistrictSlug ?? 'all');
  }, [selectedDistrictSlug]);

  const handleDistrictFilterChange = (slug: string) => {
    setArteryFilter(slug);
    if (slug === 'all' || slug === 'citywide') {
      selectDistrict(null);
    } else {
      const center = findDistrictCenterInCache(queryClient, activeCitySlug, slug);
      selectDistrict(slug, getDistrictNameTr(slug), center);
    }
  };

  const availableDistricts = useMemo(() => {
    const slugs = new Set<string>();
    for (const e of network?.edges ?? []) {
      if (e.district_slug) slugs.add(e.district_slug);
    }
    return Array.from(slugs);
  }, [network?.edges]);

  const demandMultiplier = network?.demand_multiplier ?? 1.0;

  useEffect(() => {
    setDemandSliderPct(Math.round(demandMultiplier * 100));
  }, [demandMultiplier]);

  const summary = network?.summary;
  const activeIncidents = network?.active_incidents ?? [];
  const diversionRoutes = network?.diversion_routes ?? [];
  const gridlockedStreets = network?.gridlocked_streets ?? [];

  const hasActiveIncidents = (summary?.active_incidents_count ?? 0) > 0;
  const hasAnySimChange =
    hasActiveIncidents || Math.abs(demandMultiplier - 1.0) > 0.01;

  // Save current traffic & diversion scenario to /api/v1/scenarios
  const saveScenarioMutation = useMutation({
    mutationFn: () => {
      const stamp = new Date().toLocaleTimeString('tr-TR', {
        hour: '2-digit',
        minute: '2-digit',
      });
      return createScenario({
        name: `Trafik Yönlendirme Senaryosu (${stamp})`,
        description: `${summary?.active_incidents_count ?? 0} aktif yol olayı, ${formatNumber(summary?.diverted_vehicles_vph ?? 0)} araç/saat yönlendirme, ${summary?.gridlocked_roads_count ?? 0} kilitli sokak`,
        domain: 'traffic',
        parameters: {
          demand_multiplier: demandMultiplier,
          incidents: activeIncidents.map((inc) => ({
            edge_id: inc.edge_id,
            road_name: inc.road_name,
            incident_type: inc.incident_type,
          })),
          diverted_vehicles_vph: summary?.diverted_vehicles_vph ?? 0,
          gridlocked_roads_count: summary?.gridlocked_roads_count ?? 0,
          avg_speed_kmh: summary?.avg_speed_kmh ?? 0,
          congestion_index: summary?.congestion_index ?? 0,
        },
      });
    },
    onSuccess: (created) => {
      queryClient.invalidateQueries({ queryKey: ['scenarios'] });
      setSimState({
        active: true,
        scenario_id: created.id,
        scenario_name: created.name,
        domain: 'traffic',
        updated_at: new Date().toISOString(),
      });
      setSavedToast(true);
      window.setTimeout(() => setSavedToast(false), 3000);
    },
  });

  const applyDemandMultiplier = (mult: number) => {
    const clamped = Math.max(0.6, Math.min(1.6, Number(mult.toFixed(2))));
    setDemandSliderPct(Math.round(clamped * 100));
    demandMutation.mutate({
      demand_multiplier: clamped,
      district: 'all',
    });
  };

  const handleFlyToEdge = (edge: TrafficEdge) => {
    setScenariosDrawerOpen(false);
    selectEdge(edge.id);
    const mid = getTrafficEdgeMidpoint(edge);
    if (mid) {
      flyToTarget({
        lng: mid[0],
        lat: mid[1],
        zoom: 15.5,
        pitch: 58,
        bearing: 16,
        duration: 1100,
        presetId: 'custom',
      });
    }
  };

  const handleFlyToGridlocked = (st: GridlockedStreet) => {
    setScenariosDrawerOpen(false);
    selectEdge(st.edge_id);
    flyToTarget({
      lng: st.lng,
      lat: st.lat,
      zoom: 15.8,
      pitch: 60,
      bearing: 18,
      duration: 1050,
      presetId: 'custom',
    });
  };

  const handleFlyToDiversion = (route: DiversionRoute) => {
    setScenariosDrawerOpen(false);
    const mid = getPolylineMidpoint(route.coordinates);
    if (mid) {
      flyToTarget({
        lng: mid[0],
        lat: mid[1],
        zoom: 15.2,
        pitch: 56,
        bearing: 14,
        duration: 1100,
        presetId: 'custom',
      });
    }
  };

  // Filtered artery list for quick roadwork / closure toggles
  const effectiveArteryFilter: TrafficDistrictFilter = arteryFilter;

  const quickArteries = useMemo(() => {
    const edges = network?.edges ?? [];
    const classRank: Record<string, number> = {
      highway: 0,
      arterial: 1,
      collector: 2,
      local: 3,
    };
    return edges
      .filter((e) =>
        effectiveArteryFilter === 'all' ? true : e.district_slug === effectiveArteryFilter,
      )
      .sort((a, b) => {
        const aInc = isIncidentEdge(a) ? 0 : 1;
        const bInc = isIncidentEdge(b) ? 0 : 1;
        if (aInc !== bInc) return aInc - bInc;
        const rDiff = (classRank[a.road_class] ?? 3) - (classRank[b.road_class] ?? 3);
        if (rDiff !== 0) return rDiff;
        return b.vc_ratio - a.vc_ratio;
      });
  }, [network?.edges, effectiveArteryFilter]);

  // ECharts Speed & Congestion Comparison Chart (Top 8 busiest/impacted arteries with distinct non-truncated Y labels)
  const speedCongestionChartOption = useMemo<EChartsCoreOption>(() => {
    const sourceEdges =
      effectiveArteryFilter === 'all'
        ? (network?.edges ?? [])
        : (network?.edges ?? []).filter((e) => e.district_slug === effectiveArteryFilter);
    const pool = sourceEdges.length > 0 ? sourceEdges : (network?.edges ?? []);

    const topEdges = [...pool]
      .sort((a, b) => {
        const aScore = (isIncidentEdge(a) ? 2 : 0) + a.vc_ratio;
        const bScore = (isIncidentEdge(b) ? 2 : 0) + b.vc_ratio;
        return bScore - aScore;
      })
      .slice(0, 8)
      .reverse();

    const compactRoadName = (raw: string) =>
      raw
        .replace(/\bCaddesi\b/gi, 'Cad.')
        .replace(/\bBulvarı\b/gi, 'Blv.')
        .replace(/\bOtoyolu\b/gi, 'Oty.')
        .replace(/\bSokağı\b/gi, 'Sk.')
        .replace(/\bKavşağı\b/gi, 'Kvş.')
        .replace(/\s+/g, ' ')
        .trim();

    // Ensure every Y-axis segment label is distinct without ellipsis truncation
    const baseNameCounts = new Map<string, number>();
    for (const edge of topEdges) {
      const base = compactRoadName(edge.road_name || edge.name);
      baseNameCounts.set(base, (baseNameCounts.get(base) ?? 0) + 1);
    }
    const usedLabels = new Map<string, number>();
    const yLabels = topEdges.map((edge) => {
      const base = compactRoadName(edge.road_name || edge.name);
      let candidate = base;
      if ((baseNameCounts.get(base) ?? 0) > 1) {
        const hint = edge.neighborhood || getTrafficDistrictLabelTr(edge.district_slug);
        if (hint) {
          candidate = `${base} · ${hint}`;
        }
      }
      const seen = usedLabels.get(candidate) ?? 0;
      usedLabels.set(candidate, seen + 1);
      return seen > 0 ? `${candidate} #${seen + 1}` : candidate;
    });

    return {
      backgroundColor: 'transparent',
      animationDuration: 380,
      grid: {
        top: 24,
        right: 32,
        bottom: 20,
        left: 122,
      },
      legend: {
        top: 0,
        right: 4,
        itemWidth: 10,
        itemHeight: 6,
        textStyle: { color: '#94a3b8', fontSize: 9 },
        data: ['Anlık Hız', 'Serbest Hız'],
      },
      tooltip: {
        trigger: 'axis',
        axisPointer: { type: 'shadow' },
        backgroundColor: 'rgba(5, 13, 29, 0.95)',
        borderColor: 'rgba(245, 158, 11, 0.4)',
        borderWidth: 1,
        textStyle: { color: '#e2e8f0', fontSize: 11 },
        formatter: (params: unknown) => {
          const arr = Array.isArray(params) ? params : [params];
          const p = arr[0] as { dataIndex?: number };
          const edge = p?.dataIndex !== undefined ? topEdges[p.dataIndex] : undefined;
          if (!edge) return '';
          const meta = TRAFFIC_STATUS_META[edge.status];
          return `
            <div style="font-family:Inter,sans-serif">
              <div style="font-weight:700;color:#f8fafc;margin-bottom:4px">${edge.road_name}${edge.neighborhood ? ` (${edge.neighborhood})` : ''}</div>
              <div>İlçe: <b>${getTrafficDistrictLabelTr(edge.district_slug)}</b></div>
              <div>Anlık Hız: <b style="color:${meta?.hex ?? '#f59e0b'}">${edge.current_speed_kmh.toFixed(1)} km/s</b> (Serbest: ${edge.free_flow_speed_kmh.toFixed(0)} km/s)</div>
              <div>Doygunluk (v/C): <b>%${Math.round(edge.vc_ratio * 100)}</b></div>
              <div>Gecikme: <b>+${edge.delay_min.toFixed(1)} dk</b></div>
              ${edge.diverted_added_vph > 0 ? `<div style="color:#38bdf8">Yönlendirilen: <b>+${formatNumber(edge.diverted_added_vph)} araç/s</b></div>` : ''}
            </div>
          `;
        },
      },
      xAxis: {
        type: 'value',
        min: 0,
        max: 90,
        splitNumber: 3,
        axisLine: { show: false },
        axisTick: { show: false },
        splitLine: { lineStyle: { color: 'rgba(245, 158, 11, 0.08)', type: 'dashed' } },
        axisLabel: {
          color: '#64748b',
          fontSize: 9,
          fontFamily: 'JetBrains Mono, monospace',
          formatter: '{value}',
        },
      },
      yAxis: {
        type: 'category',
        data: yLabels,
        axisLine: { lineStyle: { color: 'rgba(148, 163, 184, 0.2)' } },
        axisTick: { show: false },
        axisLabel: {
          color: '#cbd5e1',
          fontSize: 9,
          fontFamily: 'Inter, sans-serif',
        },
      },
      series: [
        {
          name: 'Serbest Hız',
          type: 'bar',
          barGap: '-100%',
          barWidth: 10,
          z: 1,
          data: topEdges.map((e) => Number(e.free_flow_speed_kmh.toFixed(1))),
          itemStyle: {
            borderRadius: [0, 4, 4, 0],
            color: 'rgba(148, 163, 184, 0.16)',
          },
        },
        {
          name: 'Anlık Hız',
          type: 'bar',
          barWidth: 10,
          z: 2,
          data: topEdges.map((e) => {
            const hex = TRAFFIC_STATUS_META[e.status]?.hex ?? '#f59e0b';
            return {
              value: Number(e.current_speed_kmh.toFixed(1)),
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
            formatter: '{c}',
          },
        },
      ],
    };
  }, [network?.edges, effectiveArteryFilter]);

  // TanStack Road & Congestion Table
  const tableEdges = useMemo(() => {
    const all = network?.edges ?? [];
    const byDistrict =
      effectiveArteryFilter === 'all'
        ? all
        : all.filter((e) => e.district_slug === effectiveArteryFilter);
    if (!onlyProblemRoads) return byDistrict;
    return byDistrict.filter(
      (e) =>
        e.status === 'gridlock' ||
        e.status === 'congested' ||
        e.diverted_added_vph > 0 ||
        isIncidentEdge(e),
    );
  }, [network?.edges, effectiveArteryFilter, onlyProblemRoads]);

  const roadColumns = useMemo<ColumnDef<TrafficEdge>[]>(
    () => [
      {
        accessorKey: 'road_name',
        header: 'Cadde / Arter',
        cell: ({ row }) => {
          const e = row.original;
          const meta = TRAFFIC_STATUS_META[e.status];
          return (
            <div className="min-w-0 max-w-[126px]">
              <div className="flex items-center gap-1">
                <span
                  className="h-1.5 w-1.5 shrink-0 rounded-full"
                  style={{ backgroundColor: meta?.hex ?? '#10b981' }}
                />
                <span className="truncate font-medium text-slate-200">
                  {e.road_name || e.name}
                </span>
              </div>
              <div className="truncate text-[9px] text-slate-400">
                {e.neighborhood} • {ROAD_CLASS_LABELS_TR[e.road_class]?.split(' ')[0]}
              </div>
            </div>
          );
        },
      },
      {
        accessorKey: 'vc_ratio',
        header: 'v/C',
        cell: ({ row }) => {
          const pct = Math.round(row.original.vc_ratio * 100);
          const cls =
            pct >= 95
              ? 'text-red-400'
              : pct >= 75
                ? 'text-orange-300'
                : pct >= 55
                  ? 'text-amber-300'
                  : 'text-emerald-300';
          return (
            <span className={cn('font-mono text-[10px] font-semibold tabular-nums', cls)}>
              %{pct}
            </span>
          );
        },
      },
      {
        accessorKey: 'current_speed_kmh',
        header: 'Hız',
        cell: ({ row }) => (
          <span className="font-mono text-[10px] text-slate-200 tabular-nums">
            {row.original.current_speed_kmh.toFixed(0)}
            <span className="text-[8px] text-slate-500"> km/s</span>
          </span>
        ),
      },
      {
        accessorKey: 'diverted_added_vph',
        header: '+Yük',
        cell: ({ row }) => {
          const added = row.original.diverted_added_vph;
          if (added <= 0) {
            return <span className="font-mono text-[10px] text-slate-600">—</span>;
          }
          return (
            <span className="rounded border border-sky-400/40 bg-sky-500/15 px-1 py-0.5 font-mono text-[9px] font-semibold text-sky-300 tabular-nums">
              +{formatNumber(added)}
            </span>
          );
        },
      },
    ],
    [],
  );

  const roadTable = useReactTable({
    data: tableEdges,
    columns: roadColumns,
    state: {
      sorting: roadSorting,
      globalFilter: roadSearch,
    },
    onSortingChange: setRoadSorting,
    onGlobalFilterChange: setRoadSearch,
    globalFilterFn: (row, _columnId, filterValue) => {
      const q = String(filterValue).toLowerCase().trim();
      if (!q) return true;
      const e = row.original;
      return (
        e.road_name.toLowerCase().includes(q) ||
        e.name.toLowerCase().includes(q) ||
        e.neighborhood.toLowerCase().includes(q) ||
        e.district_slug.toLowerCase().includes(q) ||
        getTrafficDistrictLabelTr(e.district_slug).toLowerCase().includes(q)
      );
    },
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
    getFilteredRowModel: getFilteredRowModel(),
  });

  const avgSpeed = summary?.avg_speed_kmh ?? 0;
  const baselineSpeed = summary?.baseline_avg_speed_kmh ?? 0;
  const congestionIdx = summary?.congestion_index ?? 0;

  return (
    <div className="space-y-3">
      {/* 1. 3D Traffic Velocity & Congestion Core */}
      <TrafficCore3D summary={summary} demandMultiplier={demandMultiplier} />

      {/* 2. Canlı Trafik & Yönlendirme Etki Raporu Card */}
      <div
        className={cn(
          'rounded-xl border p-3 transition-all',
          hasActiveIncidents
            ? 'border-rose-500/55 bg-gradient-to-br from-rose-950/70 via-[#1a0b1a]/88 to-sky-950/40 shadow-[0_0_24px_rgba(244,63,94,0.2)]'
            : 'hud-card',
        )}
      >
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-1.5">
            {hasActiveIncidents ? (
              <AlertTriangle className="h-4 w-4 animate-pulse text-rose-400" />
            ) : (
              <Activity className="h-4 w-4 text-amber-400" />
            )}
            <h3
              className={cn(
                'text-xs font-bold tracking-wide',
                hasActiveIncidents ? 'text-rose-200 uppercase' : 'text-slate-100',
              )}
            >
              {hasActiveIncidents
                ? 'YÖNLENDİRME & KİLİTLENME RAPORU'
                : 'Canlı Trafik & Akış Raporu'}
            </h3>
          </div>

          <span
            className={cn(
              'rounded-md border px-1.5 py-0.5 font-mono text-[10px] font-semibold',
              hasActiveIncidents
                ? 'border-rose-400/55 bg-rose-500/20 text-rose-200'
                : 'border-emerald-500/35 bg-emerald-500/15 text-emerald-300',
            )}
          >
            {hasActiveIncidents ? `${activeIncidents.length} OLAY AKTİF` : 'NORMAL AKIŞ'}
          </span>
        </div>

        {/* 4 Summary Metrics Grid */}
        <div className="mt-2.5 grid grid-cols-2 gap-1.5">
          <div className="rounded-lg border border-slate-800/80 bg-slate-950/65 px-2.5 py-1.5">
            <div className="text-[9px] text-slate-400">Ort. Hız (Baz: {baselineSpeed.toFixed(0)})</div>
            <div
              className="font-mono text-xs font-bold tabular-nums"
              style={{ color: getCongestionColorHex(congestionIdx) }}
            >
              {avgSpeed.toFixed(1)}{' '}
              <span className="text-[9px] font-normal text-slate-400">km/s</span>
            </div>
          </div>

          <div className="rounded-lg border border-slate-800/80 bg-slate-950/65 px-2.5 py-1.5">
            <div className="text-[9px] text-slate-400">Yoğunluk Endeksi</div>
            <div
              className="font-mono text-xs font-bold tabular-nums"
              style={{ color: getCongestionColorHex(congestionIdx) }}
            >
              %{Math.round(congestionIdx)}
            </div>
          </div>

          <div className="rounded-lg border border-slate-800/80 bg-slate-950/65 px-2.5 py-1.5">
            <div className="text-[9px] text-slate-400">Yönlendirilen Araç</div>
            <div className="font-mono text-xs font-bold text-sky-300 tabular-nums">
              {formatNumber(summary?.diverted_vehicles_vph ?? 0)}{' '}
              <span className="text-[9px] font-normal text-slate-400">araç/s</span>
            </div>
          </div>

          <div className="rounded-lg border border-slate-800/80 bg-slate-950/65 px-2.5 py-1.5">
            <div className="text-[9px] text-slate-400">Toplam Gecikme</div>
            <div className="font-mono text-xs font-bold text-amber-300 tabular-nums">
              {formatNumber(summary?.total_delay_vehicle_hours ?? 0, 1)}{' '}
              <span className="text-[9px] font-normal text-slate-400">araç-s</span>
            </div>
          </div>
        </div>

        {!hasActiveIncidents ? (
          <p className="mt-2 text-[11px] leading-snug text-slate-400">
            {summary?.total_roads ?? 0} pilot arter ve bağlantıda yönlendirme gerekmiyor. Haritada
            herhangi bir caddeye tıklayarak yol çalışması veya tam kapanma simüle edin.
          </p>
        ) : (
          <div className="mt-3 space-y-2.5">
            {/* Active Incidents Pills */}
            <div className="flex flex-wrap gap-1">
              {activeIncidents.map((inc) => (
                <button
                  key={inc.edge_id}
                  type="button"
                  onClick={() => {
                    selectEdge(inc.edge_id);
                    flyToTarget({
                      lng: inc.lng,
                      lat: inc.lat,
                      zoom: 15.6,
                      pitch: 58,
                      bearing: 16,
                      duration: 1000,
                      presetId: 'custom',
                    });
                  }}
                  className="inline-flex items-center gap-1 rounded-md border border-rose-400/55 bg-rose-500/22 px-2 py-0.5 text-[10px] font-semibold text-rose-100 transition hover:bg-rose-500/35 cursor-pointer"
                >
                  <span className="font-mono text-[9px] text-rose-300">
                    [{INCIDENT_BADGE_TAG_TR[inc.incident_type]}]
                  </span>
                  <span>{inc.road_name}</span>
                  <span className="font-mono text-[9px] text-amber-200 tabular-nums">
                    ({formatNumber(inc.displaced_vph)} a/s)
                  </span>
                </button>
              ))}
            </div>

            {/* Gridlocked / Bottleneck Streets */}
            {gridlockedStreets.length > 0 && (
              <div>
                <div className="mb-1 flex items-center justify-between text-[10px] font-semibold uppercase tracking-wider text-red-200">
                  <span>Kilitlenen / Darboğaz Sokaklar</span>
                  <span className="font-mono tabular-nums">
                    {gridlockedStreets.length} sokak
                  </span>
                </div>
                <div className="hud-scroll max-h-[126px] space-y-1 overflow-y-auto pr-0.5">
                  {gridlockedStreets.map((st) => (
                    <button
                      key={st.edge_id}
                      type="button"
                      onClick={() => handleFlyToGridlocked(st)}
                      className="flex w-full items-center justify-between gap-2 rounded-lg border border-red-500/45 bg-red-950/45 px-2 py-1.5 text-left transition hover:border-red-400/75 hover:bg-red-900/50 cursor-pointer"
                    >
                      <div className="min-w-0">
                        <div className="truncate text-[11px] font-semibold text-red-100">
                          {st.road_name}
                        </div>
                        <div className="truncate text-[9px] text-red-200/75">
                          {getTrafficDistrictLabelTr(st.district_slug)} •{' '}
                          {st.neighborhood}
                        </div>
                      </div>
                      <div className="shrink-0 text-right font-mono text-[10px] tabular-nums">
                        <div className="font-bold text-red-300">
                          %{Math.round(st.vc_ratio * 100)} • {st.current_speed_kmh.toFixed(0)} km/s
                        </div>
                        {st.diverted_added_vph > 0 && (
                          <div className="text-[9px] font-semibold text-sky-300">
                            +{formatNumber(st.diverted_added_vph)} araç/saat
                          </div>
                        )}
                      </div>
                    </button>
                  ))}
                </div>
              </div>
            )}

            {/* Alternative Diversion Routes */}
            {diversionRoutes.length > 0 && (
              <div>
                <div className="mb-1 flex items-center justify-between text-[10px] font-semibold uppercase tracking-wider text-sky-200">
                  <span className="flex items-center gap-1">
                    <GitFork className="h-3 w-3 text-sky-400" />
                    Alternatif Yönlendirme Rotaları
                  </span>
                  <span className="font-mono tabular-nums">{diversionRoutes.length} rota</span>
                </div>
                <div className="hud-scroll max-h-[138px] space-y-1.5 overflow-y-auto pr-0.5">
                  {diversionRoutes.map((route, idx) => {
                    const isPrimary = route.route_rank === 1;
                    return (
                      <button
                        key={`${route.incident_edge_id}-${route.route_rank}-${idx}`}
                        type="button"
                        onClick={() => handleFlyToDiversion(route)}
                        className={cn(
                          'w-full rounded-lg border px-2.5 py-1.5 text-left transition cursor-pointer',
                          isPrimary
                            ? 'border-sky-400/45 bg-sky-950/45 hover:border-sky-300/70'
                            : 'border-purple-400/40 bg-purple-950/40 hover:border-purple-300/70',
                        )}
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span
                            className={cn(
                              'rounded px-1.5 py-0.5 text-[9px] font-bold',
                              isPrimary
                                ? 'bg-sky-500/25 text-sky-200'
                                : 'bg-purple-500/25 text-purple-200',
                            )}
                          >
                            {route.route_rank}. Alternatif
                          </span>
                          <div className="flex items-center gap-2 font-mono text-[10px] tabular-nums">
                            <span className="font-semibold text-sky-200">
                              {formatNumber(route.diverted_vph)} araç/s
                            </span>
                            <span className="text-amber-300">
                              +{route.extra_delay_min.toFixed(1)} dk
                            </span>
                          </div>
                        </div>
                        <div className="mt-1 flex flex-wrap items-center gap-1 text-[10px] text-slate-200">
                          {route.streets.map((st, sIdx) => (
                            <span key={`${st}-${sIdx}`} className="inline-flex items-center gap-1">
                              <span>{st}</span>
                              {sIdx < route.streets.length - 1 && (
                                <ArrowRight className="h-2.5 w-2.5 text-sky-400" />
                              )}
                            </span>
                          ))}
                        </div>
                      </button>
                    );
                  })}
                </div>
              </div>
            )}

            {/* Reset & Save Scenario Action Buttons */}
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

      {/* 3. Pik Saat Talep Çarpanı Kontrolü */}
      <div className="hud-card rounded-xl p-3">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-1.5">
            <SlidersHorizontal className="h-3.5 w-3.5 text-amber-400" />
            <h3 className="text-xs font-semibold text-slate-100">
              Pik Saat Talep Çarpanı
            </h3>
          </div>
          <span className="rounded border border-amber-400/35 bg-amber-500/15 px-1.5 py-0.5 font-mono text-[10px] font-bold text-amber-200 tabular-nums">
            %{demandSliderPct}
          </span>
        </div>

        {/* 4 Quick Demand Pills */}
        <div className="mt-2 grid grid-cols-2 gap-1.5">
          {DEMAND_PRESETS.map((preset) => {
            const active = Math.abs(demandMultiplier - preset.value) < 0.03;
            return (
              <button
                key={preset.value}
                type="button"
                disabled={isMutating}
                onClick={() => applyDemandMultiplier(preset.value)}
                className={cn(
                  'rounded-lg border px-2 py-1.5 text-[10px] font-semibold transition cursor-pointer disabled:opacity-50',
                  active
                    ? 'border-amber-400/65 bg-amber-500/24 text-amber-100 shadow-[0_0_12px_rgba(245,158,11,0.22)]'
                    : 'border-slate-800 bg-slate-950/65 text-slate-400 hover:border-amber-500/35 hover:text-slate-100',
                )}
              >
                {preset.label}
              </button>
            );
          })}
        </div>

        {/* Smooth Demand Slider */}
        <div className="mt-2.5 space-y-1">
          <input
            type="range"
            min={70}
            max={160}
            step={5}
            value={demandSliderPct}
            disabled={isMutating}
            onChange={(e) => setDemandSliderPct(Number(e.target.value))}
            onPointerUp={() => applyDemandMultiplier(demandSliderPct / 100)}
            onKeyUp={() => applyDemandMultiplier(demandSliderPct / 100)}
            className="h-1.5 w-full cursor-pointer appearance-none rounded-lg bg-slate-800 accent-amber-400"
          />
          <div className="flex justify-between font-mono text-[9px] text-slate-500">
            <span>%60 Düşük</span>
            <span>%100 Baz</span>
            <span>%160 Ekstrem Pik</span>
          </div>
        </div>

        {hasAnySimChange && !hasActiveIncidents && (
          <button
            type="button"
            disabled={isMutating}
            onClick={() => resetMutation.mutate('all')}
            className="mt-2 flex w-full items-center justify-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900/70 py-1 text-[10px] font-medium text-slate-300 transition hover:border-amber-400/40 hover:text-white cursor-pointer"
          >
            <RotateCcw className="h-3 w-3" />
            <span>Talebi %100 Baz Değere Sıfırla</span>
          </button>
        )}
      </div>

      {/* 4. Hızlı Arter & Yol Çalışması Kontrol Listesi */}
      <div className="hud-card rounded-xl p-3">
        <div className="flex items-center justify-between gap-2">
          <div>
            <h3 className="text-xs font-semibold text-slate-100">
              Hızlı Arter & Yol Çalışması Kontrolü
            </h3>
            <p className="text-[10px] text-slate-400">
              Satıra tıklayıp odaklayın, tek tıkla olay başlatın
            </p>
          </div>
          <span className="rounded bg-slate-900/90 px-1.5 py-0.5 font-mono text-[10px] text-amber-300 tabular-nums">
            {quickArteries.length} yol
          </span>
        </div>

        {/* Full 39-District Filter Pills + Dropdown */}
        <div className="mt-2">
          <DistrictFilterSelect
            value={effectiveArteryFilter}
            onChange={handleDistrictFilterChange}
            availableDistricts={availableDistricts}
            accentClass="border-amber-400/55 bg-amber-500/20 text-amber-100"
          />
        </div>

        {/* Scrollable Arteries List */}
        <div className="hud-scroll mt-2 max-h-[205px] space-y-1.5 overflow-y-auto pr-0.5">
          {quickArteries.length === 0 ? (
            <div className="space-y-1.5 py-5 text-center text-[11px] text-slate-500">
              <div>
                {effectiveArteryFilter === 'all'
                  ? 'Yol ağı verileri yükleniyor...'
                  : `${getTrafficDistrictLabelTr(effectiveArteryFilter)} için kayıtlı arter bulunamadı.`}
              </div>
              {effectiveArteryFilter !== 'all' && (
                <button
                  type="button"
                  onClick={() => handleDistrictFilterChange('all')}
                  className="rounded-md border border-amber-500/35 bg-amber-500/15 px-2 py-0.5 text-[10px] font-semibold text-amber-200 hover:bg-amber-500/25 cursor-pointer"
                >
                  Tüm İlçeleri Göster
                </button>
              )}
            </div>
          ) : (
            quickArteries.map((e) => {
              const isSelected = selectedEdgeId === e.id;
              const incActive = isIncidentEdge(e);
              const meta = TRAFFIC_STATUS_META[e.status];
              return (
                <div
                  key={e.id}
                  onClick={() => handleFlyToEdge(e)}
                  className={cn(
                    'flex cursor-pointer items-center justify-between gap-2 rounded-lg border px-2 py-1.5 transition',
                    isSelected
                      ? 'border-amber-400/65 bg-amber-500/18'
                      : incActive
                        ? 'border-rose-500/45 bg-rose-950/30 hover:border-rose-400/65'
                        : 'border-slate-800/80 bg-slate-950/55 hover:border-amber-500/30 hover:bg-slate-900/80',
                  )}
                >
                  <div className="min-w-0">
                    <div className="flex items-center gap-1.5">
                      <span
                        className="h-2 w-2 shrink-0 rounded-full"
                        style={{ backgroundColor: meta?.hex ?? '#10b981' }}
                      />
                      <span className="truncate text-[11px] font-semibold text-slate-100">
                        {e.road_name || e.name}
                      </span>
                    </div>
                    <div className="mt-0.5 flex items-center gap-1.5 text-[10px] text-slate-400">
                      <span className="truncate">
                        {getTrafficDistrictLabelTr(e.district_slug)} •{' '}
                        {e.neighborhood}
                      </span>
                      <span className="font-mono text-amber-300/90 tabular-nums">
                        {e.current_speed_kmh.toFixed(0)} km/s
                      </span>
                    </div>
                  </div>

                  {/* 1-Click Incident Toggle Buttons */}
                  <div className="flex shrink-0 items-center gap-1">
                    {incActive ? (
                      <button
                        type="button"
                        disabled={isMutating}
                        onClick={(ev) => {
                          ev.stopPropagation();
                          incidentMutation.mutate({
                            edge_id: e.id,
                            incident_type: 'clear',
                            district: 'all',
                          });
                        }}
                        title="Yolu Normal Akışa Aç"
                        className="flex items-center gap-1 rounded-lg border border-emerald-400/50 bg-emerald-500/20 px-2 py-1 font-mono text-[10px] font-semibold text-emerald-200 transition hover:bg-emerald-500/32 cursor-pointer disabled:opacity-50"
                      >
                        <CheckCircle2 className="h-3 w-3" />
                        <span>Aç</span>
                      </button>
                    ) : (
                      <>
                        <button
                          type="button"
                          disabled={isMutating}
                          onClick={(ev) => {
                            ev.stopPropagation();
                            selectEdge(e.id);
                            incidentMutation.mutate({
                              edge_id: e.id,
                              incident_type: 'roadwork',
                              district: 'all',
                            });
                          }}
                          title="Yol Çalışması Başlat"
                          className="flex items-center gap-0.5 rounded-lg border border-amber-400/45 bg-amber-500/15 px-1.5 py-1 text-[10px] font-semibold text-amber-200 transition hover:bg-amber-500/28 cursor-pointer disabled:opacity-50"
                        >
                          <Construction className="h-3 w-3" />
                          <span>Çalışma</span>
                        </button>
                        <button
                          type="button"
                          disabled={isMutating}
                          onClick={(ev) => {
                            ev.stopPropagation();
                            selectEdge(e.id);
                            incidentMutation.mutate({
                              edge_id: e.id,
                              incident_type: 'closure',
                              district: 'all',
                            });
                          }}
                          title="Yolu Tam Kapat"
                          className="flex items-center gap-0.5 rounded-lg border border-red-400/45 bg-red-500/15 px-1.5 py-1 text-[10px] font-semibold text-red-200 transition hover:bg-red-500/28 cursor-pointer disabled:opacity-50"
                        >
                          <Ban className="h-3 w-3" />
                          <span>Kapat</span>
                        </button>
                      </>
                    )}
                  </div>
                </div>
              );
            })
          )}
        </div>
      </div>

      {/* 5. ECharts Hız & Yoğunluk Karşılaştırma Grafiği */}
      <div className="hud-card rounded-xl p-3">
        <div className="flex items-center justify-between">
          <div>
            <h3 className="flex items-center gap-1.5 text-xs font-semibold text-slate-100">
              <Gauge className="h-3.5 w-3.5 text-amber-400" />
              Hız & Yoğunluk Karşılaştırması
            </h3>
            <p className="text-[10px] text-slate-400">
              En yoğun 8 arterde anlık hız vs serbest akış hızı (km/s)
            </p>
          </div>
          <span className="rounded border border-amber-500/25 bg-amber-500/10 px-1.5 py-0.5 font-mono text-[10px] text-amber-300 tabular-nums">
            {avgSpeed.toFixed(1)} km/s
          </span>
        </div>
        <div className="mt-2 h-[196px] w-full">
          <EChartBox option={speedCongestionChartOption} />
        </div>
      </div>

      {/* 6. TanStack Road & Congestion Table */}
      <div className="hud-card flex flex-col rounded-xl p-3">
        <div className="flex items-center justify-between gap-2">
          <div>
            <h3 className="text-xs font-semibold text-slate-100">
              Cadde & Yoğunluk Tablosu
            </h3>
            <p className="text-[10px] text-slate-400">
              Odaklamak ve olay panelini açmak için satıra tıklayın
            </p>
          </div>
          <button
            type="button"
            onClick={() => setOnlyProblemRoads((prev) => !prev)}
            className={cn(
              'rounded-md border px-2 py-0.5 text-[10px] font-medium transition cursor-pointer',
              onlyProblemRoads
                ? 'border-rose-400/55 bg-rose-500/20 text-rose-200'
                : 'border-slate-700 bg-slate-900/70 text-slate-400 hover:text-slate-200',
            )}
          >
            {onlyProblemRoads ? 'Sadece Sorunlu' : 'Tüm Yollar'}
          </button>
        </div>

        {/* Search Input */}
        <div className="relative mt-2">
          <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-500" />
          <input
            type="text"
            value={roadSearch}
            onChange={(e) => setRoadSearch(e.target.value)}
            placeholder="Cadde, mahalle veya ilçe ara..."
            className="w-full rounded-lg border border-amber-500/15 bg-slate-950/70 py-1.5 pl-8 pr-3 text-xs text-slate-100 placeholder:text-slate-500 focus:border-amber-400/45 focus:outline-none"
          />
        </div>

        {/* Scrollable TanStack Table */}
        <div className="hud-scroll mt-2 max-h-[240px] overflow-y-auto rounded-lg border border-slate-800/70">
          <table className="w-full border-collapse text-left text-xs">
            <thead className="sticky top-0 z-10 bg-[#071123]/95 text-[9px] uppercase tracking-wider text-slate-400 backdrop-blur-sm">
              {roadTable.getHeaderGroups().map((hg) => (
                <tr key={hg.id} className="border-b border-amber-500/15">
                  {hg.headers.map((header) => (
                    <th key={header.id} className="px-2 py-2 font-semibold">
                      <button
                        type="button"
                        onClick={header.column.getToggleSortingHandler()}
                        className="flex items-center gap-0.5 hover:text-amber-300 cursor-pointer"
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
              {roadTable.getRowModel().rows.length === 0 ? (
                <tr>
                  <td colSpan={4} className="px-3 py-6 text-center text-[11px] text-slate-500">
                    {tableEdges.length === 0
                      ? onlyProblemRoads
                        ? 'Şu anda yoğun veya kilitli yol yok'
                        : 'Trafik ağı yükleniyor...'
                      : 'Eşleşen cadde bulunamadı'}
                  </td>
                </tr>
              ) : (
                roadTable.getRowModel().rows.map((row) => {
                  const selected = row.original.id === selectedEdgeId;
                  return (
                    <tr
                      key={row.id}
                      onClick={() => handleFlyToEdge(row.original)}
                      className={cn(
                        'cursor-pointer transition-colors',
                        selected ? 'bg-amber-500/20 text-white' : 'hover:bg-slate-800/55',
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

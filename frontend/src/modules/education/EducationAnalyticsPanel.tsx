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
  ArrowRight,
  ArrowUpDown,
  BookmarkPlus,
  BookOpen,
  Building2,
  Bus,
  Check,
  Crosshair,
  GraduationCap,
  MapPin,
  PlusCircle,
  RotateCcw,
  School,
  Search,
  Sparkles,
} from 'lucide-react';
import { createScenario } from '../../lib/api';
import { getDistrictNameTr } from '../../lib/districts';
import { cn, formatCompact, formatNumber } from '../../lib/utils';
import { useCommandStore } from '../../store/useCommandStore';
import { EChartBox } from '../../components/charts/EChartBox';
import {
  DistrictFilterSelect,
  findDistrictCenterInCache,
} from '../../components/hud/DistrictFilterSelect';
import { EducationCore3D } from './EducationCore3D';
import { buildMergedEducationFacilities } from './educationLayers';
import { useEducationStore } from './useEducationStore';
import { useEducationNetworkQuery, useEducationSimMutations } from './useEducationData';
import {
  EDUCATION_DEFICIT_PRESETS,
  EDUCATION_PILOT_SLUGS,
  EDUCATION_STATUS_META,
  getClassSizeColorHex,
  getEducationDistrictLabelTr,
  getEducationTypeLabelTr,
  getFacilityColorMeta,
  isFiniteCoord,
  PLACEMENT_TYPE_META,
  RUSH_HOUR_META,
  safeFixed,
  safeNum,
} from './utils';
import type {
  EducationFacility,
  PlacedEducationFacility,
  PlacementFacilityType,
  ReliefArc,
  RushHourMode,
} from './types';

const PLACEMENT_TYPES: PlacementFacilityType[] = [
  'primary_school',
  'high_school',
  'library',
];

const RUSH_MODES: RushHourMode[] = [
  'normal',
  'morning_dropoff',
  'afternoon_pickup',
];

export function EducationAnalyticsPanel() {
  const queryClient = useQueryClient();
  const activeCitySlug = useCommandStore((s) => s.activeCitySlug);
  const selectedDistrictSlug = useCommandStore((s) => s.selectedDistrictSlug);
  const selectDistrict = useCommandStore((s) => s.selectDistrict);
  const flyToTarget = useCommandStore((s) => s.flyToTarget);
  const setScenariosDrawerOpen = useCommandStore((s) => s.setScenariosDrawerOpen);
  const setSimState = useCommandStore((s) => s.setSimState);

  const selectedFacilityId = useEducationStore((s) => s.selectedFacilityId);
  const selectFacility = useEducationStore((s) => s.selectFacility);
  const placementMode = useEducationStore((s) => s.placementMode);
  const togglePlacementMode = useEducationStore((s) => s.togglePlacementMode);
  const setPlacementMode = useEducationStore((s) => s.setPlacementMode);
  const placementType = useEducationStore((s) => s.placementType);
  const setPlacementType = useEducationStore((s) => s.setPlacementType);
  const showCoverageRings = useEducationStore((s) => s.showCoverageRings);
  const toggleShowCoverageRings = useEducationStore((s) => s.toggleShowCoverageRings);
  const showShuttleZones = useEducationStore((s) => s.showShuttleZones);
  const toggleShowShuttleZones = useEducationStore((s) => s.toggleShowShuttleZones);
  const isMutating = useEducationStore((s) => s.isMutating);

  const { data: network } = useEducationNetworkQuery(true, 'all');
  const { placeMutation, rushHourMutation, resetMutation } = useEducationSimMutations();

  const [districtFilter, setDistrictFilter] = useState<string>(
    () => selectedDistrictSlug ?? 'all',
  );
  const [tableSearch, setTableSearch] = useState('');
  const [onlyOverloadedRows, setOnlyOverloadedRows] = useState(false);
  const [sorting, setSorting] = useState<SortingState>([
    { id: 'occupancy_pct', desc: true },
  ]);
  const [savedToast, setSavedToast] = useState(false);

  useEffect(() => {
    setDistrictFilter(selectedDistrictSlug ?? 'all');
  }, [selectedDistrictSlug]);

  const handleDistrictFilterChange = (slug: string) => {
    setDistrictFilter(slug);
    if (slug === 'all' || slug === 'citywide') {
      selectDistrict(null);
    } else {
      const center = findDistrictCenterInCache(queryClient, activeCitySlug, slug);
      selectDistrict(slug, getDistrictNameTr(slug), center);
    }
  };

  const summary = network?.summary;
  const rushHourMode: RushHourMode = network?.rush_hour_mode ?? 'normal';
  const placedFacilities = network?.placed_facilities ?? [];
  const reliefArcs = network?.relief_arcs ?? [];
  const rawDistrictStats = network?.district_stats as unknown;
  const districtStats = useMemo(() => {
    const arr = Array.isArray(rawDistrictStats)
      ? rawDistrictStats
      : rawDistrictStats && typeof rawDistrictStats === 'object'
        ? Object.values(rawDistrictStats as Record<string, unknown>)
        : [];
    return arr.map((item) => {
      const rec = item as Record<string, unknown>;
      return {
        district_slug: String(rec.district_slug ?? ''),
        name: String(rec.name ?? rec.district_name ?? rec.district_slug ?? 'İlçe'),
        schools_count: safeNum(rec.schools_count, 0),
        libraries_count: safeNum(rec.libraries_count, 0),
        avg_class_size: safeNum(rec.avg_class_size, 0),
        occupancy_pct: safeNum(rec.occupancy_pct, 0),
        deficit_score: safeNum(rec.deficit_score, 0),
      };
    });
  }, [rawDistrictStats]);

  const { facilities: mergedFacilities } = useMemo(
    () => buildMergedEducationFacilities(network),
    [network],
  );

  const availableDistricts = useMemo(() => {
    const slugs = new Set<string>();
    for (const f of mergedFacilities) {
      if (f.district_slug) slugs.add(f.district_slug);
    }
    return Array.from(slugs);
  }, [mergedFacilities]);

  const hasAnySimulation =
    placedFacilities.length > 0 ||
    reliefArcs.length > 0 ||
    rushHourMode !== 'normal';

  const safeFlyTo = (lng: number, lat: number, zoom = 14.4) => {
    if (!isFiniteCoord(lng, lat)) return;
    flyToTarget({
      lng,
      lat,
      zoom,
      pitch: 54,
      bearing: 14,
      duration: 1050,
      presetId: 'custom',
    });
  };

  // Save current education scenario to /api/v1/scenarios
  const saveScenarioMutation = useMutation({
    mutationFn: () => {
      const stamp = new Date().toLocaleTimeString('tr-TR', {
        hour: '2-digit',
        minute: '2-digit',
      });
      return createScenario({
        name: `Eğitim & Planlama Senaryosu (${stamp})`,
        description: `Ort. ${safeFixed(summary?.avg_students_per_classroom, 1)} öğr/derslik, ${safeNum(summary?.placed_facilities_count, placedFacilities.length)} yeni tesis, ${formatNumber(safeNum(summary?.total_relieved_students, 0))} rahatlatılan öğrenci, mod: ${RUSH_HOUR_META[rushHourMode]?.label ?? rushHourMode}`,
        domain: 'education',
        parameters: {
          avg_students_per_classroom: safeNum(summary?.avg_students_per_classroom, 0),
          overloaded_schools_count: safeNum(summary?.overloaded_schools_count, 0),
          placed_facilities: placedFacilities.map((p) => ({
            id: p.id,
            name: p.name,
            facility_type: p.facility_type,
            lng: p.lng,
            lat: p.lat,
          })),
          total_relieved_students: safeNum(summary?.total_relieved_students, 0),
          rush_hour_mode: rushHourMode,
        },
      });
    },
    onSuccess: (created) => {
      queryClient.invalidateQueries({ queryKey: ['scenarios'] });
      setSimState({
        active: true,
        scenario_id: created.id,
        scenario_name: created.name,
        domain: 'education',
        updated_at: new Date().toISOString(),
      });
      setSavedToast(true);
      window.setTimeout(() => setSavedToast(false), 3000);
    },
  });

  const handleSelectFacility = (f: EducationFacility) => {
    setScenariosDrawerOpen(false);
    selectFacility(f.id);
    safeFlyTo(f.lng, f.lat, 14.8);
  };

  const handleSelectPlaced = (p: PlacedEducationFacility) => {
    setScenariosDrawerOpen(false);
    selectFacility(p.id);
    safeFlyTo(p.lng, p.lat, 14.5);
  };

  const handleFlyToReliefArc = (arc: ReliefArc) => {
    setScenariosDrawerOpen(false);
    if (isFiniteCoord(arc.from_lng, arc.from_lat) && isFiniteCoord(arc.to_lng, arc.to_lat)) {
      safeFlyTo((arc.from_lng + arc.to_lng) / 2, (arc.from_lat + arc.to_lat) / 2, 14.0);
    }
    selectFacility(arc.to_placed_id);
  };

  const handlePresetPlace = (preset: (typeof EDUCATION_DEFICIT_PRESETS)[number]) => {
    setScenariosDrawerOpen(false);
    setPlacementMode(false);
    const meta = PLACEMENT_TYPE_META[placementType];
    safeFlyTo(preset.lng, preset.lat, 14.2);
    placeMutation.mutate({
      lng: preset.lng,
      lat: preset.lat,
      facility_type: placementType,
      name: `${preset.default_name_prefix} ${meta.newLabel}`,
      capacity: meta.defaultCapacity,
      district: 'all',
    });
  };

  // ECharts: İlçe Derslik Yoğunluğu & Kapasite Grafiği
  const districtChartOption = useMemo<EChartsCoreOption>(() => {
    const sortedStats = [...districtStats]
      .sort((a, b) => safeNum(b.avg_class_size, 0) - safeNum(a.avg_class_size, 0))
      .slice(0, 8);

    const shortName = (name: string) =>
      name.length > 10 ? `${name.slice(0, 9)}…` : name;

    return {
      backgroundColor: 'transparent',
      animationDuration: 400,
      legend: {
        top: 0,
        right: 4,
        itemWidth: 10,
        itemHeight: 6,
        textStyle: { color: '#cbd5e1', fontSize: 9.5, fontFamily: 'Inter, sans-serif' },
        data: ['Sınıf Mevcudu', 'Doluluk (%)'],
      },
      grid: {
        top: 26,
        right: 34,
        bottom: 24,
        left: 34,
      },
      tooltip: {
        trigger: 'axis',
        axisPointer: { type: 'shadow' },
        backgroundColor: 'rgba(5, 13, 29, 0.95)',
        borderColor: 'rgba(99, 102, 241, 0.45)',
        borderWidth: 1,
        textStyle: { color: '#e2e8f0', fontSize: 11 },
        formatter: (params: unknown) => {
          const arr = Array.isArray(params) ? params : [params];
          const first = arr[0] as { dataIndex?: number };
          const stat =
            first?.dataIndex !== undefined ? sortedStats[first.dataIndex] : undefined;
          if (!stat) return '';
          const cHex = getClassSizeColorHex(stat.avg_class_size);
          return `
            <div style="font-family:Inter,sans-serif">
              <div style="font-weight:700;color:#f8fafc;margin-bottom:3px">${stat.name}</div>
              <div>Ort. Sınıf Mevcudu: <b style="color:${cHex}">${safeFixed(stat.avg_class_size, 1)} öğr</b></div>
              <div>Doluluk Oranı: <b style="color:#a5b4fc">%${safeFixed(stat.occupancy_pct, 1)}</b></div>
              <div>Okul / Kütüphane: <b>${formatNumber(safeNum(stat.schools_count, 0))} / ${formatNumber(safeNum(stat.libraries_count, 0))}</b></div>
              <div>Açık Skoru: <b style="color:#fbbf24">${safeFixed(stat.deficit_score, 1)}</b></div>
            </div>
          `;
        },
      },
      xAxis: {
        type: 'category',
        data: sortedStats.map((d) => shortName(d.name || getEducationDistrictLabelTr(d.district_slug))),
        axisLine: { lineStyle: { color: 'rgba(148, 163, 184, 0.2)' } },
        axisTick: { show: false },
        axisLabel: {
          color: '#cbd5e1',
          fontSize: 9,
          interval: 0,
          rotate: sortedStats.length > 5 ? 18 : 0,
          fontFamily: 'Inter, sans-serif',
        },
      },
      yAxis: [
        {
          type: 'value',
          min: 0,
          max: 48,
          splitNumber: 3,
          axisLine: { show: false },
          axisTick: { show: false },
          splitLine: { lineStyle: { color: 'rgba(99, 102, 241, 0.1)', type: 'dashed' } },
          axisLabel: {
            color: '#64748b',
            fontSize: 9,
            fontFamily: 'JetBrains Mono, monospace',
          },
        },
        {
          type: 'value',
          min: 0,
          max: 120,
          splitNumber: 3,
          axisLine: { show: false },
          axisTick: { show: false },
          splitLine: { show: false },
          axisLabel: {
            color: '#64748b',
            fontSize: 9,
            fontFamily: 'JetBrains Mono, monospace',
            formatter: '%{value}',
          },
        },
      ],
      series: [
        {
          name: 'Sınıf Mevcudu',
          type: 'bar',
          barMaxWidth: 14,
          yAxisIndex: 0,
          data: sortedStats.map((d) => ({
            value: Number(safeFixed(d.avg_class_size, 1)),
            itemStyle: {
              color: getClassSizeColorHex(d.avg_class_size),
              borderRadius: [3, 3, 0, 0],
            },
          })),
        },
        {
          name: 'Doluluk (%)',
          type: 'line',
          yAxisIndex: 1,
          smooth: 0.35,
          symbolSize: 5,
          data: sortedStats.map((d) => Number(safeFixed(d.occupancy_pct, 1))),
          lineStyle: {
            width: 2,
            color: '#34d399',
          },
          itemStyle: {
            color: '#34d399',
          },
        },
      ],
    };
  }, [districtStats]);

  // TanStack Eğitim Kurumları Tablosu (filtered by full 39-district selector)
  const tableData = useMemo(() => {
    const byDistrict = mergedFacilities.filter((f) => {
      if (districtFilter === 'all') return true;
      if (districtFilter === 'citywide') return !EDUCATION_PILOT_SLUGS.has(f.district_slug);
      return f.district_slug === districtFilter;
    });
    if (!onlyOverloadedRows) return byDistrict;
    return byDistrict.filter(
      (f) => f.status === 'overloaded' || f.status === 'crowded' || f.is_planned,
    );
  }, [mergedFacilities, districtFilter, onlyOverloadedRows]);

  const columns = useMemo<ColumnDef<EducationFacility>[]>(
    () => [
      {
        accessorKey: 'name',
        header: 'Kurum',
        cell: ({ row }) => {
          const f = row.original;
          const colorMeta = getFacilityColorMeta(f);
          return (
            <div className="min-w-0 max-w-[132px]">
              <div className="flex items-center gap-1">
                <span
                  className="h-1.5 w-1.5 shrink-0 rounded-full"
                  style={{ backgroundColor: colorMeta.hex }}
                />
                <span className="truncate font-medium text-slate-200">{f.name}</span>
              </div>
              <div className="truncate text-[9px] text-slate-400">
                {getEducationTypeLabelTr(f.facility_type)} •{' '}
                {getEducationDistrictLabelTr(f.district_slug)}
              </div>
            </div>
          );
        },
      },
      {
        accessorKey: 'students_per_classroom',
        header: 'Sınıf',
        cell: ({ row }) => {
          const val = safeNum(row.original.students_per_classroom, 0);
          return (
            <span className="font-mono text-[10px] text-indigo-200 tabular-nums">
              {val > 0 ? safeFixed(val, 1) : '—'}
            </span>
          );
        },
      },
      {
        accessorKey: 'occupancy_pct',
        header: 'Doluluk',
        cell: ({ row }) => {
          const pct = Math.round(safeNum(row.original.occupancy_pct, 0));
          const colorMeta = getFacilityColorMeta(row.original);
          return (
            <span
              className="font-mono text-[10px] font-semibold tabular-nums"
              style={{ color: colorMeta.hex }}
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
          const f = row.original;
          if (f.is_planned) {
            return (
              <span className="inline-block rounded border border-emerald-400/55 bg-emerald-500/20 px-1 py-0.5 text-[8.5px] font-bold text-emerald-200">
                YENİ
              </span>
            );
          }
          const meta = EDUCATION_STATUS_META[f.status] ?? EDUCATION_STATUS_META.optimal;
          return (
            <span
              className={cn(
                'inline-block rounded border px-1 py-0.5 text-[8.5px] font-semibold',
                meta.badgeClass,
              )}
            >
              {meta.shortTag}
            </span>
          );
        },
      },
    ],
    [],
  );

  const table = useReactTable({
    data: tableData,
    columns,
    state: {
      sorting,
      globalFilter: tableSearch,
    },
    onSortingChange: setSorting,
    onGlobalFilterChange: setTableSearch,
    globalFilterFn: (row, _columnId, filterValue) => {
      const q = String(filterValue).toLowerCase().trim();
      if (!q) return true;
      const f = row.original;
      return (
        f.name.toLowerCase().includes(q) ||
        f.neighborhood.toLowerCase().includes(q) ||
        f.district_slug.toLowerCase().includes(q) ||
        getEducationDistrictLabelTr(f.district_slug).toLowerCase().includes(q) ||
        getEducationTypeLabelTr(f.facility_type).toLowerCase().includes(q)
      );
    },
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
    getFilteredRowModel: getFilteredRowModel(),
  });

  const avgClassSize = safeNum(summary?.avg_students_per_classroom, 0);
  const overloadedCount = safeNum(summary?.overloaded_schools_count, 0);
  const activeShuttles = safeNum(summary?.active_shuttle_buses, 0);
  const totalRelieved = safeNum(summary?.total_relieved_students, 0);
  const schoolZoneCongestion = safeNum(summary?.school_zone_congestion_added_pct, 0);

  return (
    <div className="space-y-3">
      {/* 1. 3D Interactive Eğitim & Kampüs Çekirdeği */}
      <EducationCore3D summary={summary} rushHourMode={rushHourMode} />

      {/* 2. Eğitim Kapasitesi & Planlama Raporu Card */}
      <div
        className={cn(
          'rounded-xl border p-3 transition-all',
          placedFacilities.length > 0
            ? 'border-emerald-400/50 bg-gradient-to-br from-emerald-950/50 via-[#0a1428]/92 to-indigo-950/45 shadow-[0_0_22px_rgba(16,185,129,0.18)]'
            : rushHourMode !== 'normal'
              ? 'border-amber-400/50 bg-gradient-to-br from-amber-950/45 via-[#0b1326]/92 to-indigo-950/40 shadow-[0_0_20px_rgba(245,158,11,0.16)]'
              : 'hud-card',
        )}
      >
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-1.5">
            <School className="h-4 w-4 text-indigo-400" />
            <h3 className="text-xs font-bold tracking-wide text-slate-100">
              Eğitim Kapasitesi & Planlama Raporu
            </h3>
          </div>
          <span
            className={cn(
              'shrink-0 rounded-md border px-1.5 py-0.5 font-mono text-[10px] font-semibold',
              placedFacilities.length > 0
                ? 'border-emerald-400/55 bg-emerald-500/20 text-emerald-200'
                : 'border-indigo-400/40 bg-indigo-500/18 text-indigo-200',
            )}
          >
            {placedFacilities.length > 0
              ? `+${placedFacilities.length} YENİ`
              : `${safeNum(summary?.total_facilities, mergedFacilities.length)} KURUM`}
          </span>
        </div>

        {/* 4 Summary KPIs */}
        <div className="mt-2.5 grid grid-cols-2 gap-1.5">
          <div className="rounded-lg border border-slate-800/80 bg-slate-950/65 px-2.5 py-1.5">
            <div className="text-[9px] text-slate-400">Ort. Derslik Yoğunluğu</div>
            <div
              className="font-mono text-xs font-bold tabular-nums"
              style={{ color: getClassSizeColorHex(avgClassSize, placedFacilities.length) }}
            >
              {safeFixed(avgClassSize, 1)}{' '}
              <span className="text-[9px] font-normal text-slate-400">öğr/derslik</span>
            </div>
          </div>

          <div className="rounded-lg border border-slate-800/80 bg-slate-950/65 px-2.5 py-1.5">
            <div className="text-[9px] text-slate-400">Aşırı Yoğun Okul</div>
            <div
              className={cn(
                'font-mono text-xs font-bold tabular-nums',
                overloadedCount > 0 ? 'text-rose-300' : 'text-emerald-300',
              )}
            >
              {formatNumber(overloadedCount)}{' '}
              <span className="text-[9px] font-normal text-slate-400">
                / {formatNumber(safeNum(summary?.schools_count, 0))}
              </span>
            </div>
          </div>

          <div className="rounded-lg border border-slate-800/80 bg-slate-950/65 px-2.5 py-1.5">
            <div className="text-[9px] text-slate-400">Aktif Okul Servisi</div>
            <div className="font-mono text-xs font-bold text-amber-300 tabular-nums">
              {formatNumber(activeShuttles)}{' '}
              <span className="text-[9px] font-normal text-slate-400">araç</span>
            </div>
          </div>

          <div className="rounded-lg border border-slate-800/80 bg-slate-950/65 px-2.5 py-1.5">
            <div className="text-[9px] text-slate-400">Rahatlatılan Öğrenci</div>
            <div
              className={cn(
                'font-mono text-xs font-bold tabular-nums',
                totalRelieved > 0 ? 'text-emerald-300' : 'text-slate-300',
              )}
            >
              {formatNumber(totalRelieved)}{' '}
              <span className="text-[9px] font-normal text-slate-400">öğrenci</span>
            </div>
          </div>
        </div>

        {/* Yeni Okul / Kütüphane Yerleştirme Aracı */}
        <div className="mt-3 space-y-2 border-t border-indigo-500/20 pt-2.5">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-wider text-indigo-200">
              <PlusCircle className="h-3.5 w-3.5 text-emerald-400" />
              <span>Yeni Okul / Kütüphane Yerleştirme Aracı</span>
            </div>
          </div>

          {/* Type Selector (İlkokul, Lise, Kütüphane) */}
          <div className="grid grid-cols-3 gap-1">
            {PLACEMENT_TYPES.map((typeKey) => {
              const meta = PLACEMENT_TYPE_META[typeKey];
              const active = placementType === typeKey;
              return (
                <button
                  key={typeKey}
                  type="button"
                  onClick={() => setPlacementType(typeKey)}
                  className={cn(
                    'flex items-center justify-center gap-1 rounded-lg border px-2 py-1.5 text-[10.5px] font-semibold transition cursor-pointer',
                    active
                      ? 'border-indigo-400/70 bg-indigo-500/28 text-indigo-50 shadow-[0_0_12px_rgba(99,102,241,0.3)]'
                      : 'border-slate-800 bg-slate-950/65 text-slate-400 hover:border-indigo-500/35 hover:text-slate-200',
                  )}
                >
                  {typeKey === 'library' ? (
                    <BookOpen className="h-3 w-3 shrink-0 text-teal-300" />
                  ) : (
                    <GraduationCap className="h-3 w-3 shrink-0 text-indigo-300" />
                  )}
                  <span>{meta.label}</span>
                </button>
              );
            })}
          </div>

          {/* Map Crosshair Placement Button */}
          <button
            type="button"
            onClick={togglePlacementMode}
            className={cn(
              'flex w-full items-center justify-center gap-1.5 rounded-xl border px-3 py-2 text-[11px] font-semibold transition cursor-pointer',
              placementMode
                ? 'border-emerald-300/80 bg-emerald-500/28 text-emerald-50 shadow-[0_0_16px_rgba(16,185,129,0.4)]'
                : 'border-emerald-400/50 bg-emerald-500/16 text-emerald-100 hover:bg-emerald-500/26',
            )}
          >
            <Crosshair className={cn('h-3.5 w-3.5', placementMode && 'animate-pulse')} />
            <span>
              {placementMode
                ? `Yerleştirme Aktif (${PLACEMENT_TYPE_META[placementType].newLabel}) — Haritaya Tıklayın`
                : `Haritadan Yerleştir (${PLACEMENT_TYPE_META[placementType].newLabel})`}
            </span>
          </button>

          {/* 1-Click Deficit Presets (clean 2-line non-truncated labels) */}
          <div>
            <div className="mb-1 text-[9.5px] font-semibold uppercase tracking-wider text-slate-400">
              Hızlı Açık Bölgesi Önerileri
            </div>
            <div className="grid grid-cols-3 gap-1">
              {EDUCATION_DEFICIT_PRESETS.map((preset) => (
                <button
                  key={preset.id}
                  type="button"
                  disabled={isMutating}
                  onClick={() => handlePresetPlace(preset)}
                  title={`${preset.label} bölgesine ${PLACEMENT_TYPE_META[placementType].newLabel} yerleştir`}
                  className="flex flex-col items-center justify-center rounded-lg border border-slate-800 bg-slate-950/75 px-1.5 py-1.5 text-center transition hover:border-emerald-400/55 hover:bg-emerald-500/15 hover:text-emerald-100 disabled:opacity-50 cursor-pointer"
                >
                  <span className="inline-flex items-center gap-0.5 whitespace-nowrap text-[10px] font-semibold text-slate-100">
                    <MapPin className="h-2.5 w-2.5 shrink-0 text-emerald-400" />
                    {preset.neighborhood}
                  </span>
                  <span className="mt-0.5 whitespace-nowrap text-[8.5px] text-slate-400">
                    {getEducationDistrictLabelTr(preset.district_slug)}
                  </span>
                </button>
              ))}
            </div>
          </div>
        </div>

        {/* Active Planlanan Yeni Tesisler */}
        {placedFacilities.length > 0 && (
          <div className="mt-3 space-y-1.5 border-t border-emerald-500/25 pt-2.5">
            <div className="flex items-center justify-between text-[10px] font-semibold uppercase tracking-wider text-emerald-200">
              <span className="flex items-center gap-1">
                <Sparkles className="h-3.5 w-3.5 text-emerald-400" />
                Planlanan Yeni Tesisler
              </span>
              <span className="font-mono tabular-nums">{placedFacilities.length} tesis</span>
            </div>
            <div className="hud-scroll max-h-[132px] space-y-1.5 overflow-y-auto pr-0.5">
              {placedFacilities.map((p) => (
                <button
                  key={p.id}
                  type="button"
                  onClick={() => handleSelectPlaced(p)}
                  className={cn(
                    'w-full rounded-lg border px-2.5 py-1.5 text-left transition cursor-pointer',
                    selectedFacilityId === p.id
                      ? 'border-emerald-300/80 bg-emerald-500/22'
                      : 'border-emerald-400/35 bg-emerald-950/38 hover:border-emerald-300/65',
                  )}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="truncate text-[11px] font-semibold text-emerald-100">
                      {p.name}
                    </span>
                    <span className="shrink-0 rounded bg-emerald-500/25 px-1.5 py-0.5 font-mono text-[9px] font-bold text-emerald-200">
                      {getEducationTypeLabelTr(p.facility_type)}
                    </span>
                  </div>
                  <div className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-0.5 font-mono text-[9.5px] text-slate-300 tabular-nums">
                    <span>
                      Nüfus: <strong className="text-emerald-200">{formatCompact(safeNum(p.covered_population, 0))}</strong>
                    </span>
                    <span>•</span>
                    <span>
                      <strong className="text-indigo-200">{formatNumber(safeNum(p.relieved_schools_count, 0))}</strong> okul rahatladı
                    </span>
                    <span>•</span>
                    <span className="text-emerald-300">
                      -{safeFixed(p.avg_class_size_drop, 1)} öğr/snf
                    </span>
                  </div>
                </button>
              ))}
            </div>
          </div>
        )}

        {/* Active Yoğunluk Rahatlama Arkları */}
        {reliefArcs.length > 0 && (
          <div className="mt-3 space-y-1.5 border-t border-indigo-500/25 pt-2.5">
            <div className="flex items-center justify-between text-[10px] font-semibold uppercase tracking-wider text-indigo-200">
              <span>Yoğunluk Rahatlama Arkları</span>
              <span className="font-mono tabular-nums">{reliefArcs.length} aktarım</span>
            </div>
            <div className="hud-scroll max-h-[124px] space-y-1.5 overflow-y-auto pr-0.5">
              {reliefArcs.map((arc, idx) => (
                <button
                  key={arc.id ?? `${arc.from_school_id}-${arc.to_placed_id}-${idx}`}
                  type="button"
                  onClick={() => handleFlyToReliefArc(arc)}
                  className="w-full rounded-lg border border-indigo-400/35 bg-slate-950/65 px-2.5 py-1.5 text-left transition hover:border-emerald-400/60 cursor-pointer"
                >
                  <div className="flex items-center justify-between gap-2 text-[10px]">
                    <span className="font-mono font-bold text-emerald-300 tabular-nums">
                      -{formatNumber(safeNum(arc.relieved_students, 0))} öğrenci
                    </span>
                    {typeof arc.old_class_size === 'number' &&
                      typeof arc.new_class_size === 'number' && (
                        <span className="rounded bg-indigo-500/20 px-1.5 py-0.5 font-mono text-[9px] font-semibold text-indigo-200 tabular-nums">
                          {safeFixed(arc.old_class_size, 1)} → {safeFixed(arc.new_class_size, 1)} /snf
                        </span>
                      )}
                  </div>
                  <div className="mt-1 flex items-center gap-1 text-[10px] text-slate-200">
                    <span className="truncate font-medium text-rose-200">{arc.from_name}</span>
                    <ArrowRight className="h-3 w-3 shrink-0 text-emerald-400" />
                    <span className="truncate font-semibold text-emerald-200">
                      {arc.to_name}
                    </span>
                  </div>
                </button>
              ))}
            </div>
          </div>
        )}

        {/* Reset & Save Scenario Buttons */}
        <div className="mt-3 grid grid-cols-2 gap-2">
          <button
            type="button"
            disabled={isMutating || !hasAnySimulation}
            onClick={() => {
              setPlacementMode(false);
              resetMutation.mutate('all');
            }}
            className="flex items-center justify-center gap-1.5 rounded-lg border border-cyan-400/40 bg-cyan-500/18 px-2.5 py-1.5 text-[11px] font-semibold text-cyan-100 transition hover:bg-cyan-500/30 disabled:opacity-45 cursor-pointer"
          >
            <RotateCcw className="h-3.5 w-3.5" />
            <span>Tümünü Sıfırla</span>
          </button>

          <button
            type="button"
            disabled={saveScenarioMutation.isPending}
            onClick={() => saveScenarioMutation.mutate()}
            className="flex items-center justify-center gap-1.5 rounded-lg border border-indigo-400/50 bg-indigo-500/20 px-2.5 py-1.5 text-[11px] font-semibold text-indigo-100 transition hover:bg-indigo-500/32 disabled:opacity-50 cursor-pointer"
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

      {/* 3. Okul Giriş-Çıkış Servis Trafiği Modu */}
      <div className="hud-card rounded-xl p-3">
        <div className="flex items-center justify-between gap-2">
          <div className="flex min-w-0 items-center gap-1.5">
            <Bus className="h-3.5 w-3.5 shrink-0 text-amber-400" />
            <h3 className="truncate text-xs font-semibold text-slate-100">
              Okul Servis Trafiği Modu
            </h3>
          </div>
          <div className="flex shrink-0 items-center gap-1">
            <button
              type="button"
              onClick={toggleShowCoverageRings}
              className={cn(
                'shrink-0 whitespace-nowrap rounded border px-1.5 py-0.5 text-[9.5px] font-semibold transition cursor-pointer',
                showCoverageRings
                  ? 'border-emerald-400/50 bg-emerald-500/20 text-emerald-200'
                  : 'border-slate-700 bg-slate-900 text-slate-500',
              )}
            >
              Kapsama
            </button>
            <button
              type="button"
              onClick={toggleShowShuttleZones}
              className={cn(
                'shrink-0 whitespace-nowrap rounded border px-1.5 py-0.5 text-[9.5px] font-semibold transition cursor-pointer',
                showShuttleZones
                  ? 'border-amber-400/55 bg-amber-500/20 text-amber-200'
                  : 'border-slate-700 bg-slate-900 text-slate-500',
              )}
            >
              Servis Zonu
            </button>
          </div>
        </div>

        {/* 3 Crisp Toggle Pills */}
        <div className="mt-2.5 grid grid-cols-3 gap-1">
          {RUSH_MODES.map((mode) => {
            const meta = RUSH_HOUR_META[mode];
            const active = rushHourMode === mode;
            return (
              <button
                key={mode}
                type="button"
                disabled={isMutating}
                title={meta.label}
                onClick={() => rushHourMutation.mutate({ mode, district: 'all' })}
                className={cn(
                  'whitespace-nowrap rounded-lg border px-1.5 py-1.5 text-center text-[10px] font-semibold transition disabled:opacity-50 cursor-pointer',
                  active
                    ? mode === 'normal'
                      ? 'border-indigo-400/65 bg-indigo-500/25 text-indigo-100 shadow-[0_0_12px_rgba(99,102,241,0.28)]'
                      : 'border-amber-400/70 bg-amber-500/25 text-amber-100 shadow-[0_0_12px_rgba(245,158,11,0.32)]'
                    : 'border-slate-800 bg-slate-950/65 text-slate-400 hover:border-amber-500/35 hover:text-slate-200',
                )}
              >
                {meta.shortLabel}
              </button>
            );
          })}
        </div>

        {/* Live Shuttle Bus & School-Zone Congestion Impact */}
        <div className="mt-2.5 grid grid-cols-2 gap-1.5">
          <div className="rounded-lg border border-slate-800/80 bg-slate-950/65 px-2.5 py-1.5">
            <div className="text-[9px] text-slate-400">Aktif Servis Aracı</div>
            <div className="font-mono text-xs font-bold text-amber-300 tabular-nums">
              {formatNumber(activeShuttles)}{' '}
              <span className="text-[9px] font-normal text-slate-400">servis</span>
            </div>
          </div>

          <div className="rounded-lg border border-slate-800/80 bg-slate-950/65 px-2.5 py-1.5">
            <div className="text-[9px] text-slate-400">Okul Çevresi Trafik Etkisi</div>
            <div
              className={cn(
                'font-mono text-xs font-bold tabular-nums',
                schoolZoneCongestion > 0 ? 'text-orange-300' : 'text-emerald-300',
              )}
            >
              +{safeFixed(schoolZoneCongestion, 1)}%{' '}
              <span className="text-[9px] font-normal text-slate-400">yoğunluk</span>
            </div>
          </div>
        </div>
      </div>

      {/* 4. ECharts İlçe Derslik Yoğunluğu & Kapasite Grafiği */}
      <div className="hud-card rounded-xl p-3">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-1.5">
            <GraduationCap className="h-3.5 w-3.5 text-indigo-400" />
            <div>
              <h3 className="text-xs font-semibold text-slate-100">
                İlçe Derslik Yoğunluğu & Kapasite Grafiği
              </h3>
              <p className="text-[10px] text-slate-400">
                İlçelere göre ortalama sınıf mevcudu ve doluluk oranı
              </p>
            </div>
          </div>
        </div>
        <div className="mt-2 h-[196px] w-full">
          <EChartBox option={districtChartOption} />
        </div>
      </div>

      {/* 5. TanStack Eğitim Kurumları Tablosu */}
      <div className="hud-card rounded-xl p-3">
        <div className="flex items-center justify-between gap-2">
          <div className="flex min-w-0 items-center gap-1.5">
            <Building2 className="h-3.5 w-3.5 shrink-0 text-indigo-400" />
            <h3 className="truncate text-xs font-semibold text-slate-100">
              Eğitim Kurumları Tablosu
            </h3>
          </div>
          <div className="flex shrink-0 items-center gap-1.5">
            <span className="font-mono text-[10px] text-indigo-300 tabular-nums">
              {tableData.length} kurum
            </span>
            <button
              type="button"
              onClick={() => setOnlyOverloadedRows((v) => !v)}
              className={cn(
                'whitespace-nowrap rounded-md border px-1.5 py-0.5 text-[9.5px] font-semibold transition cursor-pointer',
                onlyOverloadedRows
                  ? 'border-rose-400/55 bg-rose-500/20 text-rose-200'
                  : 'border-slate-700 bg-slate-900/80 text-slate-400 hover:text-slate-200',
              )}
            >
              {onlyOverloadedRows ? 'Yoğun / Yeni' : 'Tümü'}
            </button>
          </div>
        </div>

        {/* Full 39-District Filter Pills + Dropdown */}
        <div className="mt-2">
          <DistrictFilterSelect
            value={districtFilter}
            onChange={handleDistrictFilterChange}
            availableDistricts={availableDistricts}
            includeCitywide
            accentClass="border-indigo-400/55 bg-indigo-500/20 text-indigo-100"
          />
        </div>

        <div className="relative mt-2">
          <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-500" />
          <input
            type="text"
            value={tableSearch}
            onChange={(e) => setTableSearch(e.target.value)}
            placeholder="Okul, kütüphane veya ilçe ara..."
            className="w-full rounded-lg border border-indigo-500/25 bg-slate-950/75 py-1.5 pl-8 pr-2.5 text-[11px] text-slate-100 placeholder:text-slate-500 focus:border-indigo-400/55 focus:outline-none"
          />
        </div>

        <div className="hud-scroll mt-2 max-h-[215px] overflow-auto rounded-lg border border-slate-800/80">
          <table className="w-full border-collapse text-left text-[10.5px]">
            <thead className="sticky top-0 z-10 bg-[#071122] text-[9.5px] uppercase tracking-wider text-slate-400">
              {table.getHeaderGroups().map((hg) => (
                <tr key={hg.id} className="border-b border-slate-800">
                  {hg.headers.map((header) => (
                    <th
                      key={header.id}
                      onClick={header.column.getToggleSortingHandler()}
                      className="cursor-pointer select-none px-2 py-1.5 font-semibold hover:text-indigo-300"
                    >
                      <div className="inline-flex items-center gap-1">
                        {flexRender(
                          header.column.columnDef.header,
                          header.getContext(),
                        )}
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
                  <td colSpan={4} className="py-6 text-center text-[11px] text-slate-500">
                    Eşleşen eğitim kurumu kaydı bulunamadı.
                  </td>
                </tr>
              ) : (
                table.getRowModel().rows.map((row) => {
                  const f = row.original;
                  const isSelected = selectedFacilityId === f.id;
                  return (
                    <tr
                      key={row.id}
                      onClick={() => handleSelectFacility(f)}
                      className={cn(
                        'cursor-pointer transition-colors hover:bg-indigo-500/12',
                        isSelected && 'bg-indigo-500/20',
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
      </div>
    </div>
  );
}

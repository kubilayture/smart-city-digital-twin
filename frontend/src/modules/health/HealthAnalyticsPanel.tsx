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
  Ambulance,
  ArrowRight,
  ArrowUpDown,
  BookmarkPlus,
  Building2,
  Check,
  Crosshair,
  HeartPulse,
  MapPin,
  Radar,
  RotateCcw,
  Search,
  Siren,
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
import { HealthCore3D } from './HealthCore3D';
import { useHealthStore } from './useHealthStore';
import { useHealthNetworkQuery, useHealthSimMutations } from './useHealthData';
import {
  getBandColorMeta,
  getDistrictLabelTr,
  getErOccupancyColorHex,
  getFacilityTypeLabelTr,
  HEALTH_INCIDENT_PRESETS,
  HOSPITAL_STATUS_META,
  isFiniteCoord,
  isHospitalFacility,
  PILOT_SLUGS,
  safeFixed,
  safeNum,
} from './utils';
import type {
  DiversionArc,
  HealthDistrictFilter,
  HealthFacility,
  NearestHospitalItem,
} from './types';

export function HealthAnalyticsPanel() {
  const queryClient = useQueryClient();
  const activeCitySlug = useCommandStore((s) => s.activeCitySlug);
  const selectedDistrictSlug = useCommandStore((s) => s.selectedDistrictSlug);
  const selectDistrict = useCommandStore((s) => s.selectDistrict);
  const flyToTarget = useCommandStore((s) => s.flyToTarget);
  const setScenariosDrawerOpen = useCommandStore((s) => s.setScenariosDrawerOpen);
  const setSimState = useCommandStore((s) => s.setSimState);

  const selectedFacilityId = useHealthStore((s) => s.selectedFacilityId);
  const selectFacility = useHealthStore((s) => s.selectFacility);
  const isochronePinMode = useHealthStore((s) => s.isochronePinMode);
  const toggleIsochronePinMode = useHealthStore((s) => s.toggleIsochronePinMode);
  const setIsochronePinMode = useHealthStore((s) => s.setIsochronePinMode);
  const showIsochrone = useHealthStore((s) => s.showIsochrone);
  const toggleShowIsochrone = useHealthStore((s) => s.toggleShowIsochrone);
  const showDiversionArcs = useHealthStore((s) => s.showDiversionArcs);
  const toggleShowDiversionArcs = useHealthStore((s) => s.toggleShowDiversionArcs);
  const isMutating = useHealthStore((s) => s.isMutating);

  const { data: network } = useHealthNetworkQuery(true, 'all');
  const { isochroneMutation, surgeMutation, resetMutation } = useHealthSimMutations();

  const [hospitalFilter, setHospitalFilter] = useState<HealthDistrictFilter>(
    () => selectedDistrictSlug ?? 'all',
  );
  const [tableSearch, setTableSearch] = useState('');
  const [onlyStressedRows, setOnlyStressedRows] = useState(false);
  const [sorting, setSorting] = useState<SortingState>([
    { id: 'er_occupancy_pct', desc: true },
  ]);
  const [savedToast, setSavedToast] = useState(false);

  useEffect(() => {
    setHospitalFilter(selectedDistrictSlug ?? 'all');
  }, [selectedDistrictSlug]);

  const handleDistrictFilterChange = (slug: string) => {
    setHospitalFilter(slug);
    if (slug === 'all' || slug === 'citywide') {
      selectDistrict(null);
    } else {
      const center = findDistrictCenterInCache(queryClient, activeCitySlug, slug);
      selectDistrict(slug, getDistrictNameTr(slug), center);
    }
  };

  const summary = network?.summary;
  const facilities = network?.facilities ?? [];
  const activeIso = network?.active_isochrone ?? null;
  const diversionArcs = network?.diversion_arcs ?? [];
  const trafficSpeedFactor = safeNum(network?.traffic_speed_factor, 1);

  const hospitals = useMemo(
    () => facilities.filter((f) => isHospitalFacility(f)),
    [facilities],
  );

  const availableDistricts = useMemo(() => {
    const slugs = new Set<string>();
    for (const h of hospitals) {
      if (h.district_slug) slugs.add(h.district_slug);
    }
    return Array.from(slugs);
  }, [hospitals]);

  const divertingHospitals = useMemo(
    () => hospitals.filter((h) => h.status === 'diverting'),
    [hospitals],
  );

  const hasActiveCrisis =
    safeNum(summary?.diverting_hospitals_count, 0) > 0 ||
    safeNum(summary?.active_diversions_count, 0) > 0 ||
    diversionArcs.length > 0;

  const hasAnySimulation =
    hasActiveCrisis ||
    Boolean(activeIso) ||
    hospitals.some((h) => safeNum(h.surge_added_patients, 0) > 0);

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

  // Save current health scenario to /api/v1/scenarios
  const saveScenarioMutation = useMutation({
    mutationFn: () => {
      const stamp = new Date().toLocaleTimeString('tr-TR', {
        hour: '2-digit',
        minute: '2-digit',
      });
      return createScenario({
        name: `Sağlık & 112 Senaryosu (${stamp})`,
        description: `Ort. Acil %${safeFixed(summary?.avg_er_occupancy_pct, 1)}, ${safeNum(summary?.diverting_hospitals_count, 0)} sevk eden hastane, ${formatNumber(safeNum(summary?.total_diverted_patients, 0))} sevk edilen hasta${activeIso ? `, 112: ${activeIso.origin_name}` : ''}`,
        domain: 'health',
        parameters: {
          avg_er_occupancy_pct: safeNum(summary?.avg_er_occupancy_pct, 0),
          free_er_beds: safeNum(summary?.free_er_beds, 0),
          diverting_hospitals: divertingHospitals.map((h) => ({ id: h.id, name: h.name })),
          total_diverted_patients: safeNum(summary?.total_diverted_patients, 0),
          active_isochrone_origin: activeIso
            ? { name: activeIso.origin_name, lng: activeIso.lng, lat: activeIso.lat }
            : null,
        },
      });
    },
    onSuccess: (created) => {
      queryClient.invalidateQueries({ queryKey: ['scenarios'] });
      setSimState({
        active: true,
        scenario_id: created.id,
        scenario_name: created.name,
        domain: 'health',
        updated_at: new Date().toISOString(),
      });
      setSavedToast(true);
      window.setTimeout(() => setSavedToast(false), 3000);
    },
  });

  const handleSelectHospital = (h: HealthFacility) => {
    setScenariosDrawerOpen(false);
    selectFacility(h.id);
    safeFlyTo(h.lng, h.lat, 14.8);
  };

  const handleSelectNearest = (nh: NearestHospitalItem) => {
    setScenariosDrawerOpen(false);
    selectFacility(nh.hospital_id);
    safeFlyTo(nh.lng, nh.lat, 14.8);
  };

  const handleFlyToDiversion = (arc: DiversionArc) => {
    setScenariosDrawerOpen(false);
    if (isFiniteCoord(arc.from_lng, arc.from_lat) && isFiniteCoord(arc.to_lng, arc.to_lat)) {
      safeFlyTo((arc.from_lng + arc.to_lng) / 2, (arc.from_lat + arc.to_lat) / 2, 13.3);
    }
    selectFacility(arc.from_hospital_id);
  };

  const handlePresetIsochrone = (preset: (typeof HEALTH_INCIDENT_PRESETS)[number]) => {
    setScenariosDrawerOpen(false);
    setIsochronePinMode(false);
    safeFlyTo(preset.lng, preset.lat, 13.0);
    isochroneMutation.mutate({
      lng: preset.lng,
      lat: preset.lat,
      origin_name: preset.origin_name,
      district: 'all',
    });
  };

  // Filtered quick hospital control list
  const quickHospitals = useMemo(() => {
    const statusPriority: Record<string, number> = {
      diverting: 0,
      critical: 1,
      busy: 2,
      normal: 3,
    };
    return hospitals
      .filter((h) => {
        if (hospitalFilter === 'all') return true;
        if (hospitalFilter === 'citywide') return !PILOT_SLUGS.has(h.district_slug);
        return h.district_slug === hospitalFilter;
      })
      .sort((a, b) => {
        const pDiff = (statusPriority[a.status] ?? 3) - (statusPriority[b.status] ?? 3);
        if (pDiff !== 0) return pDiff;
        return safeNum(b.er_occupancy_pct, 0) - safeNum(a.er_occupancy_pct, 0);
      });
  }, [hospitals, hospitalFilter]);

  // ECharts: Hospital ER & ICU Occupancy Grouped Bar Chart
  const occupancyChartOption = useMemo<EChartsCoreOption>(() => {
    const topHospitals = [...hospitals]
      .sort((a, b) => {
        const aScore = (a.status === 'diverting' ? 200 : 0) + safeNum(a.er_occupancy_pct, 0);
        const bScore = (b.status === 'diverting' ? 200 : 0) + safeNum(b.er_occupancy_pct, 0);
        return bScore - aScore;
      })
      .slice(0, 7)
      .reverse();

    const shortLabel = (name: string) =>
      name.length > 17 ? `${name.slice(0, 16)}…` : name;

    return {
      backgroundColor: 'transparent',
      animationDuration: 400,
      legend: {
        top: 0,
        right: 4,
        itemWidth: 10,
        itemHeight: 6,
        textStyle: { color: '#cbd5e1', fontSize: 9.5, fontFamily: 'Inter, sans-serif' },
        data: ['Acil (%)', 'Yoğun Bakım (%)'],
      },
      grid: {
        top: 24,
        right: 32,
        bottom: 18,
        left: 104,
      },
      tooltip: {
        trigger: 'axis',
        axisPointer: { type: 'shadow' },
        backgroundColor: 'rgba(5, 13, 29, 0.95)',
        borderColor: 'rgba(16, 185, 129, 0.45)',
        borderWidth: 1,
        textStyle: { color: '#e2e8f0', fontSize: 11 },
        formatter: (params: unknown) => {
          const arr = Array.isArray(params) ? params : [params];
          const first = arr[0] as { dataIndex?: number };
          const h = first?.dataIndex !== undefined ? topHospitals[first.dataIndex] : undefined;
          if (!h) return '';
          const meta = HOSPITAL_STATUS_META[h.status] ?? HOSPITAL_STATUS_META.normal;
          return `
            <div style="font-family:Inter,sans-serif">
              <div style="font-weight:700;color:#f8fafc;margin-bottom:3px">${h.name}</div>
              <div>Durum: <b style="color:${meta.hex}">${meta.label}</b></div>
              <div>Acil Doluluk: <b style="color:${meta.hex}">%${safeFixed(h.er_occupancy_pct, 1)}</b> (${formatNumber(safeNum(h.er_free_beds, 0))} boş)</div>
              <div>Yoğun Bakım: <b style="color:#22d3ee">%${safeFixed(h.icu_occupancy_pct, 1)}</b></div>
              <div>Toplam Yatak: <b>${formatNumber(safeNum(h.bed_capacity, 0))}</b></div>
            </div>
          `;
        },
      },
      xAxis: {
        type: 'value',
        min: 0,
        max: 110,
        splitNumber: 3,
        axisLine: { show: false },
        axisTick: { show: false },
        splitLine: { lineStyle: { color: 'rgba(16, 185, 129, 0.1)', type: 'dashed' } },
        axisLabel: {
          color: '#64748b',
          fontSize: 9,
          fontFamily: 'JetBrains Mono, monospace',
          formatter: '%{value}',
        },
      },
      yAxis: {
        type: 'category',
        data: topHospitals.map((h) => shortLabel(h.name)),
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
          name: 'Acil (%)',
          type: 'bar',
          barWidth: 6.5,
          barGap: '20%',
          data: topHospitals.map((h) => {
            const hex = HOSPITAL_STATUS_META[h.status]?.hex ?? '#10b981';
            return {
              value: Number(safeFixed(h.er_occupancy_pct, 1)),
              itemStyle: { color: hex, borderRadius: [0, 3, 3, 0] },
            };
          }),
        },
        {
          name: 'Yoğun Bakım (%)',
          type: 'bar',
          barWidth: 6.5,
          data: topHospitals.map((h) => ({
            value: Number(safeFixed(h.icu_occupancy_pct, 1)),
            itemStyle: { color: '#06b6d4', borderRadius: [0, 3, 3, 0] },
          })),
        },
      ],
    };
  }, [hospitals]);

  // TanStack Hospital & Capacity Table
  const tableData = useMemo(() => {
    const byDistrict = hospitals.filter((h) => {
      if (hospitalFilter === 'all') return true;
      if (hospitalFilter === 'citywide') return !PILOT_SLUGS.has(h.district_slug);
      return h.district_slug === hospitalFilter;
    });
    if (!onlyStressedRows) return byDistrict;
    return byDistrict.filter(
      (h) => h.status === 'diverting' || h.status === 'critical' || safeNum(h.er_occupancy_pct, 0) >= 80,
    );
  }, [hospitals, hospitalFilter, onlyStressedRows]);

  const columns = useMemo<ColumnDef<HealthFacility>[]>(
    () => [
      {
        accessorKey: 'name',
        header: 'Hastane',
        cell: ({ row }) => {
          const h = row.original;
          const meta = HOSPITAL_STATUS_META[h.status] ?? HOSPITAL_STATUS_META.normal;
          return (
            <div className="min-w-0 max-w-[126px]">
              <div className="flex items-center gap-1">
                <span
                  className="h-1.5 w-1.5 shrink-0 rounded-full"
                  style={{ backgroundColor: meta.hex }}
                />
                <span className="truncate font-medium text-slate-200">{h.name}</span>
              </div>
              <div className="truncate text-[9px] text-slate-400">
                {getDistrictLabelTr(h.district_slug)} • {formatNumber(safeNum(h.bed_capacity, 0))} ytk
              </div>
            </div>
          );
        },
      },
      {
        accessorKey: 'er_occupancy_pct',
        header: 'Acil',
        cell: ({ row }) => {
          const pct = Math.round(safeNum(row.original.er_occupancy_pct, 0));
          const hex = HOSPITAL_STATUS_META[row.original.status]?.hex ?? '#10b981';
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
        accessorKey: 'er_free_beds',
        header: 'Boş',
        cell: ({ row }) => (
          <span className="font-mono text-[10px] text-emerald-200 tabular-nums">
            {formatNumber(safeNum(row.original.er_free_beds, 0))}
          </span>
        ),
      },
      {
        accessorKey: 'status',
        header: 'Durum',
        cell: ({ row }) => {
          const meta = HOSPITAL_STATUS_META[row.original.status] ?? HOSPITAL_STATUS_META.normal;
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
      const h = row.original;
      return (
        h.name.toLowerCase().includes(q) ||
        h.neighborhood.toLowerCase().includes(q) ||
        h.district_slug.toLowerCase().includes(q) ||
        getDistrictLabelTr(h.district_slug).toLowerCase().includes(q) ||
        getFacilityTypeLabelTr(h.facility_type).toLowerCase().includes(q)
      );
    },
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
    getFilteredRowModel: getFilteredRowModel(),
  });

  const avgEr = safeNum(summary?.avg_er_occupancy_pct, 0);

  return (
    <div className="space-y-3">
      {/* 1. 3D Interactive Sağlık / Acil Nabız Çekirdeği */}
      <HealthCore3D summary={summary} trafficSpeedFactor={trafficSpeedFactor} />

      {/* 2. Acil Kapasite & 112 Erişim Raporu Card */}
      <div
        className={cn(
          'rounded-xl border p-3 transition-all',
          hasActiveCrisis
            ? 'border-red-500/55 bg-gradient-to-br from-red-950/65 via-[#0d1b20]/90 to-emerald-950/35 shadow-[0_0_24px_rgba(239,68,68,0.22)]'
            : activeIso
              ? 'border-emerald-400/45 bg-gradient-to-br from-emerald-950/50 via-[#081920]/90 to-cyan-950/40 shadow-[0_0_20px_rgba(16,185,129,0.16)]'
              : 'hud-card',
        )}
      >
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-1.5">
            {hasActiveCrisis ? (
              <AlertTriangle className="h-4 w-4 animate-pulse text-red-400" />
            ) : (
              <Activity className="h-4 w-4 text-emerald-400" />
            )}
            <h3
              className={cn(
                'text-xs font-bold tracking-wide',
                hasActiveCrisis ? 'text-red-200 uppercase' : 'text-slate-100',
              )}
            >
              {hasActiveCrisis
                ? 'ACİL KAPASİTE & SEVK RAPORU'
                : 'Acil Kapasite & 112 Erişim Raporu'}
            </h3>
          </div>

          <span
            className={cn(
              'shrink-0 rounded-md border px-1.5 py-0.5 font-mono text-[10px] font-semibold',
              hasActiveCrisis
                ? 'border-red-400/55 bg-red-500/20 text-red-200'
                : 'border-emerald-500/35 bg-emerald-500/15 text-emerald-300',
            )}
          >
            {hasActiveCrisis
              ? `${safeNum(summary?.diverting_hospitals_count, 0)} SEVK`
              : `${safeNum(summary?.total_hospitals, hospitals.length)} HASTANE`}
          </span>
        </div>

        {/* 4 Summary KPIs */}
        <div className="mt-2.5 grid grid-cols-2 gap-1.5">
          <div className="rounded-lg border border-slate-800/80 bg-slate-950/65 px-2.5 py-1.5">
            <div className="text-[9px] text-slate-400">Ort. Acil Doluluk</div>
            <div
              className="font-mono text-xs font-bold tabular-nums"
              style={{ color: getErOccupancyColorHex(avgEr, hasActiveCrisis) }}
            >
              %{safeFixed(avgEr, 1)}
            </div>
          </div>

          <div className="rounded-lg border border-slate-800/80 bg-slate-950/65 px-2.5 py-1.5">
            <div className="text-[9px] text-slate-400">Boş Acil Yatak</div>
            <div className="font-mono text-xs font-bold text-emerald-300 tabular-nums">
              {formatNumber(safeNum(summary?.free_er_beds, 0))}{' '}
              <span className="text-[9px] font-normal text-slate-400">
                / {formatNumber(safeNum(summary?.total_er_beds, 0))}
              </span>
            </div>
          </div>

          <div className="rounded-lg border border-slate-800/80 bg-slate-950/65 px-2.5 py-1.5">
            <div className="text-[9px] text-slate-400">112 Ort. Varış</div>
            <div className="font-mono text-xs font-bold text-cyan-300 tabular-nums">
              {safeFixed(summary?.avg_ambulance_eta_min, 1)}{' '}
              <span className="text-[9px] font-normal text-slate-400">dk</span>
            </div>
          </div>

          <div className="rounded-lg border border-slate-800/80 bg-slate-950/65 px-2.5 py-1.5">
            <div className="text-[9px] text-slate-400">Sevk Edilen Hasta</div>
            <div
              className={cn(
                'font-mono text-xs font-bold tabular-nums',
                safeNum(summary?.total_diverted_patients, 0) > 0
                  ? 'text-red-300'
                  : 'text-slate-300',
              )}
            >
              {formatNumber(safeNum(summary?.total_diverted_patients, 0))}{' '}
              <span className="text-[9px] font-normal text-slate-400">hasta</span>
            </div>
          </div>
        </div>

        {/* Active 5 / 10 / 15 dk Ambulance Isochrone Report */}
        {activeIso ? (
          <div className="mt-3 space-y-2 border-t border-emerald-500/20 pt-2.5">
            <div className="flex items-center justify-between gap-2">
              <div className="flex min-w-0 items-center gap-1.5 text-[10px] font-semibold uppercase tracking-wider text-emerald-200">
                <Radar className="h-3.5 w-3.5 shrink-0 text-emerald-400" />
                <span className="truncate">5 / 10 / 15 dk 112 Erişim</span>
              </div>
              <span className="shrink-0 rounded border border-cyan-400/40 bg-cyan-500/15 px-1.5 py-0.5 font-mono text-[9.5px] font-semibold text-cyan-200 tabular-nums">
                Trafik {safeFixed(trafficSpeedFactor, 2)}x • %
                {Math.round(safeNum(activeIso.traffic_congestion_pct, 0))}
              </span>
            </div>

            <button
              type="button"
              onClick={() => safeFlyTo(activeIso.lng, activeIso.lat, 13.0)}
              className="flex w-full items-center justify-between gap-2 rounded-lg border border-emerald-400/35 bg-emerald-950/45 px-2.5 py-1.5 text-left transition hover:border-emerald-300/65 cursor-pointer"
            >
              <div className="flex min-w-0 items-center gap-1.5">
                <MapPin className="h-3.5 w-3.5 shrink-0 text-emerald-300" />
                <span className="truncate text-[11px] font-semibold text-emerald-100">
                  {activeIso.origin_name || '112 Olay Noktası'}
                </span>
              </div>
              <span className="shrink-0 font-mono text-[9.5px] text-emerald-300">
                {getDistrictLabelTr(activeIso.district_slug)}
              </span>
            </button>

            {/* 5 / 10 / 15 min Band Cards */}
            {Array.isArray(activeIso.bands) && activeIso.bands.length > 0 && (
              <div className="grid grid-cols-3 gap-1.5">
                {activeIso.bands.map((band) => {
                  const meta = getBandColorMeta(band.minutes);
                  return (
                    <div
                      key={band.minutes}
                      className="rounded-lg border border-slate-800/90 bg-slate-950/70 px-2 py-1.5"
                    >
                      <div className="flex items-center justify-between">
                        <span
                          className="font-mono text-[10px] font-bold"
                          style={{ color: meta.hex }}
                        >
                          {band.minutes} dk
                        </span>
                        <span className="font-mono text-[9px] text-slate-400 tabular-nums">
                          {safeFixed(band.radius_km, 1)} km
                        </span>
                      </div>
                      <div className="mt-1 font-mono text-[11px] font-bold text-slate-100 tabular-nums">
                        {formatCompact(safeNum(band.covered_population, 0))}
                      </div>
                      <div className="text-[9px] text-slate-400">
                        {formatNumber(safeNum(band.reachable_hospitals_count, 0))} hastane
                      </div>
                    </div>
                  );
                })}
              </div>
            )}

            {/* Ranked Nearest Reachable Hospitals */}
            {Array.isArray(activeIso.nearest_hospitals) &&
              activeIso.nearest_hospitals.length > 0 && (
                <div>
                  <div className="mb-1 text-[10px] font-semibold uppercase tracking-wider text-cyan-200">
                    En Yakın Uygun Hastaneler
                  </div>
                  <div className="hud-scroll max-h-[126px] space-y-1 overflow-y-auto pr-0.5">
                    {activeIso.nearest_hospitals.slice(0, 5).map((nh, idx) => (
                      <button
                        key={`${nh.hospital_id}-${idx}`}
                        type="button"
                        onClick={() => handleSelectNearest(nh)}
                        className="flex w-full items-center justify-between gap-2 rounded-lg border border-slate-800/90 bg-slate-950/65 px-2 py-1.5 text-left transition hover:border-cyan-400/50 cursor-pointer"
                      >
                        <div className="flex min-w-0 items-center gap-1.5">
                          <span className="flex h-4 w-4 shrink-0 items-center justify-center rounded-full bg-emerald-500/20 font-mono text-[9.5px] font-bold text-emerald-300">
                            {safeNum(nh.priority_rank, idx + 1)}
                          </span>
                          <div className="min-w-0">
                            <div className="truncate text-[11px] font-semibold text-slate-100">
                              {nh.name}
                            </div>
                            <div className="text-[9px] text-slate-400 tabular-nums">
                              {safeFixed(nh.distance_km, 1)} km •{' '}
                              {formatNumber(safeNum(nh.er_free_beds, 0))} boş yatak (%
                              {Math.round(safeNum(nh.er_occupancy_pct, 0))})
                            </div>
                          </div>
                        </div>
                        <span className="shrink-0 rounded border border-cyan-400/40 bg-cyan-500/15 px-1.5 py-0.5 font-mono text-[10px] font-bold text-cyan-200 tabular-nums">
                          {safeFixed(nh.eta_min, 1)} dk
                        </span>
                      </button>
                    ))}
                  </div>
                </div>
              )}
          </div>
        ) : (
          <p className="mt-2 text-[11px] leading-snug text-slate-400">
            Haritada bir hastaneye tıklayarak acil yoğunluk simüle edin veya aşağıdan 112 olay
            noktası seçerek 5 / 10 / 15 dk ambulans erişim analizini başlatın.
          </p>
        )}

        {/* Active Automatic Patient Diversion Arcs */}
        {diversionArcs.length > 0 && (
          <div className="mt-3 space-y-1.5 border-t border-red-500/25 pt-2.5">
            <div className="flex items-center justify-between text-[10px] font-semibold uppercase tracking-wider text-red-200">
              <span className="flex items-center gap-1">
                <Ambulance className="h-3.5 w-3.5 text-red-400" />
                Otomatik Hasta Sevk Arkları
              </span>
              <span className="font-mono tabular-nums">
                {diversionArcs.length} sevk hattı
              </span>
            </div>
            <div className="hud-scroll max-h-[128px] space-y-1.5 overflow-y-auto pr-0.5">
              {diversionArcs.map((arc, idx) => (
                <button
                  key={arc.id ?? `${arc.from_hospital_id}-${arc.to_hospital_id}-${idx}`}
                  type="button"
                  onClick={() => handleFlyToDiversion(arc)}
                  className="w-full rounded-lg border border-red-400/45 bg-red-950/40 px-2.5 py-1.5 text-left transition hover:border-red-300/75 cursor-pointer"
                >
                  <div className="flex items-center justify-between gap-2 text-[10px]">
                    <span className="font-mono font-bold text-red-200 tabular-nums">
                      {formatNumber(safeNum(arc.diverted_patients, 0))} hasta sevk
                    </span>
                    <span className="rounded bg-emerald-500/20 px-1.5 py-0.5 font-mono text-[9px] font-semibold text-emerald-200 tabular-nums">
                      Varış {safeFixed(arc.eta_min, 1)} dk
                    </span>
                  </div>
                  <div className="mt-1 flex items-center gap-1 text-[10px] text-slate-200">
                    <span className="truncate font-medium text-red-100">{arc.from_name}</span>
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
              setIsochronePinMode(false);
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
            className="flex items-center justify-center gap-1.5 rounded-lg border border-emerald-400/45 bg-emerald-500/18 px-2.5 py-1.5 text-[11px] font-semibold text-emerald-100 transition hover:bg-emerald-500/30 disabled:opacity-50 cursor-pointer"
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

      {/* 3. Hızlı 112 Olay Noktası (İzokron) & Hastane Sevk Kontrolleri */}
      <div className="hud-card rounded-xl p-3">
        <div className="flex items-center justify-between gap-2">
          <div className="flex min-w-0 items-center gap-1.5">
            <Radar className="h-3.5 w-3.5 shrink-0 text-emerald-400" />
            <h3 className="truncate text-xs font-semibold text-slate-100">
              112 Olay Noktası &amp; Sevk
            </h3>
          </div>
          <div className="flex shrink-0 items-center gap-1">
            <button
              type="button"
              onClick={toggleShowIsochrone}
              className={cn(
                'shrink-0 whitespace-nowrap rounded border px-1.5 py-0.5 text-[9.5px] font-semibold transition cursor-pointer',
                showIsochrone
                  ? 'border-emerald-400/50 bg-emerald-500/20 text-emerald-200'
                  : 'border-slate-700 bg-slate-900 text-slate-500',
              )}
            >
              İzokron
            </button>
            <button
              type="button"
              onClick={toggleShowDiversionArcs}
              className={cn(
                'shrink-0 whitespace-nowrap rounded border px-1.5 py-0.5 text-[9.5px] font-semibold transition cursor-pointer',
                showDiversionArcs
                  ? 'border-red-400/50 bg-red-500/20 text-red-200'
                  : 'border-slate-700 bg-slate-900 text-slate-500',
              )}
            >
              Sevk Arkı
            </button>
          </div>
        </div>

        {/* Quick Incident Preset Buttons + Map Pin Toggle */}
        <div className="mt-2 grid grid-cols-2 gap-1.5">
          {HEALTH_INCIDENT_PRESETS.map((preset) => (
            <button
              key={preset.id}
              type="button"
              disabled={isMutating}
              onClick={() => handlePresetIsochrone(preset)}
              className="flex items-center justify-center gap-1.5 rounded-lg border border-slate-800 bg-slate-950/70 px-2 py-1.5 text-[10.5px] font-semibold text-slate-200 transition hover:border-emerald-400/50 hover:bg-emerald-500/15 hover:text-emerald-100 disabled:opacity-50 cursor-pointer"
            >
              <MapPin className="h-3 w-3 shrink-0 text-emerald-400" />
              <span className="truncate">{preset.label}</span>
            </button>
          ))}

          <button
            type="button"
            onClick={toggleIsochronePinMode}
            className={cn(
              'flex items-center justify-center gap-1.5 rounded-lg border px-2 py-1.5 text-[10.5px] font-semibold transition cursor-pointer',
              isochronePinMode
                ? 'border-cyan-300/75 bg-cyan-500/28 text-cyan-50 shadow-[0_0_14px_rgba(6,182,212,0.38)]'
                : 'border-cyan-400/45 bg-cyan-500/15 text-cyan-200 hover:bg-cyan-500/25',
            )}
          >
            <Crosshair className="h-3.5 w-3.5 shrink-0" />
            <span className="truncate">
              {isochronePinMode ? 'Nokta Seçimi Aktif' : 'Haritadan Nokta Seç'}
            </span>
          </button>
        </div>

        {/* Pilot / Citywide Hospital Filter Pills */}
        <div className="mt-3 flex items-center justify-between gap-2">
          <span className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">
            Hızlı Hastane Sevk Kontrolü
          </span>
          <span className="font-mono text-[10px] text-emerald-300 tabular-nums">
            {quickHospitals.length} hastane
          </span>
        </div>

        <div className="mt-1.5">
          <DistrictFilterSelect
            value={hospitalFilter}
            onChange={handleDistrictFilterChange}
            availableDistricts={availableDistricts}
            includeCitywide
            accentClass="border-emerald-400/55 bg-emerald-500/20 text-emerald-100"
          />
        </div>

        {/* Scrollable Hospital Control List */}
        <div className="hud-scroll mt-2 max-h-[210px] space-y-1.5 overflow-y-auto pr-0.5">
          {quickHospitals.length === 0 ? (
            <div className="space-y-1.5 py-5 text-center text-[11px] text-slate-500">
              <div>
                {hospitalFilter === 'all'
                  ? 'Sağlık ağı verileri yükleniyor...'
                  : `${getDistrictLabelTr(hospitalFilter)} için kayıtlı hastane bulunamadı.`}
              </div>
              {hospitalFilter !== 'all' && (
                <button
                  type="button"
                  onClick={() => handleDistrictFilterChange('all')}
                  className="rounded-md border border-emerald-500/35 bg-emerald-500/15 px-2 py-0.5 text-[10px] font-semibold text-emerald-200 hover:bg-emerald-500/25 cursor-pointer"
                >
                  Tüm İlçeleri Göster
                </button>
              )}
            </div>
          ) : (
            quickHospitals.map((h) => {
              const isSelected = selectedFacilityId === h.id;
              const isSurged =
                safeNum(h.surge_added_patients, 0) > 0 || h.status === 'diverting';
              const meta = HOSPITAL_STATUS_META[h.status] ?? HOSPITAL_STATUS_META.normal;

              return (
                <div
                  key={h.id}
                  onClick={() => handleSelectHospital(h)}
                  className={cn(
                    'flex cursor-pointer items-center justify-between gap-2 rounded-lg border px-2 py-1.5 transition',
                    isSelected
                      ? 'border-emerald-400/65 bg-emerald-500/18'
                      : h.status === 'diverting'
                        ? 'border-red-500/45 bg-red-950/30 hover:border-red-400/70'
                        : 'border-slate-800/80 bg-slate-950/55 hover:border-emerald-500/35 hover:bg-slate-900/80',
                  )}
                >
                  <div className="min-w-0">
                    <div className="flex items-center gap-1.5">
                      <span
                        className="h-2 w-2 shrink-0 rounded-full"
                        style={{ backgroundColor: meta.hex }}
                      />
                      <span className="truncate text-[11px] font-semibold text-slate-100">
                        {h.name}
                      </span>
                    </div>
                    <div className="mt-0.5 flex items-center gap-1.5 text-[10px] text-slate-400">
                      <span className="truncate">
                        {getDistrictLabelTr(h.district_slug)} •{' '}
                        {formatNumber(safeNum(h.er_free_beds, 0))} boş
                      </span>
                      <span
                        className="font-mono font-semibold tabular-nums"
                        style={{ color: meta.hex }}
                      >
                        %{Math.round(safeNum(h.er_occupancy_pct, 0))}
                      </span>
                    </div>
                  </div>

                  {/* 1-Click +75 Sevk / Normal Button */}
                  <button
                    type="button"
                    disabled={isMutating}
                    onClick={(ev) => {
                      ev.stopPropagation();
                      surgeMutation.mutate({
                        hospital_id: h.id,
                        added_patients: isSurged ? 0 : 75,
                        district: 'all',
                      });
                    }}
                    className={cn(
                      'inline-flex shrink-0 items-center gap-1 rounded-md border px-2 py-1 text-[10px] font-semibold transition disabled:opacity-50 cursor-pointer',
                      isSurged
                        ? 'border-emerald-400/55 bg-emerald-500/20 text-emerald-200 hover:bg-emerald-500/32'
                        : 'border-red-400/45 bg-red-500/15 text-red-200 hover:bg-red-500/28',
                    )}
                  >
                    {isSurged ? (
                      <>
                        <RotateCcw className="h-3 w-3" />
                        <span>Normal</span>
                      </>
                    ) : (
                      <>
                        <Siren className="h-3 w-3" />
                        <span>+75 Sevk</span>
                      </>
                    )}
                  </button>
                </div>
              );
            })
          )}
        </div>
      </div>

      {/* 4. ECharts Hastane Acil & Yoğun Bakım Doluluk Grafiği */}
      <div className="hud-card rounded-xl p-3">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-1.5">
            <HeartPulse className="h-3.5 w-3.5 text-emerald-400" />
            <div>
              <h3 className="text-xs font-semibold text-slate-100">
                Hastane Acil & Yoğun Bakım Doluluğu
              </h3>
              <p className="text-[10px] text-slate-400">
                En yüksek yoğunluklu 7 hastane karşılaştırması
              </p>
            </div>
          </div>
        </div>
        <div className="mt-2 h-[205px] w-full">
          <EChartBox option={occupancyChartOption} />
        </div>
      </div>

      {/* 5. TanStack Hastane & Kapasite Tablosu */}
      <div className="hud-card rounded-xl p-3">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-1.5">
            <Building2 className="h-3.5 w-3.5 text-emerald-400" />
            <h3 className="text-xs font-semibold text-slate-100">
              Hastane & Kapasite Tablosu
            </h3>
          </div>
          <button
            type="button"
            onClick={() => setOnlyStressedRows((v) => !v)}
            className={cn(
              'rounded-md border px-1.5 py-0.5 text-[9.5px] font-semibold transition cursor-pointer',
              onlyStressedRows
                ? 'border-red-400/55 bg-red-500/20 text-red-200'
                : 'border-slate-700 bg-slate-900/80 text-slate-400 hover:text-slate-200',
            )}
          >
            {onlyStressedRows ? 'Kritik / Sevk' : 'Tümü'}
          </button>
        </div>

        <div className="relative mt-2">
          <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-500" />
          <input
            type="text"
            value={tableSearch}
            onChange={(e) => setTableSearch(e.target.value)}
            placeholder="Hastane veya ilçe ara..."
            className="w-full rounded-lg border border-emerald-500/20 bg-slate-950/75 py-1.5 pl-8 pr-2.5 text-[11px] text-slate-100 placeholder:text-slate-500 focus:border-emerald-400/50 focus:outline-none"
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
                      className="cursor-pointer select-none px-2 py-1.5 font-semibold hover:text-emerald-300"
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
                    Eşleşen hastane kaydı bulunamadı.
                  </td>
                </tr>
              ) : (
                table.getRowModel().rows.map((row) => {
                  const h = row.original;
                  const isSelected = selectedFacilityId === h.id;
                  return (
                    <tr
                      key={row.id}
                      onClick={() => handleSelectHospital(h)}
                      className={cn(
                        'cursor-pointer transition-colors hover:bg-emerald-500/10',
                        isSelected && 'bg-emerald-500/18',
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

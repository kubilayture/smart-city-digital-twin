import { useMemo, useState } from 'react';
import type { ColumnDef } from '@tanstack/react-table';
import { Building2 } from 'lucide-react';
import { cn, formatNumber } from '../../lib/utils';
import { useCommandStore } from '../../store/useCommandStore';
import { getActiveCityManifest } from '../../store/slices/citySlice';
import { useDistrictFilterSync } from '../../hooks/useDistrictFilterSync';
import { useSaveScenarioAction } from '../../hooks/useSaveScenarioAction';
import { useSafeFlyTo } from '../../hooks/useSafeFlyTo';
import { DistrictFilterSelect } from '../../components/hud/DistrictFilterSelect';
import { EntityDataTable } from '../../components/analytics/EntityDataTable';
import { EducationCore3D } from './EducationCore3D';
import { EducationImpactReport } from './EducationImpactReport';
import { EducationRushHourCard } from './EducationRushHourCard';
import {
  EducationDistrictChart,
  type NormalizedDistrictStat,
} from './EducationDistrictChart';
import { buildMergedEducationFacilities } from './educationLayers';
import { useEducationStore } from './useEducationStore';
import { useEducationNetworkQuery, useEducationSimMutations } from './useEducationData';
import {
  EDUCATION_STATUS_META,
  getEducationDeficitPresets,
  getEducationDistrictLabelTr,
  getEducationTypeLabelTr,
  getFacilityColorMeta,
  isFiniteCoord,
  PLACEMENT_TYPE_META,
  RUSH_HOUR_META,
  safeFixed,
  safeNum,
  type EducationPlacementPreset,
} from './utils';
import type {
  EducationFacility,
  PlacedEducationFacility,
  ReliefArc,
  RushHourMode,
} from './types';

export function EducationAnalyticsPanel() {
  const activeCity = useCommandStore(getActiveCityManifest);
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
  const { districtFilter, handleDistrictFilterChange } = useDistrictFilterSync('all');
  const safeFlyTo = useSafeFlyTo();

  const [onlyOverloadedRows, setOnlyOverloadedRows] = useState(false);

  const summary = network?.summary;
  const rushHourMode: RushHourMode = network?.rush_hour_mode ?? 'normal';
  const placedFacilities = network?.placed_facilities ?? [];
  const reliefArcs = network?.relief_arcs ?? [];

  const pilotSlugSet = useMemo(() => new Set(activeCity.pilot_slugs ?? []), [activeCity.pilot_slugs]);
  const deficitPresets = useMemo(() => getEducationDeficitPresets(activeCity), [activeCity]);

  const rawDistrictStats = network?.district_stats as unknown;
  const districtStats = useMemo<NormalizedDistrictStat[]>(() => {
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
    for (const f of mergedFacilities) if (f.district_slug) slugs.add(f.district_slug);
    return Array.from(slugs);
  }, [mergedFacilities]);

  const hasAnySimulation =
    placedFacilities.length > 0 || reliefArcs.length > 0 || rushHourMode !== 'normal';

  const { saveScenario, isSaving, savedToast } = useSaveScenarioAction('education', () => {
    const stamp = new Date().toLocaleTimeString('tr-TR', {
      hour: '2-digit',
      minute: '2-digit',
    });
    return {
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
    };
  });

  const handleSelectFacility = (f: EducationFacility) => {
    selectFacility(f.id);
    safeFlyTo(f.lng, f.lat, { zoom: 14.8, pitch: 54, bearing: 14 });
  };

  const handleSelectPlaced = (p: PlacedEducationFacility) => {
    selectFacility(p.id);
    safeFlyTo(p.lng, p.lat, { zoom: 14.5, pitch: 54, bearing: 14 });
  };

  const handleFlyToReliefArc = (arc: ReliefArc) => {
    if (isFiniteCoord(arc.from_lng, arc.from_lat) && isFiniteCoord(arc.to_lng, arc.to_lat)) {
      safeFlyTo((arc.from_lng + arc.to_lng) / 2, (arc.from_lat + arc.to_lat) / 2, {
        zoom: 14.0,
        pitch: 54,
        bearing: 14,
      });
    }
    selectFacility(arc.to_placed_id);
  };

  const handlePresetPlace = (preset: EducationPlacementPreset) => {
    setPlacementMode(false);
    const meta = PLACEMENT_TYPE_META[placementType];
    safeFlyTo(preset.lng, preset.lat, { zoom: 14.2, pitch: 54, bearing: 14 });
    placeMutation.mutate({
      lng: preset.lng,
      lat: preset.lat,
      facility_type: placementType,
      name: `${preset.default_name_prefix} ${meta.newLabel}`,
      capacity: meta.defaultCapacity,
      district: 'all',
    });
  };

  const tableData = useMemo(() => {
    const byDistrict = mergedFacilities.filter((f) => {
      if (districtFilter === 'all') return true;
      if (districtFilter === 'citywide') return !pilotSlugSet.has(f.district_slug);
      return f.district_slug === districtFilter;
    });
    return onlyOverloadedRows
      ? byDistrict.filter(
          (f) => f.status === 'overloaded' || f.status === 'crowded' || f.is_planned,
        )
      : byDistrict;
  }, [mergedFacilities, districtFilter, pilotSlugSet, onlyOverloadedRows]);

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
          const colorMeta = getFacilityColorMeta(row.original);
          return (
            <span
              className="font-mono text-[10px] font-semibold tabular-nums"
              style={{ color: colorMeta.hex }}
            >
              %{Math.round(safeNum(row.original.occupancy_pct, 0))}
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

  return (
    <div className="space-y-3">
      <EducationCore3D summary={summary} rushHourMode={rushHourMode} />

      <EducationImpactReport
        summary={summary}
        totalFacilitiesFallback={mergedFacilities.length}
        rushHourMode={rushHourMode}
        placementMode={placementMode}
        placementType={placementType}
        deficitPresets={deficitPresets}
        placedFacilities={placedFacilities}
        reliefArcs={reliefArcs}
        selectedFacilityId={selectedFacilityId}
        hasAnySimulation={hasAnySimulation}
        isMutating={isMutating}
        isSaving={isSaving}
        savedToast={savedToast}
        onSetPlacementType={setPlacementType}
        onTogglePlacementMode={togglePlacementMode}
        onPresetPlace={handlePresetPlace}
        onSelectPlaced={handleSelectPlaced}
        onFlyToReliefArc={handleFlyToReliefArc}
        onReset={() => {
          setPlacementMode(false);
          resetMutation.mutate('all');
        }}
        onSave={saveScenario}
      />

      <EducationRushHourCard
        rushHourMode={rushHourMode}
        showCoverageRings={showCoverageRings}
        showShuttleZones={showShuttleZones}
        activeShuttles={safeNum(summary?.active_shuttle_buses, 0)}
        schoolZoneCongestion={safeNum(summary?.school_zone_congestion_added_pct, 0)}
        isMutating={isMutating}
        onToggleCoverageRings={toggleShowCoverageRings}
        onToggleShuttleZones={toggleShowShuttleZones}
        onSelectMode={(mode) => rushHourMutation.mutate({ mode, district: 'all' })}
      />

      <EducationDistrictChart districtStats={districtStats} />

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

        <div className="mt-2">
          <DistrictFilterSelect
            value={districtFilter}
            onChange={handleDistrictFilterChange}
            availableDistricts={availableDistricts}
            includeCitywide
            accentClass="border-indigo-400/55 bg-indigo-500/20 text-indigo-100"
          />
        </div>

        <EntityDataTable
          accent="indigo"
          data={tableData}
          columns={columns}
          initialSorting={[{ id: 'occupancy_pct', desc: true }]}
          searchPlaceholder="Okul, kütüphane veya ilçe ara..."
          emptyText="Eşleşen eğitim kurumu kaydı bulunamadı."
          maxHeightClass="max-h-[215px]"
          getRowId={(f) => f.id}
          selectedRowId={selectedFacilityId}
          onRowClick={handleSelectFacility}
          matchesSearch={(f, q) =>
            f.name.toLowerCase().includes(q) ||
            f.neighborhood.toLowerCase().includes(q) ||
            f.district_slug.toLowerCase().includes(q) ||
            getEducationDistrictLabelTr(f.district_slug).toLowerCase().includes(q) ||
            getEducationTypeLabelTr(f.facility_type).toLowerCase().includes(q)
          }
        />
      </div>
    </div>
  );
}

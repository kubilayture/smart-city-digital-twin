import { useMemo, useState } from 'react';
import type { ColumnDef } from '@tanstack/react-table';
import { Building2 } from 'lucide-react';
import { cn, formatNumber } from '../../lib/utils';
import { useCommandStore } from '../../store/useCommandStore';
import { getActiveCityManifest } from '../../store/slices/citySlice';
import { useDistrictFilterSync } from '../../hooks/useDistrictFilterSync';
import { useSaveScenarioAction } from '../../hooks/useSaveScenarioAction';
import { useSafeFlyTo } from '../../hooks/useSafeFlyTo';
import { EntityDataTable } from '../../components/analytics/EntityDataTable';
import { HealthCore3D } from './HealthCore3D';
import { HealthImpactReport } from './HealthImpactReport';
import { HealthControlSection } from './HealthControlSection';
import { HealthOccupancyChart } from './HealthOccupancyChart';
import { useHealthStore } from './useHealthStore';
import { useHealthNetworkQuery, useHealthSimMutations } from './useHealthData';
import {
  getDistrictLabelTr,
  getFacilityTypeLabelTr,
  getHealthIncidentPresets,
  HOSPITAL_STATUS_META,
  isFiniteCoord,
  isHospitalFacility,
  safeFixed,
  safeNum,
  type IncidentPreset,
} from './utils';
import type { DiversionArc, HealthFacility, NearestHospitalItem } from './types';

export function HealthAnalyticsPanel() {
  const activeCity = useCommandStore(getActiveCityManifest);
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
  const { districtFilter, handleDistrictFilterChange } = useDistrictFilterSync('all');
  const safeFlyTo = useSafeFlyTo();

  const [onlyStressedRows, setOnlyStressedRows] = useState(false);

  const summary = network?.summary;
  const facilities = network?.facilities ?? [];
  const activeIso = network?.active_isochrone ?? null;
  const diversionArcs = network?.diversion_arcs ?? [];
  const trafficSpeedFactor = safeNum(network?.traffic_speed_factor, 1);

  const pilotSlugSet = useMemo(() => new Set(activeCity.pilot_slugs ?? []), [activeCity.pilot_slugs]);
  const incidentPresets = useMemo(() => getHealthIncidentPresets(activeCity), [activeCity]);

  const hospitals = useMemo(() => facilities.filter((f) => isHospitalFacility(f)), [facilities]);
  const availableDistricts = useMemo(() => {
    const slugs = new Set<string>();
    for (const h of hospitals) if (h.district_slug) slugs.add(h.district_slug);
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

  const { saveScenario, isSaving, savedToast } = useSaveScenarioAction('health', () => {
    const stamp = new Date().toLocaleTimeString('tr-TR', {
      hour: '2-digit',
      minute: '2-digit',
    });
    return {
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
    };
  });

  const handleSelectHospital = (h: HealthFacility) => {
    selectFacility(h.id);
    safeFlyTo(h.lng, h.lat, { zoom: 14.8, pitch: 54, bearing: 14 });
  };

  const handleSelectNearest = (nh: NearestHospitalItem) => {
    selectFacility(nh.hospital_id);
    safeFlyTo(nh.lng, nh.lat, { zoom: 14.8, pitch: 54, bearing: 14 });
  };

  const handleFlyToDiversion = (arc: DiversionArc) => {
    if (isFiniteCoord(arc.from_lng, arc.from_lat) && isFiniteCoord(arc.to_lng, arc.to_lat)) {
      safeFlyTo((arc.from_lng + arc.to_lng) / 2, (arc.from_lat + arc.to_lat) / 2, {
        zoom: 13.3,
        pitch: 54,
        bearing: 14,
      });
    }
    selectFacility(arc.from_hospital_id);
  };

  const handlePresetIsochrone = (preset: IncidentPreset) => {
    setIsochronePinMode(false);
    safeFlyTo(preset.lng, preset.lat, { zoom: 13.0, pitch: 54, bearing: 14 });
    isochroneMutation.mutate({
      lng: preset.lng,
      lat: preset.lat,
      origin_name: preset.origin_name,
      district: 'all',
    });
  };

  const quickHospitals = useMemo(() => {
    const statusPriority: Record<string, number> = {
      diverting: 0,
      critical: 1,
      busy: 2,
      normal: 3,
    };
    return hospitals
      .filter((h) => {
        if (districtFilter === 'all') return true;
        if (districtFilter === 'citywide') return !pilotSlugSet.has(h.district_slug);
        return h.district_slug === districtFilter;
      })
      .sort((a, b) => {
        const pDiff = (statusPriority[a.status] ?? 3) - (statusPriority[b.status] ?? 3);
        if (pDiff !== 0) return pDiff;
        return safeNum(b.er_occupancy_pct, 0) - safeNum(a.er_occupancy_pct, 0);
      });
  }, [hospitals, districtFilter, pilotSlugSet]);

  const tableData = useMemo(() => {
    const byDistrict = hospitals.filter((h) => {
      if (districtFilter === 'all') return true;
      if (districtFilter === 'citywide') return !pilotSlugSet.has(h.district_slug);
      return h.district_slug === districtFilter;
    });
    if (!onlyStressedRows) return byDistrict;
    return byDistrict.filter(
      (h) =>
        h.status === 'diverting' ||
        h.status === 'critical' ||
        safeNum(h.er_occupancy_pct, 0) >= 80,
    );
  }, [hospitals, districtFilter, pilotSlugSet, onlyStressedRows]);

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
          const hex = HOSPITAL_STATUS_META[row.original.status]?.hex ?? '#10b981';
          return (
            <span className="font-mono text-[10px] font-semibold tabular-nums" style={{ color: hex }}>
              %{Math.round(safeNum(row.original.er_occupancy_pct, 0))}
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

  return (
    <div className="space-y-3">
      <HealthCore3D summary={summary} trafficSpeedFactor={trafficSpeedFactor} />

      <HealthImpactReport
        summary={summary}
        hospitalsCount={hospitals.length}
        activeIso={activeIso}
        diversionArcs={diversionArcs}
        trafficSpeedFactor={trafficSpeedFactor}
        hasActiveCrisis={hasActiveCrisis}
        hasAnySimulation={hasAnySimulation}
        isMutating={isMutating}
        isSaving={isSaving}
        savedToast={savedToast}
        onFlyToOrigin={(lng, lat) => safeFlyTo(lng, lat, { zoom: 13.0, pitch: 54, bearing: 14 })}
        onSelectNearest={handleSelectNearest}
        onFlyToDiversion={handleFlyToDiversion}
        onReset={() => {
          setIsochronePinMode(false);
          resetMutation.mutate('all');
        }}
        onSave={saveScenario}
      />

      <HealthControlSection
        incidentPresets={incidentPresets}
        hospitalFilter={districtFilter}
        availableDistricts={availableDistricts}
        quickHospitals={quickHospitals}
        selectedFacilityId={selectedFacilityId}
        isochronePinMode={isochronePinMode}
        showIsochrone={showIsochrone}
        showDiversionArcs={showDiversionArcs}
        isMutating={isMutating}
        onToggleShowIsochrone={toggleShowIsochrone}
        onToggleShowDiversionArcs={toggleShowDiversionArcs}
        onToggleIsochronePinMode={toggleIsochronePinMode}
        onPresetIsochrone={handlePresetIsochrone}
        onDistrictFilterChange={handleDistrictFilterChange}
        onSelectHospital={handleSelectHospital}
        onToggleSurge={(h, isSurged) =>
          surgeMutation.mutate({
            hospital_id: h.id,
            added_patients: isSurged ? 0 : 75,
            district: 'all',
          })
        }
      />

      <HealthOccupancyChart hospitals={hospitals} />

      <div className="hud-card rounded-xl p-3">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-1.5">
            <Building2 className="h-3.5 w-3.5 text-emerald-400" />
            <h3 className="text-xs font-semibold text-slate-100">Hastane &amp; Kapasite Tablosu</h3>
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

        <EntityDataTable
          accent="emerald"
          data={tableData}
          columns={columns}
          initialSorting={[{ id: 'er_occupancy_pct', desc: true }]}
          searchPlaceholder="Hastane veya ilçe ara..."
          emptyText="Eşleşen hastane kaydı bulunamadı."
          maxHeightClass="max-h-[215px]"
          getRowId={(h) => h.id}
          selectedRowId={selectedFacilityId}
          onRowClick={handleSelectHospital}
          matchesSearch={(h, q) =>
            h.name.toLowerCase().includes(q) ||
            h.neighborhood.toLowerCase().includes(q) ||
            h.district_slug.toLowerCase().includes(q) ||
            getDistrictLabelTr(h.district_slug).toLowerCase().includes(q) ||
            getFacilityTypeLabelTr(h.facility_type).toLowerCase().includes(q)
          }
        />
      </div>
    </div>
  );
}

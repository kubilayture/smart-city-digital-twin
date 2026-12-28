import { Crosshair, MapPin, Radar, RotateCcw, Siren } from 'lucide-react';
import { cn, formatNumber } from '../../lib/utils';
import { DistrictFilterSelect } from '../../components/hud/DistrictFilterSelect';
import {
  getDistrictLabelTr,
  HOSPITAL_STATUS_META,
  safeNum,
  type IncidentPreset,
} from './utils';
import type { HealthDistrictFilter, HealthFacility } from './types';

interface HealthControlSectionProps {
  incidentPresets: IncidentPreset[];
  hospitalFilter: HealthDistrictFilter;
  availableDistricts: string[];
  quickHospitals: HealthFacility[];
  selectedFacilityId: string | null;
  isochronePinMode: boolean;
  showIsochrone: boolean;
  showDiversionArcs: boolean;
  isMutating: boolean;
  onToggleShowIsochrone: () => void;
  onToggleShowDiversionArcs: () => void;
  onToggleIsochronePinMode: () => void;
  onPresetIsochrone: (preset: IncidentPreset) => void;
  onDistrictFilterChange: (slug: string) => void;
  onSelectHospital: (h: HealthFacility) => void;
  onToggleSurge: (h: HealthFacility, isSurged: boolean) => void;
}

export function HealthControlSection({
  incidentPresets,
  hospitalFilter,
  availableDistricts,
  quickHospitals,
  selectedFacilityId,
  isochronePinMode,
  showIsochrone,
  showDiversionArcs,
  isMutating,
  onToggleShowIsochrone,
  onToggleShowDiversionArcs,
  onToggleIsochronePinMode,
  onPresetIsochrone,
  onDistrictFilterChange,
  onSelectHospital,
  onToggleSurge,
}: HealthControlSectionProps) {
  return (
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
            onClick={onToggleShowIsochrone}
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
            onClick={onToggleShowDiversionArcs}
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

      {/* City-Aware Quick Incident Presets + Map Pin Toggle */}
      <div className="mt-2 grid grid-cols-2 gap-1.5">
        {incidentPresets.map((preset) => (
          <button
            key={preset.id}
            type="button"
            disabled={isMutating}
            onClick={() => onPresetIsochrone(preset)}
            className="flex items-center justify-center gap-1.5 rounded-lg border border-slate-800 bg-slate-950/70 px-2 py-1.5 text-[10.5px] font-semibold text-slate-200 transition hover:border-emerald-400/50 hover:bg-emerald-500/15 hover:text-emerald-100 disabled:opacity-50 cursor-pointer"
          >
            <MapPin className="h-3 w-3 shrink-0 text-emerald-400" />
            <span className="truncate">{preset.label}</span>
          </button>
        ))}

        <button
          type="button"
          onClick={onToggleIsochronePinMode}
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

      {/* Pilot / Citywide Hospital Filter */}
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
          onChange={onDistrictFilterChange}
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
                onClick={() => onDistrictFilterChange('all')}
                className="rounded-md border border-emerald-500/35 bg-emerald-500/15 px-2 py-0.5 text-[10px] font-semibold text-emerald-200 hover:bg-emerald-500/25 cursor-pointer"
              >
                Tüm İlçeleri Göster
              </button>
            )}
          </div>
        ) : (
          quickHospitals.map((h) => {
            const isSelected = selectedFacilityId === h.id;
            const isSurged = safeNum(h.surge_added_patients, 0) > 0 || h.status === 'diverting';
            const meta = HOSPITAL_STATUS_META[h.status] ?? HOSPITAL_STATUS_META.normal;

            return (
              <div
                key={h.id}
                onClick={() => onSelectHospital(h)}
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
                    <span className="font-mono font-semibold tabular-nums" style={{ color: meta.hex }}>
                      %{Math.round(safeNum(h.er_occupancy_pct, 0))}
                    </span>
                  </div>
                </div>

                <button
                  type="button"
                  disabled={isMutating}
                  onClick={(ev) => {
                    ev.stopPropagation();
                    onToggleSurge(h, isSurged);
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
  );
}

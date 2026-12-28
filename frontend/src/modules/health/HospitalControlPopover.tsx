import { Activity, AlertTriangle, Ambulance, HeartPulse, Radar, RotateCcw, Siren } from 'lucide-react';
import { cn, formatNumber } from '../../lib/utils';
import { useCommandStore } from '../../store/useCommandStore';
import { FloatingControlPopover } from '../../components/hud/FloatingControlPopover';
import { useHealthStore } from './useHealthStore';
import { useHealthNetworkQuery, useHealthSimMutations } from './useHealthData';
import {
  getDistrictLabelTr,
  getFacilityTypeLabelTr,
  getTraumaLevelBadge,
  HOSPITAL_STATUS_META,
  isFiniteCoord,
  safeFixed,
  safeNum,
} from './utils';

export function HospitalControlPopover() {
  const activeModule = useCommandStore((s) => s.activeModule);
  const scenariosDrawerOpen = useCommandStore((s) => s.scenariosDrawerOpen);
  const flyToTarget = useCommandStore((s) => s.flyToTarget);

  const selectedFacilityId = useHealthStore((s) => s.selectedFacilityId);
  const clearSelection = useHealthStore((s) => s.clearSelection);
  const isMutating = useHealthStore((s) => s.isMutating);

  const { data: network } = useHealthNetworkQuery(activeModule === 'health', 'all');
  const { surgeMutation, isochroneMutation } = useHealthSimMutations();

  const selectedFacility =
    selectedFacilityId && network
      ? network.facilities.find((f) => f.id === selectedFacilityId) ?? null
      : null;

  if (activeModule !== 'health' || scenariosDrawerOpen || !selectedFacility) {
    return null;
  }

  const statusMeta =
    HOSPITAL_STATUS_META[selectedFacility.status] ?? HOSPITAL_STATUS_META.normal;
  const erPct = safeNum(selectedFacility.er_occupancy_pct, 0);
  const icuPct = safeNum(selectedFacility.icu_occupancy_pct, 0);
  const freeBeds = safeNum(selectedFacility.er_free_beds, 0);
  const erBeds = safeNum(selectedFacility.er_beds, 0);
  const ambulances = safeNum(selectedFacility.ambulances_available, 0);
  const surgeAdded = safeNum(selectedFacility.surge_added_patients, 0);
  const isSurged = surgeAdded > 0;

  const activeDiversionsFromThis = (network?.diversion_arcs ?? []).filter(
    (arc) => arc.from_hospital_id === selectedFacility.id,
  );

  const handleFlyToHospital = () => {
    if (!isFiniteCoord(selectedFacility.lng, selectedFacility.lat)) return;
    flyToTarget({
      lng: selectedFacility.lng,
      lat: selectedFacility.lat,
      zoom: 15.2,
      pitch: 56,
      bearing: 16,
      duration: 1000,
      presetId: 'custom',
    });
  };

  const handleSurge = (addedPatients: number) => {
    surgeMutation.mutate({
      hospital_id: selectedFacility.id,
      added_patients: addedPatients,
      district: 'all',
    });
  };

  const handleIsochroneAroundHospital = () => {
    if (!isFiniteCoord(selectedFacility.lng, selectedFacility.lat)) return;
    isochroneMutation.mutate({
      lng: selectedFacility.lng,
      lat: selectedFacility.lat,
      origin_name: `${selectedFacility.name} Çevresi`,
      district: 'all',
    });
  };

  return (
    <FloatingControlPopover
      accent="emerald"
      widthClass="w-[452px]"
      isMutating={isMutating}
      statusColorHex={statusMeta.hex}
      title={selectedFacility.name}
      statusBadge={
        <span
          className={cn(
            'shrink-0 rounded border px-1.5 py-0.5 text-[10px] font-semibold',
            statusMeta.badgeClass,
          )}
        >
          {statusMeta.label}
        </span>
      }
      subtitle={
        <>
          <span className="rounded border border-emerald-400/30 bg-emerald-500/15 px-1.5 py-0.5 text-[10px] font-semibold text-emerald-200">
            {getFacilityTypeLabelTr(selectedFacility.facility_type)}
          </span>
          <span className="rounded border border-cyan-400/30 bg-cyan-500/12 px-1.5 py-0.5 font-mono text-[10px] text-cyan-200">
            {getTraumaLevelBadge(selectedFacility.trauma_level)}
          </span>
          <span className="text-slate-600">•</span>
          <span>{getDistrictLabelTr(selectedFacility.district_slug)}</span>
          {selectedFacility.neighborhood && (
            <>
              <span className="text-slate-600">/</span>
              <span className="text-slate-300">{selectedFacility.neighborhood}</span>
            </>
          )}
        </>
      }
      flyToTitle="Kamerayı Hastaneye Odakla"
      onFlyTo={handleFlyToHospital}
      onClose={clearSelection}
      footer={
        activeDiversionsFromThis.length > 0 ? (
          <div className="mt-2.5 flex items-center justify-between gap-2 rounded-xl border border-red-500/35 bg-red-500/12 px-2.5 py-1.5 text-[11px]">
            <div className="flex items-center gap-1.5 text-red-200">
              <AlertTriangle className="h-3.5 w-3.5 shrink-0 text-red-400" />
              <span className="font-semibold">
                {activeDiversionsFromThis.length} hastaneye otomatik sevk aktif
              </span>
            </div>
            <span className="font-mono text-[10px] font-bold text-emerald-300 tabular-nums">
              {formatNumber(
                activeDiversionsFromThis.reduce(
                  (acc, a) => acc + safeNum(a.diverted_patients, 0),
                  0,
                ),
              )}{' '}
              hasta
            </span>
          </div>
        ) : null
      }
    >
      <div className="mt-2.5 grid grid-cols-4 gap-1.5">
        <div className="hud-card rounded-lg px-2 py-1.5">
          <div className="text-[9px] uppercase text-slate-400">Acil Doluluk</div>
          <div className="font-mono text-xs font-bold tabular-nums" style={{ color: statusMeta.hex }}>
            %{safeFixed(erPct, 0)}
          </div>
        </div>
        <div className="hud-card rounded-lg px-2 py-1.5">
          <div className="text-[9px] uppercase text-slate-400">Boş Acil Yatak</div>
          <div className="font-mono text-xs font-bold text-emerald-200 tabular-nums">
            {formatNumber(freeBeds)}
            <span className="text-[9px] font-normal text-slate-400">/{formatNumber(erBeds)}</span>
          </div>
        </div>
        <div className="hud-card rounded-lg px-2 py-1.5">
          <div className="flex items-center gap-0.5 text-[9px] uppercase text-slate-400">
            <HeartPulse className="h-2.5 w-2.5 text-cyan-300" />
            <span>Yoğun Bakım</span>
          </div>
          <div className="font-mono text-xs font-bold text-cyan-200 tabular-nums">
            %{safeFixed(icuPct, 0)}
          </div>
        </div>
        <div className="hud-card rounded-lg px-2 py-1.5">
          <div className="flex items-center gap-0.5 text-[9px] uppercase text-slate-400">
            <Ambulance className="h-2.5 w-2.5 text-emerald-300" />
            <span>Hazır 112</span>
          </div>
          <div className="font-mono text-xs font-bold text-slate-100 tabular-nums">
            {formatNumber(ambulances)}
          </div>
        </div>
      </div>

      <div className="mt-2 space-y-1">
        <div className="flex items-center justify-between text-[10px]">
          <span className="text-slate-400">
            Toplam Yatak Kapasitesi: {formatNumber(safeNum(selectedFacility.bed_capacity, 0))}
          </span>
          <span className="font-mono font-semibold text-slate-200 tabular-nums">
            {isSurged ? `+${formatNumber(surgeAdded)} ek acil vaka • ` : ''}%{safeFixed(erPct, 1)}
          </span>
        </div>
        <div className="h-1.5 w-full overflow-hidden rounded-full bg-slate-900/90">
          <div
            className="h-full rounded-full transition-all duration-500"
            style={{
              width: `${Math.max(3, Math.min(100, erPct))}%`,
              backgroundColor: statusMeta.hex,
              boxShadow: `0 0 10px ${statusMeta.hex}`,
            }}
          />
        </div>
      </div>

      <div className="mt-3 grid grid-cols-3 gap-1.5">
        <button
          type="button"
          disabled={isMutating}
          onClick={() => handleSurge(30)}
          className="flex items-center justify-center gap-1 rounded-xl border border-amber-400/55 bg-amber-500/18 px-2 py-2 text-[11px] font-semibold text-amber-100 transition hover:bg-amber-500/30 disabled:opacity-50 cursor-pointer"
        >
          <Activity className="h-3.5 w-3.5 shrink-0 text-amber-300" />
          <span className="truncate">Acil Yoğunluk (+30)</span>
        </button>

        <button
          type="button"
          disabled={isMutating}
          onClick={() => handleSurge(75)}
          className="flex items-center justify-center gap-1 rounded-xl border border-red-400/65 bg-red-500/22 px-2 py-2 text-[11px] font-semibold text-red-100 shadow-[0_0_14px_rgba(239,68,68,0.22)] transition hover:bg-red-500/34 disabled:opacity-50 cursor-pointer"
        >
          <Siren className="h-3.5 w-3.5 shrink-0 text-red-300" />
          <span className="truncate">Tam Dolum & Sevk (+75)</span>
        </button>

        <button
          type="button"
          disabled={isMutating}
          onClick={handleIsochroneAroundHospital}
          className="flex items-center justify-center gap-1 rounded-xl border border-cyan-400/55 bg-cyan-500/18 px-2 py-2 text-[11px] font-semibold text-cyan-100 transition hover:bg-cyan-500/30 disabled:opacity-50 cursor-pointer"
        >
          <Radar className="h-3.5 w-3.5 shrink-0 text-cyan-300" />
          <span className="truncate">5/10/15 dk Erişim</span>
        </button>
      </div>

      {isSurged && (
        <button
          type="button"
          disabled={isMutating}
          onClick={() => handleSurge(0)}
          className="mt-2 flex w-full items-center justify-center gap-1.5 rounded-xl border border-emerald-400/60 bg-emerald-500/20 px-3 py-1.5 text-xs font-semibold text-emerald-100 transition hover:bg-emerald-500/32 disabled:opacity-50 cursor-pointer"
        >
          <RotateCcw className="h-3.5 w-3.5 text-emerald-300" />
          <span>Normalleştir (0)</span>
        </button>
      )}
    </FloatingControlPopover>
  );
}

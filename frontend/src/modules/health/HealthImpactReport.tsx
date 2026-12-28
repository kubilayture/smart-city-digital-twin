import { Activity, AlertTriangle, Ambulance, ArrowRight, MapPin, Radar } from 'lucide-react';
import { cn, formatCompact, formatNumber } from '../../lib/utils';
import { ScenarioActionRow } from '../../components/analytics/ScenarioActionRow';
import {
  getBandColorMeta,
  getDistrictLabelTr,
  getErOccupancyColorHex,
  safeFixed,
  safeNum,
} from './utils';
import type {
  ActiveIsochrone,
  DiversionArc,
  HealthSummary,
  NearestHospitalItem,
} from './types';

interface HealthImpactReportProps {
  summary?: HealthSummary;
  hospitalsCount: number;
  activeIso: ActiveIsochrone | null;
  diversionArcs: DiversionArc[];
  trafficSpeedFactor: number;
  hasActiveCrisis: boolean;
  hasAnySimulation: boolean;
  isMutating: boolean;
  isSaving: boolean;
  savedToast: boolean;
  onFlyToOrigin: (lng: number, lat: number) => void;
  onSelectNearest: (nh: NearestHospitalItem) => void;
  onFlyToDiversion: (arc: DiversionArc) => void;
  onReset: () => void;
  onSave: () => void;
}

export function HealthImpactReport({
  summary,
  hospitalsCount,
  activeIso,
  diversionArcs,
  trafficSpeedFactor,
  hasActiveCrisis,
  hasAnySimulation,
  isMutating,
  isSaving,
  savedToast,
  onFlyToOrigin,
  onSelectNearest,
  onFlyToDiversion,
  onReset,
  onSave,
}: HealthImpactReportProps) {
  const avgEr = safeNum(summary?.avg_er_occupancy_pct, 0);

  return (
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
            : `${safeNum(summary?.total_hospitals, hospitalsCount)} HASTANE`}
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
              safeNum(summary?.total_diverted_patients, 0) > 0 ? 'text-red-300' : 'text-slate-300',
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
            onClick={() => onFlyToOrigin(activeIso.lng, activeIso.lat)}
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
                      <span className="font-mono text-[10px] font-bold" style={{ color: meta.hex }}>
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

          {Array.isArray(activeIso.nearest_hospitals) && activeIso.nearest_hospitals.length > 0 && (
            <div>
              <div className="mb-1 text-[10px] font-semibold uppercase tracking-wider text-cyan-200">
                En Yakın Uygun Hastaneler
              </div>
              <div className="hud-scroll max-h-[126px] space-y-1 overflow-y-auto pr-0.5">
                {activeIso.nearest_hospitals.slice(0, 5).map((nh, idx) => (
                  <button
                    key={`${nh.hospital_id}-${idx}`}
                    type="button"
                    onClick={() => onSelectNearest(nh)}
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
            <span className="font-mono tabular-nums">{diversionArcs.length} sevk hattı</span>
          </div>
          <div className="hud-scroll max-h-[128px] space-y-1.5 overflow-y-auto pr-0.5">
            {diversionArcs.map((arc, idx) => (
              <button
                key={arc.id ?? `${arc.from_hospital_id}-${arc.to_hospital_id}-${idx}`}
                type="button"
                onClick={() => onFlyToDiversion(arc)}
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
                  <span className="truncate font-semibold text-emerald-200">{arc.to_name}</span>
                </div>
              </button>
            ))}
          </div>
        </div>
      )}

      <div className="mt-3">
        <ScenarioActionRow
          saveTone="emerald"
          resetDisabled={isMutating || !hasAnySimulation}
          saveDisabled={isSaving}
          savedToast={savedToast}
          onReset={onReset}
          onSave={onSave}
        />
      </div>
    </div>
  );
}

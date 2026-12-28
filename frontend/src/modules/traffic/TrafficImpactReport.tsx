import { Activity, AlertTriangle, ArrowRight, GitFork } from 'lucide-react';
import { cn, formatNumber } from '../../lib/utils';
import { ScenarioActionRow } from '../../components/analytics/ScenarioActionRow';
import {
  getCongestionColorHex,
  getTrafficDistrictLabelTr,
  INCIDENT_BADGE_TAG_TR,
} from './utils';
import type {
  ActiveTrafficIncident,
  DiversionRoute,
  GridlockedStreet,
  TrafficNetworkResponse,
} from './types';

interface TrafficImpactReportProps {
  network?: TrafficNetworkResponse;
  isMutating: boolean;
  isSaving: boolean;
  savedToast: boolean;
  onSelectIncident: (inc: ActiveTrafficIncident) => void;
  onSelectGridlocked: (st: GridlockedStreet) => void;
  onSelectDiversion: (route: DiversionRoute) => void;
  onReset: () => void;
  onSave: () => void;
}

export function TrafficImpactReport({
  network,
  isMutating,
  isSaving,
  savedToast,
  onSelectIncident,
  onSelectGridlocked,
  onSelectDiversion,
  onReset,
  onSave,
}: TrafficImpactReportProps) {
  const summary = network?.summary;
  const activeIncidents = network?.active_incidents ?? [];
  const diversionRoutes = network?.diversion_routes ?? [];
  const gridlockedStreets = network?.gridlocked_streets ?? [];
  const hasActiveIncidents = (summary?.active_incidents_count ?? 0) > 0;
  const avgSpeed = summary?.avg_speed_kmh ?? 0;
  const baselineSpeed = summary?.baseline_avg_speed_kmh ?? 0;
  const congestionIdx = summary?.congestion_index ?? 0;

  return (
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
              hasActiveIncidents ? 'uppercase text-rose-200' : 'text-slate-100',
            )}
          >
            {hasActiveIncidents ? 'YÖNLENDİRME & KİLİTLENME RAPORU' : 'Canlı Trafik & Akış Raporu'}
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
          <div className="flex flex-wrap gap-1">
            {activeIncidents.map((inc) => (
              <button
                key={inc.edge_id}
                type="button"
                onClick={() => onSelectIncident(inc)}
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

          {gridlockedStreets.length > 0 && (
            <div>
              <div className="mb-1 flex items-center justify-between text-[10px] font-semibold uppercase tracking-wider text-red-200">
                <span>Kilitlenen / Darboğaz Sokaklar</span>
                <span className="font-mono tabular-nums">{gridlockedStreets.length} sokak</span>
              </div>
              <div className="hud-scroll max-h-[126px] space-y-1 overflow-y-auto pr-0.5">
                {gridlockedStreets.map((st) => (
                  <button
                    key={st.edge_id}
                    type="button"
                    onClick={() => onSelectGridlocked(st)}
                    className="flex w-full items-center justify-between gap-2 rounded-lg border border-red-500/45 bg-red-950/45 px-2 py-1.5 text-left transition hover:border-red-400/75 hover:bg-red-900/50 cursor-pointer"
                  >
                    <div className="min-w-0">
                      <div className="truncate text-[11px] font-semibold text-red-100">
                        {st.road_name}
                      </div>
                      <div className="truncate text-[9px] text-red-200/75">
                        {getTrafficDistrictLabelTr(st.district_slug)} • {st.neighborhood}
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
                      onClick={() => onSelectDiversion(route)}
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

          <ScenarioActionRow
            resetDisabled={isMutating}
            saveDisabled={isSaving}
            savedToast={savedToast}
            saveTone="amber"
            onReset={onReset}
            onSave={onSave}
          />
        </div>
      )}
    </div>
  );
}

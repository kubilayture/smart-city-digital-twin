import { Activity, AlertTriangle, Building2, GraduationCap } from 'lucide-react';
import { cn, formatCompact, formatNumber } from '../../lib/utils';
import { ScenarioActionRow } from '../../components/analytics/ScenarioActionRow';
import { getFacilityLabelTr, getWaterDistrictLabelTr } from './utils';
import type { AffectedFacility, AffectedNeighborhood, WaterNetworkResponse } from './types';

interface WaterImpactReportProps {
  network?: WaterNetworkResponse;
  hasImpact: boolean;
  isMutating: boolean;
  isSaving: boolean;
  savedToast: boolean;
  onFlyToNeighborhood: (nb: AffectedNeighborhood) => void;
  onFlyToFacility: (fac: AffectedFacility) => void;
  onReset: () => void;
  onSave: () => void;
}

export function WaterImpactReport({
  network,
  hasImpact,
  isMutating,
  isSaving,
  savedToast,
  onFlyToNeighborhood,
  onFlyToFacility,
  onReset,
  onSave,
}: WaterImpactReportProps) {
  const summary = network?.summary;
  const openValvesCount = summary
    ? Math.max(0, summary.total_valves - summary.closed_valves - summary.throttled_valves)
    : 0;

  return (
    <div
      className={cn(
        'rounded-xl border p-3 transition-all',
        hasImpact
          ? 'border-red-500/55 bg-gradient-to-br from-red-950/65 via-[#180a16]/85 to-amber-950/40 shadow-[0_0_24px_rgba(239,68,68,0.18)]'
          : 'hud-card',
      )}
    >
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-1.5">
          {hasImpact ? (
            <AlertTriangle className="h-4 w-4 animate-pulse text-red-400" />
          ) : (
            <Activity className="h-4 w-4 text-cyan-400" />
          )}
          <h3
            className={cn(
              'text-xs font-bold tracking-wide',
              hasImpact ? 'uppercase text-red-200' : 'text-slate-100',
            )}
          >
            {hasImpact ? 'KRİTİK ETKİ RAPORU' : 'Anlık Şebeke Sağlığı'}
          </h3>
        </div>
        <span
          className={cn(
            'rounded-md border px-1.5 py-0.5 font-mono text-[10px] font-semibold',
            hasImpact
              ? 'border-red-400/50 bg-red-500/20 text-red-200'
              : 'border-emerald-500/35 bg-emerald-500/15 text-emerald-300',
          )}
        >
          {hasImpact ? 'KESİNTİ AKTİF' : 'STABİL'}
        </span>
      </div>

      <div className="mt-2.5 grid grid-cols-3 gap-1.5">
        <div className="rounded-lg border border-slate-800/80 bg-slate-950/65 px-2 py-1.5">
          <div className="text-[9px] text-slate-400">Açık Vana</div>
          <div className="font-mono text-xs font-bold text-cyan-300 tabular-nums">
            {openValvesCount}/{summary?.total_valves ?? 0}
          </div>
        </div>
        <div className="rounded-lg border border-slate-800/80 bg-slate-950/65 px-2 py-1.5">
          <div className="text-[9px] text-slate-400">Ort. Basınç</div>
          <div className="font-mono text-xs font-bold text-slate-100 tabular-nums">
            {(summary?.avg_pressure_bar ?? 0).toFixed(2)}{' '}
            <span className="text-[9px] font-normal text-slate-400">bar</span>
          </div>
        </div>
        <div className="rounded-lg border border-slate-800/80 bg-slate-950/65 px-2 py-1.5">
          <div className="text-[9px] text-slate-400">Debi Kaybı</div>
          <div
            className={cn(
              'font-mono text-xs font-bold tabular-nums',
              (summary?.flow_loss_ls ?? 0) > 0 ? 'text-amber-300' : 'text-emerald-300',
            )}
          >
            {(summary?.flow_loss_ls ?? 0).toFixed(0)}{' '}
            <span className="text-[9px] font-normal text-slate-400">L/s</span>
          </div>
        </div>
      </div>

      {!hasImpact ? (
        <p className="mt-2 text-[11px] leading-snug text-slate-400">
          Tüm pilot şebekelerde ({summary?.total_pipes ?? 0} hat) su akışı normal. Haritada
          herhangi bir vanaya veya boruya tıklayarak anlık kesinti simülasyonu başlatın.
        </p>
      ) : (
        <div className="mt-3 space-y-2.5">
          <div className="flex items-center justify-between rounded-xl border border-red-400/35 bg-red-950/55 px-3 py-2">
            <div>
              <div className="text-[10px] font-medium uppercase tracking-wider text-red-200/80">
                Etkilenen Nüfus
              </div>
              <div className="font-mono text-2xl font-extrabold leading-tight text-white tabular-nums">
                {formatNumber(summary?.affected_population ?? 0)}
              </div>
            </div>
            <div className="space-y-1 text-right font-mono text-[10px] tabular-nums">
              <div className="text-red-300">
                {summary?.closed_valves ?? 0} Kapalı • {summary?.throttled_valves ?? 0} Kısık
              </div>
              {(summary?.burst_pipes ?? 0) > 0 && (
                <div className="font-semibold text-rose-300">
                  {summary?.burst_pipes} Boru Patlağı
                </div>
              )}
              <div className="text-amber-200">
                {summary?.affected_neighborhoods_count ?? 0} Mahalle •{' '}
                {summary?.affected_streets_count ?? 0} Sokak
              </div>
            </div>
          </div>

          {(network?.affected_neighborhoods?.length ?? 0) > 0 && (
            <div>
              <div className="mb-1 text-[10px] font-semibold uppercase tracking-wider text-slate-300">
                Etkilenen Mahalleler
              </div>
              <div className="flex flex-wrap gap-1">
                {network!.affected_neighborhoods.map((nb) => (
                  <button
                    key={`${nb.district_slug}-${nb.name}`}
                    type="button"
                    onClick={() => onFlyToNeighborhood(nb)}
                    title={`${nb.name} — ${formatNumber(nb.affected_population)} kişi (${nb.pressure_bar.toFixed(1)} bar)`}
                    className={cn(
                      'inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-[10px] font-medium transition hover:brightness-125 cursor-pointer',
                      nb.impact_level === 'no_water'
                        ? 'border-red-400/50 bg-red-500/20 text-red-100'
                        : 'border-amber-400/45 bg-amber-500/18 text-amber-100',
                    )}
                  >
                    <span>{nb.name}</span>
                    <span className="font-mono text-[9px] opacity-80 tabular-nums">
                      ({formatCompact(nb.affected_population)})
                    </span>
                  </button>
                ))}
              </div>
            </div>
          )}

          {(network?.affected_facilities?.length ?? 0) > 0 && (
            <div>
              <div className="mb-1 flex items-center justify-between text-[10px] font-semibold uppercase tracking-wider text-red-200">
                <span>Risk Altındaki Kritik Tesisler</span>
                <span className="font-mono tabular-nums">
                  {summary?.affected_hospitals_count ?? 0} Hastane •{' '}
                  {summary?.affected_schools_count ?? 0} Okul
                </span>
              </div>
              <div className="hud-scroll max-h-[115px] space-y-1 overflow-y-auto pr-0.5">
                {network!.affected_facilities.map((fac) => {
                  const labelTr = getFacilityLabelTr(fac.facility_type, fac.domain);
                  return (
                    <button
                      key={fac.id}
                      type="button"
                      onClick={() => onFlyToFacility(fac)}
                      className="flex w-full items-center justify-between gap-2 rounded-lg border border-red-500/30 bg-slate-950/75 px-2 py-1.5 text-left transition hover:border-red-400/60 hover:bg-red-950/40 cursor-pointer"
                    >
                      <div className="flex min-w-0 items-center gap-1.5">
                        {labelTr === 'Hastane' ? (
                          <Building2 className="h-3.5 w-3.5 shrink-0 text-red-400" />
                        ) : (
                          <GraduationCap className="h-3.5 w-3.5 shrink-0 text-amber-400" />
                        )}
                        <div className="min-w-0">
                          <div className="truncate text-[11px] font-semibold text-slate-100">
                            {fac.name}
                          </div>
                          <div className="truncate text-[9px] text-slate-400">
                            {getWaterDistrictLabelTr(fac.district_slug)} • {fac.neighborhood}
                          </div>
                        </div>
                      </div>
                      <span
                        className={cn(
                          'shrink-0 rounded border px-1.5 py-0.5 text-[9px] font-bold',
                          fac.impact_level === 'no_water'
                            ? 'border-red-400/50 bg-red-500/25 text-red-200'
                            : 'border-amber-400/50 bg-amber-500/20 text-amber-200',
                        )}
                      >
                        {labelTr}
                      </span>
                    </button>
                  );
                })}
              </div>
            </div>
          )}

          {(network?.affected_streets?.length ?? 0) > 0 && (
            <div>
              <div className="mb-1 text-[10px] font-semibold uppercase tracking-wider text-slate-300">
                Etkilenen Sokaklar ({network!.affected_streets.length})
              </div>
              <div className="hud-scroll max-h-[104px] space-y-1 overflow-y-auto rounded-lg border border-slate-800/80 bg-slate-950/55 p-1.5">
                {network!.affected_streets.map((st, idx) => (
                  <div
                    key={`${st.district_slug}-${st.street_name}-${idx}`}
                    className="flex items-center justify-between gap-2 rounded px-1.5 py-0.5 text-[10px] hover:bg-slate-800/50"
                  >
                    <div className="min-w-0">
                      <span className="font-medium text-slate-200">{st.street_name}</span>
                      <span className="ml-1.5 text-[9px] text-slate-400">{st.neighborhood}</span>
                    </div>
                    <span
                      className={cn(
                        'shrink-0 font-mono font-semibold tabular-nums',
                        st.status === 'no_water' || st.status === 'burst'
                          ? 'text-red-400'
                          : 'text-amber-300',
                      )}
                    >
                      {st.pressure_bar.toFixed(1)} bar
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}

          <ScenarioActionRow
            resetLabel="Tüm Vanaları Sıfırla"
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

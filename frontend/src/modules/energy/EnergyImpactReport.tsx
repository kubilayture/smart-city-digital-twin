import {
  Activity,
  AlertTriangle,
  ArrowRight,
  Building2,
  GraduationCap,
  RefreshCw,
  ZapOff,
} from 'lucide-react';
import { cn, formatNumber } from '../../lib/utils';
import { ScenarioActionRow } from '../../components/analytics/ScenarioActionRow';
import {
  ENERGY_IMPACT_META,
  getEnergyDistrictLabelTr,
  getEnergyFacilityLabelTr,
  getUtilizationColorHex,
  hasVoltageInName,
  isHospitalFacility,
} from './utils';
import type {
  AffectedEnergyFacility,
  AffectedEnergyNeighborhood,
  EnergySummary,
  EnergyNode,
  LoadTransferItem,
} from './types';

interface EnergyImpactReportProps {
  summary?: EnergySummary;
  faultedNodes: EnergyNode[];
  loadTransfers: LoadTransferItem[];
  affectedNeighborhoods: AffectedEnergyNeighborhood[];
  affectedFacilities: AffectedEnergyFacility[];
  hasActiveOutageOrStress: boolean;
  isMutating: boolean;
  isSaving: boolean;
  savedToast: boolean;
  onFlyToNode: (node: EnergyNode) => void;
  onFlyToTransfer: (tr: LoadTransferItem) => void;
  onFlyToNeighborhood: (nb: AffectedEnergyNeighborhood) => void;
  onFlyToFacility: (fac: AffectedEnergyFacility) => void;
  onReset: () => void;
  onSave: () => void;
}

export function EnergyImpactReport({
  summary,
  faultedNodes,
  loadTransfers,
  affectedNeighborhoods,
  affectedFacilities,
  hasActiveOutageOrStress,
  isMutating,
  isSaving,
  savedToast,
  onFlyToNode,
  onFlyToTransfer,
  onFlyToNeighborhood,
  onFlyToFacility,
  onReset,
  onSave,
}: EnergyImpactReportProps) {
  const avgUtil = summary?.avg_utilization_pct ?? 0;
  const hasBlackout = (summary?.blackout_neighborhoods_count ?? 0) > 0;

  return (
    <div
      className={cn(
        'rounded-xl border p-3 transition-all',
        hasActiveOutageOrStress
          ? hasBlackout || (summary?.faulted_count ?? 0) > 0
            ? 'border-red-500/55 bg-gradient-to-br from-red-950/70 via-[#1a0a1e]/90 to-cyan-950/40 shadow-[0_0_24px_rgba(239,68,68,0.22)]'
            : 'border-amber-500/55 bg-gradient-to-br from-amber-950/60 via-[#1a1024]/88 to-purple-950/40 shadow-[0_0_20px_rgba(245,158,11,0.18)]'
          : 'hud-card',
      )}
    >
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-1.5">
          {hasActiveOutageOrStress ? (
            <AlertTriangle className="h-4 w-4 animate-pulse text-red-400" />
          ) : (
            <Activity className="h-4 w-4 text-purple-400" />
          )}
          <h3
            className={cn(
              'text-xs font-bold tracking-wide',
              hasActiveOutageOrStress ? 'text-red-200 uppercase' : 'text-slate-100',
            )}
          >
            {hasActiveOutageOrStress
              ? 'ENERJİ KESİNTİSİ & YÜK AKTARIM RAPORU'
              : 'Canlı Şebeke & Kesinti Raporu'}
          </h3>
        </div>

        <span
          className={cn(
            'shrink-0 rounded-md border px-1.5 py-0.5 font-mono text-[10px] font-semibold',
            hasActiveOutageOrStress
              ? 'border-red-400/55 bg-red-500/20 text-red-200'
              : 'border-emerald-500/35 bg-emerald-500/15 text-emerald-300',
          )}
        >
          {hasActiveOutageOrStress ? `${summary?.faulted_count ?? 0} ARIZA` : 'DENGELİ ŞEBEKE'}
        </span>
      </div>

      {/* 4 Summary KPIs */}
      <div className="mt-2.5 grid grid-cols-2 gap-1.5">
        <div className="rounded-lg border border-slate-800/80 bg-slate-950/65 px-2.5 py-1.5">
          <div className="text-[9px] text-slate-400">Toplam Yük</div>
          <div className="font-mono text-xs font-bold text-purple-300 tabular-nums">
            {formatNumber(summary?.total_load_mw ?? 0, 1)}{' '}
            <span className="text-[9px] font-normal text-slate-400">MW</span>
          </div>
        </div>

        <div className="rounded-lg border border-slate-800/80 bg-slate-950/65 px-2.5 py-1.5">
          <div className="text-[9px] text-slate-400">Ort. Kullanım</div>
          <div
            className="font-mono text-xs font-bold tabular-nums"
            style={{ color: getUtilizationColorHex(avgUtil, hasBlackout) }}
          >
            %{avgUtil.toFixed(1)}
          </div>
        </div>

        <div className="rounded-lg border border-slate-800/80 bg-slate-950/65 px-2.5 py-1.5">
          <div className="text-[9px] text-slate-400">Kesilen Yük</div>
          <div
            className={cn(
              'font-mono text-xs font-bold tabular-nums',
              (summary?.shed_mw ?? 0) > 0 ? 'text-red-300' : 'text-slate-300',
            )}
          >
            {(summary?.shed_mw ?? 0).toFixed(1)}{' '}
            <span className="text-[9px] font-normal text-slate-400">MW</span>
          </div>
        </div>

        <div className="rounded-lg border border-slate-800/80 bg-slate-950/65 px-2.5 py-1.5">
          <div className="text-[9px] text-slate-400">Etkilenen Nüfus</div>
          <div
            className={cn(
              'font-mono text-xs font-bold tabular-nums',
              (summary?.affected_population ?? 0) > 0 ? 'text-amber-300' : 'text-emerald-300',
            )}
          >
            {formatNumber(summary?.affected_population ?? 0)}{' '}
            <span className="text-[9px] font-normal text-slate-400">kişi</span>
          </div>
        </div>
      </div>

      {!hasActiveOutageOrStress ? (
        <p className="mt-2 text-[11px] leading-snug text-slate-400">
          {summary?.total_substations ?? 0} ana trafo merkezi ve{' '}
          {summary?.total_transformers ?? 0} dağıtım trafosu normal çalışma aralığında. Haritada
          herhangi bir 3B trafo kulesine tıklayarak arıza veya yedek fider aktarımı simüle edin.
        </p>
      ) : (
        <div className="mt-3 space-y-2.5">
          {faultedNodes.length > 0 && (
            <div>
              <div className="mb-1 text-[10px] font-semibold uppercase tracking-wider text-red-200">
                Aktif Trafo Arızaları
              </div>
              <div className="flex flex-wrap gap-1">
                {faultedNodes.map((n) => (
                  <button
                    key={n.id}
                    type="button"
                    onClick={() => onFlyToNode(n)}
                    className="inline-flex items-center gap-1 rounded-md border border-red-400/55 bg-red-500/22 px-2 py-0.5 text-[10px] font-semibold text-red-100 transition hover:bg-red-500/35 cursor-pointer"
                  >
                    <ZapOff className="h-2.5 w-2.5 text-red-300" />
                    <span>{n.name}</span>
                    {!hasVoltageInName(n.name) && (
                      <span className="font-mono text-[9px] text-red-200/90">
                        ({n.voltage_kv}kV)
                      </span>
                    )}
                  </button>
                ))}
              </div>
            </div>
          )}

          {loadTransfers.length > 0 && (
            <div>
              <div className="mb-1 flex items-center justify-between text-[10px] font-semibold uppercase tracking-wider text-cyan-200">
                <span className="flex items-center gap-1">
                  <RefreshCw className="h-3 w-3 text-cyan-400" />
                  Yedek Fider Yük Aktarımları
                </span>
                <span className="font-mono tabular-nums">{loadTransfers.length} aktarım</span>
              </div>
              <div className="hud-scroll max-h-[120px] space-y-1.5 overflow-y-auto pr-0.5">
                {loadTransfers.map((tr, idx) => (
                  <button
                    key={`${tr.from_node_id}-${tr.to_node_id}-${idx}`}
                    type="button"
                    onClick={() => onFlyToTransfer(tr)}
                    className="w-full rounded-lg border border-cyan-400/45 bg-cyan-950/45 px-2.5 py-1.5 text-left transition hover:border-cyan-300/75 cursor-pointer"
                  >
                    <div className="flex items-center justify-between gap-2 text-[10px]">
                      <span className="font-mono font-bold text-cyan-200 tabular-nums">
                        +{tr.transferred_mw.toFixed(1)} MW
                      </span>
                      <span
                        className={cn(
                          'rounded px-1.5 py-0.5 font-mono text-[9px] font-semibold tabular-nums',
                          tr.backup_utilization_pct >= 95
                            ? 'bg-amber-500/25 text-amber-200'
                            : 'bg-cyan-500/20 text-cyan-200',
                        )}
                      >
                        Yedek Kull. %{Math.round(tr.backup_utilization_pct)}
                      </span>
                    </div>
                    <div className="mt-1 flex items-center gap-1 text-[10px] text-slate-200">
                      <span className="truncate font-medium">{tr.from_name}</span>
                      <ArrowRight className="h-3 w-3 shrink-0 text-cyan-400" />
                      <span className="truncate font-semibold text-cyan-100">{tr.to_name}</span>
                    </div>
                  </button>
                ))}
              </div>
            </div>
          )}

          {affectedNeighborhoods.length > 0 && (
            <div>
              <div className="mb-1 flex items-center justify-between text-[10px] font-semibold uppercase tracking-wider text-amber-200">
                <span>Etkilenen Mahalleler</span>
                <span className="font-mono tabular-nums">
                  {affectedNeighborhoods.length} mahalle
                </span>
              </div>
              <div className="hud-scroll max-h-[120px] space-y-1 overflow-y-auto pr-0.5">
                {affectedNeighborhoods.map((nb, idx) => {
                  const meta = ENERGY_IMPACT_META[nb.impact_level];
                  return (
                    <button
                      key={`${nb.district_slug}-${nb.name}-${idx}`}
                      type="button"
                      onClick={() => onFlyToNeighborhood(nb)}
                      className="flex w-full items-center justify-between gap-2 rounded-lg border border-slate-800/90 bg-slate-950/60 px-2 py-1.5 text-left transition hover:border-purple-400/50 cursor-pointer"
                    >
                      <div className="min-w-0">
                        <div className="flex items-center gap-1.5">
                          <span className="truncate text-[11px] font-semibold text-slate-100">
                            {nb.name}
                          </span>
                          <span
                            className={cn(
                              'shrink-0 rounded border px-1 py-0.2 text-[8.5px] font-semibold',
                              meta?.badgeClass,
                            )}
                          >
                            {meta?.label ?? nb.impact_level}
                          </span>
                        </div>
                        <div className="text-[9px] text-slate-400">
                          {getEnergyDistrictLabelTr(nb.district_slug)} •{' '}
                          {formatNumber(nb.affected_population)} kişi
                        </div>
                      </div>
                      <div className="shrink-0 font-mono text-[10px] font-bold text-amber-300 tabular-nums">
                        {nb.shed_mw > 0 ? `-${nb.shed_mw.toFixed(1)} MW` : 'Aktif'}
                      </div>
                    </button>
                  );
                })}
              </div>
            </div>
          )}

          {affectedFacilities.length > 0 && (
            <div>
              <div className="mb-1 flex items-center justify-between text-[10px] font-semibold uppercase tracking-wider text-rose-200">
                <span>Kritik Tesisler</span>
                <span className="font-mono tabular-nums">
                  {summary?.affected_hospitals_count ?? 0} Hastane •{' '}
                  {summary?.affected_schools_count ?? 0} Okul
                </span>
              </div>
              <div className="hud-scroll max-h-[126px] space-y-1 overflow-y-auto pr-0.5">
                {affectedFacilities.map((fac) => {
                  const isHosp = isHospitalFacility(fac.facility_type, fac.domain);
                  return (
                    <button
                      key={fac.id}
                      type="button"
                      onClick={() => onFlyToFacility(fac)}
                      className={cn(
                        'flex w-full items-center justify-between gap-2 rounded-lg border px-2 py-1.5 text-left transition cursor-pointer',
                        fac.generator_active
                          ? 'border-emerald-400/45 bg-emerald-950/35 hover:border-emerald-300/70'
                          : 'border-red-500/40 bg-red-950/35 hover:border-red-400/70',
                      )}
                    >
                      <div className="flex min-w-0 items-center gap-1.5">
                        {isHosp ? (
                          <Building2 className="h-3.5 w-3.5 shrink-0 text-emerald-300" />
                        ) : (
                          <GraduationCap className="h-3.5 w-3.5 shrink-0 text-amber-300" />
                        )}
                        <div className="min-w-0">
                          <div className="truncate text-[11px] font-semibold text-slate-100">
                            {fac.name}
                          </div>
                          <div className="truncate text-[9px] text-slate-400">
                            {getEnergyFacilityLabelTr(fac.facility_type, fac.domain)} •{' '}
                            {fac.neighborhood}
                          </div>
                        </div>
                      </div>

                      {fac.generator_active ? (
                        <span className="shrink-0 rounded border border-emerald-400/55 bg-emerald-500/22 px-1.5 py-0.5 font-mono text-[8.5px] font-bold text-emerald-200">
                          [JENERATÖR AKTİF]
                        </span>
                      ) : (
                        <span
                          className={cn(
                            'shrink-0 rounded border px-1.5 py-0.5 text-[8.5px] font-bold',
                            ENERGY_IMPACT_META[fac.impact_level]?.badgeClass,
                          )}
                        >
                          {ENERGY_IMPACT_META[fac.impact_level]?.label ?? fac.impact_level}
                        </span>
                      )}
                    </button>
                  );
                })}
              </div>
            </div>
          )}

          <ScenarioActionRow
            saveTone="purple"
            resetDisabled={isMutating}
            saveDisabled={isSaving}
            savedToast={savedToast}
            onReset={onReset}
            onSave={onSave}
          />
        </div>
      )}
    </div>
  );
}

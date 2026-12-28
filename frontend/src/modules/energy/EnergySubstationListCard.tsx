import { Power, ZapOff } from 'lucide-react';
import { cn } from '../../lib/utils';
import { DistrictFilterSelect } from '../../components/hud/DistrictFilterSelect';
import {
  ENERGY_NODE_STATUS_META,
  getEnergyDistrictLabelTr,
  hasVoltageInName,
} from './utils';
import type { EnergyDistrictFilter, EnergyNode } from './types';

interface EnergySubstationListCardProps {
  districtFilter: EnergyDistrictFilter;
  availableDistricts: string[];
  quickNodes: EnergyNode[];
  selectedNodeId: string | null;
  isMutating: boolean;
  onDistrictFilterChange: (slug: string) => void;
  onFlyToNode: (node: EnergyNode) => void;
  onToggleFault: (node: EnergyNode) => void;
}

export function EnergySubstationListCard({
  districtFilter,
  availableDistricts,
  quickNodes,
  selectedNodeId,
  isMutating,
  onDistrictFilterChange,
  onFlyToNode,
  onToggleFault,
}: EnergySubstationListCardProps) {
  return (
    <div className="hud-card rounded-xl p-3">
      <div className="flex items-center justify-between gap-2">
        <div>
          <h3 className="text-xs font-semibold text-slate-100">
            Hızlı Trafo Kontrol Listesi
          </h3>
          <p className="text-[10px] text-slate-400">
            Satıra tıklayıp odaklayın, tek tıkla arıza tetikleyin
          </p>
        </div>
        <span className="rounded bg-slate-900/90 px-1.5 py-0.5 font-mono text-[10px] text-purple-300 tabular-nums">
          {quickNodes.length} düğüm
        </span>
      </div>

      <div className="mt-2">
        <DistrictFilterSelect
          value={districtFilter}
          onChange={onDistrictFilterChange}
          availableDistricts={availableDistricts}
          accentClass="border-purple-400/55 bg-purple-500/20 text-purple-100"
        />
      </div>

      <div className="hud-scroll mt-2 max-h-[205px] space-y-1.5 overflow-y-auto pr-0.5">
        {quickNodes.length === 0 ? (
          <div className="space-y-1.5 py-5 text-center text-[11px] text-slate-500">
            <div>
              {districtFilter === 'all'
                ? 'Enerji şebekesi verileri yükleniyor...'
                : `${getEnergyDistrictLabelTr(districtFilter)} için kayıtlı trafo bulunamadı.`}
            </div>
            {districtFilter !== 'all' && (
              <button
                type="button"
                onClick={() => onDistrictFilterChange('all')}
                className="rounded-md border border-purple-500/35 bg-purple-500/15 px-2 py-0.5 text-[10px] font-semibold text-purple-200 hover:bg-purple-500/25 cursor-pointer"
              >
                Tüm İlçeleri Göster
              </button>
            )}
          </div>
        ) : (
          quickNodes.map((n) => {
            const isSelected = selectedNodeId === n.id;
            const isFaulted = n.status === 'fault';
            const meta = ENERGY_NODE_STATUS_META[n.status];
            return (
              <div
                key={n.id}
                onClick={() => onFlyToNode(n)}
                className={cn(
                  'flex cursor-pointer items-center justify-between gap-2 rounded-lg border px-2 py-1.5 transition',
                  isSelected
                    ? 'border-purple-400/65 bg-purple-500/18'
                    : isFaulted
                      ? 'border-red-500/45 bg-red-950/30 hover:border-red-400/70'
                      : 'border-slate-800/80 bg-slate-950/55 hover:border-purple-500/35 hover:bg-slate-900/80',
                )}
              >
                <div className="min-w-0">
                  <div className="flex items-center gap-1.5">
                    <span
                      className="h-2 w-2 shrink-0 rounded-full"
                      style={{ backgroundColor: meta?.hex ?? '#a855f7' }}
                    />
                    <span className="truncate text-[11px] font-semibold text-slate-100">
                      {n.name}
                    </span>
                    {!hasVoltageInName(n.name) && (
                      <span className="shrink-0 rounded bg-slate-800/90 px-1 py-0.2 font-mono text-[8.5px] text-purple-300">
                        {n.voltage_kv}kV
                      </span>
                    )}
                  </div>
                  <div className="mt-0.5 flex items-center gap-1.5 text-[10px] text-slate-400">
                    <span className="truncate">
                      {getEnergyDistrictLabelTr(n.district_slug)} • {n.neighborhood}
                    </span>
                    <span className="font-mono text-purple-300/90 tabular-nums">
                      %{Math.round(n.utilization_pct)}
                    </span>
                  </div>
                </div>

                <button
                  type="button"
                  disabled={isMutating}
                  onClick={(ev) => {
                    ev.stopPropagation();
                    onToggleFault(n);
                  }}
                  className={cn(
                    'inline-flex shrink-0 items-center gap-1 rounded-md border px-2 py-1 text-[10px] font-semibold transition disabled:opacity-50 cursor-pointer',
                    isFaulted
                      ? 'border-emerald-400/55 bg-emerald-500/20 text-emerald-200 hover:bg-emerald-500/32'
                      : 'border-red-400/45 bg-red-500/15 text-red-200 hover:bg-red-500/28',
                  )}
                >
                  {isFaulted ? (
                    <>
                      <Power className="h-3 w-3" />
                      <span>Geri Ver</span>
                    </>
                  ) : (
                    <>
                      <ZapOff className="h-3 w-3" />
                      <span>Arıza</span>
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

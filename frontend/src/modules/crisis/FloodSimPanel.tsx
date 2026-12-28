import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { CloudRain, Droplets, MapPin, Play, RotateCcw, Zap } from 'lucide-react';
import { cn, formatCompact } from '../../lib/utils';
import { useCommandStore } from '../../store/useCommandStore';
import { invalidateAllCityModules } from '../../lib/queryInvalidation';
import { useSafeFlyTo } from '../../hooks/useSafeFlyTo';
import { fetchFloodStatus, resetFloodSim, runFloodSim } from './hazardApi';

export function FloodSimPanel() {
  const queryClient = useQueryClient();
  const activeCitySlug = useCommandStore((s) => s.activeCitySlug);
  const safeFlyTo = useSafeFlyTo();

  const { data: flood } = useQuery({
    queryKey: ['flood-status', activeCitySlug],
    queryFn: fetchFloodStatus,
    staleTime: 10_000,
  });

  const [rainRate, setRainRate] = useState<number>(55);
  const [durationHr, setDurationHr] = useState<number>(2.5);
  const [coupleInfra, setCoupleInfra] = useState<boolean>(true);

  const simMutation = useMutation({
    mutationFn: runFloodSim,
    onSuccess: (updated) => {
      queryClient.setQueryData(['flood-status', activeCitySlug], updated);
      const worst = updated.basins[0];
      if (worst) safeFlyTo(worst.lng, worst.lat, { zoom: 12.2, pitch: 54 });
      if (coupleInfra) invalidateAllCityModules(queryClient, activeCitySlug);
    },
  });

  const resetMutation = useMutation({
    mutationFn: () => resetFloodSim(true),
    onSuccess: (updated) => {
      queryClient.setQueryData(['flood-status', activeCitySlug], updated);
      invalidateAllCityModules(queryClient, activeCitySlug);
    },
  });

  const isPending = simMutation.isPending || resetMutation.isPending;
  const summary = flood?.summary;

  return (
    <div className="space-y-3">
      <div className="hud-card rounded-xl p-3">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-1.5">
            <CloudRain className="h-4 w-4 text-sky-400" />
            <h3 className="text-xs font-bold text-slate-100">
              Kentsel Sel &amp; Alt Geçit Taşkını (SCS-CN)
            </h3>
          </div>
          <span
            className={cn(
              'rounded border px-1.5 py-0.5 font-mono text-[9.5px] font-bold',
              flood?.active
                ? 'border-sky-400/55 bg-sky-500/20 text-sky-200'
                : 'border-slate-700 bg-slate-900 text-slate-400',
            )}
          >
            {flood?.active ? `${summary?.max_water_depth_m.toFixed(2)} m` : 'KURU'}
          </span>
        </div>

        <div className="mt-3 space-y-2">
          <div>
            <div className="flex justify-between text-[10px]">
              <span className="text-slate-400">Yağış Şiddeti</span>
              <span className="font-mono font-bold text-sky-300 tabular-nums">
                {rainRate} mm/saat
              </span>
            </div>
            <input
              type="range"
              min={15}
              max={110}
              step={5}
              value={rainRate}
              onChange={(e) => setRainRate(Number(e.target.value))}
              className="mt-1 h-1.5 w-full cursor-pointer appearance-none rounded-lg bg-slate-800 accent-sky-400"
            />
          </div>

          <div>
            <div className="flex justify-between text-[10px]">
              <span className="text-slate-400">Sağanak Süresi</span>
              <span className="font-mono font-bold text-cyan-300 tabular-nums">
                {durationHr.toFixed(1)} saat ({(rainRate * durationHr).toFixed(0)} mm)
              </span>
            </div>
            <input
              type="range"
              min={0.5}
              max={6}
              step={0.5}
              value={durationHr}
              onChange={(e) => setDurationHr(Number(e.target.value))}
              className="mt-1 h-1.5 w-full cursor-pointer appearance-none rounded-lg bg-slate-800 accent-cyan-400"
            />
          </div>
        </div>

        <label className="mt-2.5 flex cursor-pointer items-center justify-between gap-2 rounded-lg border border-slate-800 bg-slate-950/65 px-2.5 py-1.5 text-[10.5px] text-slate-300">
          <span>Alt Geçit Trafik &amp; Trafo Kuplajı</span>
          <input
            type="checkbox"
            checked={coupleInfra}
            onChange={(e) => setCoupleInfra(e.target.checked)}
            className="h-3.5 w-3.5 accent-sky-400"
          />
        </label>

        <div className="mt-2.5 grid grid-cols-2 gap-1.5">
          <button
            type="button"
            disabled={isPending}
            onClick={() =>
              simMutation.mutate({
                rain_mm_per_hour: rainRate,
                duration_hours: durationHr,
                couple_infrastructure: coupleInfra,
              })
            }
            className="flex items-center justify-center gap-1.5 rounded-lg border border-sky-400/55 bg-sky-500/22 px-2 py-1.5 text-[11px] font-semibold text-sky-100 hover:bg-sky-500/35 disabled:opacity-50 cursor-pointer"
          >
            <Play className="h-3 w-3 fill-current" />
            <span>Sel Simüle Et</span>
          </button>

          <button
            type="button"
            disabled={isPending}
            onClick={() =>
              simMutation.mutate({
                duration_hours: durationHr,
                use_live_rain: true,
                couple_infrastructure: coupleInfra,
              })
            }
            className="flex items-center justify-center gap-1.5 rounded-lg border border-emerald-400/45 bg-emerald-500/18 px-2 py-1.5 text-[10px] font-semibold text-emerald-100 hover:bg-emerald-500/30 disabled:opacity-50 cursor-pointer"
          >
            <Droplets className="h-3 w-3" />
            <span>Canlı Yağışı Aktar</span>
          </button>
        </div>

        {flood?.active && (
          <button
            type="button"
            disabled={isPending}
            onClick={() => resetMutation.mutate()}
            className="mt-1.5 flex w-full items-center justify-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900/75 py-1 text-[10.5px] font-semibold text-slate-300 hover:text-white cursor-pointer"
          >
            <RotateCcw className="h-3 w-3" />
            <span>Taşkını &amp; Kapanan Yolları Sıfırla</span>
          </button>
        )}
      </div>

      {/* Results & Basin List */}
      <div className="hud-card rounded-xl p-3 space-y-2.5">
        {flood?.active && summary && (
          <div className="grid grid-cols-2 gap-1.5">
            <div className="rounded-lg border border-slate-800 bg-slate-950/65 px-2.5 py-1.5">
              <div className="text-[9px] text-slate-400">Maks. Su Derinliği</div>
              <div className="font-mono text-xs font-bold text-sky-300 tabular-nums">
                {summary.max_water_depth_m.toFixed(2)} m
              </div>
            </div>
            <div className="rounded-lg border border-slate-800 bg-slate-950/65 px-2.5 py-1.5">
              <div className="text-[9px] text-slate-400">Kapalı Alt Geçit</div>
              <div className="font-mono text-xs font-bold text-orange-300 tabular-nums">
                {summary.closed_underpasses_count} / {summary.total_basins}
              </div>
            </div>
            <div className="rounded-lg border border-slate-800 bg-slate-950/65 px-2.5 py-1.5">
              <div className="text-[9px] text-slate-400">Riskli Trafo Havzası</div>
              <div className="font-mono text-xs font-bold text-rose-300 tabular-nums">
                {summary.substation_risk_count} bölge
              </div>
            </div>
            <div className="rounded-lg border border-slate-800 bg-slate-950/65 px-2.5 py-1.5">
              <div className="text-[9px] text-slate-400">Etkilenen Nüfus</div>
              <div className="font-mono text-xs font-bold text-amber-200 tabular-nums">
                {formatCompact(summary.affected_population)} kişi
              </div>
            </div>
          </div>
        )}

        <div>
          <div className="mb-1 flex items-center justify-between text-[10px] font-semibold uppercase tracking-wider text-sky-200">
            <span>Dere Yatakları &amp; Alt Geçitler</span>
            <span className="font-mono">{flood?.basins.length ?? 0} havza</span>
          </div>
          <div className="hud-scroll max-h-[210px] space-y-1.5 overflow-y-auto pr-0.5">
            {(flood?.basins ?? []).map((b) => (
              <button
                key={b.id}
                type="button"
                onClick={() => safeFlyTo(b.lng, b.lat, { zoom: 14.4, pitch: 54 })}
                className="flex w-full items-center justify-between gap-2 rounded-lg border border-slate-800 bg-slate-950/65 px-2.5 py-1.5 text-left transition hover:border-sky-400/50 cursor-pointer"
              >
                <div className="min-w-0">
                  <div className="flex items-center gap-1 text-[10.5px] font-semibold text-slate-100">
                    <MapPin className="h-2.5 w-2.5 shrink-0" style={{ color: b.hex }} />
                    <span className="truncate">{b.name}</span>
                  </div>
                  <div className="flex items-center gap-1.5 text-[9px] text-slate-400">
                    <span>CN {b.curve_number} • Drenaj {b.drainage_cap_mmh} mm/sa</span>
                    {b.substation_at_risk && (
                      <span className="inline-flex items-center gap-0.5 text-rose-300">
                        <Zap className="h-2.5 w-2.5" /> Trafo Riski
                      </span>
                    )}
                  </div>
                </div>
                <span
                  className="shrink-0 rounded border px-1.5 py-0.5 font-mono text-[9.5px] font-bold tabular-nums"
                  style={{ borderColor: `${b.hex}77`, color: b.hex, backgroundColor: `${b.hex}1c` }}
                >
                  {b.water_depth_m.toFixed(2)} m
                </span>
              </button>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}

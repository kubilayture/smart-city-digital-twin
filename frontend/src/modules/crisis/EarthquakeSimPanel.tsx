import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Activity, Crosshair, MapPin, Play, RotateCcw, ShieldAlert } from 'lucide-react';
import { cn, formatCompact, formatNumber } from '../../lib/utils';
import { useCommandStore } from '../../store/useCommandStore';
import { invalidateAllCityModules } from '../../lib/queryInvalidation';
import { useSafeFlyTo } from '../../hooks/useSafeFlyTo';
import { useCrisisStore } from './useCrisisStore';
import { fetchEarthquakeStatus, resetEarthquakeSim, runEarthquakeSim } from './hazardApi';
import type { FaultPreset } from './hazardTypes';

export function EarthquakeSimPanel() {
  const queryClient = useQueryClient();
  const activeCitySlug = useCommandStore((s) => s.activeCitySlug);
  const earthquakePinMode = useCrisisStore((s) => s.earthquakePinMode);
  const toggleEarthquakePinMode = useCrisisStore((s) => s.toggleEarthquakePinMode);
  const setEarthquakePinMode = useCrisisStore((s) => s.setEarthquakePinMode);
  const safeFlyTo = useSafeFlyTo();

  const { data: eq } = useQuery({
    queryKey: ['earthquake-status', activeCitySlug],
    queryFn: fetchEarthquakeStatus,
    staleTime: 10_000,
  });

  const [selectedPresetId, setSelectedPresetId] = useState<string>('');
  const [magnitude, setMagnitude] = useState<number>(7.2);
  const [depthKm, setDepthKm] = useState<number>(11);
  const [coupleInfra, setCoupleInfra] = useState<boolean>(true);

  const simMutation = useMutation({
    mutationFn: runEarthquakeSim,
    onSuccess: (updated) => {
      queryClient.setQueryData(['earthquake-status', activeCitySlug], updated);
      setEarthquakePinMode(false);
      if (updated.event) {
        safeFlyTo(updated.event.lng, updated.event.lat, { zoom: 10.6, pitch: 52, bearing: -10 });
      }
      if (coupleInfra) invalidateAllCityModules(queryClient, activeCitySlug);
    },
  });

  const resetMutation = useMutation({
    mutationFn: () => resetEarthquakeSim(true),
    onSuccess: (updated) => {
      queryClient.setQueryData(['earthquake-status', activeCitySlug], updated);
      invalidateAllCityModules(queryClient, activeCitySlug);
    },
  });

  const presets = eq?.presets ?? [];
  const activePreset = presets.find((p) => p.id === selectedPresetId) ?? presets[0];
  const summary = eq?.summary;
  const isPending = simMutation.isPending || resetMutation.isPending;

  const handleChoosePreset = (p: FaultPreset) => {
    setSelectedPresetId(p.id);
    setMagnitude(p.default_magnitude);
    setDepthKm(p.default_depth_km);
  };

  const handleSimulate = () => {
    simMutation.mutate({
      scenario_id: activePreset?.id ?? null,
      magnitude,
      depth_km: depthKm,
      couple_infrastructure: coupleInfra,
    });
  };

  return (
    <div className="space-y-3">
      {/* Control Card */}
      <div className="hud-card rounded-xl p-3">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-1.5">
            <Activity className="h-4 w-4 text-rose-400" />
            <h3 className="text-xs font-bold text-slate-100">
              Deprem Şiddet, Enkaz &amp; AFAD Toplanma
            </h3>
          </div>
          <span
            className={cn(
              'rounded border px-1.5 py-0.5 font-mono text-[9.5px] font-bold',
              eq?.active
                ? 'border-rose-400/55 bg-rose-500/20 text-rose-200'
                : 'border-slate-700 bg-slate-900 text-slate-400',
            )}
          >
            {eq?.active ? `MMI ${summary?.max_mmi_roman}` : 'HAZIR'}
          </span>
        </div>

        {/* City Fault Presets */}
        <div className="mt-2.5 grid grid-cols-2 gap-1.5">
          {presets.map((p) => {
            const active = activePreset?.id === p.id;
            return (
              <button
                key={p.id}
                type="button"
                onClick={() => handleChoosePreset(p)}
                className={cn(
                  'rounded-lg border px-2 py-1.5 text-left transition cursor-pointer',
                  active
                    ? 'border-rose-400/65 bg-rose-500/20 text-rose-100'
                    : 'border-slate-800 bg-slate-950/65 text-slate-400 hover:border-rose-500/35 hover:text-slate-100',
                )}
              >
                <div className="truncate text-[10.5px] font-semibold">{p.short_label}</div>
                <div className="truncate text-[9px] opacity-75">{p.name}</div>
              </button>
            );
          })}
        </div>

        {/* Magnitude & Depth Sliders */}
        <div className="mt-3 space-y-2">
          <div>
            <div className="flex justify-between text-[10px]">
              <span className="text-slate-400">Moment Büyüklüğü (Mw)</span>
              <span className="font-mono font-bold text-rose-300 tabular-nums">
                M {magnitude.toFixed(1)}
              </span>
            </div>
            <input
              type="range"
              min={5.4}
              max={7.6}
              step={0.1}
              value={magnitude}
              onChange={(e) => setMagnitude(Number(e.target.value))}
              className="mt-1 h-1.5 w-full cursor-pointer appearance-none rounded-lg bg-slate-800 accent-rose-400"
            />
          </div>

          <div>
            <div className="flex justify-between text-[10px]">
              <span className="text-slate-400">Odak Derinliği</span>
              <span className="font-mono font-bold text-amber-300 tabular-nums">
                {depthKm.toFixed(0)} km
              </span>
            </div>
            <input
              type="range"
              min={6}
              max={25}
              step={1}
              value={depthKm}
              onChange={(e) => setDepthKm(Number(e.target.value))}
              className="mt-1 h-1.5 w-full cursor-pointer appearance-none rounded-lg bg-slate-800 accent-amber-400"
            />
          </div>
        </div>

        {/* 4-Motor Coupling Switch */}
        <label className="mt-2.5 flex cursor-pointer items-center justify-between gap-2 rounded-lg border border-slate-800 bg-slate-950/65 px-2.5 py-1.5 text-[10.5px] text-slate-300">
          <span>4-Motor Altyapı Kuplajı (Su / Trafik / Enerji / 112)</span>
          <input
            type="checkbox"
            checked={coupleInfra}
            onChange={(e) => setCoupleInfra(e.target.checked)}
            className="h-3.5 w-3.5 accent-rose-400"
          />
        </label>

        {/* Actions */}
        <div className="mt-2.5 grid grid-cols-2 gap-1.5">
          <button
            type="button"
            disabled={isPending}
            onClick={handleSimulate}
            className="flex items-center justify-center gap-1.5 rounded-lg border border-rose-400/55 bg-rose-500/25 px-2.5 py-1.5 text-[11px] font-semibold text-rose-100 transition hover:bg-rose-500/38 disabled:opacity-50 cursor-pointer"
          >
            <Play className="h-3 w-3 fill-current" />
            <span>Deprem Simüle Et</span>
          </button>

          <button
            type="button"
            onClick={toggleEarthquakePinMode}
            className={cn(
              'flex items-center justify-center gap-1.5 rounded-lg border px-2 py-1.5 text-[10.5px] font-semibold transition cursor-pointer',
              earthquakePinMode
                ? 'border-amber-300/75 bg-amber-500/28 text-amber-50'
                : 'border-cyan-400/40 bg-cyan-500/15 text-cyan-200 hover:bg-cyan-500/25',
            )}
          >
            <Crosshair className="h-3 w-3" />
            <span>{earthquakePinMode ? 'Haritaya Tıklayın' : 'Üs Noktası Seç'}</span>
          </button>
        </div>

        {eq?.active && (
          <button
            type="button"
            disabled={isPending}
            onClick={() => resetMutation.mutate()}
            className="mt-1.5 flex w-full items-center justify-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900/75 py-1 text-[10.5px] font-semibold text-slate-300 hover:text-white cursor-pointer"
          >
            <RotateCcw className="h-3 w-3" />
            <span>Deprem &amp; Bağlı Altyapıyı Sıfırla</span>
          </button>
        )}
      </div>

      {/* KPIs */}
      {eq?.active && summary && (
        <div className="hud-card rounded-xl p-3 space-y-2.5">
          <div className="grid grid-cols-2 gap-1.5">
            <div className="rounded-lg border border-slate-800 bg-slate-950/65 px-2.5 py-1.5">
              <div className="text-[9px] text-slate-400">Maks. Yer İvmesi / MMI</div>
              <div className="font-mono text-xs font-bold text-rose-300 tabular-nums">
                {summary.max_pga_g.toFixed(2)}g · MMI {summary.max_mmi_roman}
              </div>
            </div>
            <div className="rounded-lg border border-slate-800 bg-slate-950/65 px-2.5 py-1.5">
              <div className="text-[9px] text-slate-400">Ağır Hasarlı Bina (Tahmin)</div>
              <div className="font-mono text-xs font-bold text-amber-300 tabular-nums">
                {formatNumber(summary.heavy_damaged_buildings)}
              </div>
            </div>
            <div className="rounded-lg border border-slate-800 bg-slate-950/65 px-2.5 py-1.5">
              <div className="text-[9px] text-slate-400">Toplanma İhtiyacı</div>
              <div className="font-mono text-xs font-bold text-cyan-200 tabular-nums">
                {formatCompact(summary.displaced_population)} kişi
              </div>
            </div>
            <div className="rounded-lg border border-slate-800 bg-slate-950/65 px-2.5 py-1.5">
              <div className="text-[9px] text-slate-400">AFAD Alan Kapasite Açığı</div>
              <div
                className={cn(
                  'font-mono text-xs font-bold tabular-nums',
                  summary.assembly_deficit_people > 0 ? 'text-rose-300' : 'text-emerald-300',
                )}
              >
                {summary.assembly_deficit_people > 0
                  ? `-${formatCompact(summary.assembly_deficit_people)}`
                  : 'Yeterli'}
              </div>
            </div>
          </div>

          {(eq.event?.coupled_actions?.length ?? 0) > 0 && (
            <div className="rounded-lg border border-rose-500/30 bg-rose-950/30 p-2">
              <div className="mb-1 flex items-center gap-1 text-[9.5px] font-bold uppercase text-rose-200">
                <ShieldAlert className="h-3 w-3" />
                Tetiklenen Altyapı Kuplajları
              </div>
              <ul className="space-y-0.5 text-[10px] text-slate-300">
                {eq.event!.coupled_actions.map((act, i) => (
                  <li key={i} className="truncate">• {act}</li>
                ))}
              </ul>
            </div>
          )}

          {/* AFAD Assembly Areas Occupancy List */}
          <div>
            <div className="mb-1 flex items-center justify-between text-[10px] font-semibold uppercase tracking-wider text-emerald-200">
              <span>AFAD Toplanma Alanları</span>
              <span className="font-mono">{eq.assembly_areas.length} alan</span>
            </div>
            <div className="hud-scroll max-h-[175px] space-y-1 overflow-y-auto pr-0.5">
              {eq.assembly_areas.slice(0, 8).map((a) => (
                <button
                  key={a.id}
                  type="button"
                  onClick={() => safeFlyTo(a.lng, a.lat, { zoom: 14.5, pitch: 55 })}
                  className="flex w-full items-center justify-between gap-2 rounded-lg border border-slate-800 bg-slate-950/65 px-2 py-1.5 text-left transition hover:border-cyan-400/45 cursor-pointer"
                >
                  <div className="min-w-0">
                    <div className="flex items-center gap-1 text-[10.5px] font-semibold text-slate-100">
                      <MapPin className="h-2.5 w-2.5 shrink-0 text-emerald-400" />
                      <span className="truncate">{a.name}</span>
                    </div>
                    <div className="text-[9px] text-slate-400 tabular-nums">
                      {formatCompact(a.assigned_people)} / {formatCompact(a.capacity_people)} kişi
                    </div>
                  </div>
                  <span
                    className={cn(
                      'shrink-0 rounded border px-1.5 py-0.5 font-mono text-[9.5px] font-bold tabular-nums',
                      a.status === 'overloaded'
                        ? 'border-rose-400/55 bg-rose-500/20 text-rose-200'
                        : a.status === 'busy'
                          ? 'border-amber-400/50 bg-amber-500/20 text-amber-200'
                          : 'border-emerald-400/45 bg-emerald-500/18 text-emerald-200',
                    )}
                  >
                    %{Math.round(a.occupancy_pct)}
                  </span>
                </button>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

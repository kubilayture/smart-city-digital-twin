import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Bus, MapPin, Play, RotateCcw, TrainFront } from 'lucide-react';
import { requestJson } from '../../lib/httpClient';
import { cn, formatCompact, formatNumber } from '../../lib/utils';
import { useCommandStore } from '../../store/useCommandStore';
import { invalidateDomainQueries } from '../../lib/queryInvalidation';
import { useSafeFlyTo } from '../../hooks/useSafeFlyTo';

export interface TransitDisruptionStatus {
  city: string;
  active: boolean;
  lines: {
    id: string;
    name: string;
    mode: string;
    mode_label: string;
    color: string;
    hourly_capacity: number;
    coordinates: [number, number][];
  }[];
  disruption: {
    line_id: string;
    line_name: string;
    mode: string;
    mode_label: string;
    color: string;
    duration_minutes: number;
    mode_shift_auto_pct: number;
    midpoint: [number, number];
    coordinates: [number, number][];
    coupled_actions: string[];
  } | null;
  station_hotspots: {
    id: string;
    name: string;
    lng: number;
    lat: number;
    waiting_passengers: number;
    extra_buses_needed: number;
  }[];
  parallel_roads: { id: string; name: string; district_slug: string; lng: number; lat: number }[];
  summary: {
    displaced_passengers: number;
    displaced_per_hour: number;
    injected_vehicles_vph: number;
    required_shuttle_buses: number;
    surface_demand_added_pct: number;
    impacted_corridors_count: number;
  };
}

export const fetchTransitDisruptionStatus = (): Promise<TransitDisruptionStatus> =>
  requestJson<TransitDisruptionStatus>('/traffic/transit-disruption/status', undefined, 'Traffic API');

export function TrafficTransitDisruptionPanel() {
  const queryClient = useQueryClient();
  const activeCitySlug = useCommandStore((s) => s.activeCitySlug);
  const safeFlyTo = useSafeFlyTo();

  const { data } = useQuery({
    queryKey: ['transit-disruption-status', activeCitySlug],
    queryFn: fetchTransitDisruptionStatus,
    staleTime: 10_000,
  });

  const [selectedLineId, setSelectedLineId] = useState<string>('');
  const [durationMin, setDurationMin] = useState<number>(60);
  const [autoShiftPct, setAutoShiftPct] = useState<number>(42);
  const [coupleTraffic, setCoupleTraffic] = useState<boolean>(true);

  const simMutation = useMutation({
    mutationFn: (lineId: string) =>
      requestJson<TransitDisruptionStatus>(
        '/traffic/simulate/transit-disruption',
        {
          method: 'POST',
          body: JSON.stringify({
            line_id: lineId,
            duration_minutes: durationMin,
            mode_shift_auto_pct: autoShiftPct,
            couple_traffic: coupleTraffic,
          }),
        },
        'Traffic API',
      ),
    onSuccess: (updated) => {
      queryClient.setQueryData(['transit-disruption-status', activeCitySlug], updated);
      if (updated.disruption?.midpoint) {
        safeFlyTo(updated.disruption.midpoint[0], updated.disruption.midpoint[1], {
          zoom: 12.6,
          pitch: 54,
        });
      }
      if (coupleTraffic) invalidateDomainQueries(queryClient, 'traffic', activeCitySlug);
    },
  });

  const resetMutation = useMutation({
    mutationFn: () =>
      requestJson('/traffic/simulate/reset', { method: 'POST', body: JSON.stringify({}) }, 'Traffic API'),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['transit-disruption-status', activeCitySlug] });
      invalidateDomainQueries(queryClient, 'traffic', activeCitySlug);
    },
  });

  const lines = data?.lines ?? [];
  const activeLine = lines.find((l) => l.id === selectedLineId) ?? lines[0];
  const summary = data?.summary;
  const isPending = simMutation.isPending || resetMutation.isPending;

  return (
    <div className="space-y-3">
      <div className="hud-card rounded-xl p-3">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-1.5">
            <TrainFront className="h-4 w-4 text-amber-400" />
            <h3 className="text-xs font-bold text-slate-100">
              Toplu Taşıma Çökmesi &amp; Modal Kayma
            </h3>
          </div>
          <span
            className={cn(
              'rounded border px-1.5 py-0.5 font-mono text-[9.5px] font-bold',
              data?.active
                ? 'border-rose-400/55 bg-rose-500/20 text-rose-200'
                : 'border-slate-700 bg-slate-900 text-slate-400',
            )}
          >
            {data?.active ? 'KESİNTİ AKTİF' : `${lines.length} HAT`}
          </span>
        </div>

        {/* Transit Line Selector */}
        <div className="hud-scroll mt-2.5 max-h-[145px] space-y-1 overflow-y-auto pr-0.5">
          {lines.map((ln) => {
            const selected = activeLine?.id === ln.id;
            return (
              <button
                key={ln.id}
                type="button"
                onClick={() => setSelectedLineId(ln.id)}
                className={cn(
                  'flex w-full items-center justify-between gap-2 rounded-lg border px-2 py-1.5 text-left transition cursor-pointer',
                  selected
                    ? 'border-amber-400/65 bg-amber-500/18 text-amber-100'
                    : 'border-slate-800 bg-slate-950/60 text-slate-300 hover:border-amber-500/35',
                )}
              >
                <div className="flex min-w-0 items-center gap-1.5">
                  <span
                    className="h-2.5 w-2.5 shrink-0 rounded-full"
                    style={{ backgroundColor: ln.color }}
                  />
                  <div className="min-w-0">
                    <div className="truncate text-[10.5px] font-semibold">{ln.name}</div>
                    <div className="text-[9px] text-slate-400">{ln.mode_label}</div>
                  </div>
                </div>
                <span className="shrink-0 font-mono text-[9.5px] text-slate-300 tabular-nums">
                  {formatCompact(ln.hourly_capacity)}/sa
                </span>
              </button>
            );
          })}
        </div>

        {/* Sliders */}
        <div className="mt-2.5 space-y-2">
          <div>
            <div className="flex justify-between text-[10px]">
              <span className="text-slate-400">Kesinti Süresi</span>
              <span className="font-mono font-bold text-amber-300">{durationMin} dk</span>
            </div>
            <input
              type="range"
              min={30}
              max={180}
              step={15}
              value={durationMin}
              onChange={(e) => setDurationMin(Number(e.target.value))}
              className="mt-1 h-1.5 w-full cursor-pointer appearance-none rounded-lg bg-slate-800 accent-amber-400"
            />
          </div>

          <div>
            <div className="flex justify-between text-[10px]">
              <span className="text-slate-400">Özel Araç / Taksi Modal Kayması</span>
              <span className="font-mono font-bold text-rose-300">%{autoShiftPct}</span>
            </div>
            <input
              type="range"
              min={20}
              max={70}
              step={5}
              value={autoShiftPct}
              onChange={(e) => setAutoShiftPct(Number(e.target.value))}
              className="mt-1 h-1.5 w-full cursor-pointer appearance-none rounded-lg bg-slate-800 accent-rose-400"
            />
          </div>
        </div>

        <label className="mt-2.5 flex cursor-pointer items-center justify-between gap-2 rounded-lg border border-slate-800 bg-slate-950/65 px-2.5 py-1.5 text-[10.5px] text-slate-300">
          <span>Üst Yüzey Karayolu BPR Kuplajı</span>
          <input
            type="checkbox"
            checked={coupleTraffic}
            onChange={(e) => setCoupleTraffic(e.target.checked)}
            className="h-3.5 w-3.5 accent-amber-400"
          />
        </label>

        <div className="mt-2.5 grid grid-cols-2 gap-1.5">
          <button
            type="button"
            disabled={isPending || !activeLine}
            onClick={() => activeLine && simMutation.mutate(activeLine.id)}
            className="flex items-center justify-center gap-1.5 rounded-lg border border-amber-400/60 bg-amber-500/22 px-2 py-1.5 text-[11px] font-semibold text-amber-100 hover:bg-amber-500/35 disabled:opacity-50 cursor-pointer"
          >
            <Play className="h-3 w-3 fill-current" />
            <span>Hattı Durdur</span>
          </button>

          <button
            type="button"
            disabled={isPending || !data?.active}
            onClick={() => resetMutation.mutate()}
            className="flex items-center justify-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900/75 px-2 py-1.5 text-[11px] font-semibold text-slate-300 hover:text-white disabled:opacity-45 cursor-pointer"
          >
            <RotateCcw className="h-3 w-3" />
            <span>Sıfırla</span>
          </button>
        </div>
      </div>

      {data?.active && summary && (
        <div className="hud-card rounded-xl p-3 space-y-2.5">
          <div className="grid grid-cols-2 gap-1.5">
            <div className="rounded-lg border border-slate-800 bg-slate-950/65 px-2.5 py-1.5">
              <div className="text-[9px] text-slate-400">Etkilenen Yolcu</div>
              <div className="font-mono text-xs font-bold text-rose-300 tabular-nums">
                {formatCompact(summary.displaced_passengers)}
              </div>
            </div>
            <div className="rounded-lg border border-slate-800 bg-slate-950/65 px-2.5 py-1.5">
              <div className="text-[9px] text-slate-400">Yola Taşan Araç/s</div>
              <div className="font-mono text-xs font-bold text-amber-300 tabular-nums">
                +{formatNumber(summary.injected_vehicles_vph)}
              </div>
            </div>
            <div className="rounded-lg border border-slate-800 bg-slate-950/65 px-2.5 py-1.5">
              <div className="flex items-center gap-1 text-[9px] text-slate-400">
                <Bus className="h-2.5 w-2.5 text-cyan-400" /> Gereken Ek Otobüs
              </div>
              <div className="font-mono text-xs font-bold text-cyan-200 tabular-nums">
                {formatNumber(summary.required_shuttle_buses)} körüklü
              </div>
            </div>
            <div className="rounded-lg border border-slate-800 bg-slate-950/65 px-2.5 py-1.5">
              <div className="text-[9px] text-slate-400">Yüzey Trafik Artışı</div>
              <div className="font-mono text-xs font-bold text-orange-300 tabular-nums">
                +{summary.surface_demand_added_pct.toFixed(1)}%
              </div>
            </div>
          </div>

          <div className="space-y-1">
            <div className="text-[10px] font-semibold uppercase text-amber-200">
              Yığılan Aktarma Noktaları
            </div>
            {data.station_hotspots.map((st) => (
              <button
                key={st.id}
                type="button"
                onClick={() => safeFlyTo(st.lng, st.lat, { zoom: 14.5, pitch: 55 })}
                className="flex w-full items-center justify-between gap-2 rounded-lg border border-slate-800 bg-slate-950/65 px-2 py-1.5 text-left hover:border-amber-400/50 cursor-pointer"
              >
                <span className="flex min-w-0 items-center gap-1 text-[10.5px] font-medium text-slate-100">
                  <MapPin className="h-2.5 w-2.5 shrink-0 text-rose-400" />
                  <span className="truncate">{st.name}</span>
                </span>
                <span className="shrink-0 font-mono text-[9.5px] text-amber-300">
                  {formatCompact(st.waiting_passengers)} yolcu · +{st.extra_buses_needed} otobüs
                </span>
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

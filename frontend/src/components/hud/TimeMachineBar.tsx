import { useEffect, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Clock, Pause, Play, Radio, X } from 'lucide-react';
import { fetchTelemetryTimeline } from '../../lib/api';
import { useCommandStore } from '../../store/useCommandStore';
import { cn } from '../../lib/utils';

export function TimeMachineBar() {
  const activeCitySlug = useCommandStore((s) => s.activeCitySlug);
  const timeMachineOpen = useCommandStore((s) => s.timeMachineOpen);
  const timeMachineFrame = useCommandStore((s) => s.timeMachineFrame);
  const toggleTimeMachine = useCommandStore((s) => s.toggleTimeMachine);
  const setTimeMachineFrame = useCommandStore((s) => s.setTimeMachineFrame);

  const [cursorIndex, setCursorIndex] = useState<number>(23);
  const [isPlaying, setIsPlaying] = useState<boolean>(false);
  const [speedMs, setSpeedMs] = useState<number>(900);

  const { data: timeline } = useQuery({
    queryKey: ['telemetry-timeline', activeCitySlug],
    queryFn: () => fetchTelemetryTimeline(24),
    enabled: timeMachineOpen,
    staleTime: 60_000,
    retry: 1,
  });

  const frames = timeline?.frames ?? [];

  // Reset cursor when city or frames change
  useEffect(() => {
    if (frames.length > 0 && cursorIndex >= frames.length) {
      setCursorIndex(frames.length - 1);
    }
  }, [frames.length, cursorIndex]);

  // Playback interval — only updates local cursorIndex; store sync happens cleanly in effect below
  useEffect(() => {
    if (!timeMachineOpen || !isPlaying || frames.length === 0) return;
    const id = window.setInterval(() => {
      setCursorIndex((prev) => (prev + 1 >= frames.length ? 0 : prev + 1));
    }, speedMs);
    return () => window.clearInterval(id);
  }, [timeMachineOpen, isPlaying, frames.length, speedMs]);

  // Sync active historical frame to command store outside render/updater
  useEffect(() => {
    if (!timeMachineOpen || !isPlaying || frames.length === 0) return;
    setTimeMachineFrame(frames[cursorIndex] ?? null);
  }, [timeMachineOpen, isPlaying, cursorIndex, frames, setTimeMachineFrame]);

  if (!timeMachineOpen) return null;

  const currentFrame = timeMachineFrame ?? frames[cursorIndex] ?? null;
  const isHistorical = Boolean(timeMachineFrame);

  const handleScrub = (idx: number) => {
    setIsPlaying(false);
    setCursorIndex(idx);
    setTimeMachineFrame(frames[idx] ?? null);
  };

  const handleReturnLive = () => {
    setIsPlaying(false);
    if (frames.length > 0) setCursorIndex(frames.length - 1);
    setTimeMachineFrame(null);
  };

  return (
    <div className="pointer-events-none fixed inset-x-0 bottom-[74px] z-20 flex justify-center px-3">
      <div className="hud-glass pointer-events-auto flex w-full max-w-[780px] flex-col gap-2 rounded-2xl border border-cyan-400/35 px-4 py-2.5 shadow-2xl">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Clock className="h-4 w-4 text-cyan-300" />
            <span className="text-xs font-bold tracking-wide text-slate-100">
              4D Zaman Makinesi
            </span>
            <span className="rounded bg-cyan-500/15 px-1.5 py-0.5 font-mono text-[10px] text-cyan-200">
              {timeline?.city_name ?? activeCitySlug} · TimescaleDB 24s
            </span>
            {isHistorical && currentFrame ? (
              <span className="rounded border border-amber-400/45 bg-amber-500/18 px-1.5 py-0.5 font-mono text-[10px] font-bold text-amber-200">
                {currentFrame.date_label} {currentFrame.hour_label}
              </span>
            ) : (
              <span className="inline-flex items-center gap-1 rounded border border-emerald-400/45 bg-emerald-500/15 px-1.5 py-0.5 font-mono text-[10px] font-bold text-emerald-300">
                <Radio className="h-2.5 w-2.5" /> CANLI
              </span>
            )}
          </div>

          <div className="flex items-center gap-1.5">
            <button
              type="button"
              onClick={() => {
                if (!isPlaying && frames.length > 0) {
                  setTimeMachineFrame(frames[cursorIndex] ?? frames[0]);
                }
                setIsPlaying((p) => !p);
              }}
              disabled={frames.length === 0}
              className="inline-flex items-center gap-1 rounded-lg border border-cyan-400/45 bg-cyan-500/20 px-2 py-1 text-[11px] font-semibold text-cyan-100 hover:bg-cyan-500/35 disabled:opacity-40 cursor-pointer"
            >
              {isPlaying ? <Pause className="h-3 w-3" /> : <Play className="h-3 w-3" />}
              <span>{isPlaying ? 'Duraklat' : 'Oynat'}</span>
            </button>

            <button
              type="button"
              onClick={() => setSpeedMs((s) => (s === 900 ? 450 : 900))}
              className="rounded-lg border border-slate-700 bg-slate-900/75 px-2 py-1 font-mono text-[10px] font-semibold text-slate-300 hover:border-cyan-400/40 cursor-pointer"
              title="Oynatma hızını değiştir"
            >
              {speedMs === 450 ? '2x' : '1x'}
            </button>

            {isHistorical && (
              <button
                type="button"
                onClick={handleReturnLive}
                className="rounded-lg border border-emerald-400/45 bg-emerald-500/18 px-2 py-1 text-[10.5px] font-semibold text-emerald-200 hover:bg-emerald-500/30 cursor-pointer"
              >
                Canlıya Dön
              </button>
            )}

            <button
              type="button"
              onClick={() => {
                setIsPlaying(false);
                toggleTimeMachine();
              }}
              aria-label="Zaman Makinesini Kapat"
              className="rounded-lg p-1 text-slate-400 hover:bg-slate-800 hover:text-white cursor-pointer"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>

        {/* Scrubber Slider */}
        <div className="flex items-center gap-3">
          <span className="font-mono text-[10px] text-slate-400">
            {frames[0]?.hour_label ?? '-24s'}
          </span>
          <input
            type="range"
            min={0}
            max={Math.max(0, frames.length - 1)}
            value={Math.min(cursorIndex, Math.max(0, frames.length - 1))}
            onChange={(e) => handleScrub(Number(e.target.value))}
            disabled={frames.length === 0}
            aria-label="24 Saatlik Zaman Çizelgesi"
            className="h-1.5 flex-1 accent-cyan-400 cursor-pointer"
          />
          <span className="font-mono text-[10px] text-cyan-300">
            {frames[frames.length - 1]?.hour_label ?? 'Şimdi'}
          </span>
        </div>

        {/* Historical Snapshot 5-Domain Telemetry Strip */}
        {currentFrame && (
          <div className="grid grid-cols-5 gap-1.5 text-center">
            <div className="rounded-lg border border-slate-800/80 bg-slate-950/65 px-2 py-1">
              <div className="text-[9px] text-slate-400">Baraj</div>
              <div className="font-mono text-[11px] font-bold text-cyan-300 tabular-nums">
                %{currentFrame.metrics.water_dam_pct.toFixed(1)}
              </div>
            </div>
            <div className="rounded-lg border border-slate-800/80 bg-slate-950/65 px-2 py-1">
              <div className="text-[9px] text-slate-400">Trafik</div>
              <div
                className={cn(
                  'font-mono text-[11px] font-bold tabular-nums',
                  currentFrame.metrics.traffic_index >= 70
                    ? 'text-rose-300'
                    : 'text-amber-300',
                )}
              >
                %{Math.round(currentFrame.metrics.traffic_index)}
              </div>
            </div>
            <div className="rounded-lg border border-slate-800/80 bg-slate-950/65 px-2 py-1">
              <div className="text-[9px] text-slate-400">Enerji</div>
              <div className="font-mono text-[11px] font-bold text-purple-300 tabular-nums">
                {Math.round(currentFrame.metrics.energy_mw)} MW
              </div>
            </div>
            <div className="rounded-lg border border-slate-800/80 bg-slate-950/65 px-2 py-1">
              <div className="text-[9px] text-slate-400">Acil</div>
              <div className="font-mono text-[11px] font-bold text-emerald-300 tabular-nums">
                %{currentFrame.metrics.health_er_pct.toFixed(1)}
              </div>
            </div>
            <div className="rounded-lg border border-slate-800/80 bg-slate-950/65 px-2 py-1">
              <div className="text-[9px] text-slate-400">Eğitim</div>
              <div className="font-mono text-[11px] font-bold text-indigo-300 tabular-nums">
                %{currentFrame.metrics.education_active_pct.toFixed(1)}
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

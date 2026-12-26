import { useEffect } from 'react';
import { Gauge, Layers, X } from 'lucide-react';
import { useCommandStore } from '../../store/useCommandStore';
import { usePerfTelemetrySnapshot } from '../../lib/usePerfTelemetry';
import { cn } from '../../lib/utils';

const LOD_TIER_META: Record<0 | 1 | 2, { label: string; badgeClass: string }> = {
  0: {
    label: 'Makro',
    badgeClass: 'border-sky-400/45 bg-sky-500/18 text-sky-200',
  },
  1: {
    label: 'İlçe',
    badgeClass: 'border-cyan-400/45 bg-cyan-500/18 text-cyan-200',
  },
  2: {
    label: 'Sokak',
    badgeClass: 'border-emerald-400/45 bg-emerald-500/18 text-emerald-200',
  },
};

export function PerfHudBadge() {
  const showPerfHud = useCommandStore((s) => s.showPerfHud);
  const togglePerfHud = useCommandStore((s) => s.togglePerfHud);
  const storeLod = useCommandStore((s) => s.viewportLod);
  const storeZoom = useCommandStore((s) => s.viewportZoom);

  const snapshot = usePerfTelemetrySnapshot(showPerfHud);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.ctrlKey && e.shiftKey && (e.code === 'KeyP' || e.key.toLowerCase() === 'p')) {
        e.preventDefault();
        togglePerfHud();
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [togglePerfHud]);

  if (!showPerfHud) return null;

  const fps = Number.isFinite(snapshot.fps) ? Math.round(snapshot.fps) : 0;
  const p95 = Number.isFinite(snapshot.frameTimeP95Ms) ? snapshot.frameTimeP95Ms : 0;
  const rawLod = snapshot.lod ?? storeLod ?? 0;
  const lod: 0 | 1 | 2 = rawLod === 2 ? 2 : rawLod === 1 ? 1 : 0;
  const lodMeta = LOD_TIER_META[lod];
  const zoom = Number.isFinite(snapshot.zoom) && snapshot.zoom > 0 ? snapshot.zoom : storeZoom;
  const layers = Number.isFinite(snapshot.activeDeckLayers) ? snapshot.activeDeckLayers : 0;
  const entities = Number.isFinite(snapshot.renderedEntities) ? snapshot.renderedEntities : 0;
  const culledPct = Number.isFinite(snapshot.culledRatioPct)
    ? Math.max(0, Math.min(100, Math.round(snapshot.culledRatioPct)))
    : 0;
  const heapMb =
    typeof snapshot.jsHeapMB === 'number' && Number.isFinite(snapshot.jsHeapMB) && snapshot.jsHeapMB > 0
      ? Math.round(snapshot.jsHeapMB)
      : null;

  const fpsToneClass =
    fps >= 50
      ? 'border-emerald-400/45 bg-emerald-500/18 text-emerald-300'
      : fps >= 30
        ? 'border-amber-400/45 bg-amber-500/18 text-amber-300'
        : 'border-rose-400/55 bg-rose-500/20 text-rose-300';

  return (
    <div
      role="status"
      aria-label="Gerçek Zamanlı Performans ve LOD Telemetrisi"
      className="hud-glass pointer-events-auto fixed top-[74px] left-[64px] z-30 flex items-center gap-1.5 rounded-xl border border-cyan-400/30 px-2.5 py-1.5 text-[11px] shadow-xl md:left-[168px]"
    >
      {/* FPS Pill */}
      <div
        title={`Kare Hızı: ${fps} FPS • P95 Kare Süresi: ${p95.toFixed(1)} ms`}
        className={cn(
          'inline-flex shrink-0 items-center gap-1 rounded-lg border px-1.5 py-0.5 font-mono font-bold tabular-nums whitespace-nowrap',
          fpsToneClass,
        )}
      >
        <Gauge className="h-3 w-3 shrink-0" />
        <span>{fps} FPS</span>
      </div>

      {/* LOD Tier Badge */}
      <span
        title="Viewport Zoom tabanlı Detay Seviyesi (LOD 0: Makro, LOD 1: İlçe, LOD 2: Sokak)"
        className={cn(
          'inline-flex shrink-0 items-center rounded-lg border px-1.5 py-0.5 font-mono text-[10px] font-semibold whitespace-nowrap',
          lodMeta.badgeClass,
        )}
      >
        LOD {lod} · {lodMeta.label}
      </span>

      {/* Zoom */}
      <span className="shrink-0 font-mono text-[10.5px] text-slate-200 tabular-nums whitespace-nowrap">
        <span className="text-slate-400">Z</span> {Number.isFinite(zoom) ? zoom.toFixed(1) : '—'}
      </span>

      <span className="h-3 w-px shrink-0 bg-slate-700/80" />

      {/* Active Deck Layers */}
      <span
        title={`Aktif Deck.gl Katmanı: ${layers} • Çizilen Öğe: ${entities}`}
        className="inline-flex shrink-0 items-center gap-1 font-mono text-[10.5px] text-cyan-200 tabular-nums whitespace-nowrap"
      >
        <Layers className="h-3 w-3 shrink-0 text-cyan-400" />
        <span>{layers} Katman</span>
      </span>

      {/* Viewport Culling Ratio */}
      <span
        title="Görüş alanı dışı elenen (culled) harita varlığı oranı"
        className="shrink-0 rounded bg-slate-900/85 px-1.5 py-0.5 font-mono text-[10px] text-slate-300 tabular-nums whitespace-nowrap"
      >
        Culling %{culledPct}
      </span>

      {/* Optional JS Heap RAM */}
      {heapMb !== null && (
        <span
          title="Chrome JS Heap Bellek Kullanımı"
          className="hidden shrink-0 rounded bg-slate-900/85 px-1.5 py-0.5 font-mono text-[10px] text-purple-200 tabular-nums whitespace-nowrap sm:inline-block"
        >
          RAM {heapMb} MB
        </span>
      )}

      {/* Close Button */}
      <button
        type="button"
        onClick={togglePerfHud}
        title="Performans göstergesini kapat (Ctrl+Shift+P)"
        aria-label="Performans göstergesini kapat"
        className="ml-0.5 shrink-0 rounded-md p-0.5 text-slate-400 transition hover:bg-slate-800 hover:text-white cursor-pointer"
      >
        <X className="h-3 w-3" />
      </button>
    </div>
  );
}

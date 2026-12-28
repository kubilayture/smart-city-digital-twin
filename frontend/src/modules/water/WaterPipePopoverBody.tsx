import { Flame, Wrench } from 'lucide-react';
import { cn } from '../../lib/utils';
import { EDGE_STATUS_META } from './utils';
import type { WaterEdge } from './types';

interface WaterPipePopoverBodyProps {
  edge: WaterEdge;
  isMutating: boolean;
  onToggleBurst: () => void;
}

export function WaterPipePopoverBody({
  edge,
  isMutating,
  onToggleBurst,
}: WaterPipePopoverBodyProps) {
  return (
    <>
      <div className="mt-2.5 grid grid-cols-4 gap-1.5">
        <div className="hud-card rounded-lg px-2 py-1.5">
          <div className="text-[9px] uppercase text-slate-400">Çap</div>
          <div className="font-mono text-xs font-bold text-slate-100 tabular-nums">
            Ø{edge.diameter_mm}
            <span className="ml-0.5 text-[9px] font-normal text-slate-400">mm</span>
          </div>
        </div>
        <div className="hud-card rounded-lg px-2 py-1.5">
          <div className="text-[9px] uppercase text-slate-400">Debi</div>
          <div className="font-mono text-xs font-bold text-cyan-300 tabular-nums">
            {edge.flow_ls.toFixed(1)}
            <span className="ml-0.5 text-[9px] font-normal text-slate-400">L/s</span>
          </div>
        </div>
        <div className="hud-card rounded-lg px-2 py-1.5">
          <div className="text-[9px] uppercase text-slate-400">Basınç</div>
          <div className="font-mono text-xs font-bold text-amber-300 tabular-nums">
            {edge.pressure_bar.toFixed(2)}
            <span className="ml-0.5 text-[9px] font-normal text-slate-400">bar</span>
          </div>
        </div>
        <div className="hud-card rounded-lg px-2 py-1.5">
          <div className="text-[9px] uppercase text-slate-400">Durum</div>
          <div className="mt-0.5 truncate">
            <span
              className={cn(
                'inline-block rounded border px-1 py-0.5 text-[9px] font-semibold',
                EDGE_STATUS_META[edge.status]?.badgeClass,
              )}
            >
              {EDGE_STATUS_META[edge.status]?.label ?? edge.status}
            </span>
          </div>
        </div>
      </div>

      <div className="mt-3">
        <button
          type="button"
          disabled={isMutating}
          onClick={onToggleBurst}
          className={cn(
            'flex w-full items-center justify-center gap-2 rounded-xl border px-3 py-2 text-xs font-semibold transition cursor-pointer disabled:opacity-50',
            edge.status === 'burst'
              ? 'border-emerald-400/60 bg-emerald-500/22 text-emerald-100 hover:bg-emerald-500/32'
              : 'border-rose-400/60 bg-rose-500/22 text-rose-100 hover:bg-rose-500/32 shadow-[0_0_16px_rgba(244,63,94,0.28)]',
          )}
        >
          {edge.status === 'burst' ? (
            <>
              <Wrench className="h-3.5 w-3.5" />
              <span>Patlağı Onar (Normal Akışa Dön)</span>
            </>
          ) : (
            <>
              <Flame className="h-3.5 w-3.5" />
              <span>Boru Patlağı Simüle Et</span>
            </>
          )}
        </button>
      </div>
    </>
  );
}

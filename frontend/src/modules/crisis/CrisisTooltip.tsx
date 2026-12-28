import { cn } from '../../lib/utils';
import { getCrisisDomainMeta, getSeverityBadgeMeta, safeNum } from './utils';
import type { CrisisHoverTarget } from './types';

export function CrisisTooltip({ target }: { target: CrisisHoverTarget }) {
  if (target.kind === 'crisis-hotspot') {
    const domMeta = getCrisisDomainMeta(target.hotspot.domain);
    const sevMeta = getSeverityBadgeMeta(target.hotspot.severity);
    return (
      <div>
        <div className="flex items-center justify-between gap-2">
          <span className="text-sm font-semibold leading-tight text-slate-50">
            {target.hotspot.label}
          </span>
          <span
            className={cn(
              'shrink-0 rounded border px-1.5 py-0.5 font-mono text-[9.5px] font-bold',
              sevMeta.badgeClass,
            )}
          >
            {sevMeta.label}
          </span>
        </div>
        <div className="mt-1 flex items-center gap-1.5 text-[10px]">
          <span className={cn('rounded border px-1.5 py-0.5 font-semibold', domMeta.badgeClass)}>
            {domMeta.tag} {domMeta.label}
          </span>
          <span className="font-mono text-slate-400">
            Ø{Math.round(safeNum(target.hotspot.radius_m, 0))}m
          </span>
        </div>
        <p className="mt-1.5 border-t border-rose-500/20 pt-1.5 text-[11px] leading-snug text-slate-300">
          {target.hotspot.detail}
        </p>
        <div className="mt-1.5 text-[10px] font-medium text-rose-300">
          Odaklanmak için tıklayın →
        </div>
      </div>
    );
  }

  return (
    <div>
      <div className="flex items-center justify-between gap-2">
        <span className="text-sm font-semibold leading-tight text-rose-100">
          Zincirleme Etki Adımı #{target.link.step_order}
        </span>
        <span className="shrink-0 rounded border border-cyan-400/50 bg-cyan-500/18 px-1.5 py-0.5 font-mono text-[10px] font-bold text-cyan-200">
          T+{safeNum(target.link.time_offset_min, 0)} dk
        </span>
      </div>
      <div className="mt-1.5 flex items-center gap-1.5 text-[10.5px]">
        <span
          className="font-semibold"
          style={{ color: getCrisisDomainMeta(target.link.from_domain).hex }}
        >
          {target.link.from_label}
        </span>
        <span className="text-slate-400">→</span>
        <span
          className="font-semibold"
          style={{ color: getCrisisDomainMeta(target.link.to_domain).hex }}
        >
          {target.link.to_label}
        </span>
      </div>
      <p className="mt-1.5 border-t border-rose-500/20 pt-1.5 text-[11px] leading-snug text-slate-300">
        {target.link.description}
      </p>
    </div>
  );
}

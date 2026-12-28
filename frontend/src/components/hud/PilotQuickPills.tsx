import { useCommandStore } from '../../store/useCommandStore';
import { cn } from '../../lib/utils';

type PillAccent = 'cyan' | 'amber' | 'purple' | 'emerald' | 'indigo';

const PILL_STYLES: Record<PillAccent, { container: string; active: string }> = {
  cyan: {
    container: 'border-cyan-500/20',
    active: 'bg-cyan-500/25 text-cyan-100 shadow-[0_0_12px_rgba(6,182,212,0.28)]',
  },
  amber: {
    container: 'border-amber-500/20',
    active: 'bg-amber-500/25 text-amber-100 shadow-[0_0_12px_rgba(245,158,11,0.28)]',
  },
  purple: {
    container: 'border-purple-500/25',
    active: 'bg-purple-500/28 text-purple-100 shadow-[0_0_12px_rgba(168,85,247,0.3)]',
  },
  emerald: {
    container: 'border-emerald-500/25',
    active: 'bg-emerald-500/28 text-emerald-100 shadow-[0_0_12px_rgba(16,185,129,0.3)]',
  },
  indigo: {
    container: 'border-indigo-500/25',
    active: 'bg-indigo-500/28 text-indigo-100 shadow-[0_0_12px_rgba(99,102,241,0.32)]',
  },
};

export function PilotQuickPills({ accent }: { accent: PillAccent }) {
  const activeCitySlug = useCommandStore((s) => s.activeCitySlug);
  const cities = useCommandStore((s) => s.cities);
  const activePilotSlug = useCommandStore((s) => s.activePilotSlug);
  const flyToPreset = useCommandStore((s) => s.flyToPreset);

  const activeCity = cities.find((c) => c.slug === activeCitySlug) ?? cities[0];
  const pilots = activeCity?.pilots ?? [];
  if (pilots.length === 0) return null;

  const style = PILL_STYLES[accent];

  return (
    <div
      className={cn(
        'flex shrink-0 items-center gap-0.5 rounded-xl border bg-slate-950/65 p-0.5',
        style.container,
      )}
    >
      {pilots.map((p) => {
        const active = activePilotSlug === p.slug;
        return (
          <button
            key={p.slug}
            type="button"
            onClick={() => flyToPreset(p.slug)}
            className={cn(
              'shrink-0 whitespace-nowrap rounded-lg px-2 py-1 text-[11px] font-medium transition cursor-pointer',
              active
                ? style.active
                : 'text-slate-400 hover:bg-slate-800/70 hover:text-slate-100',
            )}
          >
            {p.name}
          </button>
        );
      })}
    </div>
  );
}

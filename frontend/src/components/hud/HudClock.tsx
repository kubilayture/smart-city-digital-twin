import { useEffect, useState } from 'react';
import { formatIstanbulClock } from '../../lib/utils';

/**
 * Isolated 1-second clock component so TopHudBar does not re-render every second.
 */
export function HudClock() {
  const [clock, setClock] = useState(() => formatIstanbulClock(new Date()));

  useEffect(() => {
    const id = window.setInterval(() => {
      setClock(formatIstanbulClock(new Date()));
    }, 1000);
    return () => window.clearInterval(id);
  }, []);

  return (
    <div className="hidden shrink-0 flex-col items-end whitespace-nowrap rounded-lg border border-slate-800/80 bg-slate-950/60 px-2 py-1 xl:flex">
      <span className="whitespace-nowrap font-mono text-xs font-semibold leading-none text-slate-100 tabular-nums">
        {clock.time}
      </span>
      <span className="mt-0.5 whitespace-nowrap text-[10px] leading-none text-slate-400">
        {clock.dateStr}
      </span>
    </div>
  );
}

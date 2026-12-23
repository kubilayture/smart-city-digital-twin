import {
  Activity,
  BarChart3,
  Building2,
  Car,
  Compass,
  Droplets,
  GraduationCap,
  HeartPulse,
  Layers,
  Map as MapIcon,
  RotateCcw,
  ShieldAlert,
  Waves,
  Zap,
} from 'lucide-react';
import { useCommandStore } from '../../store/useCommandStore';
import { cn, MODULE_CONFIGS } from '../../lib/utils';
import type { ModuleId } from '../../types';

const MODULE_ITEMS: { id: ModuleId; icon: typeof Activity }[] = [
  { id: 'overview', icon: Activity },
  { id: 'water', icon: Droplets },
  { id: 'traffic', icon: Car },
  { id: 'energy', icon: Zap },
  { id: 'health', icon: HeartPulse },
  { id: 'education', icon: GraduationCap },
  { id: 'crisis', icon: ShieldAlert },
];

export function LeftModuleDock() {
  const activeModule = useCommandStore((s) => s.activeModule);
  const setActiveModule = useCommandStore((s) => s.setActiveModule);
  const show3DBuildings = useCommandStore((s) => s.show3DBuildings);
  const show3DColumns = useCommandStore((s) => s.show3DColumns);
  const showMartinMvt = useCommandStore((s) => s.showMartinMvt);
  const showSeismicLayer = useCommandStore((s) => s.showSeismicLayer);
  const is3DPitch = useCommandStore((s) => s.is3DPitch);
  const toggle3DBuildings = useCommandStore((s) => s.toggle3DBuildings);
  const toggle3DColumns = useCommandStore((s) => s.toggle3DColumns);
  const toggleMartinMvt = useCommandStore((s) => s.toggleMartinMvt);
  const toggleSeismicLayer = useCommandStore((s) => s.toggleSeismicLayer);
  const toggle3DPitch = useCommandStore((s) => s.toggle3DPitch);
  const resetCamera = useCommandStore((s) => s.resetCamera);

  return (
    <aside className="pointer-events-none fixed left-3 top-20 bottom-20 z-20 flex flex-col justify-between">
      {/* Main 7-Module Vertical Dock */}
      <div className="hud-glass pointer-events-auto flex flex-col gap-1 rounded-2xl p-1.5">
        <div className="px-2 py-1 text-[9px] font-semibold uppercase tracking-[0.16em] text-slate-500">
          Modüller
        </div>
        {MODULE_ITEMS.map(({ id, icon: Icon }) => {
          const cfg = MODULE_CONFIGS[id];
          const active = activeModule === id;
          return (
            <button
              key={id}
              type="button"
              onClick={() => setActiveModule(id)}
              title={cfg.description}
              className={cn(
                'group relative flex items-center gap-2.5 rounded-xl px-2.5 py-2 text-left text-xs font-medium transition-all duration-200 cursor-pointer',
                active
                  ? 'bg-slate-900/95 text-white shadow-[inset_0_0_0_1px_rgba(56,189,248,0.45)]'
                  : 'text-slate-400 hover:bg-slate-900/60 hover:text-slate-100',
              )}
            >
              {active && (
                <span
                  className="absolute left-0 top-1/2 h-5 w-0.5 -translate-y-1/2 rounded-r-full"
                  style={{
                    backgroundColor: cfg.colorHex,
                    boxShadow: `0 0 10px ${cfg.colorHex}`,
                  }}
                />
              )}
              <Icon
                className="h-4 w-4 shrink-0 transition-transform duration-200 group-hover:scale-110"
                style={{ color: active ? cfg.colorHex : undefined }}
              />
              <span className="hidden pr-1 md:inline">{cfg.label}</span>
            </button>
          );
        })}

        {/* Divider */}
        <div className="my-1.5 h-px bg-cyan-500/15" />

        {/* Map Quick Controls */}
        <div className="px-2 py-0.5 text-[9px] font-semibold uppercase tracking-[0.16em] text-slate-500">
          3B Harita
        </div>

        <button
          type="button"
          onClick={toggle3DBuildings}
          title="3B Binaları Aç / Kapat"
          className={cn(
            'flex items-center gap-2.5 rounded-xl px-2.5 py-1.5 text-xs font-medium transition-all cursor-pointer',
            show3DBuildings
              ? 'bg-cyan-500/15 text-cyan-200 border border-cyan-500/30'
              : 'text-slate-400 hover:bg-slate-900/60 hover:text-slate-200 border border-transparent',
          )}
        >
          <Building2 className="h-3.5 w-3.5 shrink-0" />
          <span className="hidden md:inline">3B Binalar</span>
        </button>

        <button
          type="button"
          onClick={toggle3DColumns}
          title="3B Metrik Sütunlarını Aç / Kapat"
          className={cn(
            'flex items-center gap-2.5 rounded-xl px-2.5 py-1.5 text-xs font-medium transition-all cursor-pointer',
            show3DColumns
              ? 'bg-cyan-500/15 text-cyan-200 border border-cyan-500/30'
              : 'text-slate-400 hover:bg-slate-900/60 hover:text-slate-200 border border-transparent',
          )}
        >
          <BarChart3 className="h-3.5 w-3.5 shrink-0" />
          <span className="hidden md:inline">3B Sütunlar</span>
        </button>

        <button
          type="button"
          onClick={toggle3DPitch}
          title="2B / 3B Eğim Geçişi"
          className={cn(
            'flex items-center gap-2.5 rounded-xl px-2.5 py-1.5 text-xs font-medium transition-all cursor-pointer',
            is3DPitch
              ? 'bg-sky-500/15 text-sky-200 border border-sky-500/30'
              : 'text-slate-400 hover:bg-slate-900/60 hover:text-slate-200 border border-transparent',
          )}
        >
          {is3DPitch ? (
            <Layers className="h-3.5 w-3.5 shrink-0" />
          ) : (
            <Compass className="h-3.5 w-3.5 shrink-0" />
          )}
          <span className="hidden md:inline">{is3DPitch ? '3B Açı' : '2B Kuşbakışı'}</span>
        </button>

        <button
          type="button"
          onClick={toggleMartinMvt}
          title="Martin PostGIS Canlı Vektör Karo (MVT) Katmanı"
          className={cn(
            'flex items-center gap-2.5 rounded-xl px-2.5 py-1.5 text-xs font-medium transition-all cursor-pointer',
            showMartinMvt
              ? 'bg-emerald-500/15 text-emerald-200 border border-emerald-500/35'
              : 'text-slate-400 hover:bg-slate-900/60 hover:text-slate-200 border border-transparent',
          )}
        >
          <MapIcon className="h-3.5 w-3.5 shrink-0" />
          <span className="hidden md:inline">PostGIS MVT</span>
        </button>

        <button
          type="button"
          onClick={toggleSeismicLayer}
          title="Canlı Bölgesel Deprem Merkezleri (EMSC)"
          className={cn(
            'flex items-center gap-2.5 rounded-xl px-2.5 py-1.5 text-xs font-medium transition-all cursor-pointer',
            showSeismicLayer
              ? 'bg-rose-500/18 text-rose-200 border border-rose-500/40'
              : 'text-slate-400 hover:bg-slate-900/60 hover:text-slate-200 border border-transparent',
          )}
        >
          <Waves className="h-3.5 w-3.5 shrink-0" />
          <span className="hidden md:inline">Canlı Deprem</span>
        </button>

        <button
          type="button"
          onClick={resetCamera}
          title="Aktif İl Geneline Dön"
          className="flex items-center gap-2.5 rounded-xl border border-transparent px-2.5 py-1.5 text-xs font-medium text-slate-400 transition-all hover:bg-slate-900/60 hover:text-slate-100 cursor-pointer"
        >
          <RotateCcw className="h-3.5 w-3.5 shrink-0" />
          <span className="hidden md:inline">Sıfırla</span>
        </button>
      </div>
    </aside>
  );
}

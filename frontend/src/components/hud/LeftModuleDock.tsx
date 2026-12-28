import {
  Activity,
  BarChart3,
  Building2,
  Car,
  Compass,
  Droplets,
  Gauge,
  GraduationCap,
  HeartPulse,
  Layers,
  Map as MapIcon,
  Moon,
  Mountain,
  RotateCcw,
  ShieldAlert,
  Sun,
  Sunset,
  Waves,
  Zap,
} from 'lucide-react';
import { useCommandStore } from '../../store/useCommandStore';
import { getActiveCityManifest } from '../../store/slices/citySlice';
import { cn, getModuleLabel, MODULE_CONFIGS } from '../../lib/utils';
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
  const activeCity = useCommandStore(getActiveCityManifest);
  const activeModule = useCommandStore((s) => s.activeModule);
  const setActiveModule = useCommandStore((s) => s.setActiveModule);
  const mapThemeMode = useCommandStore((s) => s.mapThemeMode);
  const cycleMapThemeMode = useCommandStore((s) => s.cycleMapThemeMode);
  const show3DBuildings = useCommandStore((s) => s.show3DBuildings);
  const show3DTerrain = useCommandStore((s) => s.show3DTerrain);
  const show3DColumns = useCommandStore((s) => s.show3DColumns);
  const showMartinMvt = useCommandStore((s) => s.showMartinMvt);
  const showSeismicLayer = useCommandStore((s) => s.showSeismicLayer);
  const showPerfHud = useCommandStore((s) => s.showPerfHud);
  const is3DPitch = useCommandStore((s) => s.is3DPitch);
  const toggle3DBuildings = useCommandStore((s) => s.toggle3DBuildings);
  const toggle3DTerrain = useCommandStore((s) => s.toggle3DTerrain);
  const toggle3DColumns = useCommandStore((s) => s.toggle3DColumns);
  const toggleMartinMvt = useCommandStore((s) => s.toggleMartinMvt);
  const toggleSeismicLayer = useCommandStore((s) => s.toggleSeismicLayer);
  const togglePerfHud = useCommandStore((s) => s.togglePerfHud);
  const toggle3DPitch = useCommandStore((s) => s.toggle3DPitch);
  const resetCamera = useCommandStore((s) => s.resetCamera);

  return (
    <aside className="pointer-events-none fixed left-3 top-20 bottom-20 z-20 flex flex-col justify-between">
      {/* Main 7-Module Vertical Dock */}
      <div className="hud-glass hud-scroll pointer-events-auto flex max-h-full flex-col gap-0.5 overflow-y-auto rounded-2xl p-1.5">
        <div className="px-2 py-0.5 text-[9px] font-semibold uppercase tracking-[0.16em] text-slate-500">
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
                'group relative flex items-center gap-2.5 rounded-xl px-2.5 py-1.5 text-left text-xs font-medium whitespace-nowrap transition-all duration-200 cursor-pointer',
                active
                  ? 'bg-slate-900/95 text-white shadow-[inset_0_0_0_1px_rgba(56,189,248,0.45)]'
                  : 'text-slate-400 hover:bg-slate-900/60 hover:text-slate-100',
              )}
            >
              {active && (
                <span
                  className="absolute left-0 top-1/2 h-4 w-0.5 -translate-y-1/2 rounded-r-full"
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
              <span className="hidden pr-1 md:inline">
                {getModuleLabel(id, activeCity.branding.water_agency)}
              </span>
            </button>
          );
        })}

        {/* Divider */}
        <div className="my-1 h-px bg-cyan-500/15" />

        {/* Map Quick Controls */}
        <div className="px-2 py-0.5 text-[9px] font-semibold uppercase tracking-[0.16em] text-slate-500">
          3B Harita
        </div>

        <button
          type="button"
          onClick={cycleMapThemeMode}
          title="3B Atmosfer & Bina Cephe Işığı (Gece / Gün Batımı / Gündüz)"
          className={cn(
            'flex items-center gap-2.5 rounded-xl px-2.5 py-1.5 text-xs font-medium whitespace-nowrap transition-all cursor-pointer',
            mapThemeMode === 'day'
              ? 'border border-amber-400/45 bg-amber-500/18 text-amber-200'
              : mapThemeMode === 'sunset'
                ? 'border border-orange-400/45 bg-orange-500/18 text-orange-200'
                : 'border border-indigo-400/35 bg-indigo-500/15 text-indigo-200',
          )}
        >
          {mapThemeMode === 'day' ? (
            <Sun className="h-3.5 w-3.5 shrink-0" />
          ) : mapThemeMode === 'sunset' ? (
            <Sunset className="h-3.5 w-3.5 shrink-0" />
          ) : (
            <Moon className="h-3.5 w-3.5 shrink-0" />
          )}
          <span className="hidden md:inline">
            {mapThemeMode === 'day' ? 'Gündüz' : mapThemeMode === 'sunset' ? 'Gün Batımı' : 'Gece Işığı'}
          </span>
        </button>

        <button
          type="button"
          onClick={toggle3DBuildings}
          title="3B Binaları Aç / Kapat"
          className={cn(
            'flex items-center gap-2.5 rounded-xl px-2.5 py-1.5 text-xs font-medium whitespace-nowrap transition-all cursor-pointer',
            show3DBuildings
              ? 'border border-cyan-500/30 bg-cyan-500/15 text-cyan-200'
              : 'border border-transparent text-slate-400 hover:bg-slate-900/60 hover:text-slate-200',
          )}
        >
          <Building2 className="h-3.5 w-3.5 shrink-0" />
          <span className="hidden md:inline">3B Binalar</span>
        </button>

        <button
          type="button"
          onClick={toggle3DTerrain}
          title="Gerçek 3B Arazi Topoğrafyası (DEM & Yükselti Rölyefi)"
          className={cn(
            'flex items-center gap-2.5 rounded-xl px-2.5 py-1.5 text-xs font-medium whitespace-nowrap transition-all cursor-pointer',
            show3DTerrain
              ? 'border border-emerald-400/40 bg-emerald-500/15 text-emerald-200'
              : 'border border-transparent text-slate-400 hover:bg-slate-900/60 hover:text-slate-200',
          )}
        >
          <Mountain className="h-3.5 w-3.5 shrink-0" />
          <span className="hidden md:inline">3B Arazi</span>
        </button>

        <button
          type="button"
          onClick={toggle3DColumns}
          title="3B Metrik Sütunlarını Aç / Kapat"
          className={cn(
            'flex items-center gap-2.5 rounded-xl px-2.5 py-1.5 text-xs font-medium whitespace-nowrap transition-all cursor-pointer',
            show3DColumns
              ? 'border border-cyan-500/30 bg-cyan-500/15 text-cyan-200'
              : 'border border-transparent text-slate-400 hover:bg-slate-900/60 hover:text-slate-200',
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
            'flex items-center gap-2.5 rounded-xl px-2.5 py-1.5 text-xs font-medium whitespace-nowrap transition-all cursor-pointer',
            is3DPitch
              ? 'border border-sky-500/30 bg-sky-500/15 text-sky-200'
              : 'border border-transparent text-slate-400 hover:bg-slate-900/60 hover:text-slate-200',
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
            'flex items-center gap-2.5 rounded-xl px-2.5 py-1.5 text-xs font-medium whitespace-nowrap transition-all cursor-pointer',
            showMartinMvt
              ? 'border border-emerald-500/35 bg-emerald-500/15 text-emerald-200'
              : 'border border-transparent text-slate-400 hover:bg-slate-900/60 hover:text-slate-200',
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
            'flex items-center gap-2.5 rounded-xl px-2.5 py-1.5 text-xs font-medium whitespace-nowrap transition-all cursor-pointer',
            showSeismicLayer
              ? 'border border-rose-500/40 bg-rose-500/18 text-rose-200'
              : 'border border-transparent text-slate-400 hover:bg-slate-900/60 hover:text-slate-200',
          )}
        >
          <Waves className="h-3.5 w-3.5 shrink-0" />
          <span className="hidden md:inline">Canlı Deprem</span>
        </button>

        <button
          type="button"
          onClick={togglePerfHud}
          title="Canlı Performans, FPS & LOD Göstergesi (Ctrl+Shift+P)"
          className={cn(
            'flex items-center gap-2.5 rounded-xl px-2.5 py-1.5 text-xs font-medium whitespace-nowrap transition-all cursor-pointer',
            showPerfHud
              ? 'border border-emerald-400/45 bg-emerald-500/18 text-emerald-200 shadow-[0_0_10px_rgba(16,185,129,0.2)]'
              : 'border border-transparent text-slate-400 hover:bg-slate-900/60 hover:text-slate-200',
          )}
        >
          <Gauge className="h-3.5 w-3.5 shrink-0" />
          <span className="hidden md:inline">FPS / LOD</span>
        </button>

        <button
          type="button"
          onClick={resetCamera}
          title="Aktif İl Geneline Dön"
          className="flex items-center gap-2.5 rounded-xl border border-transparent px-2.5 py-1.5 text-xs font-medium whitespace-nowrap text-slate-400 transition-all hover:bg-slate-900/60 hover:text-slate-100 cursor-pointer"
        >
          <RotateCcw className="h-3.5 w-3.5 shrink-0" />
          <span className="hidden md:inline">Sıfırla</span>
        </button>
      </div>
    </aside>
  );
}

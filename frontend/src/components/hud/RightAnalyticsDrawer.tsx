import { Suspense } from 'react';
import { ChevronLeft, ChevronRight, MapPin, X } from 'lucide-react';
import { getDistrictNameTr } from '../../lib/districts';
import { cn, getModuleLabel, MODULE_CONFIGS } from '../../lib/utils';
import { getDomainModule } from '../../modules/registry';
import { useCommandStore } from '../../store/useCommandStore';
import { OverviewAnalyticsPanel } from './OverviewAnalyticsPanel';
import type { DistrictFeature } from '../../types';

interface RightAnalyticsDrawerProps {
  districts: DistrictFeature[];
}

const PANEL_FALLBACK = (
  <div className="space-y-2 p-2">
    <div className="hud-card h-28 animate-pulse rounded-xl" />
    <div className="hud-card h-36 animate-pulse rounded-xl" />
  </div>
);

export function RightAnalyticsDrawer({ districts }: RightAnalyticsDrawerProps) {
  const activeCitySlug = useCommandStore((s) => s.activeCitySlug);
  const cities = useCommandStore((s) => s.cities);
  const rightDrawerOpen = useCommandStore((s) => s.rightDrawerOpen);
  const toggleRightDrawer = useCommandStore((s) => s.toggleRightDrawer);
  const activeModule = useCommandStore((s) => s.activeModule);
  const selectedDistrictSlug = useCommandStore((s) => s.selectedDistrictSlug);
  const selectedDistrictName = useCommandStore((s) => s.selectedDistrictName);
  const selectDistrict = useCommandStore((s) => s.selectDistrict);
  const liveKpis = useCommandStore((s) => s.liveKpis);

  const activeCity = cities.find((c) => c.slug === activeCitySlug) ?? cities[0];
  const modCfg = MODULE_CONFIGS[activeModule];
  const domainModule = getDomainModule(activeModule);
  const DomainPanel = domainModule?.AnalyticsPanel ?? null;

  const resolvedDistrictDisplayName = selectedDistrictSlug
    ? selectedDistrictName && selectedDistrictName !== selectedDistrictSlug
      ? selectedDistrictName
      : getDistrictNameTr(selectedDistrictSlug)
    : null;

  return (
    <div className="pointer-events-none fixed right-3 top-20 bottom-20 z-20 flex items-start">
      <button
        type="button"
        onClick={toggleRightDrawer}
        title={rightDrawerOpen ? 'Analiz Panelini Gizle' : 'Analiz Panelini Aç'}
        className="hud-glass pointer-events-auto mr-1.5 mt-4 flex h-10 w-7 items-center justify-center rounded-l-xl border-r-0 text-cyan-300 transition-all hover:bg-cyan-500/20 hover:text-white cursor-pointer"
      >
        {rightDrawerOpen ? (
          <ChevronRight className="h-4 w-4" />
        ) : (
          <ChevronLeft className="h-4 w-4" />
        )}
      </button>

      <aside
        className={cn(
          'hud-glass pointer-events-auto flex h-full flex-col overflow-hidden rounded-2xl transition-all duration-300 ease-out',
          rightDrawerOpen
            ? 'w-[348px] translate-x-0 opacity-100 xl:w-[372px]'
            : 'pointer-events-none w-0 translate-x-6 border-0 opacity-0',
        )}
      >
        {rightDrawerOpen && (
          <>
            <div className="flex shrink-0 items-center justify-between border-b border-cyan-500/15 px-4 py-3">
              <div className="min-w-0">
                <div className="flex items-center gap-2">
                  <span
                    className="h-2 w-2 shrink-0 rounded-full"
                    style={{
                      backgroundColor: modCfg.colorHex,
                      boxShadow: `0 0 10px ${modCfg.colorHex}`,
                    }}
                  />
                  <h2 className="truncate text-sm font-semibold text-slate-50">
                    {getModuleLabel(activeModule, activeCity?.branding?.water_agency)} Analitiği
                  </h2>
                </div>
                <p className="mt-0.5 truncate text-[11px] text-slate-400">
                  {activeModule === 'overview'
                    ? `${activeCity?.name ?? 'Şehir'} (${districts.length} ilçe) gerçek zamanlı dijital ikiz özeti`
                    : modCfg.description}
                </p>
              </div>
              {liveKpis?.totals && (
                <div className="shrink-0 rounded-lg border border-cyan-500/20 bg-slate-950/70 px-2 py-1 text-right">
                  <div className="font-mono text-xs font-bold text-cyan-300 tabular-nums">
                    {liveKpis.totals.districts}
                  </div>
                  <div className="text-[9px] uppercase tracking-wider text-slate-400">İlçe</div>
                </div>
              )}
            </div>

            {selectedDistrictSlug && (
              <div className="flex shrink-0 items-center justify-between border-b border-cyan-500/15 bg-cyan-500/10 px-4 py-2 text-xs">
                <div className="flex min-w-0 items-center gap-1.5 text-cyan-200">
                  <MapPin className="h-3.5 w-3.5 shrink-0 text-cyan-300" />
                  <span className="shrink-0">Odak İlçe:</span>
                  <strong className="truncate font-semibold text-white">
                    {resolvedDistrictDisplayName}
                  </strong>
                </div>
                <button
                  type="button"
                  onClick={() => selectDistrict(null)}
                  className="shrink-0 rounded p-0.5 text-cyan-300 hover:bg-cyan-500/20 hover:text-white cursor-pointer"
                  title="İlçe seçimini kaldır"
                >
                  <X className="h-3.5 w-3.5" />
                </button>
              </div>
            )}

            <div className="hud-scroll min-h-0 flex-1 space-y-3 overflow-y-auto px-3 pt-3 pb-4">
              {DomainPanel ? (
                <Suspense fallback={PANEL_FALLBACK}>
                  <DomainPanel />
                </Suspense>
              ) : (
                <OverviewAnalyticsPanel districts={districts} />
              )}
            </div>
          </>
        )}
      </aside>
    </div>
  );
}

import { Suspense } from 'react';
import { useQuery } from '@tanstack/react-query';
import { FlaskConical, SlidersHorizontal, Sparkles } from 'lucide-react';
import { fetchScenarios } from '../../lib/api';
import { cn, MODULE_CONFIGS } from '../../lib/utils';
import { getDomainModule } from '../../modules/registry';
import { useCommandStore } from '../../store/useCommandStore';
import { ScenarioDrawer } from './ScenarioDrawer';

export function BottomScenarioBar() {
  const activeCitySlug = useCommandStore((s) => s.activeCitySlug);
  const rightDrawerOpen = useCommandStore((s) => s.rightDrawerOpen);
  const activeModule = useCommandStore((s) => s.activeModule);
  const simState = useCommandStore((s) => s.simState);
  const scenariosDrawerOpen = useCommandStore((s) => s.scenariosDrawerOpen);
  const toggleScenariosDrawer = useCommandStore((s) => s.toggleScenariosDrawer);

  const modCfg = MODULE_CONFIGS[activeModule];
  const domainModule = getDomainModule(activeModule);
  const DomainBottomBar = domainModule?.BottomBarActions ?? null;

  const { data: scenarios = [], isLoading } = useQuery({
    queryKey: ['scenarios', activeCitySlug],
    queryFn: fetchScenarios,
    staleTime: 20_000,
    retry: 1,
  });

  return (
    <div
      className={cn(
        'pointer-events-none fixed bottom-3 z-20 flex flex-col items-center transition-all duration-300 left-3 md:left-[164px]',
        rightDrawerOpen ? 'right-3 lg:right-[388px] xl:right-[412px]' : 'right-3',
      )}
    >
      {scenariosDrawerOpen && (
        <ScenarioDrawer scenarios={scenarios} isLoading={isLoading} />
      )}

      {/* Main Single-Row Bottom Floating Scenario Bar */}
      <div className="hud-glass hud-scroll pointer-events-auto flex max-w-full flex-nowrap items-center gap-1.5 overflow-x-auto rounded-2xl px-3 py-1.5">
        <div className="flex shrink-0 items-center gap-1.5 whitespace-nowrap pr-0.5">
          <span
            className="h-2 w-2 shrink-0 rounded-full"
            style={{
              backgroundColor: modCfg.colorHex,
              boxShadow: `0 0 10px ${modCfg.colorHex}`,
            }}
          />
          <span className="whitespace-nowrap text-xs font-semibold text-slate-100">
            <span className="2xl:hidden">{modCfg.shortLabel}</span>
            <span className="hidden 2xl:inline">{modCfg.label}</span>
          </span>
          <span className="hidden whitespace-nowrap text-[11px] text-slate-400 2xl:inline">
            • {modCfg.phaseNote}
          </span>
        </div>

        <div className="h-4 w-px shrink-0 bg-cyan-500/20" />

        {DomainBottomBar ? (
          <Suspense fallback={null}>
            <DomainBottomBar />
          </Suspense>
        ) : (
          <div className="hidden shrink-0 items-center gap-1.5 whitespace-nowrap lg:flex">
            <span
              className="inline-flex shrink-0 items-center gap-1 whitespace-nowrap rounded-lg border border-slate-700/70 bg-slate-900/70 px-2 py-1 text-[11px] text-slate-400"
              title="Modül seçerek canlı simülasyon parametrelerini kontrol edin"
            >
              <SlidersHorizontal className="h-3 w-3 shrink-0 text-slate-500" />
              Parametreler
            </span>
            <span
              className="hidden shrink-0 items-center gap-1 whitespace-nowrap rounded-lg border border-slate-700/70 bg-slate-900/70 px-2 py-1 text-[11px] text-slate-400 2xl:inline-flex"
              title="Çoklu altyapı yapay zeka kestirimi için AI Copilot veya Çapraz Kriz modülünü açın"
            >
              <Sparkles className="h-3 w-3 shrink-0 text-slate-500" />
              YZ Kestirimi
            </span>
          </div>
        )}

        {simState?.scenario_name && (
          <span
            title={`Aktif Senaryo: ${simState.scenario_name}`}
            className="max-w-[130px] shrink-0 truncate whitespace-nowrap rounded-lg border border-emerald-500/30 bg-emerald-500/12 px-2 py-1 font-mono text-[10.5px] text-emerald-300"
          >
            Aktif: {simState.scenario_name}
          </span>
        )}

        <button
          type="button"
          onClick={toggleScenariosDrawer}
          className={cn(
            'flex shrink-0 items-center gap-1.5 whitespace-nowrap rounded-xl border px-2.5 py-1.5 text-xs font-semibold transition-all cursor-pointer',
            scenariosDrawerOpen
              ? 'border-cyan-400/60 bg-cyan-500/25 text-white shadow-[0_0_16px_rgba(56,189,248,0.3)]'
              : 'border-cyan-500/30 bg-cyan-500/15 text-cyan-200 hover:bg-cyan-500/25 hover:text-white',
          )}
        >
          <FlaskConical className="h-3.5 w-3.5 shrink-0" />
          <span>Senaryolar</span>
          <span className="rounded bg-slate-950/70 px-1.5 py-0.5 font-mono text-[10px] text-cyan-300 tabular-nums">
            {scenarios.length}
          </span>
        </button>
      </div>
    </div>
  );
}

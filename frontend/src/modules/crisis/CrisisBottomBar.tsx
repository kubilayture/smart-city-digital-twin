import { Flame, GitCompareArrows, RotateCcw, Share2 } from 'lucide-react';
import { cn } from '../../lib/utils';
import { useCommandStore } from '../../store/useCommandStore';
import { useCrisisStore } from './useCrisisStore';
import {
  useCascadePresetsQuery,
  useCascadeSimMutations,
  useCascadeStatusQuery,
} from './useCrisisData';
import { getPresetShortBarLabel, isFiniteCoord, safeNum } from './utils';
import type { CascadePreset } from './types';

export function CrisisBottomBar() {
  const flyToTarget = useCommandStore((s) => s.flyToTarget);
  const setScenariosDrawerOpen = useCommandStore((s) => s.setScenariosDrawerOpen);

  const showCascadeArcs = useCrisisStore((s) => s.showCascadeArcs);
  const toggleCascadeArcs = useCrisisStore((s) => s.toggleCascadeArcs);
  const openCompareModal = useCrisisStore((s) => s.openCompareModal);
  const isMutating = useCrisisStore((s) => s.isMutating);

  const { data: cascadePresetsData } = useCascadePresetsQuery(true);
  const { data: cascadeStatus } = useCascadeStatusQuery(true);
  const { runMutation, resetMutation } = useCascadeSimMutations();

  const cascadePresets = cascadePresetsData?.presets ?? [];
  const hasImpact =
    Boolean(cascadeStatus) &&
    (Boolean(cascadeStatus?.active_preset) ||
      safeNum(cascadeStatus?.overall_risk_score, 0) > 15 ||
      (cascadeStatus?.affected_hotspots?.length ?? 0) > 0);

  const handleRunPreset = (preset: CascadePreset) => {
    setScenariosDrawerOpen(false);
    if (preset.camera && isFiniteCoord(preset.camera.lng, preset.camera.lat)) {
      flyToTarget({
        lng: preset.camera.lng,
        lat: preset.camera.lat,
        zoom: safeNum(preset.camera.zoom, 12.6),
        pitch: safeNum(preset.camera.pitch, 55),
        bearing: safeNum(preset.camera.bearing, 12),
        duration: 1400,
        presetId: 'custom',
      });
    }
    runMutation.mutate(preset.id);
  };

  return (
    <div className="flex shrink-0 flex-nowrap items-center gap-1.5">
      <div className="flex shrink-0 flex-nowrap items-center gap-0.5 rounded-xl border border-rose-500/25 bg-slate-950/65 p-0.5">
        {cascadePresets.length > 0 ? (
          cascadePresets.slice(0, 4).map((preset) => {
            const active = cascadeStatus?.active_preset?.id === preset.id;
            return (
              <button
                key={preset.id}
                type="button"
                disabled={isMutating}
                onClick={() => handleRunPreset(preset)}
                title={preset.description}
                className={cn(
                  'inline-flex shrink-0 items-center gap-1 whitespace-nowrap rounded-lg px-2 py-1 text-[11px] font-semibold transition disabled:opacity-50 cursor-pointer',
                  active
                    ? 'bg-rose-500/30 text-rose-50 shadow-[0_0_12px_rgba(244,63,94,0.35)]'
                    : 'text-slate-300 hover:bg-rose-500/18 hover:text-rose-100',
                )}
              >
                <Flame className="h-3 w-3 shrink-0 text-rose-400" />
                <span>{getPresetShortBarLabel(preset)}</span>
              </button>
            );
          })
        ) : (
          <span className="whitespace-nowrap px-2 py-1 text-[11px] text-slate-400">
            Yükleniyor...
          </span>
        )}
      </div>

      <button
        type="button"
        onClick={toggleCascadeArcs}
        title="3B çapraz modül zincirleme arklarını göster/gizle"
        className={cn(
          'inline-flex shrink-0 items-center gap-1 whitespace-nowrap rounded-xl border px-2 py-1.5 text-[11px] font-semibold transition cursor-pointer',
          showCascadeArcs
            ? 'border-rose-400/55 bg-rose-500/20 text-rose-100 hover:bg-rose-500/30'
            : 'border-slate-700/80 bg-slate-900/70 text-slate-400 hover:text-slate-200',
        )}
      >
        <Share2 className="h-3.5 w-3.5 shrink-0" />
        <span className="hidden 2xl:inline">Arklar</span>
      </button>

      <button
        type="button"
        onClick={openCompareModal}
        title="Kayıtlı senaryoları yan yana karşılaştır"
        className="inline-flex shrink-0 items-center gap-1 whitespace-nowrap rounded-xl border border-purple-400/55 bg-purple-500/20 px-2 py-1.5 text-[11px] font-semibold text-purple-100 transition hover:bg-purple-500/32 cursor-pointer"
      >
        <GitCompareArrows className="h-3.5 w-3.5 shrink-0 text-purple-300" />
        <span>Karşılaştır</span>
      </button>

      {hasImpact && (
        <button
          type="button"
          disabled={isMutating}
          onClick={() => resetMutation.mutate()}
          className="inline-flex shrink-0 items-center gap-1 whitespace-nowrap rounded-xl border border-amber-400/65 bg-amber-500/22 px-2 py-1.5 text-[11px] font-semibold text-amber-100 shadow-[0_0_14px_rgba(245,158,11,0.28)] transition hover:bg-amber-500/34 disabled:opacity-45 cursor-pointer"
        >
          <RotateCcw className="h-3.5 w-3.5 shrink-0" />
          <span>Sıfırla</span>
        </button>
      )}
    </div>
  );
}

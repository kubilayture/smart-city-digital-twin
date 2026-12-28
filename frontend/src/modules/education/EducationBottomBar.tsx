import { Bus, Crosshair, GraduationCap, RotateCcw } from 'lucide-react';
import { cn } from '../../lib/utils';
import { useCommandStore } from '../../store/useCommandStore';
import { PilotQuickPills } from '../../components/hud/PilotQuickPills';
import { useEducationStore } from './useEducationStore';
import { useEducationNetworkQuery, useEducationSimMutations } from './useEducationData';
import { getEducationDeficitPresets, PLACEMENT_TYPE_META } from './utils';

export function EducationBottomBar() {
  const activeCitySlug = useCommandStore((s) => s.activeCitySlug);
  const cities = useCommandStore((s) => s.cities);
  const flyToTarget = useCommandStore((s) => s.flyToTarget);
  const setScenariosDrawerOpen = useCommandStore((s) => s.setScenariosDrawerOpen);

  const placementMode = useEducationStore((s) => s.placementMode);
  const placementType = useEducationStore((s) => s.placementType);
  const togglePlacementMode = useEducationStore((s) => s.togglePlacementMode);
  const setPlacementMode = useEducationStore((s) => s.setPlacementMode);
  const isMutating = useEducationStore((s) => s.isMutating);

  const { data: educationNetwork } = useEducationNetworkQuery(true, 'all');
  const { placeMutation, rushHourMutation, resetMutation } = useEducationSimMutations();

  const activeCity = cities.find((c) => c.slug === activeCitySlug) ?? cities[0];
  const deficitPresets = getEducationDeficitPresets(activeCity);
  const primaryPreset = deficitPresets[deficitPresets.length - 1] ?? deficitPresets[0];
  const eduDemoLabel = primaryPreset?.label ?? `${activeCity?.name ?? 'Merkez'} Yeni Okul`;

  const isMorningRushActive = educationNetwork?.rush_hour_mode === 'morning_dropoff';
  const hasImpact =
    Boolean(educationNetwork) &&
    ((educationNetwork?.placed_facilities?.length ?? 0) > 0 ||
      (educationNetwork?.relief_arcs?.length ?? 0) > 0 ||
      (educationNetwork?.rush_hour_mode ?? 'normal') !== 'normal');

  const handleSchoolDemo = () => {
    setScenariosDrawerOpen(false);
    setPlacementMode(false);
    const meta = PLACEMENT_TYPE_META[placementType] ?? PLACEMENT_TYPE_META.primary_school;
    const lng = primaryPreset?.lng ?? activeCity?.camera.lng ?? 29.0;
    const lat = primaryPreset?.lat ?? activeCity?.camera.lat ?? 41.0;
    const prefix = primaryPreset?.default_name_prefix ?? activeCity?.name ?? 'Merkez';

    flyToTarget({
      lng,
      lat,
      zoom: 14.2,
      pitch: 54,
      bearing: 14,
      duration: 1200,
      presetId: primaryPreset?.district_slug ?? activeCitySlug,
    });
    placeMutation.mutate({
      lng,
      lat,
      facility_type: placementType,
      name: `${prefix} ${meta.newLabel}`,
      capacity: meta.defaultCapacity,
      district: 'all',
    });
  };

  return (
    <div className="flex shrink-0 flex-nowrap items-center gap-1.5">
      <PilotQuickPills accent="indigo" />

      <button
        type="button"
        onClick={togglePlacementMode}
        title="Haritada herhangi bir noktaya tıklayıp yeni okul veya kütüphane yerleştirin"
        className={cn(
          'inline-flex shrink-0 items-center gap-1 whitespace-nowrap rounded-xl border px-2 py-1.5 text-[11px] font-semibold transition cursor-pointer',
          placementMode
            ? 'border-emerald-300/75 bg-emerald-500/28 text-emerald-50 shadow-[0_0_14px_rgba(16,185,129,0.4)]'
            : 'border-indigo-400/45 bg-indigo-500/18 text-indigo-100 hover:bg-indigo-500/28',
        )}
      >
        <Crosshair className="h-3.5 w-3.5 shrink-0" />
        <span>Tesis Ekle</span>
      </button>

      <button
        type="button"
        disabled={isMutating}
        onClick={() =>
          rushHourMutation.mutate({
            mode: isMorningRushActive ? 'normal' : 'morning_dropoff',
            district: 'all',
          })
        }
        title="Sabah 07:30 okul servisi trafik zonlarını aç/kapat"
        className={cn(
          'inline-flex shrink-0 items-center gap-1 whitespace-nowrap rounded-xl border px-2 py-1.5 text-[11px] font-semibold transition disabled:opacity-50 cursor-pointer',
          isMorningRushActive
            ? 'border-amber-400/70 bg-amber-500/26 text-amber-100 shadow-[0_0_14px_rgba(245,158,11,0.32)]'
            : 'border-slate-700/80 bg-slate-900/70 text-slate-300 hover:border-amber-400/45 hover:text-amber-100',
        )}
      >
        <Bus className="h-3.5 w-3.5 shrink-0 text-amber-300" />
        <span>Servis</span>
      </button>

      <button
        type="button"
        disabled={isMutating}
        onClick={handleSchoolDemo}
        title={`Yeni Okul Testi (${eduDemoLabel})`}
        className="inline-flex shrink-0 items-center gap-1 whitespace-nowrap rounded-xl border border-emerald-400/60 bg-emerald-500/20 px-2 py-1.5 text-[11px] font-semibold text-emerald-100 transition hover:bg-emerald-500/32 disabled:opacity-50 cursor-pointer"
      >
        <GraduationCap className="h-3.5 w-3.5 shrink-0 text-emerald-300" />
        <span>Okul Testi</span>
      </button>

      {hasImpact && (
        <button
          type="button"
          disabled={isMutating}
          onClick={() => {
            setPlacementMode(false);
            resetMutation.mutate('all');
          }}
          className="inline-flex shrink-0 items-center gap-1 whitespace-nowrap rounded-xl border border-amber-400/60 bg-amber-500/22 px-2 py-1.5 text-[11px] font-semibold text-amber-100 shadow-[0_0_14px_rgba(245,158,11,0.25)] transition hover:bg-amber-500/34 disabled:opacity-45 cursor-pointer"
        >
          <RotateCcw className="h-3.5 w-3.5 shrink-0" />
          <span>Sıfırla</span>
        </button>
      )}
    </div>
  );
}

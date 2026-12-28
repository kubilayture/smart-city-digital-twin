import { Crosshair, RotateCcw, Siren } from 'lucide-react';
import { cn } from '../../lib/utils';
import { useCommandStore } from '../../store/useCommandStore';
import { PilotQuickPills } from '../../components/hud/PilotQuickPills';
import { useHealthStore } from './useHealthStore';
import { useHealthNetworkQuery, useHealthSimMutations } from './useHealthData';
import { getHealthIncidentPresets, isFiniteCoord } from './utils';

export function HealthBottomBar() {
  const activeCitySlug = useCommandStore((s) => s.activeCitySlug);
  const cities = useCommandStore((s) => s.cities);
  const flyToPreset = useCommandStore((s) => s.flyToPreset);
  const flyToTarget = useCommandStore((s) => s.flyToTarget);
  const setScenariosDrawerOpen = useCommandStore((s) => s.setScenariosDrawerOpen);

  const isochronePinMode = useHealthStore((s) => s.isochronePinMode);
  const toggleIsochronePinMode = useHealthStore((s) => s.toggleIsochronePinMode);
  const setIsochronePinMode = useHealthStore((s) => s.setIsochronePinMode);
  const selectFacility = useHealthStore((s) => s.selectFacility);
  const isMutating = useHealthStore((s) => s.isMutating);

  const { data: healthNetwork } = useHealthNetworkQuery(true, 'all');
  const { isochroneMutation, surgeMutation, resetMutation } = useHealthSimMutations();

  const activeCity = cities.find((c) => c.slug === activeCitySlug) ?? cities[0];
  const incidentPresets = getHealthIncidentPresets(activeCity);
  const primaryPreset = incidentPresets[incidentPresets.length - 1] ?? incidentPresets[0];
  const healthDemoLabel = primaryPreset
    ? `${primaryPreset.label} + 112`
    : `${activeCity?.name ?? 'Merkez'} Acil + 112`;

  const hasImpact =
    Boolean(healthNetwork) &&
    ((healthNetwork?.summary.diverting_hospitals_count ?? 0) > 0 ||
      (healthNetwork?.summary.active_diversions_count ?? 0) > 0 ||
      Boolean(healthNetwork?.active_isochrone) ||
      (healthNetwork?.facilities ?? []).some((f) => (f.surge_added_patients ?? 0) > 0));

  const handleEmergencyDemo = () => {
    setScenariosDrawerOpen(false);
    setIsochronePinMode(false);
    const facilities = healthNetwork?.facilities ?? [];
    const targetSlug =
      primaryPreset?.district_slug ?? activeCity?.pilots?.[0]?.slug ?? activeCitySlug;

    const targetHospital =
      facilities.find(
        (f) =>
          f.district_slug === targetSlug &&
          f.facility_type !== 'asm' &&
          f.facility_type !== 'pharmacy',
      ) ??
      facilities.find((f) => f.facility_type !== 'asm' && f.facility_type !== 'pharmacy') ??
      facilities[0];

    if (targetHospital) {
      selectFacility(targetHospital.id);
      if (isFiniteCoord(targetHospital.lng, targetHospital.lat)) {
        flyToTarget({
          lng: targetHospital.lng,
          lat: targetHospital.lat,
          zoom: 13.4,
          pitch: 54,
          bearing: 14,
          duration: 1300,
          presetId: targetHospital.district_slug || targetSlug,
        });
      } else {
        flyToPreset(targetSlug);
      }
      surgeMutation.mutate({
        hospital_id: targetHospital.id,
        added_patients: 75,
        district: 'all',
      });
    } else {
      flyToPreset(targetSlug);
    }

    const isoLng =
      primaryPreset?.lng ?? targetHospital?.lng ?? activeCity?.camera.lng ?? 29.0;
    const isoLat =
      primaryPreset?.lat ?? targetHospital?.lat ?? activeCity?.camera.lat ?? 41.0;
    const isoLabel =
      primaryPreset?.origin_name ?? `${activeCity?.name ?? 'Merkez'} 112 Olayı`;

    isochroneMutation.mutate({
      lng: isoLng,
      lat: isoLat,
      origin_name: isoLabel,
      district: 'all',
    });
  };

  return (
    <div className="flex shrink-0 flex-nowrap items-center gap-1.5">
      <PilotQuickPills accent="emerald" />

      <button
        type="button"
        onClick={toggleIsochronePinMode}
        title="Haritada herhangi bir noktaya tıklayıp 5/10/15 dk ambulans erişim alanı oluşturun"
        className={cn(
          'inline-flex shrink-0 items-center gap-1 whitespace-nowrap rounded-xl border px-2 py-1.5 text-[11px] font-semibold transition cursor-pointer',
          isochronePinMode
            ? 'border-cyan-300/75 bg-cyan-500/28 text-cyan-50 shadow-[0_0_14px_rgba(6,182,212,0.38)]'
            : 'border-emerald-400/45 bg-emerald-500/16 text-emerald-200 hover:bg-emerald-500/28',
        )}
      >
        <Crosshair className="h-3.5 w-3.5 shrink-0" />
        <span>112 Noktası</span>
      </button>

      <button
        type="button"
        disabled={isMutating}
        onClick={handleEmergencyDemo}
        title={`Acil Kriz Testi (${healthDemoLabel})`}
        className="inline-flex shrink-0 items-center gap-1 whitespace-nowrap rounded-xl border border-red-400/60 bg-red-500/20 px-2 py-1.5 text-[11px] font-semibold text-red-100 transition hover:bg-red-500/32 disabled:opacity-50 cursor-pointer"
      >
        <Siren className="h-3.5 w-3.5 shrink-0 text-red-300" />
        <span>Acil Testi</span>
      </button>

      {hasImpact && (
        <button
          type="button"
          disabled={isMutating}
          onClick={() => {
            setIsochronePinMode(false);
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

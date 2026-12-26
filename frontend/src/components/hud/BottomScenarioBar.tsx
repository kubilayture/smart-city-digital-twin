import { useState, type FormEvent } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Activity,
  Bus,
  Car,
  Construction,
  Crosshair,
  FlaskConical,
  Flame,
  GitBranch,
  GitCompareArrows,
  GraduationCap,
  Play,
  Plus,
  RotateCcw,
  Share2,
  Siren,
  SlidersHorizontal,
  Sparkles,
  TrainFront,
  Trash2,
  Waves,
  X,
  Zap,
  ZapOff,
} from 'lucide-react';
import { applyScenario, createScenario, deleteScenario, fetchScenarios } from '../../lib/api';
import { useCommandStore } from '../../store/useCommandStore';
import { cn, DOMAIN_LABELS, formatTimeShort, MODULE_CONFIGS } from '../../lib/utils';
import { useWaterStore } from '../../modules/water/useWaterStore';
import { useWaterNetworkQuery, useWaterSimMutations } from '../../modules/water/useWaterData';
import { useTrafficStore } from '../../modules/traffic/useTrafficStore';
import { useTrafficNetworkQuery, useTrafficSimMutations } from '../../modules/traffic/useTrafficData';
import { getTrafficEdgeMidpoint } from '../../modules/traffic/utils';
import { useEnergyStore } from '../../modules/energy/useEnergyStore';
import { useEnergyNetworkQuery, useEnergySimMutations } from '../../modules/energy/useEnergyData';
import { isFiniteCoord } from '../../modules/energy/utils';
import { useHealthStore } from '../../modules/health/useHealthStore';
import { useHealthNetworkQuery, useHealthSimMutations } from '../../modules/health/useHealthData';
import { isFiniteCoord as isFiniteHealthCoord } from '../../modules/health/utils';
import { useEducationStore } from '../../modules/education/useEducationStore';
import {
  useEducationNetworkQuery,
  useEducationSimMutations,
} from '../../modules/education/useEducationData';
import {
  EDUCATION_DEFICIT_PRESETS,
  PLACEMENT_TYPE_META,
} from '../../modules/education/utils';
import { useCrisisStore } from '../../modules/crisis/useCrisisStore';
import {
  useCascadePresetsQuery,
  useCascadeSimMutations,
  useCascadeStatusQuery,
} from '../../modules/crisis/useCrisisData';
import {
  getPresetShortBarLabel,
  isFiniteCoord as isFiniteCrisisCoord,
  safeNum as safeCrisisNum,
} from '../../modules/crisis/utils';
import type { CascadePreset } from '../../modules/crisis/types';
import type { ScenarioItem } from '../../types';

export function BottomScenarioBar() {
  const queryClient = useQueryClient();
  const activeCitySlug = useCommandStore((s) => s.activeCitySlug);
  const cities = useCommandStore((s) => s.cities);
  const rightDrawerOpen = useCommandStore((s) => s.rightDrawerOpen);
  const activeCity = cities.find((c) => c.slug === activeCitySlug) ?? cities[0];
  const dynamicPilots = activeCity?.pilots ?? [];
  const firstPilot = dynamicPilots[0];
  const secondPilot = dynamicPilots[1] ?? firstPilot;

  const WATER_PILOTS = dynamicPilots.map((p) => ({ slug: p.slug, label: p.name }));
  const TRAFFIC_PILOTS = dynamicPilots.map((p) => ({ slug: p.slug, label: p.name }));
  const ENERGY_PILOTS = dynamicPilots.map((p) => ({ slug: p.slug, label: p.name }));
  const HEALTH_PILOTS = dynamicPilots.map((p) => ({ slug: p.slug, label: p.name }));
  const EDUCATION_PILOTS = dynamicPilots.map((p) => ({ slug: p.slug, label: p.name }));

  const waterDemoLabel =
    firstPilot?.default_water_demo_label || `${firstPilot?.name ?? 'Merkez'} Ana İsale`;
  const trafficDemoLabel =
    firstPilot?.default_traffic_demo_label || `${firstPilot?.name ?? 'Merkez'} Ana Arter`;
  const energyDemoLabel =
    secondPilot?.default_energy_demo_label || `${secondPilot?.name ?? 'Merkez'} 154kV`;
  const healthDemoLabel =
    activeCitySlug === 'istanbul'
      ? 'Çapa Acil + 112'
      : `${firstPilot?.name ?? activeCity?.name ?? 'Merkez'} Acil + 112`;
  const eduDemoLabel =
    activeCitySlug === 'istanbul'
      ? 'Fatih Karagümrük'
      : `${secondPilot?.name ?? activeCity?.name ?? 'Merkez'} Yeni Okul`;

  const activeModule = useCommandStore((s) => s.activeModule);
  const activePilotSlug = useCommandStore((s) => s.activePilotSlug);
  const flyToPreset = useCommandStore((s) => s.flyToPreset);
  const flyToTarget = useCommandStore((s) => s.flyToTarget);
  const simState = useCommandStore((s) => s.simState);
  const scenariosDrawerOpen = useCommandStore((s) => s.scenariosDrawerOpen);
  const toggleScenariosDrawer = useCommandStore((s) => s.toggleScenariosDrawer);
  const setScenariosDrawerOpen = useCommandStore((s) => s.setScenariosDrawerOpen);
  const setSimState = useCommandStore((s) => s.setSimState);

  const isWaterMode = activeModule === 'water';
  const showFlowAnimation = useWaterStore((s) => s.showFlowAnimation);
  const toggleFlowAnimation = useWaterStore((s) => s.toggleFlowAnimation);
  const selectValve = useWaterStore((s) => s.selectValve);
  const isWaterMutating = useWaterStore((s) => s.isMutating);

  const { data: waterNetwork } = useWaterNetworkQuery(isWaterMode, 'all');
  const { valveMutation, resetMutation } = useWaterSimMutations();

  // Traffic module state & mutations
  const isTrafficMode = activeModule === 'traffic';
  const showVehicleFlow = useTrafficStore((s) => s.showVehicleFlow);
  const showTransitLines = useTrafficStore((s) => s.showTransitLines);
  const toggleVehicleFlow = useTrafficStore((s) => s.toggleVehicleFlow);
  const toggleTransitLines = useTrafficStore((s) => s.toggleTransitLines);
  const selectTrafficEdge = useTrafficStore((s) => s.selectEdge);
  const isTrafficMutating = useTrafficStore((s) => s.isMutating);

  const { data: trafficNetwork } = useTrafficNetworkQuery(isTrafficMode, 'all');
  const {
    incidentMutation: trafficIncidentMutation,
    resetMutation: trafficResetMutation,
  } = useTrafficSimMutations();

  // Energy module state & mutations
  const isEnergyMode = activeModule === 'energy';
  const showPowerFlow = useEnergyStore((s) => s.showPowerFlow);
  const showBackupTies = useEnergyStore((s) => s.showBackupTies);
  const togglePowerFlow = useEnergyStore((s) => s.togglePowerFlow);
  const toggleBackupTies = useEnergyStore((s) => s.toggleBackupTies);
  const selectEnergyNode = useEnergyStore((s) => s.selectNode);
  const isEnergyMutating = useEnergyStore((s) => s.isMutating);

  const { data: energyNetwork } = useEnergyNetworkQuery(isEnergyMode, 'all');
  const {
    faultMutation: energyFaultMutation,
    resetMutation: energyResetMutation,
  } = useEnergySimMutations();

  // Health module state & mutations
  const isHealthMode = activeModule === 'health';
  const isochronePinMode = useHealthStore((s) => s.isochronePinMode);
  const toggleIsochronePinMode = useHealthStore((s) => s.toggleIsochronePinMode);
  const setIsochronePinMode = useHealthStore((s) => s.setIsochronePinMode);
  const selectHealthFacility = useHealthStore((s) => s.selectFacility);
  const isHealthMutating = useHealthStore((s) => s.isMutating);

  const { data: healthNetwork } = useHealthNetworkQuery(isHealthMode, 'all');
  const {
    isochroneMutation: healthIsochroneMutation,
    surgeMutation: healthSurgeMutation,
    resetMutation: healthResetMutation,
  } = useHealthSimMutations();

  // Education module state & mutations
  const isEducationMode = activeModule === 'education';
  const educationPlacementMode = useEducationStore((s) => s.placementMode);
  const educationPlacementType = useEducationStore((s) => s.placementType);
  const toggleEducationPlacementMode = useEducationStore((s) => s.togglePlacementMode);
  const setEducationPlacementMode = useEducationStore((s) => s.setPlacementMode);
  const isEducationMutating = useEducationStore((s) => s.isMutating);

  const { data: educationNetwork } = useEducationNetworkQuery(isEducationMode, 'all');
  const {
    placeMutation: educationPlaceMutation,
    rushHourMutation: educationRushHourMutation,
    resetMutation: educationResetMutation,
  } = useEducationSimMutations();

  // Crisis module state & mutations
  const isCrisisMode = activeModule === 'crisis';
  const showCascadeArcs = useCrisisStore((s) => s.showCascadeArcs);
  const toggleCascadeArcs = useCrisisStore((s) => s.toggleCascadeArcs);
  const openCompareModal = useCrisisStore((s) => s.openCompareModal);
  const isCrisisMutating = useCrisisStore((s) => s.isMutating);

  const { data: cascadePresetsData } = useCascadePresetsQuery(isCrisisMode);
  const { data: cascadeStatus } = useCascadeStatusQuery(isCrisisMode || scenariosDrawerOpen);
  const {
    runMutation: crisisRunMutation,
    resetMutation: crisisResetMutation,
  } = useCascadeSimMutations();

  const cascadePresets = cascadePresetsData?.presets ?? [];
  const hasCrisisImpact =
    isCrisisMode &&
    Boolean(cascadeStatus) &&
    (Boolean(cascadeStatus?.active_preset) ||
      safeCrisisNum(cascadeStatus?.overall_risk_score, 0) > 15 ||
      (cascadeStatus?.affected_hotspots?.length ?? 0) > 0);

  const handleRunCrisisPreset = (preset: CascadePreset) => {
    setScenariosDrawerOpen(false);
    if (preset.camera && isFiniteCrisisCoord(preset.camera.lng, preset.camera.lat)) {
      flyToTarget({
        lng: preset.camera.lng,
        lat: preset.camera.lat,
        zoom: safeCrisisNum(preset.camera.zoom, 12.6),
        pitch: safeCrisisNum(preset.camera.pitch, 55),
        bearing: safeCrisisNum(preset.camera.bearing, 12),
        duration: 1400,
        presetId: 'custom',
      });
    }
    crisisRunMutation.mutate(preset.id);
  };

  const isMorningRushActive =
    isEducationMode && educationNetwork?.rush_hour_mode === 'morning_dropoff';

  const hasEducationImpact =
    isEducationMode &&
    Boolean(educationNetwork) &&
    ((educationNetwork?.placed_facilities?.length ?? 0) > 0 ||
      (educationNetwork?.relief_arcs?.length ?? 0) > 0 ||
      (educationNetwork?.rush_hour_mode ?? 'normal') !== 'normal');

  const handleFatihKaragumrukSchoolDemo = () => {
    setScenariosDrawerOpen(false);
    setEducationPlacementMode(false);
    const meta = PLACEMENT_TYPE_META[educationPlacementType] ?? PLACEMENT_TYPE_META.primary_school;
    if (activeCitySlug === 'istanbul') {
      const preset =
        EDUCATION_DEFICIT_PRESETS.find((p) => p.id === 'fatih-karagumruk') ??
        EDUCATION_DEFICIT_PRESETS[2];
      flyToTarget({
        lng: preset.lng,
        lat: preset.lat,
        zoom: 14.3,
        pitch: 54,
        bearing: 14,
        duration: 1200,
        presetId: 'fatih',
      });
      educationPlaceMutation.mutate({
        lng: preset.lng,
        lat: preset.lat,
        facility_type: educationPlacementType,
        name: `Karagümrük ${meta.newLabel}`,
        capacity: meta.defaultCapacity,
        district: 'all',
      });
      return;
    }
    const targetPilot = secondPilot ?? firstPilot;
    const lng = targetPilot?.camera.lng ?? activeCity?.camera.lng ?? 32.854;
    const lat = targetPilot?.camera.lat ?? activeCity?.camera.lat ?? 39.92;
    flyToTarget({
      lng,
      lat,
      zoom: 14.0,
      pitch: 54,
      bearing: 12,
      duration: 1200,
      presetId: targetPilot?.slug ?? activeCitySlug,
    });
    educationPlaceMutation.mutate({
      lng,
      lat,
      facility_type: educationPlacementType,
      name: `${targetPilot?.name ?? activeCity?.name ?? 'Merkez'} ${meta.newLabel}`,
      capacity: meta.defaultCapacity,
      district: 'all',
    });
  };

  const hasHealthImpact =
    isHealthMode &&
    Boolean(healthNetwork) &&
    ((healthNetwork?.summary.diverting_hospitals_count ?? 0) > 0 ||
      (healthNetwork?.summary.active_diversions_count ?? 0) > 0 ||
      Boolean(healthNetwork?.active_isochrone) ||
      (healthNetwork?.facilities ?? []).some((f) => (f.surge_added_patients ?? 0) > 0));

  const handleCapaCrisisDemo = () => {
    setScenariosDrawerOpen(false);
    setIsochronePinMode(false);
    const facilities = healthNetwork?.facilities ?? [];
    const targetPilotSlug = firstPilot?.slug ?? 'fatih';
    const targetHospital =
      (activeCitySlug === 'istanbul'
        ? facilities.find((f) => {
            const lower = f.name.toLowerCase();
            return (
              lower.includes('çapa') ||
              lower.includes('capa') ||
              lower.includes('istanbul tıp') ||
              lower.includes('i̇stanbul tıp')
            );
          })
        : undefined) ??
      facilities.find(
        (f) =>
          f.district_slug === targetPilotSlug &&
          f.facility_type !== 'asm' &&
          f.facility_type !== 'pharmacy',
      ) ??
      facilities.find((f) => f.facility_type !== 'asm' && f.facility_type !== 'pharmacy') ??
      facilities[0];

    if (targetHospital) {
      selectHealthFacility(targetHospital.id);
      if (isFiniteHealthCoord(targetHospital.lng, targetHospital.lat)) {
        flyToTarget({
          lng: targetHospital.lng,
          lat: targetHospital.lat,
          zoom: 13.4,
          pitch: 54,
          bearing: 14,
          duration: 1300,
          presetId: targetHospital.district_slug || targetPilotSlug,
        });
      } else {
        flyToPreset(targetPilotSlug);
      }
      healthSurgeMutation.mutate({
        hospital_id: targetHospital.id,
        added_patients: 75,
        district: 'all',
      });
    } else {
      flyToPreset(targetPilotSlug);
    }

    const isoLng =
      activeCitySlug === 'istanbul'
        ? 28.9522
        : firstPilot?.camera.lng ?? targetHospital?.lng ?? activeCity?.camera.lng ?? 32.854;
    const isoLat =
      activeCitySlug === 'istanbul'
        ? 41.0117
        : firstPilot?.camera.lat ?? targetHospital?.lat ?? activeCity?.camera.lat ?? 39.92;
    const isoLabel =
      activeCitySlug === 'istanbul'
        ? 'Fatih Aksaray 112 Olayı'
        : `${firstPilot?.name ?? activeCity?.name ?? 'Merkez'} 112 Olayı`;

    healthIsochroneMutation.mutate({
      lng: isoLng,
      lat: isoLat,
      origin_name: isoLabel,
      district: 'all',
    });
  };

  const hasEnergyImpact =
    isEnergyMode &&
    Boolean(energyNetwork) &&
    ((energyNetwork?.summary.faulted_count ?? 0) > 0 ||
      (energyNetwork?.summary.overloaded_count ?? 0) > 0 ||
      (energyNetwork?.summary.blackout_neighborhoods_count ?? 0) > 0 ||
      Math.abs((energyNetwork?.load_multiplier ?? 1) - 1) > 0.01);

  const handleBesiktasSubstationDemo = () => {
    setScenariosDrawerOpen(false);
    const nodes = energyNetwork?.nodes ?? [];
    const targetSlug = secondPilot?.slug ?? firstPilot?.slug ?? 'besiktas';
    const targetSub =
      nodes.find(
        (n) =>
          n.district_slug === targetSlug &&
          (n.node_type === 'main_substation' || n.voltage_kv >= 154),
      ) ??
      nodes.find((n) => n.node_type === 'main_substation' || n.voltage_kv >= 154) ??
      nodes.find((n) => n.district_slug === targetSlug) ??
      nodes[0];

    if (targetSub) {
      selectEnergyNode(targetSub.id);
      if (isFiniteCoord(targetSub.lng, targetSub.lat)) {
        flyToTarget({
          lng: targetSub.lng,
          lat: targetSub.lat,
          zoom: 14.4,
          pitch: 56,
          bearing: 16,
          duration: 1300,
          presetId: targetSub.district_slug || targetSlug,
        });
      } else {
        flyToPreset(targetSlug);
      }
      energyFaultMutation.mutate({
        node_id: targetSub.id,
        faulted: true,
        district: 'all',
      });
    } else {
      flyToPreset(targetSlug);
    }
  };

  const hasTrafficImpact =
    isTrafficMode &&
    Boolean(trafficNetwork) &&
    ((trafficNetwork?.summary.active_incidents_count ?? 0) > 0 ||
      Math.abs((trafficNetwork?.demand_multiplier ?? 1) - 1) > 0.01);

  const handleBagdatRoadworkDemo = () => {
    setScenariosDrawerOpen(false);
    const edges = trafficNetwork?.edges ?? [];
    const targetSlug = firstPilot?.slug ?? 'kadikoy';
    const targetEdge =
      (activeCitySlug === 'istanbul'
        ? edges.find(
            (e) =>
              e.road_name.toLowerCase().includes('bağdat') ||
              e.road_name.toLowerCase().includes('bagdat') ||
              e.name.toLowerCase().includes('bağdat') ||
              e.name.toLowerCase().includes('bagdat'),
          )
        : undefined) ??
      edges.find((e) => e.district_slug === targetSlug && e.road_class === 'arterial') ??
      edges.find((e) => e.district_slug === targetSlug) ??
      edges[0];

    if (targetEdge) {
      selectTrafficEdge(targetEdge.id);
      const mid = getTrafficEdgeMidpoint(targetEdge);
      if (mid) {
        flyToTarget({
          lng: mid[0],
          lat: mid[1],
          zoom: 14.5,
          pitch: 56,
          bearing: 16,
          duration: 1300,
          presetId: targetEdge.district_slug || targetSlug,
        });
      } else {
        flyToPreset(targetSlug);
      }
      trafficIncidentMutation.mutate({
        edge_id: targetEdge.id,
        incident_type: 'roadwork',
        district: 'all',
      });
    } else {
      flyToPreset(targetSlug);
    }
  };

  const hasWaterImpact =
    isWaterMode &&
    Boolean(waterNetwork?.summary) &&
    ((waterNetwork?.summary.closed_valves ?? 0) > 0 ||
      (waterNetwork?.summary.throttled_valves ?? 0) > 0 ||
      (waterNetwork?.summary.burst_pipes ?? 0) > 0);

  const handleKadikoyValveDemo = () => {
    setScenariosDrawerOpen(false);
    const targetSlug = firstPilot?.slug ?? 'kadikoy';
    flyToPreset(targetSlug);
    const nodes = waterNetwork?.nodes ?? [];
    const targetValve =
      nodes.find((n) => n.district_slug === targetSlug && n.node_type === 'main_valve') ??
      nodes.find((n) => n.district_slug === targetSlug && n.node_type === 'zone_valve') ??
      nodes.find((n) => n.node_type === 'main_valve') ??
      nodes.find((n) => n.node_type === 'zone_valve');
    if (targetValve) {
      selectValve(targetValve.id);
      valveMutation.mutate({
        valve_id: targetValve.id,
        open_ratio: 0,
        district: 'all',
      });
    }
  };

  const [name, setName] = useState('');
  const [description, setDescription] = useState('');
  const [formError, setFormError] = useState<string | null>(null);

  const modCfg = MODULE_CONFIGS[activeModule];

  const { data: scenarios = [], isLoading } = useQuery({
    queryKey: ['scenarios', activeCitySlug],
    queryFn: fetchScenarios,
    staleTime: 20_000,
    retry: 1,
  });

  const createMutation = useMutation({
    mutationFn: createScenario,
    onSuccess: (created) => {
      queryClient.invalidateQueries({ queryKey: ['scenarios', activeCitySlug] });
      setName('');
      setDescription('');
      setFormError(null);
      setSimState({
        active: true,
        scenario_id: created.id,
        scenario_name: created.name,
        domain: created.domain ?? modCfg.domain,
        updated_at: new Date().toISOString(),
      });
    },
    onError: (err: Error) => {
      setFormError(err.message || 'Senaryo kaydedilemedi.');
    },
  });

  const applyMutation = useMutation({
    mutationFn: applyScenario,
    onSuccess: (res) => {
      queryClient.invalidateQueries({ queryKey: ['scenarios', activeCitySlug] });
      queryClient.invalidateQueries({ queryKey: ['cascade-status', activeCitySlug] });
      queryClient.invalidateQueries({ queryKey: ['water-network', activeCitySlug] });
      queryClient.invalidateQueries({ queryKey: ['traffic-network', activeCitySlug] });
      queryClient.invalidateQueries({ queryKey: ['energy-network', activeCitySlug] });
      queryClient.invalidateQueries({ queryKey: ['health-network', activeCitySlug] });
      queryClient.invalidateQueries({ queryKey: ['education-network', activeCitySlug] });
      queryClient.invalidateQueries({ queryKey: ['overview-kpis', activeCitySlug] });
      setSimState({
        active: true,
        scenario_id: res.scenario.id,
        scenario_name: res.scenario.name,
        domain: res.scenario.domain,
        updated_at: new Date().toISOString(),
      });
    },
  });

  const deleteMutation = useMutation({
    mutationFn: deleteScenario,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['scenarios', activeCitySlug] });
    },
  });

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    const trimmed = name.trim();
    if (!trimmed) {
      setFormError('Lütfen bir senaryo adı girin.');
      return;
    }
    const snapshotParameters: Record<string, unknown> = {
      module: activeModule,
      captured_at: new Date().toISOString(),
    };
    if (cascadeStatus) {
      snapshotParameters.preset_id = cascadeStatus.active_preset?.id ?? null;
      snapshotParameters.overall_risk_score = Math.round(
        safeCrisisNum(cascadeStatus.overall_risk_score, 0),
      );
      snapshotParameters.totals = cascadeStatus.totals ?? {};
    }
    createMutation.mutate({
      name: trimmed,
      description: description.trim() || `${modCfg.label} modülü What-If anlık görüntüsü`,
      domain: activeModule === 'crisis' ? 'crisis' : modCfg.domain,
      parameters: snapshotParameters,
    });
  };

  const handleActivateScenario = (sc: ScenarioItem) => {
    applyMutation.mutate(sc.id);
  };

  return (
    <div
      className={cn(
        'pointer-events-none fixed bottom-3 z-20 flex flex-col items-center transition-all duration-300 left-3 md:left-[164px]',
        rightDrawerOpen ? 'right-3 lg:right-[388px] xl:right-[412px]' : 'right-3',
      )}
    >
      {/* Slide-up What-If Scenarios Drawer — constrained inside free map bounds */}
      {scenariosDrawerOpen && (
        <div className="hud-glass pointer-events-auto mb-2.5 w-full max-w-full rounded-2xl p-4 shadow-2xl xl:max-w-[660px]">
          <div className="flex items-center justify-between border-b border-cyan-500/15 pb-2.5">
            <div className="flex items-center gap-2">
              <FlaskConical className="h-4 w-4 text-cyan-300" />
              <h3 className="text-sm font-semibold text-slate-50">
                What-If Senaryo Yönetimi
              </h3>
              <span className="rounded bg-cyan-500/15 px-1.5 py-0.5 font-mono text-[10px] text-cyan-300">
                {scenarios.length} kayıt
              </span>
            </div>
            <div className="flex items-center gap-1.5">
              <button
                type="button"
                onClick={() => {
                  setScenariosDrawerOpen(false);
                  openCompareModal();
                }}
                className="inline-flex items-center gap-1 whitespace-nowrap rounded-lg border border-purple-400/50 bg-purple-500/20 px-2.5 py-1 text-[11px] font-semibold text-purple-100 transition hover:bg-purple-500/35 cursor-pointer"
                title="Kayıtlı senaryoları yan yana karşılaştır"
              >
                <GitCompareArrows className="h-3.5 w-3.5 text-purple-300" />
                <span>Karşılaştır</span>
              </button>
              <button
                type="button"
                onClick={() => setScenariosDrawerOpen(false)}
                className="rounded-lg p-1 text-slate-400 hover:bg-slate-800 hover:text-white cursor-pointer"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
          </div>

          <div className="mt-3 grid grid-cols-1 gap-3 md:grid-cols-[1.05fr_1.2fr]">
            {/* Create Snapshot Form */}
            <form onSubmit={handleSubmit} className="hud-card space-y-2.5 rounded-xl p-3">
              <div className="text-xs font-semibold text-slate-200">
                Yeni Senaryo Anlık Görüntüsü
              </div>
              <input
                type="text"
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder={`Örn. ${firstPilot?.name ?? 'Merkez'} Pik Saat +20% Yük`}
                className="w-full rounded-lg border border-cyan-500/20 bg-slate-950/75 px-2.5 py-1.5 text-xs text-slate-100 placeholder:text-slate-500 focus:border-cyan-400/50 focus:outline-none"
              />
              <textarea
                rows={2}
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                placeholder="Kısa açıklama veya varsayımlar..."
                className="w-full resize-none rounded-lg border border-cyan-500/20 bg-slate-950/75 px-2.5 py-1.5 text-xs text-slate-100 placeholder:text-slate-500 focus:border-cyan-400/50 focus:outline-none"
              />
              {formError && <p className="text-[11px] text-rose-400">{formError}</p>}
              <button
                type="submit"
                disabled={createMutation.isPending}
                className="flex w-full items-center justify-center gap-1.5 rounded-lg border border-cyan-400/40 bg-cyan-500/25 px-3 py-1.5 text-xs font-semibold text-cyan-100 transition hover:bg-cyan-500/35 disabled:opacity-50 cursor-pointer"
              >
                <Plus className="h-3.5 w-3.5" />
                {createMutation.isPending ? 'Kaydediliyor...' : 'Senaryoyu Kaydet'}
              </button>
            </form>

            {/* Saved Scenarios List */}
            <div className="hud-scroll max-h-[195px] space-y-2 overflow-y-auto pr-1">
              {isLoading ? (
                <div className="py-8 text-center text-xs text-slate-400">
                  Senaryolar yükleniyor...
                </div>
              ) : scenarios.length === 0 ? (
                <div className="rounded-xl border border-dashed border-slate-700/80 py-8 text-center text-xs text-slate-500">
                  Henüz kayıtlı senaryo bulunmuyor.
                </div>
              ) : (
                scenarios.map((sc) => {
                  const isActive =
                    simState?.scenario_id !== undefined &&
                    String(simState.scenario_id) === String(sc.id);
                  return (
                    <div
                      key={String(sc.id)}
                      className={cn(
                        'hud-card flex items-start justify-between gap-2 rounded-xl p-2.5 transition-colors',
                        isActive && 'border-cyan-400/50 bg-cyan-500/12',
                      )}
                    >
                      <div className="min-w-0">
                        <div className="flex items-center gap-1.5">
                          <span className="truncate text-xs font-semibold text-slate-100">
                            {sc.name}
                          </span>
                          {sc.domain && (
                            <span className="shrink-0 rounded bg-slate-800 px-1.5 py-0.5 text-[10px] text-cyan-300">
                              {DOMAIN_LABELS[sc.domain] ?? sc.domain}
                            </span>
                          )}
                        </div>
                        {sc.description && (
                          <p className="mt-0.5 line-clamp-1 text-[11px] text-slate-400">
                            {sc.description}
                          </p>
                        )}
                        {sc.created_at && (
                          <span className="mt-1 inline-block font-mono text-[10px] text-slate-500">
                            {formatTimeShort(sc.created_at)}
                          </span>
                        )}
                      </div>
                      <div className="flex shrink-0 items-center gap-1">
                        <button
                          type="button"
                          onClick={() => handleActivateScenario(sc)}
                          title="Senaryoyu Yükle"
                          className="rounded-lg border border-cyan-500/25 bg-cyan-500/15 p-1.5 text-cyan-300 hover:bg-cyan-500/30 cursor-pointer"
                        >
                          <Play className="h-3 w-3" />
                        </button>
                        <button
                          type="button"
                          onClick={() => deleteMutation.mutate(sc.id)}
                          disabled={deleteMutation.isPending}
                          title="Senaryoyu Sil"
                          className="rounded-lg border border-rose-500/25 bg-rose-500/10 p-1.5 text-rose-300 hover:bg-rose-500/25 cursor-pointer"
                        >
                          <Trash2 className="h-3 w-3" />
                        </button>
                      </div>
                    </div>
                  );
                })
              )}
            </div>
          </div>
        </div>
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

        {/* Module-Specific Live Action Controls (strictly single-row) */}
        {isWaterMode ? (
          <div className="flex shrink-0 flex-nowrap items-center gap-1.5">
            <div className="flex shrink-0 items-center gap-0.5 rounded-xl border border-cyan-500/20 bg-slate-950/65 p-0.5">
              {WATER_PILOTS.map((p) => {
                const active = activePilotSlug === p.slug;
                return (
                  <button
                    key={p.slug}
                    type="button"
                    onClick={() => flyToPreset(p.slug)}
                    className={cn(
                      'shrink-0 whitespace-nowrap rounded-lg px-2 py-1 text-[11px] font-medium transition cursor-pointer',
                      active
                        ? 'bg-cyan-500/25 text-cyan-100 shadow-[0_0_12px_rgba(6,182,212,0.28)]'
                        : 'text-slate-400 hover:bg-slate-800/70 hover:text-slate-100',
                    )}
                  >
                    {p.label}
                  </button>
                );
              })}
            </div>

            <button
              type="button"
              onClick={toggleFlowAnimation}
              title="Boru içi canlı su akış parçacıklarını aç/kapat"
              className={cn(
                'inline-flex shrink-0 items-center gap-1 whitespace-nowrap rounded-xl border px-2 py-1.5 text-[11px] font-medium transition cursor-pointer',
                showFlowAnimation
                  ? 'border-cyan-400/50 bg-cyan-500/18 text-cyan-200 hover:bg-cyan-500/28'
                  : 'border-slate-700/80 bg-slate-900/70 text-slate-400 hover:text-slate-200',
              )}
            >
              <Waves className="h-3.5 w-3.5 shrink-0" />
              <span className="hidden xl:inline">Su Akışı</span>
            </button>

            {!hasWaterImpact ? (
              <button
                type="button"
                disabled={isWaterMutating}
                onClick={handleKadikoyValveDemo}
                title={`Vana Testi (${waterDemoLabel})`}
                className="inline-flex shrink-0 items-center gap-1 whitespace-nowrap rounded-xl border border-amber-400/50 bg-amber-500/18 px-2.5 py-1.5 text-[11px] font-semibold text-amber-100 transition hover:bg-amber-500/30 disabled:opacity-50 cursor-pointer"
              >
                <Zap className="h-3.5 w-3.5 shrink-0 text-amber-300" />
                <span>Vana Testi</span>
              </button>
            ) : (
              <button
                type="button"
                disabled={isWaterMutating}
                onClick={() => resetMutation.mutate('all')}
                className="inline-flex shrink-0 items-center gap-1 whitespace-nowrap rounded-xl border border-red-400/60 bg-red-500/22 px-2.5 py-1.5 text-[11px] font-semibold text-red-100 shadow-[0_0_14px_rgba(239,68,68,0.28)] transition hover:bg-red-500/35 disabled:opacity-50 cursor-pointer"
              >
                <RotateCcw className="h-3.5 w-3.5 shrink-0" />
                <span>Sıfırla</span>
              </button>
            )}
          </div>
        ) : isTrafficMode ? (
          <div className="flex shrink-0 flex-nowrap items-center gap-1.5">
            <div className="flex shrink-0 items-center gap-0.5 rounded-xl border border-amber-500/20 bg-slate-950/65 p-0.5">
              {TRAFFIC_PILOTS.map((p) => {
                const active = activePilotSlug === p.slug;
                return (
                  <button
                    key={p.slug}
                    type="button"
                    onClick={() => flyToPreset(p.slug)}
                    className={cn(
                      'shrink-0 whitespace-nowrap rounded-lg px-2 py-1 text-[11px] font-medium transition cursor-pointer',
                      active
                        ? 'bg-amber-500/25 text-amber-100 shadow-[0_0_12px_rgba(245,158,11,0.28)]'
                        : 'text-slate-400 hover:bg-slate-800/70 hover:text-slate-100',
                    )}
                  >
                    {p.label}
                  </button>
                );
              })}
            </div>

            <button
              type="button"
              onClick={toggleVehicleFlow}
              title="Canlı 3B araç akış parçacıklarını aç/kapat"
              className={cn(
                'inline-flex shrink-0 items-center gap-1 whitespace-nowrap rounded-xl border px-2 py-1.5 text-[11px] font-medium transition cursor-pointer',
                showVehicleFlow
                  ? 'border-amber-400/50 bg-amber-500/18 text-amber-200 hover:bg-amber-500/28'
                  : 'border-slate-700/80 bg-slate-900/70 text-slate-400 hover:text-slate-200',
              )}
            >
              <Car className="h-3.5 w-3.5 shrink-0" />
              <span className="hidden xl:inline">Akış</span>
            </button>

            <button
              type="button"
              onClick={toggleTransitLines}
              title="Metro, Metrobüs, Marmaray ve Tramvay hatlarını göster/gizle"
              className={cn(
                'inline-flex shrink-0 items-center gap-1 whitespace-nowrap rounded-xl border px-2 py-1.5 text-[11px] font-medium transition cursor-pointer',
                showTransitLines
                  ? 'border-sky-400/50 bg-sky-500/18 text-sky-200 hover:bg-sky-500/28'
                  : 'border-slate-700/80 bg-slate-900/70 text-slate-400 hover:text-slate-200',
              )}
            >
              <TrainFront className="h-3.5 w-3.5 shrink-0" />
              <span className="hidden xl:inline">Raylı</span>
            </button>

            {!hasTrafficImpact ? (
              <button
                type="button"
                disabled={isTrafficMutating}
                onClick={handleBagdatRoadworkDemo}
                title={`Yol Çalışması Testi (${trafficDemoLabel})`}
                className="inline-flex shrink-0 items-center gap-1 whitespace-nowrap rounded-xl border border-amber-400/55 bg-amber-500/20 px-2.5 py-1.5 text-[11px] font-semibold text-amber-100 transition hover:bg-amber-500/32 disabled:opacity-50 cursor-pointer"
              >
                <Construction className="h-3.5 w-3.5 shrink-0 text-amber-300" />
                <span>Yol Testi</span>
              </button>
            ) : (
              <button
                type="button"
                disabled={isTrafficMutating}
                onClick={() => trafficResetMutation.mutate('all')}
                className="inline-flex shrink-0 items-center gap-1 whitespace-nowrap rounded-xl border border-rose-400/60 bg-rose-500/22 px-2.5 py-1.5 text-[11px] font-semibold text-rose-100 shadow-[0_0_14px_rgba(244,63,94,0.28)] transition hover:bg-rose-500/35 disabled:opacity-50 cursor-pointer"
              >
                <RotateCcw className="h-3.5 w-3.5 shrink-0" />
                <span>Sıfırla</span>
              </button>
            )}
          </div>
        ) : isEnergyMode ? (
          <div className="flex shrink-0 flex-nowrap items-center gap-1.5">
            <div className="flex shrink-0 items-center gap-0.5 rounded-xl border border-purple-500/25 bg-slate-950/65 p-0.5">
              {ENERGY_PILOTS.map((p) => {
                const active = activePilotSlug === p.slug;
                return (
                  <button
                    key={p.slug}
                    type="button"
                    onClick={() => flyToPreset(p.slug)}
                    className={cn(
                      'shrink-0 whitespace-nowrap rounded-lg px-2 py-1 text-[11px] font-medium transition cursor-pointer',
                      active
                        ? 'bg-purple-500/28 text-purple-100 shadow-[0_0_12px_rgba(168,85,247,0.3)]'
                        : 'text-slate-400 hover:bg-slate-800/70 hover:text-slate-100',
                    )}
                  >
                    {p.label}
                  </button>
                );
              })}
            </div>

            <button
              type="button"
              onClick={togglePowerFlow}
              title="Canlı elektrik akımı darbelerini aç/kapat"
              className={cn(
                'inline-flex shrink-0 items-center gap-1 whitespace-nowrap rounded-xl border px-2 py-1.5 text-[11px] font-medium transition cursor-pointer',
                showPowerFlow
                  ? 'border-purple-400/55 bg-purple-500/20 text-purple-200 hover:bg-purple-500/30'
                  : 'border-slate-700/80 bg-slate-900/70 text-slate-400 hover:text-slate-200',
              )}
            >
              <Activity className="h-3.5 w-3.5 shrink-0" />
              <span className="hidden xl:inline">Akış</span>
            </button>

            <button
              type="button"
              onClick={toggleBackupTies}
              title="Yedek ring fider hatlarını göster/gizle"
              className={cn(
                'inline-flex shrink-0 items-center gap-1 whitespace-nowrap rounded-xl border px-2 py-1.5 text-[11px] font-medium transition cursor-pointer',
                showBackupTies
                  ? 'border-cyan-400/50 bg-cyan-500/18 text-cyan-200 hover:bg-cyan-500/28'
                  : 'border-slate-700/80 bg-slate-900/70 text-slate-400 hover:text-slate-200',
              )}
            >
              <GitBranch className="h-3.5 w-3.5 shrink-0" />
              <span className="hidden 2xl:inline">Ring</span>
            </button>

            {!hasEnergyImpact ? (
              <button
                type="button"
                disabled={isEnergyMutating}
                onClick={handleBesiktasSubstationDemo}
                title={`Trafo Testi (${energyDemoLabel})`}
                className="inline-flex shrink-0 items-center gap-1 whitespace-nowrap rounded-xl border border-purple-400/60 bg-purple-500/22 px-2.5 py-1.5 text-[11px] font-semibold text-purple-100 transition hover:bg-purple-500/35 disabled:opacity-50 cursor-pointer"
              >
                <ZapOff className="h-3.5 w-3.5 shrink-0 text-purple-300" />
                <span>Trafo Testi</span>
              </button>
            ) : (
              <button
                type="button"
                disabled={isEnergyMutating}
                onClick={() => energyResetMutation.mutate('all')}
                className="inline-flex shrink-0 items-center gap-1 whitespace-nowrap rounded-xl border border-red-400/60 bg-red-500/22 px-2.5 py-1.5 text-[11px] font-semibold text-red-100 shadow-[0_0_14px_rgba(239,68,68,0.28)] transition hover:bg-red-500/35 disabled:opacity-50 cursor-pointer"
              >
                <RotateCcw className="h-3.5 w-3.5 shrink-0" />
                <span>Sıfırla</span>
              </button>
            )}
          </div>
        ) : isHealthMode ? (
          <div className="flex shrink-0 flex-nowrap items-center gap-1.5">
            <div className="flex shrink-0 items-center gap-0.5 rounded-xl border border-emerald-500/25 bg-slate-950/65 p-0.5">
              {HEALTH_PILOTS.map((p) => {
                const active = activePilotSlug === p.slug;
                return (
                  <button
                    key={p.slug}
                    type="button"
                    onClick={() => flyToPreset(p.slug)}
                    className={cn(
                      'shrink-0 whitespace-nowrap rounded-lg px-2 py-1 text-[11px] font-medium transition cursor-pointer',
                      active
                        ? 'bg-emerald-500/28 text-emerald-100 shadow-[0_0_12px_rgba(16,185,129,0.3)]'
                        : 'text-slate-400 hover:bg-slate-800/70 hover:text-slate-100',
                    )}
                  >
                    {p.label}
                  </button>
                );
              })}
            </div>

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
              disabled={isHealthMutating}
              onClick={handleCapaCrisisDemo}
              title={`Acil Kriz Testi (${healthDemoLabel})`}
              className="inline-flex shrink-0 items-center gap-1 whitespace-nowrap rounded-xl border border-red-400/60 bg-red-500/20 px-2 py-1.5 text-[11px] font-semibold text-red-100 transition hover:bg-red-500/32 disabled:opacity-50 cursor-pointer"
            >
              <Siren className="h-3.5 w-3.5 shrink-0 text-red-300" />
              <span>Acil Testi</span>
            </button>

            {hasHealthImpact && (
              <button
                type="button"
                disabled={isHealthMutating}
                onClick={() => {
                  setIsochronePinMode(false);
                  healthResetMutation.mutate('all');
                }}
                className="inline-flex shrink-0 items-center gap-1 whitespace-nowrap rounded-xl border border-amber-400/60 bg-amber-500/22 px-2 py-1.5 text-[11px] font-semibold text-amber-100 shadow-[0_0_14px_rgba(245,158,11,0.25)] transition hover:bg-amber-500/34 disabled:opacity-45 cursor-pointer"
              >
                <RotateCcw className="h-3.5 w-3.5 shrink-0" />
                <span>Sıfırla</span>
              </button>
            )}
          </div>
        ) : isEducationMode ? (
          <div className="flex shrink-0 flex-nowrap items-center gap-1.5">
            <div className="flex shrink-0 items-center gap-0.5 rounded-xl border border-indigo-500/25 bg-slate-950/65 p-0.5">
              {EDUCATION_PILOTS.map((p) => {
                const active = activePilotSlug === p.slug;
                return (
                  <button
                    key={p.slug}
                    type="button"
                    onClick={() => flyToPreset(p.slug)}
                    className={cn(
                      'shrink-0 whitespace-nowrap rounded-lg px-2 py-1 text-[11px] font-medium transition cursor-pointer',
                      active
                        ? 'bg-indigo-500/28 text-indigo-100 shadow-[0_0_12px_rgba(99,102,241,0.32)]'
                        : 'text-slate-400 hover:bg-slate-800/70 hover:text-slate-100',
                    )}
                  >
                    {p.label}
                  </button>
                );
              })}
            </div>

            <button
              type="button"
              onClick={toggleEducationPlacementMode}
              title="Haritada herhangi bir noktaya tıklayıp yeni okul veya kütüphane yerleştirin"
              className={cn(
                'inline-flex shrink-0 items-center gap-1 whitespace-nowrap rounded-xl border px-2 py-1.5 text-[11px] font-semibold transition cursor-pointer',
                educationPlacementMode
                  ? 'border-emerald-300/75 bg-emerald-500/28 text-emerald-50 shadow-[0_0_14px_rgba(16,185,129,0.4)]'
                  : 'border-indigo-400/45 bg-indigo-500/18 text-indigo-100 hover:bg-indigo-500/28',
              )}
            >
              <Crosshair className="h-3.5 w-3.5 shrink-0" />
              <span>Tesis Ekle</span>
            </button>

            <button
              type="button"
              disabled={isEducationMutating}
              onClick={() =>
                educationRushHourMutation.mutate({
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
              disabled={isEducationMutating}
              onClick={handleFatihKaragumrukSchoolDemo}
              title={`Yeni Okul Testi (${eduDemoLabel})`}
              className="inline-flex shrink-0 items-center gap-1 whitespace-nowrap rounded-xl border border-emerald-400/60 bg-emerald-500/20 px-2 py-1.5 text-[11px] font-semibold text-emerald-100 transition hover:bg-emerald-500/32 disabled:opacity-50 cursor-pointer"
            >
              <GraduationCap className="h-3.5 w-3.5 shrink-0 text-emerald-300" />
              <span>Okul Testi</span>
            </button>

            {hasEducationImpact && (
              <button
                type="button"
                disabled={isEducationMutating}
                onClick={() => {
                  setEducationPlacementMode(false);
                  educationResetMutation.mutate('all');
                }}
                className="inline-flex shrink-0 items-center gap-1 whitespace-nowrap rounded-xl border border-amber-400/60 bg-amber-500/22 px-2 py-1.5 text-[11px] font-semibold text-amber-100 shadow-[0_0_14px_rgba(245,158,11,0.25)] transition hover:bg-amber-500/34 disabled:opacity-45 cursor-pointer"
              >
                <RotateCcw className="h-3.5 w-3.5 shrink-0" />
                <span>Sıfırla</span>
              </button>
            )}
          </div>
        ) : isCrisisMode ? (
          <div className="flex shrink-0 flex-nowrap items-center gap-1.5">
            <div className="flex shrink-0 flex-nowrap items-center gap-0.5 rounded-xl border border-rose-500/25 bg-slate-950/65 p-0.5">
              {cascadePresets.length > 0 ? (
                cascadePresets.slice(0, 4).map((preset) => {
                  const active = cascadeStatus?.active_preset?.id === preset.id;
                  return (
                    <button
                      key={preset.id}
                      type="button"
                      disabled={isCrisisMutating}
                      onClick={() => handleRunCrisisPreset(preset)}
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

            {hasCrisisImpact && (
              <button
                type="button"
                disabled={isCrisisMutating}
                onClick={() => crisisResetMutation.mutate()}
                className="inline-flex shrink-0 items-center gap-1 whitespace-nowrap rounded-xl border border-amber-400/65 bg-amber-500/22 px-2 py-1.5 text-[11px] font-semibold text-amber-100 shadow-[0_0_14px_rgba(245,158,11,0.28)] transition hover:bg-amber-500/34 disabled:opacity-45 cursor-pointer"
              >
                <RotateCcw className="h-3.5 w-3.5 shrink-0" />
                <span>Sıfırla</span>
              </button>
            )}
          </div>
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

        {/* Active Scenario Badge */}
        {simState?.scenario_name && (
          <span
            title={`Aktif Senaryo: ${simState.scenario_name}`}
            className="max-w-[130px] shrink-0 truncate whitespace-nowrap rounded-lg border border-emerald-500/30 bg-emerald-500/12 px-2 py-1 font-mono text-[10.5px] text-emerald-300"
          >
            Aktif: {simState.scenario_name}
          </span>
        )}

        {/* Working Scenarios Button */}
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

import { useMemo, useState } from 'react';
import { Flame, ShieldCheck } from 'lucide-react';
import { cn, formatNumber } from '../../lib/utils';
import { useCommandStore } from '../../store/useCommandStore';
import { getActiveCityManifest } from '../../store/slices/citySlice';
import { useDistrictFilterSync } from '../../hooks/useDistrictFilterSync';
import { useSaveScenarioAction } from '../../hooks/useSaveScenarioAction';
import { useSafeFlyTo } from '../../hooks/useSafeFlyTo';
import { DemandPresetSliderCard } from '../../components/analytics/DemandPresetSliderCard';
import { EntityDataTable } from '../../components/analytics/EntityDataTable';
import { EnergyCore3D } from './EnergyCore3D';
import { EnergyClimatePanel } from './EnergyClimatePanel';
import { EnergyImpactReport } from './EnergyImpactReport';
import { EnergySubstationListCard } from './EnergySubstationListCard';
import { EnergyChartsSection } from './EnergyChartsSection';
import { ENERGY_EDGE_COLUMNS, ENERGY_NODE_COLUMNS } from './energyTableColumns';
import { useEnergyStore } from './useEnergyStore';
import { useEnergyNetworkQuery, useEnergySimMutations } from './useEnergyData';
import { getEnergyDistrictLabelTr, getEnergyPolylineMidpoint } from './utils';
import type {
  AffectedEnergyFacility,
  AffectedEnergyNeighborhood,
  EnergyNode,
  LoadTransferItem,
} from './types';

const DEFAULT_LOAD_PRESETS: { value: number; label: string }[] = [
  { value: 0.85, label: '%85 Gece' },
  { value: 1.0, label: '%100 Normal' },
  { value: 1.25, label: '%125 Klima Piki' },
  { value: 1.45, label: '%145 Ekstrem Sıcak' },
];

export function EnergyAnalyticsPanel() {
  const activeCity = useCommandStore(getActiveCityManifest);
  const activeSubTab = useEnergyStore((s) => s.activeSubTab);
  const setActiveSubTab = useEnergyStore((s) => s.setActiveSubTab);
  const selectedNodeId = useEnergyStore((s) => s.selectedNodeId);
  const selectNode = useEnergyStore((s) => s.selectNode);
  const isMutating = useEnergyStore((s) => s.isMutating);

  const { data: network } = useEnergyNetworkQuery(true, 'all');
  const { faultMutation, peakLoadMutation, resetMutation } = useEnergySimMutations();
  const { districtFilter, handleDistrictFilterChange } = useDistrictFilterSync('all');
  const safeFlyTo = useSafeFlyTo();

  const [tableTab, setTableTab] = useState<'nodes' | 'edges'>('nodes');
  const [onlyProblemRows, setOnlyProblemRows] = useState(false);

  const loadMultiplier = network?.load_multiplier ?? 1.0;
  const autoLoadTransfer = network?.auto_load_transfer ?? true;
  const summary = network?.summary;
  const nodes = network?.nodes ?? [];
  const edges = network?.edges ?? [];
  const generationMix = network?.generation_mix ?? [];
  const loadTransfers = network?.load_transfers ?? [];
  const affectedNeighborhoods = network?.affected_neighborhoods ?? [];
  const affectedFacilities = network?.affected_facilities ?? [];

  const baseMw = activeCity.demo_presets?.energy_base_mw ?? 6420;
  const loadPresets =
    activeCity.demo_presets?.energy_load_presets &&
    activeCity.demo_presets.energy_load_presets.length > 0
      ? activeCity.demo_presets.energy_load_presets
      : DEFAULT_LOAD_PRESETS;

  const faultedNodes = useMemo(() => nodes.filter((n) => n.status === 'fault'), [nodes]);

  const hasActiveOutageOrStress =
    (summary?.faulted_count ?? 0) > 0 ||
    (summary?.overloaded_count ?? 0) > 0 ||
    (summary?.blackout_neighborhoods_count ?? 0) > 0 ||
    (summary?.active_transfers_count ?? 0) > 0;

  const hasAnySimChange =
    hasActiveOutageOrStress || Math.abs(loadMultiplier - 1.0) > 0.01 || !autoLoadTransfer;

  const { saveScenario, isSaving, savedToast } = useSaveScenarioAction('energy', () => {
    const stamp = new Date().toLocaleTimeString('tr-TR', {
      hour: '2-digit',
      minute: '2-digit',
    });
    return {
      name: `Enerji Şebekesi Senaryosu (${stamp})`,
      description: `${summary?.faulted_count ?? 0} arızalı trafo, ${summary?.shed_mw?.toFixed(1) ?? 0} MW kesinti, ${formatNumber(summary?.affected_population ?? 0)} etkilenen kişi, ${summary?.active_transfers_count ?? 0} yedek aktarım`,
      domain: 'energy',
      parameters: {
        load_multiplier: loadMultiplier,
        auto_load_transfer: autoLoadTransfer,
        faulted_nodes: faultedNodes.map((n) => ({ id: n.id, name: n.name })),
        shed_mw: summary?.shed_mw ?? 0,
        affected_population: summary?.affected_population ?? 0,
        active_transfers_count: summary?.active_transfers_count ?? 0,
        avg_utilization_pct: summary?.avg_utilization_pct ?? 0,
      },
    };
  });

  const applyPeakLoad = (mult: number, nextAutoTransfer = autoLoadTransfer) => {
    peakLoadMutation.mutate({
      load_multiplier: Math.max(0.7, Math.min(1.6, Number(mult.toFixed(2)))),
      auto_load_transfer: nextAutoTransfer,
      district: 'all',
    });
  };

  const handleFlyToNode = (node: EnergyNode) => {
    selectNode(node.id);
    safeFlyTo(node.lng, node.lat, { zoom: 15.6, pitch: 58 });
  };

  const handleFlyToTransfer = (tr: LoadTransferItem) => {
    const mid = getEnergyPolylineMidpoint(tr.coordinates);
    if (mid) safeFlyTo(mid[0], mid[1], { zoom: 15.2, pitch: 58 });
  };

  const handleFlyToNeighborhood = (nb: AffectedEnergyNeighborhood) => {
    safeFlyTo(nb.lng, nb.lat, { zoom: 15.3, pitch: 58 });
  };

  const handleFlyToFacility = (fac: AffectedEnergyFacility) => {
    safeFlyTo(fac.lng, fac.lat, { zoom: 16.0, pitch: 58 });
  };

  const availableDistricts = useMemo(() => {
    const slugs = new Set<string>();
    for (const n of nodes) if (n.district_slug) slugs.add(n.district_slug);
    for (const e of edges) if (e.district_slug) slugs.add(e.district_slug);
    return Array.from(slugs);
  }, [nodes, edges]);

  const quickNodes = useMemo(() => {
    const statusPriority: Record<string, number> = {
      fault: 0,
      blackout: 1,
      overload: 2,
      backup_powered: 3,
      normal: 4,
    };
    return nodes
      .filter((n) => (districtFilter === 'all' ? true : n.district_slug === districtFilter))
      .sort((a, b) => {
        const pDiff = (statusPriority[a.status] ?? 4) - (statusPriority[b.status] ?? 4);
        if (pDiff !== 0) return pDiff;
        if (a.node_type !== b.node_type) return a.node_type === 'main_substation' ? -1 : 1;
        return b.utilization_pct - a.utilization_pct;
      });
  }, [nodes, districtFilter]);

  const filteredNodes = useMemo(() => {
    const byDistrict =
      districtFilter === 'all' ? nodes : nodes.filter((n) => n.district_slug === districtFilter);
    return onlyProblemRows
      ? byDistrict.filter((n) => n.status !== 'normal' || n.utilization_pct >= 85)
      : byDistrict;
  }, [nodes, districtFilter, onlyProblemRows]);

  const filteredEdges = useMemo(() => {
    const byDistrict =
      districtFilter === 'all' ? edges : edges.filter((e) => e.district_slug === districtFilter);
    return onlyProblemRows
      ? byDistrict.filter(
          (e) =>
            e.status === 'overload' || e.status === 'de_energized' || e.status === 'backup_transfer',
        )
      : byDistrict;
  }, [edges, districtFilter, onlyProblemRows]);

  const problemToggleBtn = (
    <button
      type="button"
      onClick={() => setOnlyProblemRows((v) => !v)}
      className={cn(
        'shrink-0 rounded-lg border px-2 py-1.5 text-[10px] font-semibold transition cursor-pointer',
        onlyProblemRows
          ? 'border-red-400/55 bg-red-500/20 text-red-200'
          : 'border-slate-800 bg-slate-950/60 text-slate-400 hover:text-slate-200',
      )}
    >
      Kritik
    </button>
  );

  return (
    <div className="space-y-3">
      <div className="grid grid-cols-2 gap-1 rounded-xl border border-slate-800/90 bg-slate-950/75 p-1">
        {(
          [
            { id: 'grid', label: 'Şebeke & Trafo' },
            { id: 'climate', label: 'Isı Adası & GES/Yeşil' },
          ] as const
        ).map((t) => (
          <button
            key={t.id}
            type="button"
            onClick={() => setActiveSubTab(t.id)}
            className={cn(
              'whitespace-nowrap rounded-lg px-2 py-1.5 text-[10.5px] font-semibold transition cursor-pointer',
              activeSubTab === t.id
                ? 'border border-purple-400/50 bg-purple-500/20 text-purple-100'
                : 'border border-transparent text-slate-400 hover:text-slate-100',
            )}
          >
            {t.label}
          </button>
        ))}
      </div>

      {activeSubTab === 'climate' ? (
        <EnergyClimatePanel />
      ) : (
        <>
          <EnergyCore3D
            summary={summary}
            loadMultiplier={loadMultiplier}
            autoLoadTransfer={autoLoadTransfer}
          />

      <EnergyImpactReport
        summary={summary}
        faultedNodes={faultedNodes}
        loadTransfers={loadTransfers}
        affectedNeighborhoods={affectedNeighborhoods}
        affectedFacilities={affectedFacilities}
        hasActiveOutageOrStress={hasActiveOutageOrStress}
        isMutating={isMutating}
        isSaving={isSaving}
        savedToast={savedToast}
        onFlyToNode={handleFlyToNode}
        onFlyToTransfer={handleFlyToTransfer}
        onFlyToNeighborhood={handleFlyToNeighborhood}
        onFlyToFacility={handleFlyToFacility}
        onReset={() => resetMutation.mutate('all')}
        onSave={saveScenario}
      />

      <DemandPresetSliderCard
        accent="purple"
        icon={<Flame className="h-3.5 w-3.5 text-purple-400" />}
        title="Pik Saat & Sıcak Hava Yükü"
        multiplier={loadMultiplier}
        presets={loadPresets}
        rangeLabels={['%70 Gece', '%100 Normal', '%160 Ekstrem']}
        disabled={isMutating}
        onApply={(mult) => applyPeakLoad(mult)}
        showResetButton={hasAnySimChange && !hasActiveOutageOrStress}
        resetLabel="Şebeke Ayarlarını Varsayılana Sıfırla"
        onReset={() => resetMutation.mutate('all')}
      >
        <button
          type="button"
          role="switch"
          aria-checked={autoLoadTransfer}
          disabled={isMutating}
          onClick={() => applyPeakLoad(loadMultiplier, !autoLoadTransfer)}
          className={cn(
            'mt-2.5 flex w-full items-center justify-between gap-2 rounded-xl border px-2.5 py-2 text-left transition cursor-pointer disabled:opacity-50',
            autoLoadTransfer
              ? 'border-cyan-400/50 bg-cyan-500/14 hover:bg-cyan-500/22'
              : 'border-slate-700/80 bg-slate-950/70 hover:border-slate-600',
          )}
        >
          <div className="flex min-w-0 items-center gap-2">
            <ShieldCheck
              className={cn(
                'h-4 w-4 shrink-0',
                autoLoadTransfer ? 'text-cyan-300' : 'text-slate-500',
              )}
            />
            <div className="min-w-0">
              <div className="text-[11px] font-semibold text-slate-100">
                Otomatik Yedek Fider Aktarımı
              </div>
              <div className="text-[9.5px] text-slate-400">
                {autoLoadTransfer
                  ? 'Açık — Arızada komşu ring trafoya otomatik aktarır'
                  : 'Kapalı — Yedek aktarım devre dışı (doğrudan kesinti)'}
              </div>
            </div>
          </div>

          <div className="flex shrink-0 items-center gap-1.5">
            <span
              className={cn(
                'font-mono text-[9.5px] font-bold',
                autoLoadTransfer ? 'text-cyan-300' : 'text-slate-500',
              )}
            >
              {autoLoadTransfer ? 'AÇIK' : 'KAPALI'}
            </span>
            <span
              className={cn(
                'relative inline-flex h-5 w-9 items-center rounded-full transition-colors',
                autoLoadTransfer ? 'bg-cyan-400/80' : 'bg-slate-700',
              )}
            >
              <span
                className={cn(
                  'inline-block h-3.5 w-3.5 transform rounded-full bg-white shadow transition-transform',
                  autoLoadTransfer ? 'translate-x-4.5' : 'translate-x-1',
                )}
              />
            </span>
          </div>
        </button>
      </DemandPresetSliderCard>

      <EnergySubstationListCard
        districtFilter={districtFilter}
        availableDistricts={availableDistricts}
        quickNodes={quickNodes}
        selectedNodeId={selectedNodeId}
        isMutating={isMutating}
        onDistrictFilterChange={handleDistrictFilterChange}
        onFlyToNode={handleFlyToNode}
        onToggleFault={(n) =>
          faultMutation.mutate({
            node_id: n.id,
            faulted: n.status !== 'fault',
            district: 'all',
          })
        }
      />

      <EnergyChartsSection
        nodes={nodes}
        generationMix={generationMix}
        baseMw={baseMw}
        loadMultiplier={loadMultiplier}
        totalLoadMw={summary?.total_load_mw ?? 0}
      />

      <div className="hud-card rounded-xl p-3">
        <div className="flex items-center justify-between gap-2">
          <h3 className="text-xs font-semibold text-slate-100">Trafo &amp; Fider Tablosu</h3>
          <div className="flex items-center gap-1 rounded-lg border border-slate-800 bg-slate-950/75 p-0.5">
            <button
              type="button"
              onClick={() => setTableTab('nodes')}
              className={cn(
                'rounded px-2 py-0.5 text-[10px] font-semibold transition cursor-pointer',
                tableTab === 'nodes'
                  ? 'bg-purple-500/25 text-purple-100'
                  : 'text-slate-400 hover:text-slate-200',
              )}
            >
              Trafolar ({nodes.length})
            </button>
            <button
              type="button"
              onClick={() => setTableTab('edges')}
              className={cn(
                'rounded px-2 py-0.5 text-[10px] font-semibold transition cursor-pointer',
                tableTab === 'edges'
                  ? 'bg-purple-500/25 text-purple-100'
                  : 'text-slate-400 hover:text-slate-200',
              )}
            >
              Fiderler ({edges.length})
            </button>
          </div>
        </div>

        {tableTab === 'nodes' ? (
          <EntityDataTable
            key="nodes"
            accent="purple"
            data={filteredNodes}
            columns={ENERGY_NODE_COLUMNS}
            initialSorting={[{ id: 'utilization_pct', desc: true }]}
            searchPlaceholder="Trafo veya mahalle ara..."
            emptyText="Kayıt bulunamadı."
            searchRightSlot={problemToggleBtn}
            maxHeightClass="max-h-[210px]"
            getRowId={(n) => n.id}
            selectedRowId={selectedNodeId}
            onRowClick={handleFlyToNode}
            matchesSearch={(n, q) =>
              n.name.toLowerCase().includes(q) ||
              n.neighborhood.toLowerCase().includes(q) ||
              n.district_slug.toLowerCase().includes(q) ||
              getEnergyDistrictLabelTr(n.district_slug).toLowerCase().includes(q) ||
              `${n.voltage_kv}`.includes(q)
            }
          />
        ) : (
          <EntityDataTable
            key="edges"
            accent="purple"
            data={filteredEdges}
            columns={ENERGY_EDGE_COLUMNS}
            initialSorting={[{ id: 'current_load_mw', desc: true }]}
            searchPlaceholder="Fider veya hat ara..."
            emptyText="Kayıt bulunamadı."
            searchRightSlot={problemToggleBtn}
            maxHeightClass="max-h-[210px]"
            onRowClick={(e) => {
              const mid = getEnergyPolylineMidpoint(e.coordinates);
              if (mid) safeFlyTo(mid[0], mid[1], { zoom: 15.2, pitch: 58 });
            }}
            matchesSearch={(e, q) =>
              e.name.toLowerCase().includes(q) ||
              e.neighborhood.toLowerCase().includes(q) ||
              e.district_slug.toLowerCase().includes(q) ||
              getEnergyDistrictLabelTr(e.district_slug).toLowerCase().includes(q) ||
              e.edge_type.toLowerCase().includes(q)
            }
          />
        )}
      </div>
        </>
      )}
    </div>
  );
}

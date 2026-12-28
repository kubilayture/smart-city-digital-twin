import { useMemo, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import type { ColumnDef } from '@tanstack/react-table';
import { CloudRain } from 'lucide-react';
import { fetchLiveHydrology } from '../../lib/api';
import { cn, formatNumber } from '../../lib/utils';
import { useCommandStore } from '../../store/useCommandStore';
import { useDistrictFilterSync } from '../../hooks/useDistrictFilterSync';
import { useSaveScenarioAction } from '../../hooks/useSaveScenarioAction';
import { useSafeFlyTo } from '../../hooks/useSafeFlyTo';
import { EntityDataTable } from '../../components/analytics/EntityDataTable';
import { DamCylinder3D } from './DamCylinder3D';
import { WaterDroughtPanel } from './WaterDroughtPanel';
import { WaterImpactReport } from './WaterImpactReport';
import { WaterDamsChart, WaterValveListCard } from './WaterValveAndDamsSection';
import { useWaterStore } from './useWaterStore';
import { useWaterDamsQuery, useWaterNetworkQuery, useWaterSimMutations } from './useWaterData';
import {
  EDGE_STATUS_META,
  getEdgeMidpoint,
  getWaterDistrictLabelTr,
  isControllableValve,
} from './utils';
import type { AffectedFacility, AffectedNeighborhood, WaterEdge, WaterNode } from './types';

export function WaterAnalyticsPanel() {
  const activeCitySlug = useCommandStore((s) => s.activeCitySlug);
  const selectedValveId = useWaterStore((s) => s.selectedValveId);
  const selectedEdgeId = useWaterStore((s) => s.selectedEdgeId);
  const selectValve = useWaterStore((s) => s.selectValve);
  const selectEdge = useWaterStore((s) => s.selectEdge);
  const isMutating = useWaterStore((s) => s.isMutating);

  const { data: damsData } = useWaterDamsQuery(true);
  const { data: network } = useWaterNetworkQuery(true, 'all');
  const { data: hydrology } = useQuery({
    queryKey: ['live-hydrology', activeCitySlug],
    queryFn: fetchLiveHydrology,
    staleTime: 15 * 60_000,
    retry: 1,
  });
  const { valveMutation, resetMutation } = useWaterSimMutations();

  const { districtFilter, handleDistrictFilterChange } = useDistrictFilterSync('all');
  const [waterSubTab, setWaterSubTab] = useState<'network' | 'drought'>('network');
  const [onlyAffectedPipes, setOnlyAffectedPipes] = useState(false);
  const safeFlyTo = useSafeFlyTo();

  const summary = network?.summary;
  const hasImpact =
    Boolean(summary) &&
    ((summary?.closed_valves ?? 0) > 0 ||
      (summary?.throttled_valves ?? 0) > 0 ||
      (summary?.burst_pipes ?? 0) > 0 ||
      (summary?.affected_population ?? 0) > 0);

  const { saveScenario, isSaving, savedToast } = useSaveScenarioAction('water', () => {
    const stamp = new Date().toLocaleTimeString('tr-TR', { hour: '2-digit', minute: '2-digit' });
    return {
      name: `Su Kesinti Senaryosu (${stamp})`,
      description: `${formatNumber(summary?.affected_population ?? 0)} etkilenen kişi, ${summary?.closed_valves ?? 0} kapalı vana, ${summary?.burst_pipes ?? 0} boru patlağı`,
      domain: 'water',
      parameters: {
        valves: (network?.nodes ?? [])
          .filter((n) => isControllableValve(n) && n.open_ratio < 0.99)
          .map((n) => ({ id: n.id, name: n.name, open_ratio: n.open_ratio })),
        bursts: (network?.edges ?? [])
          .filter((e) => e.status === 'burst')
          .map((e) => ({ id: e.id, street: e.street_name })),
        affected_population: summary?.affected_population ?? 0,
        affected_neighborhoods: summary?.affected_neighborhoods_count ?? 0,
        flow_loss_ls: summary?.flow_loss_ls ?? 0,
      },
    };
  });

  const availableDistricts = useMemo(() => {
    const slugs = new Set<string>();
    for (const n of network?.nodes ?? []) if (n.district_slug) slugs.add(n.district_slug);
    for (const e of network?.edges ?? []) if (e.district_slug) slugs.add(e.district_slug);
    return Array.from(slugs);
  }, [network?.nodes, network?.edges]);

  const controllableValves = useMemo(
    () =>
      (network?.nodes ?? [])
        .filter((n) => isControllableValve(n))
        .filter((n) => (districtFilter === 'all' ? true : n.district_slug === districtFilter))
        .sort((a, b) => {
          const aMod = a.open_ratio < 1 ? 0 : 1;
          const bMod = b.open_ratio < 1 ? 0 : 1;
          if (aMod !== bMod) return aMod - bMod;
          if (a.node_type !== b.node_type) return a.node_type === 'main_valve' ? -1 : 1;
          return a.name.localeCompare(b.name, 'tr');
        }),
    [network?.nodes, districtFilter],
  );

  const handleFlyToValve = (node: WaterNode) => {
    selectValve(node.id);
    safeFlyTo(node.lng, node.lat, { zoom: 15.4, pitch: 58 });
  };

  const handleFlyToEdge = (edge: WaterEdge) => {
    selectEdge(edge.id);
    const mid = getEdgeMidpoint(edge);
    if (mid) safeFlyTo(mid[0], mid[1], { zoom: 15.5, pitch: 58, bearing: 14 });
  };

  const handleFlyToNeighborhood = (nb: AffectedNeighborhood) => {
    const matchEdge = (network?.edges ?? []).find(
      (e) => e.district_slug === nb.district_slug && e.neighborhood.toLowerCase() === nb.name.toLowerCase(),
    );
    if (matchEdge) {
      handleFlyToEdge(matchEdge);
      return;
    }
    const matchNode = (network?.nodes ?? []).find(
      (n) => n.district_slug === nb.district_slug && n.neighborhood.toLowerCase() === nb.name.toLowerCase(),
    );
    if (matchNode) safeFlyTo(matchNode.lng, matchNode.lat, { zoom: 15.2, bearing: 10 });
  };

  const handleFlyToFacility = (fac: AffectedFacility) =>
    safeFlyTo(fac.lng, fac.lat, { zoom: 16.0, pitch: 60, bearing: 20, duration: 1000 });

  const filteredEdges = useMemo(() => {
    const all = network?.edges ?? [];
    const byDistrict =
      districtFilter === 'all' ? all : all.filter((e) => e.district_slug === districtFilter);
    return onlyAffectedPipes ? byDistrict.filter((e) => e.status !== 'normal') : byDistrict;
  }, [network?.edges, districtFilter, onlyAffectedPipes]);

  const pipeColumns = useMemo<ColumnDef<WaterEdge>[]>(
    () => [
      {
        accessorKey: 'street_name',
        header: 'Sokak / Hat',
        cell: ({ row }) => (
          <div className="min-w-0 max-w-[130px]">
            <div className="truncate font-medium text-slate-200">
              {row.original.street_name || row.original.name}
            </div>
            <div className="truncate text-[9px] text-slate-400">
              {row.original.neighborhood} • Ø{row.original.diameter_mm}
            </div>
          </div>
        ),
      },
      {
        accessorKey: 'flow_ls',
        header: 'Debi',
        cell: ({ row }) => (
          <span className="font-mono text-[10px] text-cyan-300 tabular-nums">
            {row.original.flow_ls.toFixed(0)}
            <span className="text-[9px] text-slate-500"> L/s</span>
          </span>
        ),
      },
      {
        accessorKey: 'pressure_bar',
        header: 'Basınç',
        cell: ({ row }) => {
          const st = row.original.status;
          const cls =
            st === 'no_water' || st === 'burst'
              ? 'text-red-400'
              : st === 'low_pressure'
                ? 'text-amber-300'
                : 'text-emerald-300';
          return (
            <span className={cn('font-mono text-[10px] font-semibold tabular-nums', cls)}>
              {row.original.pressure_bar.toFixed(1)}
            </span>
          );
        },
      },
      {
        accessorKey: 'status',
        header: 'Durum',
        cell: ({ row }) => {
          const meta = EDGE_STATUS_META[row.original.status];
          return (
            <span
              className={cn(
                'inline-block whitespace-nowrap rounded border px-1 py-0.5 text-[9px] font-semibold',
                meta?.badgeClass,
              )}
            >
              {row.original.status === 'normal'
                ? 'Normal'
                : row.original.status === 'low_pressure'
                  ? 'Düşük'
                  : row.original.status === 'burst'
                    ? 'Patlak'
                    : 'Kesik'}
            </span>
          );
        },
      },
    ],
    [],
  );

  return (
    <div className="space-y-3">
      <div className="grid grid-cols-2 gap-1 rounded-xl border border-slate-800/90 bg-slate-950/75 p-1">
        {(
          [
            { id: 'network', label: 'Şebeke & Vana' },
            { id: 'drought', label: 'Kuraklık & Sıfır Günü' },
          ] as const
        ).map((t) => (
          <button
            key={t.id}
            type="button"
            onClick={() => setWaterSubTab(t.id)}
            className={cn(
              'whitespace-nowrap rounded-lg px-2 py-1.5 text-[10.5px] font-semibold transition cursor-pointer',
              waterSubTab === t.id
                ? 'border border-cyan-400/50 bg-cyan-500/20 text-cyan-100'
                : 'border border-transparent text-slate-400 hover:text-slate-100',
            )}
          >
            {t.label}
          </button>
        ))}
      </div>

      {waterSubTab === 'drought' ? (
        <>
          <DamCylinder3D damsData={damsData} />
          <WaterDroughtPanel />
        </>
      ) : (
        <>
          <DamCylinder3D damsData={damsData} />

      {hydrology && (
        <div className="hud-card rounded-xl p-3">
          <div className="flex items-center justify-between gap-2">
            <div className="flex min-w-0 items-center gap-1.5">
              <CloudRain className="h-3.5 w-3.5 shrink-0 text-sky-400" />
              <h3 className="truncate text-xs font-semibold text-slate-100">
                Havza Hidrolojisi (14 Gün)
              </h3>
            </div>
            <span className="shrink-0 rounded border border-emerald-400/40 bg-emerald-500/15 px-1.5 py-0.5 font-mono text-[9px] font-bold text-emerald-300">
              GERÇEK VERİ
            </span>
          </div>
          <p className="mt-0.5 truncate text-[10px] text-slate-400">
            {hydrology.basin_label} · Open-Meteo
          </p>
          <div className="mt-2 grid grid-cols-3 gap-1.5 text-center">
            <div className="rounded-lg border border-slate-800/80 bg-slate-950/65 px-2 py-1.5">
              <div className="text-[9px] text-slate-400">Geçmiş 7g Yağış</div>
              <div className="font-mono text-xs font-bold text-sky-300 tabular-nums">
                {hydrology.past_7d_rain_mm.toFixed(1)} mm
              </div>
            </div>
            <div className="rounded-lg border border-slate-800/80 bg-slate-950/65 px-2 py-1.5">
              <div className="text-[9px] text-slate-400">Tahmin 7g Yağış</div>
              <div className="font-mono text-xs font-bold text-cyan-300 tabular-nums">
                {hydrology.next_7d_rain_mm.toFixed(1)} mm
              </div>
            </div>
            <div className="rounded-lg border border-slate-800/80 bg-slate-950/65 px-2 py-1.5">
              <div className="text-[9px] text-slate-400">Net Denge</div>
              <div
                className={cn(
                  'font-mono text-xs font-bold tabular-nums',
                  hydrology.net_balance_mm >= 0 ? 'text-emerald-300' : 'text-amber-300',
                )}
              >
                {hydrology.net_balance_mm >= 0 ? '+' : ''}
                {hydrology.net_balance_mm.toFixed(1)} mm
              </div>
            </div>
          </div>
          <div className="mt-1.5 text-[10px] text-slate-300">{hydrology.outlook_tr}</div>
        </div>
      )}

      <WaterImpactReport
        network={network}
        hasImpact={hasImpact}
        isMutating={isMutating}
        isSaving={isSaving}
        savedToast={savedToast}
        onFlyToNeighborhood={handleFlyToNeighborhood}
        onFlyToFacility={handleFlyToFacility}
        onReset={() => resetMutation.mutate('all')}
        onSave={saveScenario}
      />

      <WaterValveListCard
        valves={controllableValves}
        selectedValveId={selectedValveId}
        districtFilter={districtFilter}
        availableDistricts={availableDistricts}
        isMutating={isMutating}
        onDistrictChange={handleDistrictFilterChange}
        onSelectValve={handleFlyToValve}
        onToggleValve={(v) =>
          valveMutation.mutate({
            valve_id: v.id,
            open_ratio: v.open_ratio > 0.05 ? 0 : 1,
            district: 'all',
          })
        }
      />

      <WaterDamsChart damsData={damsData} />

      <div className="hud-card flex flex-col rounded-xl p-3">
        <div className="flex items-center justify-between gap-2">
          <div>
            <h3 className="text-xs font-semibold text-slate-100">Şebeke Boru & Sokak Tablosu</h3>
            <p className="text-[10px] text-slate-400">
              Sokağa uçmak ve boru patlağı test etmek için tıklayın
            </p>
          </div>
          <button
            type="button"
            onClick={() => setOnlyAffectedPipes((prev) => !prev)}
            className={cn(
              'rounded-md border px-2 py-0.5 text-[10px] font-medium transition cursor-pointer',
              onlyAffectedPipes
                ? 'border-red-400/55 bg-red-500/20 text-red-200'
                : 'border-slate-700 bg-slate-900/70 text-slate-400 hover:text-slate-200',
            )}
          >
            {onlyAffectedPipes ? 'Sadece Etkilenen' : 'Tüm Hatlar'}
          </button>
        </div>

        <EntityDataTable<WaterEdge>
          accent="cyan"
          data={filteredEdges}
          columns={pipeColumns}
          initialSorting={[{ id: 'pressure_bar', desc: false }]}
          searchPlaceholder="Sokak, mahalle veya ilçe ara..."
          emptyText={
            filteredEdges.length === 0
              ? onlyAffectedPipes
                ? 'Şu anda etkilenen boru hattı yok'
                : 'Şebeke hatları yükleniyor...'
              : 'Eşleşen sokak/hat bulunamadı'
          }
          matchesSearch={(e, q) =>
            e.street_name.toLowerCase().includes(q) ||
            e.name.toLowerCase().includes(q) ||
            e.neighborhood.toLowerCase().includes(q) ||
            e.district_slug.toLowerCase().includes(q) ||
            getWaterDistrictLabelTr(e.district_slug).toLowerCase().includes(q)
          }
          getRowId={(e) => e.id}
          selectedRowId={selectedEdgeId}
          onRowClick={handleFlyToEdge}
        />
      </div>
        </>
      )}
    </div>
  );
}

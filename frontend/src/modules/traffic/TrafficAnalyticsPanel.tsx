import { useMemo, useState } from 'react';
import type { ColumnDef } from '@tanstack/react-table';
import { SlidersHorizontal } from 'lucide-react';
import { cn, formatNumber } from '../../lib/utils';
import { useDistrictFilterSync } from '../../hooks/useDistrictFilterSync';
import { useSaveScenarioAction } from '../../hooks/useSaveScenarioAction';
import { useSafeFlyTo } from '../../hooks/useSafeFlyTo';
import { DemandPresetSliderCard } from '../../components/analytics/DemandPresetSliderCard';
import { EntityDataTable } from '../../components/analytics/EntityDataTable';
import { TrafficCore3D } from './TrafficCore3D';
import { TrafficImpactReport } from './TrafficImpactReport';
import { TrafficTransitDisruptionPanel } from './TrafficTransitDisruptionPanel';
import { TrafficArteryListCard, TrafficSpeedChart } from './TrafficArteryAndChartSection';
import { useTrafficStore } from './useTrafficStore';
import { useTrafficNetworkQuery, useTrafficSimMutations } from './useTrafficData';
import {
  getPolylineMidpoint,
  getTrafficDistrictLabelTr,
  getTrafficEdgeMidpoint,
  isIncidentEdge,
  ROAD_CLASS_LABELS_TR,
  TRAFFIC_STATUS_META,
} from './utils';
import type { TrafficEdge } from './types';

const DEMAND_PRESETS = [
  { value: 0.8, label: '%80 Gece' },
  { value: 1.0, label: '%100 Normal' },
  { value: 1.25, label: '%125 Sabah Pik' },
  { value: 1.45, label: '%145 Akşam Pik' },
];

export function TrafficAnalyticsPanel() {
  const selectedEdgeId = useTrafficStore((s) => s.selectedEdgeId);
  const selectEdge = useTrafficStore((s) => s.selectEdge);
  const isMutating = useTrafficStore((s) => s.isMutating);

  const { data: network } = useTrafficNetworkQuery(true, 'all');
  const { incidentMutation, demandMutation, resetMutation } = useTrafficSimMutations();

  const { districtFilter, handleDistrictFilterChange } = useDistrictFilterSync('all');
  const [trafficSubTab, setTrafficSubTab] = useState<'road' | 'transit'>('road');
  const [onlyProblemRoads, setOnlyProblemRoads] = useState(false);
  const safeFlyTo = useSafeFlyTo();

  const summary = network?.summary;
  const demandMultiplier = network?.demand_multiplier ?? 1.0;
  const hasActiveIncidents = (summary?.active_incidents_count ?? 0) > 0;
  const hasAnySimChange = hasActiveIncidents || Math.abs(demandMultiplier - 1.0) > 0.01;

  const { saveScenario, isSaving, savedToast } = useSaveScenarioAction('traffic', () => {
    const stamp = new Date().toLocaleTimeString('tr-TR', { hour: '2-digit', minute: '2-digit' });
    return {
      name: `Trafik Yönlendirme Senaryosu (${stamp})`,
      description: `${summary?.active_incidents_count ?? 0} aktif yol olayı, ${formatNumber(summary?.diverted_vehicles_vph ?? 0)} araç/saat yönlendirme, ${summary?.gridlocked_roads_count ?? 0} kilitli sokak`,
      domain: 'traffic',
      parameters: {
        demand_multiplier: demandMultiplier,
        incidents: (network?.active_incidents ?? []).map((inc) => ({
          edge_id: inc.edge_id,
          road_name: inc.road_name,
          incident_type: inc.incident_type,
        })),
        diverted_vehicles_vph: summary?.diverted_vehicles_vph ?? 0,
        gridlocked_roads_count: summary?.gridlocked_roads_count ?? 0,
        avg_speed_kmh: summary?.avg_speed_kmh ?? 0,
        congestion_index: summary?.congestion_index ?? 0,
      },
    };
  });

  const availableDistricts = useMemo(() => {
    const slugs = new Set<string>();
    for (const e of network?.edges ?? []) if (e.district_slug) slugs.add(e.district_slug);
    return Array.from(slugs);
  }, [network?.edges]);

  const quickArteries = useMemo(() => {
    const classRank: Record<string, number> = { highway: 0, arterial: 1, collector: 2, local: 3 };
    return (network?.edges ?? [])
      .filter((e) => (districtFilter === 'all' ? true : e.district_slug === districtFilter))
      .sort((a, b) => {
        const incDiff = Number(isIncidentEdge(b)) - Number(isIncidentEdge(a));
        if (incDiff !== 0) return incDiff;
        const rDiff = (classRank[a.road_class] ?? 3) - (classRank[b.road_class] ?? 3);
        return rDiff !== 0 ? rDiff : b.vc_ratio - a.vc_ratio;
      });
  }, [network?.edges, districtFilter]);

  const handleFlyToEdge = (edge: TrafficEdge) => {
    selectEdge(edge.id);
    const mid = getTrafficEdgeMidpoint(edge);
    if (mid) safeFlyTo(mid[0], mid[1], { zoom: 15.5, pitch: 58 });
  };

  const tableEdges = useMemo(() => {
    const all = network?.edges ?? [];
    const byDistrict =
      districtFilter === 'all' ? all : all.filter((e) => e.district_slug === districtFilter);
    return onlyProblemRoads
      ? byDistrict.filter(
          (e) =>
            e.status === 'gridlock' ||
            e.status === 'congested' ||
            e.diverted_added_vph > 0 ||
            isIncidentEdge(e),
        )
      : byDistrict;
  }, [network?.edges, districtFilter, onlyProblemRoads]);

  const roadColumns = useMemo<ColumnDef<TrafficEdge>[]>(
    () => [
      {
        accessorKey: 'road_name',
        header: 'Cadde / Arter',
        cell: ({ row }) => {
          const e = row.original;
          return (
            <div className="min-w-0 max-w-[126px]">
              <div className="flex items-center gap-1">
                <span
                  className="h-1.5 w-1.5 shrink-0 rounded-full"
                  style={{ backgroundColor: TRAFFIC_STATUS_META[e.status]?.hex ?? '#10b981' }}
                />
                <span className="truncate font-medium text-slate-200">{e.road_name || e.name}</span>
              </div>
              <div className="truncate text-[9px] text-slate-400">
                {e.neighborhood} • {ROAD_CLASS_LABELS_TR[e.road_class]?.split(' ')[0]}
              </div>
            </div>
          );
        },
      },
      {
        accessorKey: 'vc_ratio',
        header: 'v/C',
        cell: ({ row }) => {
          const pct = Math.round(row.original.vc_ratio * 100);
          const cls =
            pct >= 95
              ? 'text-red-400'
              : pct >= 75
                ? 'text-orange-300'
                : pct >= 55
                  ? 'text-amber-300'
                  : 'text-emerald-300';
          return <span className={cn('font-mono text-[10px] font-semibold tabular-nums', cls)}>%{pct}</span>;
        },
      },
      {
        accessorKey: 'current_speed_kmh',
        header: 'Hız',
        cell: ({ row }) => (
          <span className="font-mono text-[10px] text-slate-200 tabular-nums">
            {row.original.current_speed_kmh.toFixed(0)}
            <span className="text-[8px] text-slate-500"> km/s</span>
          </span>
        ),
      },
      {
        accessorKey: 'diverted_added_vph',
        header: '+Yük',
        cell: ({ row }) =>
          row.original.diverted_added_vph > 0 ? (
            <span className="rounded border border-sky-400/40 bg-sky-500/15 px-1 py-0.5 font-mono text-[9px] font-semibold text-sky-300 tabular-nums">
              +{formatNumber(row.original.diverted_added_vph)}
            </span>
          ) : (
            <span className="font-mono text-[10px] text-slate-600">—</span>
          ),
      },
    ],
    [],
  );

  return (
    <div className="space-y-3">
      <div className="grid grid-cols-2 gap-1 rounded-xl border border-slate-800/90 bg-slate-950/75 p-1">
        {(
          [
            { id: 'road', label: 'Karayolu & BPR' },
            { id: 'transit', label: 'Raylı / BRT Çökmesi' },
          ] as const
        ).map((t) => (
          <button
            key={t.id}
            type="button"
            onClick={() => setTrafficSubTab(t.id)}
            className={cn(
              'whitespace-nowrap rounded-lg px-2 py-1.5 text-[10.5px] font-semibold transition cursor-pointer',
              trafficSubTab === t.id
                ? 'border border-amber-400/50 bg-amber-500/20 text-amber-100'
                : 'border border-transparent text-slate-400 hover:text-slate-100',
            )}
          >
            {t.label}
          </button>
        ))}
      </div>

      {trafficSubTab === 'transit' ? (
        <TrafficTransitDisruptionPanel />
      ) : (
        <>
          <TrafficCore3D summary={summary} demandMultiplier={demandMultiplier} />

      <TrafficImpactReport
        network={network}
        isMutating={isMutating}
        isSaving={isSaving}
        savedToast={savedToast}
        onSelectIncident={(inc) => {
          selectEdge(inc.edge_id);
          safeFlyTo(inc.lng, inc.lat, { zoom: 15.6, pitch: 58, duration: 1000 });
        }}
        onSelectGridlocked={(st) => {
          selectEdge(st.edge_id);
          safeFlyTo(st.lng, st.lat, { zoom: 15.8, pitch: 60, bearing: 18 });
        }}
        onSelectDiversion={(route) => {
          const mid = getPolylineMidpoint(route.coordinates);
          if (mid) safeFlyTo(mid[0], mid[1], { zoom: 15.2, bearing: 14 });
        }}
        onReset={() => resetMutation.mutate('all')}
        onSave={saveScenario}
      />

      <DemandPresetSliderCard
        accent="amber"
        icon={<SlidersHorizontal className="h-3.5 w-3.5 text-amber-400" />}
        title="Pik Saat Talep Çarpanı"
        multiplier={demandMultiplier}
        presets={DEMAND_PRESETS}
        minPct={60}
        maxPct={160}
        rangeLabels={['%60 Düşük', '%100 Baz', '%160 Ekstrem Pik']}
        disabled={isMutating}
        onApply={(mult) => demandMutation.mutate({ demand_multiplier: mult, district: 'all' })}
        showResetButton={hasAnySimChange && !hasActiveIncidents}
        resetLabel="Talebi %100 Baz Değere Sıfırla"
        onReset={() => resetMutation.mutate('all')}
      />

      <TrafficArteryListCard
        arteries={quickArteries}
        selectedEdgeId={selectedEdgeId}
        districtFilter={districtFilter}
        availableDistricts={availableDistricts}
        isMutating={isMutating}
        onDistrictChange={handleDistrictFilterChange}
        onSelectEdge={handleFlyToEdge}
        onTriggerIncident={(edgeId, incidentType) => {
          if (incidentType !== 'clear') selectEdge(edgeId);
          incidentMutation.mutate({ edge_id: edgeId, incident_type: incidentType, district: 'all' });
        }}
      />

      <TrafficSpeedChart
        edges={network?.edges ?? []}
        districtFilter={districtFilter}
        avgSpeed={summary?.avg_speed_kmh ?? 0}
      />

      <div className="hud-card flex flex-col rounded-xl p-3">
        <div className="flex items-center justify-between gap-2">
          <div>
            <h3 className="text-xs font-semibold text-slate-100">Cadde & Yoğunluk Tablosu</h3>
            <p className="text-[10px] text-slate-400">
              Odaklamak ve olay panelini açmak için satıra tıklayın
            </p>
          </div>
          <button
            type="button"
            onClick={() => setOnlyProblemRoads((prev) => !prev)}
            className={cn(
              'rounded-md border px-2 py-0.5 text-[10px] font-medium transition cursor-pointer',
              onlyProblemRoads
                ? 'border-rose-400/55 bg-rose-500/20 text-rose-200'
                : 'border-slate-700 bg-slate-900/70 text-slate-400 hover:text-slate-200',
            )}
          >
            {onlyProblemRoads ? 'Sadece Sorunlu' : 'Tüm Yollar'}
          </button>
        </div>

        <EntityDataTable<TrafficEdge>
          accent="amber"
          data={tableEdges}
          columns={roadColumns}
          initialSorting={[{ id: 'vc_ratio', desc: true }]}
          searchPlaceholder="Cadde, mahalle veya ilçe ara..."
          emptyText={
            tableEdges.length === 0
              ? onlyProblemRoads
                ? 'Şu anda yoğun veya kilitli yol yok'
                : 'Trafik ağı yükleniyor...'
              : 'Eşleşen cadde bulunamadı'
          }
          matchesSearch={(e, q) =>
            e.road_name.toLowerCase().includes(q) ||
            e.name.toLowerCase().includes(q) ||
            e.neighborhood.toLowerCase().includes(q) ||
            e.district_slug.toLowerCase().includes(q) ||
            getTrafficDistrictLabelTr(e.district_slug).toLowerCase().includes(q)
          }
          getRowId={(e) => e.id}
          selectedRowId={selectedEdgeId}
          onRowClick={handleFlyToEdge}
          maxHeightClass="max-h-[240px]"
        />
      </div>
        </>
      )}
    </div>
  );
}

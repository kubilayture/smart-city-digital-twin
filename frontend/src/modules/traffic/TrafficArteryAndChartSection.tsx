import { useMemo } from 'react';
import type { EChartsCoreOption } from 'echarts';
import { Ban, CheckCircle2, Construction, Gauge } from 'lucide-react';
import { cn, formatNumber } from '../../lib/utils';
import { EChartBox } from '../../components/charts/EChartBox';
import { DistrictFilterSelect } from '../../components/hud/DistrictFilterSelect';
import {
  getTrafficDistrictLabelTr,
  isIncidentEdge,
  TRAFFIC_STATUS_META,
} from './utils';
import type { TrafficEdge, TrafficIncidentAction } from './types';

interface TrafficArteryListCardProps {
  arteries: TrafficEdge[];
  selectedEdgeId: string | null;
  districtFilter: string;
  availableDistricts: string[];
  isMutating: boolean;
  onDistrictChange: (slug: string) => void;
  onSelectEdge: (edge: TrafficEdge) => void;
  onTriggerIncident: (edgeId: string, type: TrafficIncidentAction) => void;
}

export function TrafficArteryListCard({
  arteries,
  selectedEdgeId,
  districtFilter,
  availableDistricts,
  isMutating,
  onDistrictChange,
  onSelectEdge,
  onTriggerIncident,
}: TrafficArteryListCardProps) {
  return (
    <div className="hud-card rounded-xl p-3">
      <div className="flex items-center justify-between gap-2">
        <div>
          <h3 className="text-xs font-semibold text-slate-100">
            Hızlı Arter & Yol Çalışması Kontrolü
          </h3>
          <p className="text-[10px] text-slate-400">
            Satıra tıklayıp odaklayın, tek tıkla olay başlatın
          </p>
        </div>
        <span className="rounded bg-slate-900/90 px-1.5 py-0.5 font-mono text-[10px] text-amber-300 tabular-nums">
          {arteries.length} yol
        </span>
      </div>

      <div className="mt-2">
        <DistrictFilterSelect
          value={districtFilter}
          onChange={onDistrictChange}
          availableDistricts={availableDistricts}
          accentClass="border-amber-400/55 bg-amber-500/20 text-amber-100"
        />
      </div>

      <div className="hud-scroll mt-2 max-h-[205px] space-y-1.5 overflow-y-auto pr-0.5">
        {arteries.length === 0 ? (
          <div className="space-y-1.5 py-5 text-center text-[11px] text-slate-500">
            <div>
              {districtFilter === 'all'
                ? 'Yol ağı verileri yükleniyor...'
                : `${getTrafficDistrictLabelTr(districtFilter)} için kayıtlı arter bulunamadı.`}
            </div>
            {districtFilter !== 'all' && (
              <button
                type="button"
                onClick={() => onDistrictChange('all')}
                className="rounded-md border border-amber-500/35 bg-amber-500/15 px-2 py-0.5 text-[10px] font-semibold text-amber-200 hover:bg-amber-500/25 cursor-pointer"
              >
                Tüm İlçeleri Göster
              </button>
            )}
          </div>
        ) : (
          arteries.map((e) => {
            const isSelected = selectedEdgeId === e.id;
            const incActive = isIncidentEdge(e);
            const meta = TRAFFIC_STATUS_META[e.status];
            return (
              <div
                key={e.id}
                onClick={() => onSelectEdge(e)}
                className={cn(
                  'flex cursor-pointer items-center justify-between gap-2 rounded-lg border px-2 py-1.5 transition',
                  isSelected
                    ? 'border-amber-400/65 bg-amber-500/18'
                    : incActive
                      ? 'border-rose-500/45 bg-rose-950/30 hover:border-rose-400/65'
                      : 'border-slate-800/80 bg-slate-950/55 hover:border-amber-500/30 hover:bg-slate-900/80',
                )}
              >
                <div className="min-w-0">
                  <div className="flex items-center gap-1.5">
                    <span
                      className="h-2 w-2 shrink-0 rounded-full"
                      style={{ backgroundColor: meta?.hex ?? '#10b981' }}
                    />
                    <span className="truncate text-[11px] font-semibold text-slate-100">
                      {e.road_name || e.name}
                    </span>
                  </div>
                  <div className="mt-0.5 flex items-center gap-1.5 text-[10px] text-slate-400">
                    <span className="truncate">
                      {getTrafficDistrictLabelTr(e.district_slug)} • {e.neighborhood}
                    </span>
                    <span className="font-mono text-amber-300/90 tabular-nums">
                      {e.current_speed_kmh.toFixed(0)} km/s
                    </span>
                  </div>
                </div>

                <div className="flex shrink-0 items-center gap-1">
                  {incActive ? (
                    <button
                      type="button"
                      disabled={isMutating}
                      onClick={(ev) => {
                        ev.stopPropagation();
                        onTriggerIncident(e.id, 'clear');
                      }}
                      title="Yolu Normal Akışa Aç"
                      className="flex items-center gap-1 rounded-lg border border-emerald-400/50 bg-emerald-500/20 px-2 py-1 font-mono text-[10px] font-semibold text-emerald-200 transition hover:bg-emerald-500/32 cursor-pointer disabled:opacity-50"
                    >
                      <CheckCircle2 className="h-3 w-3" />
                      <span>Aç</span>
                    </button>
                  ) : (
                    <>
                      <button
                        type="button"
                        disabled={isMutating}
                        onClick={(ev) => {
                          ev.stopPropagation();
                          onTriggerIncident(e.id, 'roadwork');
                        }}
                        title="Yol Çalışması Başlat"
                        className="flex items-center gap-0.5 rounded-lg border border-amber-400/45 bg-amber-500/15 px-1.5 py-1 text-[10px] font-semibold text-amber-200 transition hover:bg-amber-500/28 cursor-pointer disabled:opacity-50"
                      >
                        <Construction className="h-3 w-3" />
                        <span>Çalışma</span>
                      </button>
                      <button
                        type="button"
                        disabled={isMutating}
                        onClick={(ev) => {
                          ev.stopPropagation();
                          onTriggerIncident(e.id, 'closure');
                        }}
                        title="Yolu Tam Kapat"
                        className="flex items-center gap-0.5 rounded-lg border border-red-400/45 bg-red-500/15 px-1.5 py-1 text-[10px] font-semibold text-red-200 transition hover:bg-red-500/28 cursor-pointer disabled:opacity-50"
                      >
                        <Ban className="h-3 w-3" />
                        <span>Kapat</span>
                      </button>
                    </>
                  )}
                </div>
              </div>
            );
          })
        )}
      </div>
    </div>
  );
}

export function TrafficSpeedChart({
  edges,
  districtFilter,
  avgSpeed,
}: {
  edges: TrafficEdge[];
  districtFilter: string;
  avgSpeed: number;
}) {
  const option = useMemo<EChartsCoreOption>(() => {
    const filtered =
      districtFilter === 'all' ? edges : edges.filter((e) => e.district_slug === districtFilter);
    const pool = filtered.length > 0 ? filtered : edges;
    const topEdges = [...pool]
      .sort(
        (a, b) =>
          (isIncidentEdge(b) ? 2 : 0) + b.vc_ratio - ((isIncidentEdge(a) ? 2 : 0) + a.vc_ratio),
      )
      .slice(0, 8)
      .reverse();

    const compact = (raw: string) =>
      raw
        .replace(/\bCaddesi\b/gi, 'Cad.')
        .replace(/\bBulvarı\b/gi, 'Blv.')
        .replace(/\bOtoyolu\b/gi, 'Oty.')
        .replace(/\bSokağı\b/gi, 'Sk.')
        .replace(/\bKavşağı\b/gi, 'Kvş.')
        .replace(/\s+/g, ' ')
        .trim();

    const counts = new Map<string, number>();
    for (const edge of topEdges) {
      const b = compact(edge.road_name || edge.name);
      counts.set(b, (counts.get(b) ?? 0) + 1);
    }
    const used = new Map<string, number>();
    const yLabels = topEdges.map((edge) => {
      const base = compact(edge.road_name || edge.name);
      const hint = edge.neighborhood || getTrafficDistrictLabelTr(edge.district_slug);
      const candidate = (counts.get(base) ?? 0) > 1 && hint ? `${base} · ${hint}` : base;
      const seen = used.get(candidate) ?? 0;
      used.set(candidate, seen + 1);
      return seen > 0 ? `${candidate} #${seen + 1}` : candidate;
    });

    return {
      backgroundColor: 'transparent',
      animationDuration: 380,
      grid: { top: 24, right: 32, bottom: 20, left: 122 },
      legend: {
        top: 0,
        right: 4,
        itemWidth: 10,
        itemHeight: 6,
        textStyle: { color: '#94a3b8', fontSize: 9 },
        data: ['Anlık Hız', 'Serbest Hız'],
      },
      tooltip: {
        trigger: 'axis',
        axisPointer: { type: 'shadow' },
        backgroundColor: 'rgba(5, 13, 29, 0.95)',
        borderColor: 'rgba(245, 158, 11, 0.4)',
        borderWidth: 1,
        textStyle: { color: '#e2e8f0', fontSize: 11 },
        formatter: (params: unknown) => {
          const arr = Array.isArray(params) ? params : [params];
          const p = arr[0] as { dataIndex?: number };
          const edge = p?.dataIndex !== undefined ? topEdges[p.dataIndex] : undefined;
          if (!edge) return '';
          const meta = TRAFFIC_STATUS_META[edge.status];
          return `
            <div style="font-family:Inter,sans-serif">
              <div style="font-weight:700;color:#f8fafc;margin-bottom:4px">${edge.road_name}${edge.neighborhood ? ` (${edge.neighborhood})` : ''}</div>
              <div>İlçe: <b>${getTrafficDistrictLabelTr(edge.district_slug)}</b></div>
              <div>Anlık Hız: <b style="color:${meta?.hex ?? '#f59e0b'}">${edge.current_speed_kmh.toFixed(1)} km/s</b> (Serbest: ${edge.free_flow_speed_kmh.toFixed(0)} km/s)</div>
              <div>Doygunluk (v/C): <b>%${Math.round(edge.vc_ratio * 100)}</b></div>
              <div>Gecikme: <b>+${edge.delay_min.toFixed(1)} dk</b></div>
              ${edge.diverted_added_vph > 0 ? `<div style="color:#38bdf8">Yönlendirilen: <b>+${formatNumber(edge.diverted_added_vph)} araç/s</b></div>` : ''}
            </div>`;
        },
      },
      xAxis: {
        type: 'value',
        min: 0,
        max: 90,
        splitNumber: 3,
        axisLine: { show: false },
        axisTick: { show: false },
        splitLine: { lineStyle: { color: 'rgba(245, 158, 11, 0.08)', type: 'dashed' } },
        axisLabel: { color: '#64748b', fontSize: 9, fontFamily: 'JetBrains Mono, monospace' },
      },
      yAxis: {
        type: 'category',
        data: yLabels,
        axisLine: { lineStyle: { color: 'rgba(148, 163, 184, 0.2)' } },
        axisTick: { show: false },
        axisLabel: { color: '#cbd5e1', fontSize: 9, fontFamily: 'Inter, sans-serif' },
      },
      series: [
        {
          name: 'Serbest Hız',
          type: 'bar',
          barGap: '-100%',
          barWidth: 10,
          z: 1,
          data: topEdges.map((e) => Number(e.free_flow_speed_kmh.toFixed(1))),
          itemStyle: { borderRadius: [0, 4, 4, 0], color: 'rgba(148, 163, 184, 0.16)' },
        },
        {
          name: 'Anlık Hız',
          type: 'bar',
          barWidth: 10,
          z: 2,
          data: topEdges.map((e) => {
            const hex = TRAFFIC_STATUS_META[e.status]?.hex ?? '#f59e0b';
            return {
              value: Number(e.current_speed_kmh.toFixed(1)),
              itemStyle: {
                borderRadius: [0, 4, 4, 0],
                color: {
                  type: 'linear',
                  x: 0,
                  y: 0,
                  x2: 1,
                  y2: 0,
                  colorStops: [
                    { offset: 0, color: `${hex}88` },
                    { offset: 1, color: hex },
                  ],
                },
              },
            };
          }),
          label: { show: true, position: 'right', color: '#e2e8f0', fontSize: 9, fontFamily: 'JetBrains Mono, monospace' },
        },
      ],
    };
  }, [edges, districtFilter]);

  return (
    <div className="hud-card rounded-xl p-3">
      <div className="flex items-center justify-between">
        <div>
          <h3 className="flex items-center gap-1.5 text-xs font-semibold text-slate-100">
            <Gauge className="h-3.5 w-3.5 text-amber-400" />
            Hız & Yoğunluk Karşılaştırması
          </h3>
          <p className="text-[10px] text-slate-400">
            En yoğun 8 arterde anlık hız vs serbest akış hızı (km/s)
          </p>
        </div>
        <span className="rounded border border-amber-500/25 bg-amber-500/10 px-1.5 py-0.5 font-mono text-[10px] text-amber-300 tabular-nums">
          {avgSpeed.toFixed(1)} km/s
        </span>
      </div>
      <div className="mt-2 h-[196px] w-full">
        <EChartBox option={option} />
      </div>
    </div>
  );
}

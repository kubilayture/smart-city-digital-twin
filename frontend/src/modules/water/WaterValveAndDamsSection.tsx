import { useMemo } from 'react';
import type { EChartsCoreOption } from 'echarts';
import { Lock, Unlock, Waves } from 'lucide-react';
import { cn, formatCompact } from '../../lib/utils';
import { EChartBox } from '../../components/charts/EChartBox';
import { DistrictFilterSelect } from '../../components/hud/DistrictFilterSelect';
import { getDamFillColorHex, getWaterDistrictLabelTr, NODE_STATUS_META } from './utils';
import type { WaterDamsResponse, WaterNode } from './types';

interface WaterValveListCardProps {
  valves: WaterNode[];
  selectedValveId: string | null;
  districtFilter: string;
  availableDistricts: string[];
  isMutating: boolean;
  onDistrictChange: (slug: string) => void;
  onSelectValve: (node: WaterNode) => void;
  onToggleValve: (node: WaterNode) => void;
}

export function WaterValveListCard({
  valves,
  selectedValveId,
  districtFilter,
  availableDistricts,
  isMutating,
  onDistrictChange,
  onSelectValve,
  onToggleValve,
}: WaterValveListCardProps) {
  return (
    <div className="hud-card rounded-xl p-3">
      <div className="flex items-center justify-between gap-2">
        <div>
          <h3 className="text-xs font-semibold text-slate-100">Hızlı İlçe &amp; Vana Kontrolü</h3>
          <p className="text-[10px] text-slate-400">
            Odaklamak için satıra, kesmek için düğmeye tıklayın
          </p>
        </div>
        <span className="shrink-0 whitespace-nowrap rounded bg-slate-900/90 px-1.5 py-0.5 font-mono text-[10px] text-cyan-300 tabular-nums">
          {valves.length} vana
        </span>
      </div>

      <div className="mt-2">
        <DistrictFilterSelect
          value={districtFilter}
          onChange={onDistrictChange}
          availableDistricts={availableDistricts}
          accentClass="border-cyan-400/55 bg-cyan-500/20 text-cyan-100"
        />
      </div>

      <div className="hud-scroll mt-2 max-h-[190px] space-y-1.5 overflow-y-auto pr-0.5">
        {valves.length === 0 ? (
          <div className="space-y-1.5 py-5 text-center text-[11px] text-slate-500">
            <div>
              {districtFilter === 'all'
                ? 'Vana verileri yükleniyor...'
                : `${getWaterDistrictLabelTr(districtFilter)} için aktif vana kaydı bulunamadı.`}
            </div>
            {districtFilter !== 'all' && (
              <button
                type="button"
                onClick={() => onDistrictChange('all')}
                className="rounded-md border border-cyan-500/35 bg-cyan-500/15 px-2 py-0.5 text-[10px] font-semibold text-cyan-200 hover:bg-cyan-500/25 cursor-pointer"
              >
                Tüm İlçeleri Göster
              </button>
            )}
          </div>
        ) : (
          valves.map((v) => {
            const isSelected = selectedValveId === v.id;
            const isClosedOrThrottled = v.open_ratio < 0.99;
            const pct = Math.round(v.open_ratio * 100);
            return (
              <div
                key={v.id}
                onClick={() => onSelectValve(v)}
                className={cn(
                  'flex cursor-pointer items-center justify-between gap-2 rounded-lg border px-2 py-1.5 transition',
                  isSelected
                    ? 'border-cyan-400/60 bg-cyan-500/18'
                    : isClosedOrThrottled
                      ? 'border-red-500/35 bg-red-950/25 hover:border-red-400/55'
                      : 'border-slate-800/80 bg-slate-950/55 hover:border-cyan-500/30 hover:bg-slate-900/80',
                )}
              >
                <div className="min-w-0">
                  <div className="flex items-center gap-1.5">
                    <span
                      className="h-2 w-2 shrink-0 rounded-full"
                      style={{ backgroundColor: NODE_STATUS_META[v.status]?.hex ?? '#22d3ee' }}
                    />
                    <span className="truncate text-[11px] font-semibold text-slate-100">
                      {v.name}
                    </span>
                    {v.node_type === 'main_valve' && (
                      <span className="shrink-0 rounded bg-cyan-500/20 px-1 py-0.5 text-[8px] font-bold text-cyan-300">
                        ANA
                      </span>
                    )}
                  </div>
                  <div className="mt-0.5 flex items-center gap-1.5 text-[10px] text-slate-400">
                    <span className="truncate">
                      {getWaterDistrictLabelTr(v.district_slug)} • {v.neighborhood}
                    </span>
                    <span className="font-mono text-cyan-300/90 tabular-nums">
                      {v.pressure_bar.toFixed(1)}b
                    </span>
                  </div>
                </div>

                <button
                  type="button"
                  disabled={isMutating}
                  onClick={(e) => {
                    e.stopPropagation();
                    onToggleValve(v);
                  }}
                  title={pct > 5 ? 'Vanayı Kapat (%0)' : 'Vanayı Tam Aç (%100)'}
                  className={cn(
                    'flex shrink-0 items-center gap-1 rounded-lg border px-2 py-1 font-mono text-[10px] font-semibold transition cursor-pointer disabled:opacity-50',
                    pct <= 5
                      ? 'border-emerald-400/45 bg-emerald-500/20 text-emerald-200 hover:bg-emerald-500/30'
                      : 'border-red-400/40 bg-red-500/15 text-red-200 hover:bg-red-500/30',
                  )}
                >
                  {pct <= 5 ? (
                    <>
                      <Unlock className="h-3 w-3" />
                      <span>Aç</span>
                    </>
                  ) : (
                    <>
                      <Lock className="h-3 w-3" />
                      <span>Kapat</span>
                    </>
                  )}
                </button>
              </div>
            );
          })
        )}
      </div>
    </div>
  );
}

export function WaterDamsChart({ damsData }: { damsData?: WaterDamsResponse }) {
  const option = useMemo<EChartsCoreOption>(() => {
    const dams = [...(damsData?.dams ?? [])].sort((a, b) => a.fill_pct - b.fill_pct);
    return {
      backgroundColor: 'transparent',
      animationDuration: 400,
      grid: { top: 12, right: 36, bottom: 18, left: 78 },
      tooltip: {
        trigger: 'axis',
        axisPointer: { type: 'shadow' },
        backgroundColor: 'rgba(5, 13, 29, 0.95)',
        borderColor: 'rgba(6, 182, 212, 0.4)',
        borderWidth: 1,
        textStyle: { color: '#e2e8f0', fontSize: 11 },
        formatter: (params: unknown) => {
          const arr = Array.isArray(params) ? params : [params];
          const p = arr[0] as { dataIndex?: number };
          const dam = p?.dataIndex !== undefined ? dams[p.dataIndex] : undefined;
          if (!dam) return '';
          return `
            <div style="font-family:Inter,sans-serif">
              <div style="font-weight:700;color:#f8fafc;margin-bottom:4px">${dam.name.toLowerCase().includes('baraj') ? dam.name : `${dam.name} Barajı`}</div>
              <div>Doluluk: <b style="color:${getDamFillColorHex(dam.fill_pct)}">%${dam.fill_pct.toFixed(1)}</b></div>
              <div>Hacim: <b>${dam.current_mcm.toFixed(1)} / ${dam.capacity_mcm.toFixed(1)} hm³</b></div>
              <div>Günlük Arz: <b>${formatCompact(dam.daily_supply_m3)} m³</b></div>
            </div>`;
        },
      },
      xAxis: {
        type: 'value',
        min: 0,
        max: 100,
        splitNumber: 4,
        axisLine: { show: false },
        axisTick: { show: false },
        splitLine: { lineStyle: { color: 'rgba(56, 189, 248, 0.08)', type: 'dashed' } },
        axisLabel: { color: '#64748b', fontSize: 9, fontFamily: 'JetBrains Mono, monospace', formatter: '%{value}' },
      },
      yAxis: {
        type: 'category',
        data: dams.map((d) => d.name),
        axisLine: { lineStyle: { color: 'rgba(148, 163, 184, 0.2)' } },
        axisTick: { show: false },
        axisLabel: { color: '#cbd5e1', fontSize: 10, fontFamily: 'Inter, sans-serif' },
      },
      series: [
        {
          type: 'bar',
          barWidth: 11,
          data: dams.map((d) => {
            const hex = getDamFillColorHex(d.fill_pct);
            return {
              value: Number(d.fill_pct.toFixed(1)),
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
          label: { show: true, position: 'right', color: '#e2e8f0', fontSize: 10, fontFamily: 'JetBrains Mono, monospace', formatter: '%{c}' },
          markLine: {
            symbol: 'none',
            silent: true,
            lineStyle: { type: 'dashed', width: 1 },
            label: { show: false },
            data: [
              { xAxis: 35, lineStyle: { color: 'rgba(239, 68, 68, 0.55)' } },
              { xAxis: 60, lineStyle: { color: 'rgba(16, 185, 129, 0.45)' } },
            ],
          },
        },
      ],
    };
  }, [damsData?.dams]);

  return (
    <div className="hud-card rounded-xl p-3">
      <div className="flex items-center justify-between">
        <div>
          <h3 className="flex items-center gap-1.5 text-xs font-semibold text-slate-100">
            <Waves className="h-3.5 w-3.5 text-cyan-400" />
            Baraj Doluluk Oranları ({damsData?.dams.length ?? 0} Baraj)
          </h3>
          <p className="text-[10px] text-slate-400">
            Eşikler: %35 Kritik (kırmızı) • %60 İdeal (yeşil)
          </p>
        </div>
        <span className="rounded border border-cyan-500/25 bg-cyan-500/10 px-1.5 py-0.5 font-mono text-[10px] text-cyan-300 tabular-nums">
          %{damsData?.weighted_fill_pct?.toFixed(1) ?? '—'}
        </span>
      </div>
      <div className="mt-2 h-[185px] w-full">
        <EChartBox option={option} />
      </div>
    </div>
  );
}

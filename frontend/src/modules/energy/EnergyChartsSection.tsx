import { useMemo } from 'react';
import type { EChartsCoreOption } from 'echarts';
import { Zap } from 'lucide-react';
import { formatNumber } from '../../lib/utils';
import { EChartBox } from '../../components/charts/EChartBox';
import {
  ENERGY_NODE_STATUS_META,
  formatEnergyNodeTitle,
  getEnergyDistrictLabelTr,
} from './utils';
import type { EnergyNode, GenerationMixItem } from './types';

interface EnergyChartsSectionProps {
  nodes: EnergyNode[];
  generationMix: GenerationMixItem[];
  baseMw: number;
  loadMultiplier: number;
  totalLoadMw: number;
}

export function EnergyChartsSection({
  nodes,
  generationMix,
  baseMw,
  loadMultiplier,
  totalLoadMw,
}: EnergyChartsSectionProps) {
  const generationMixChartOption = useMemo<EChartsCoreOption>(() => {
    const cityLoadBase = Math.max(baseMw * loadMultiplier, totalLoadMw || baseMw);
    const items = (
      generationMix.length > 0
        ? generationMix
        : [{ name: 'Veri Yükleniyor', share_pct: 100, mw: 0, color: '#a855f7' }]
    ).map((item) => {
      const share = Number.isFinite(item.share_pct) ? item.share_pct : 0;
      const mw = Number.isFinite(item.mw)
        ? item.mw
        : Number(((cityLoadBase * share) / 100).toFixed(1));
      return { ...item, share_pct: share, mw };
    });

    return {
      backgroundColor: 'transparent',
      animationDuration: 420,
      tooltip: {
        trigger: 'item',
        backgroundColor: 'rgba(5, 13, 29, 0.95)',
        borderColor: 'rgba(168, 85, 247, 0.45)',
        borderWidth: 1,
        textStyle: { color: '#e2e8f0', fontSize: 11 },
        formatter: (params: unknown) => {
          const p = params as { dataIndex?: number };
          const item = p?.dataIndex !== undefined ? items[p.dataIndex] : undefined;
          if (!item) return '';
          return `
            <div style="font-family:Inter,sans-serif">
              <div style="font-weight:700;color:#f8fafc;margin-bottom:3px">${item.name}</div>
              <div>Pay: <b style="color:${item.color}">%${item.share_pct.toFixed(1)}</b></div>
              <div>Üretim: <b>${formatNumber(item.mw, 0)} MW</b></div>
            </div>
          `;
        },
      },
      legend: {
        orient: 'vertical',
        right: 2,
        top: 'middle',
        itemWidth: 8,
        itemHeight: 8,
        itemGap: 6,
        textStyle: { color: '#cbd5e1', fontSize: 9.5, fontFamily: 'Inter, sans-serif' },
      },
      series: [
        {
          name: 'Üretim Kaynağı',
          type: 'pie',
          radius: ['46%', '74%'],
          center: ['28%', '50%'],
          avoidLabelOverlap: true,
          itemStyle: { borderColor: '#050d1d', borderWidth: 2, borderRadius: 4 },
          label: { show: false },
          emphasis: { scale: true, scaleSize: 4 },
          data: items.map((item) => ({
            value: Number(item.mw.toFixed(1)),
            name: `${item.name} (%${Math.round(item.share_pct)})`,
            itemStyle: { color: item.color },
          })),
        },
      ],
    };
  }, [generationMix, baseMw, loadMultiplier, totalLoadMw]);

  const utilizationChartOption = useMemo<EChartsCoreOption>(() => {
    const topNodes = [...nodes]
      .sort((a, b) => {
        const aScore = (a.status === 'fault' || a.status === 'blackout' ? 200 : 0) + a.utilization_pct;
        const bScore = (b.status === 'fault' || b.status === 'blackout' ? 200 : 0) + b.utilization_pct;
        return bScore - aScore;
      })
      .slice(0, 8)
      .reverse();

    const shortName = (s: string) => (s.length > 16 ? `${s.slice(0, 15)}…` : s);

    return {
      backgroundColor: 'transparent',
      animationDuration: 380,
      grid: { top: 10, right: 36, bottom: 18, left: 98 },
      tooltip: {
        trigger: 'axis',
        axisPointer: { type: 'shadow' },
        backgroundColor: 'rgba(5, 13, 29, 0.95)',
        borderColor: 'rgba(168, 85, 247, 0.45)',
        borderWidth: 1,
        textStyle: { color: '#e2e8f0', fontSize: 11 },
        formatter: (params: unknown) => {
          const arr = Array.isArray(params) ? params : [params];
          const p = arr[0] as { dataIndex?: number };
          const node = p?.dataIndex !== undefined ? topNodes[p.dataIndex] : undefined;
          if (!node) return '';
          const meta = ENERGY_NODE_STATUS_META[node.status];
          return `
            <div style="font-family:Inter,sans-serif">
              <div style="font-weight:700;color:#f8fafc;margin-bottom:3px">${formatEnergyNodeTitle(node.name, node.voltage_kv)}</div>
              <div>İlçe: <b>${getEnergyDistrictLabelTr(node.district_slug)}</b></div>
              <div>Durum: <b style="color:${meta?.hex ?? '#a855f7'}">${meta?.label ?? node.status}</b></div>
              <div>Kullanım: <b>%${node.utilization_pct.toFixed(1)}</b></div>
              <div>Yük: <b>${node.current_load_mw.toFixed(1)} MW</b> / ${node.capacity_mva.toFixed(0)} MVA</div>
              <div>Abone: <b>${formatNumber(node.served_customers)}</b></div>
            </div>
          `;
        },
      },
      xAxis: {
        type: 'value',
        min: 0,
        max: 120,
        splitNumber: 3,
        axisLine: { show: false },
        axisTick: { show: false },
        splitLine: { lineStyle: { color: 'rgba(168, 85, 247, 0.1)', type: 'dashed' } },
        axisLabel: {
          color: '#64748b',
          fontSize: 9,
          fontFamily: 'JetBrains Mono, monospace',
          formatter: '%{value}',
        },
      },
      yAxis: {
        type: 'category',
        data: topNodes.map((n) => shortName(n.name)),
        axisLine: { lineStyle: { color: 'rgba(148, 163, 184, 0.2)' } },
        axisTick: { show: false },
        axisLabel: { color: '#cbd5e1', fontSize: 9.5, fontFamily: 'Inter, sans-serif' },
      },
      series: [
        {
          name: 'Kullanım',
          type: 'bar',
          barWidth: 10,
          data: topNodes.map((n) => {
            const hex = ENERGY_NODE_STATUS_META[n.status]?.hex ?? '#a855f7';
            return {
              value: Number(n.utilization_pct.toFixed(1)),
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
          label: {
            show: true,
            position: 'right',
            color: '#e2e8f0',
            fontSize: 9,
            fontFamily: 'JetBrains Mono, monospace',
            formatter: '%{c}',
          },
        },
      ],
    };
  }, [nodes]);

  return (
    <>
      <div className="hud-card rounded-xl p-3">
        <div className="flex items-center justify-between gap-2">
          <div>
            <h3 className="text-xs font-semibold text-slate-100">Üretim Kaynak Dağılımı</h3>
            <p className="text-[10px] text-slate-400">Anlık şebeke besleme karması (MW &amp; %)</p>
          </div>
          <span className="rounded border border-purple-500/30 bg-purple-500/12 px-1.5 py-0.5 font-mono text-[10px] text-purple-300 tabular-nums">
            {formatNumber(totalLoadMw, 0)} MW
          </span>
        </div>
        <div className="mt-1.5 h-[148px] w-full">
          <EChartBox option={generationMixChartOption} />
        </div>
      </div>

      <div className="hud-card rounded-xl p-3">
        <div className="flex items-center justify-between gap-2">
          <div>
            <h3 className="text-xs font-semibold text-slate-100">Trafo Kullanım Oranı (%)</h3>
            <p className="text-[10px] text-slate-400">
              En yoğun ve kritik 8 trafo merkezi / dağıtım trafosu
            </p>
          </div>
          <span className="inline-flex items-center gap-1 rounded border border-purple-500/30 bg-purple-500/12 px-1.5 py-0.5 font-mono text-[10px] text-purple-300">
            <Zap className="h-2.5 w-2.5" />
            Canlı
          </span>
        </div>
        <div className="mt-1.5 h-[182px] w-full">
          <EChartBox option={utilizationChartOption} />
        </div>
      </div>
    </>
  );
}

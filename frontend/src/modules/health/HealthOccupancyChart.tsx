import { useMemo } from 'react';
import type { EChartsCoreOption } from 'echarts';
import { HeartPulse } from 'lucide-react';
import { formatNumber } from '../../lib/utils';
import { EChartBox } from '../../components/charts/EChartBox';
import { HOSPITAL_STATUS_META, safeFixed, safeNum } from './utils';
import type { HealthFacility } from './types';

interface HealthOccupancyChartProps {
  hospitals: HealthFacility[];
}

export function HealthOccupancyChart({ hospitals }: HealthOccupancyChartProps) {
  const occupancyChartOption = useMemo<EChartsCoreOption>(() => {
    const topHospitals = [...hospitals]
      .sort((a, b) => {
        const aScore = (a.status === 'diverting' ? 200 : 0) + safeNum(a.er_occupancy_pct, 0);
        const bScore = (b.status === 'diverting' ? 200 : 0) + safeNum(b.er_occupancy_pct, 0);
        return bScore - aScore;
      })
      .slice(0, 7)
      .reverse();

    const shortLabel = (name: string) => (name.length > 17 ? `${name.slice(0, 16)}…` : name);

    return {
      backgroundColor: 'transparent',
      animationDuration: 400,
      legend: {
        top: 0,
        right: 4,
        itemWidth: 10,
        itemHeight: 6,
        textStyle: { color: '#cbd5e1', fontSize: 9.5, fontFamily: 'Inter, sans-serif' },
        data: ['Acil (%)', 'Yoğun Bakım (%)'],
      },
      grid: { top: 24, right: 32, bottom: 18, left: 104 },
      tooltip: {
        trigger: 'axis',
        axisPointer: { type: 'shadow' },
        backgroundColor: 'rgba(5, 13, 29, 0.95)',
        borderColor: 'rgba(16, 185, 129, 0.45)',
        borderWidth: 1,
        textStyle: { color: '#e2e8f0', fontSize: 11 },
        formatter: (params: unknown) => {
          const arr = Array.isArray(params) ? params : [params];
          const first = arr[0] as { dataIndex?: number };
          const h = first?.dataIndex !== undefined ? topHospitals[first.dataIndex] : undefined;
          if (!h) return '';
          const meta = HOSPITAL_STATUS_META[h.status] ?? HOSPITAL_STATUS_META.normal;
          return `
            <div style="font-family:Inter,sans-serif">
              <div style="font-weight:700;color:#f8fafc;margin-bottom:3px">${h.name}</div>
              <div>Durum: <b style="color:${meta.hex}">${meta.label}</b></div>
              <div>Acil Doluluk: <b style="color:${meta.hex}">%${safeFixed(h.er_occupancy_pct, 1)}</b> (${formatNumber(safeNum(h.er_free_beds, 0))} boş)</div>
              <div>Yoğun Bakım: <b style="color:#22d3ee">%${safeFixed(h.icu_occupancy_pct, 1)}</b></div>
              <div>Toplam Yatak: <b>${formatNumber(safeNum(h.bed_capacity, 0))}</b></div>
            </div>
          `;
        },
      },
      xAxis: {
        type: 'value',
        min: 0,
        max: 110,
        splitNumber: 3,
        axisLine: { show: false },
        axisTick: { show: false },
        splitLine: { lineStyle: { color: 'rgba(16, 185, 129, 0.1)', type: 'dashed' } },
        axisLabel: {
          color: '#64748b',
          fontSize: 9,
          fontFamily: 'JetBrains Mono, monospace',
          formatter: '%{value}',
        },
      },
      yAxis: {
        type: 'category',
        data: topHospitals.map((h) => shortLabel(h.name)),
        axisLine: { lineStyle: { color: 'rgba(148, 163, 184, 0.2)' } },
        axisTick: { show: false },
        axisLabel: { color: '#cbd5e1', fontSize: 9.5, fontFamily: 'Inter, sans-serif' },
      },
      series: [
        {
          name: 'Acil (%)',
          type: 'bar',
          barWidth: 6.5,
          barGap: '20%',
          data: topHospitals.map((h) => {
            const hex = HOSPITAL_STATUS_META[h.status]?.hex ?? '#10b981';
            return {
              value: Number(safeFixed(h.er_occupancy_pct, 1)),
              itemStyle: { color: hex, borderRadius: [0, 3, 3, 0] },
            };
          }),
        },
        {
          name: 'Yoğun Bakım (%)',
          type: 'bar',
          barWidth: 6.5,
          data: topHospitals.map((h) => ({
            value: Number(safeFixed(h.icu_occupancy_pct, 1)),
            itemStyle: { color: '#06b6d4', borderRadius: [0, 3, 3, 0] },
          })),
        },
      ],
    };
  }, [hospitals]);

  return (
    <div className="hud-card rounded-xl p-3">
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-1.5">
          <HeartPulse className="h-3.5 w-3.5 text-emerald-400" />
          <div>
            <h3 className="text-xs font-semibold text-slate-100">
              Hastane Acil &amp; Yoğun Bakım Doluluğu
            </h3>
            <p className="text-[10px] text-slate-400">
              En yüksek yoğunluklu 7 hastane karşılaştırması
            </p>
          </div>
        </div>
      </div>
      <div className="mt-2 h-[205px] w-full">
        <EChartBox option={occupancyChartOption} />
      </div>
    </div>
  );
}

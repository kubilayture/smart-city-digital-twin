import { useMemo } from 'react';
import type { EChartsCoreOption } from 'echarts';
import { GraduationCap } from 'lucide-react';
import { formatNumber } from '../../lib/utils';
import { EChartBox } from '../../components/charts/EChartBox';
import {
  getClassSizeColorHex,
  getEducationDistrictLabelTr,
  safeFixed,
  safeNum,
} from './utils';

export interface NormalizedDistrictStat {
  district_slug: string;
  name: string;
  schools_count: number;
  libraries_count: number;
  avg_class_size: number;
  occupancy_pct: number;
  deficit_score: number;
}

interface EducationDistrictChartProps {
  districtStats: NormalizedDistrictStat[];
}

export function EducationDistrictChart({ districtStats }: EducationDistrictChartProps) {
  const districtChartOption = useMemo<EChartsCoreOption>(() => {
    const sortedStats = [...districtStats]
      .sort((a, b) => safeNum(b.avg_class_size, 0) - safeNum(a.avg_class_size, 0))
      .slice(0, 8);

    const shortName = (name: string) => (name.length > 10 ? `${name.slice(0, 9)}…` : name);

    return {
      backgroundColor: 'transparent',
      animationDuration: 400,
      legend: {
        top: 0,
        right: 4,
        itemWidth: 10,
        itemHeight: 6,
        textStyle: { color: '#cbd5e1', fontSize: 9.5, fontFamily: 'Inter, sans-serif' },
        data: ['Sınıf Mevcudu', 'Doluluk (%)'],
      },
      grid: { top: 26, right: 34, bottom: 24, left: 34 },
      tooltip: {
        trigger: 'axis',
        axisPointer: { type: 'shadow' },
        backgroundColor: 'rgba(5, 13, 29, 0.95)',
        borderColor: 'rgba(99, 102, 241, 0.45)',
        borderWidth: 1,
        textStyle: { color: '#e2e8f0', fontSize: 11 },
        formatter: (params: unknown) => {
          const arr = Array.isArray(params) ? params : [params];
          const first = arr[0] as { dataIndex?: number };
          const stat = first?.dataIndex !== undefined ? sortedStats[first.dataIndex] : undefined;
          if (!stat) return '';
          const cHex = getClassSizeColorHex(stat.avg_class_size);
          return `
            <div style="font-family:Inter,sans-serif">
              <div style="font-weight:700;color:#f8fafc;margin-bottom:3px">${stat.name}</div>
              <div>Ort. Sınıf Mevcudu: <b style="color:${cHex}">${safeFixed(stat.avg_class_size, 1)} öğr</b></div>
              <div>Doluluk Oranı: <b style="color:#a5b4fc">%${safeFixed(stat.occupancy_pct, 1)}</b></div>
              <div>Okul / Kütüphane: <b>${formatNumber(safeNum(stat.schools_count, 0))} / ${formatNumber(safeNum(stat.libraries_count, 0))}</b></div>
              <div>Açık Skoru: <b style="color:#fbbf24">${safeFixed(stat.deficit_score, 1)}</b></div>
            </div>
          `;
        },
      },
      xAxis: {
        type: 'category',
        data: sortedStats.map((d) =>
          shortName(d.name || getEducationDistrictLabelTr(d.district_slug)),
        ),
        axisLine: { lineStyle: { color: 'rgba(148, 163, 184, 0.2)' } },
        axisTick: { show: false },
        axisLabel: {
          color: '#cbd5e1',
          fontSize: 9,
          interval: 0,
          rotate: sortedStats.length > 5 ? 18 : 0,
          fontFamily: 'Inter, sans-serif',
        },
      },
      yAxis: [
        {
          type: 'value',
          min: 0,
          max: 48,
          splitNumber: 3,
          axisLine: { show: false },
          axisTick: { show: false },
          splitLine: { lineStyle: { color: 'rgba(99, 102, 241, 0.1)', type: 'dashed' } },
          axisLabel: { color: '#64748b', fontSize: 9, fontFamily: 'JetBrains Mono, monospace' },
        },
        {
          type: 'value',
          min: 0,
          max: 120,
          splitNumber: 3,
          axisLine: { show: false },
          axisTick: { show: false },
          splitLine: { show: false },
          axisLabel: {
            color: '#64748b',
            fontSize: 9,
            fontFamily: 'JetBrains Mono, monospace',
            formatter: '%{value}',
          },
        },
      ],
      series: [
        {
          name: 'Sınıf Mevcudu',
          type: 'bar',
          barMaxWidth: 14,
          yAxisIndex: 0,
          data: sortedStats.map((d) => ({
            value: Number(safeFixed(d.avg_class_size, 1)),
            itemStyle: {
              color: getClassSizeColorHex(d.avg_class_size),
              borderRadius: [3, 3, 0, 0],
            },
          })),
        },
        {
          name: 'Doluluk (%)',
          type: 'line',
          yAxisIndex: 1,
          smooth: 0.35,
          symbolSize: 5,
          data: sortedStats.map((d) => Number(safeFixed(d.occupancy_pct, 1))),
          lineStyle: { width: 2, color: '#34d399' },
          itemStyle: { color: '#34d399' },
        },
      ],
    };
  }, [districtStats]);

  return (
    <div className="hud-card rounded-xl p-3">
      <div className="flex items-center gap-1.5">
        <GraduationCap className="h-3.5 w-3.5 text-indigo-400" />
        <div>
          <h3 className="text-xs font-semibold text-slate-100">
            İlçe Derslik Yoğunluğu &amp; Kapasite Grafiği
          </h3>
          <p className="text-[10px] text-slate-400">
            İlçelere göre ortalama sınıf mevcudu ve doluluk oranı
          </p>
        </div>
      </div>
      <div className="mt-2 h-[196px] w-full">
        <EChartBox option={districtChartOption} />
      </div>
    </div>
  );
}

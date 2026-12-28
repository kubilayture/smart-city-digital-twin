import type { EChartsCoreOption } from 'echarts';
import { formatNumber } from '../../lib/utils';
import type { ScenarioItem } from '../../types';
import { safeFixed, safeNum } from './utils';
import type { ScenarioCompareMetric } from './types';

export interface ExtendedScenarioItem extends ScenarioItem {
  result_summary?: Record<string, unknown>;
}

const METRIC_SHORT_AXIS_LABELS: Record<string, string> = {
  affected_population: 'Etkilenen Nüfus',
  risk_score: 'Risk Skoru',
  shed_mw: 'Enerji Kesintisi',
  diverted_vehicles_vph: 'Yönl. Trafik',
  diverted_patients: 'Sevk Hasta',
  affected_hospitals: 'Riskli Hastane',
  affected_schools: 'Riskli Okul',
};

const DEFAULT_METRIC_SPECS: {
  key: string;
  label: string;
  unit: string;
  better_direction: 'lower' | 'higher';
}[] = [
  { key: 'affected_population', label: 'Etkilenen Nüfus', unit: 'kişi', better_direction: 'lower' },
  { key: 'risk_score', label: 'Genel Risk Skoru', unit: '/100', better_direction: 'lower' },
  { key: 'shed_mw', label: 'Enerji Kesintisi', unit: 'MW', better_direction: 'lower' },
  { key: 'diverted_vehicles_vph', label: 'Yönlendirilen Trafik', unit: 'araç/s', better_direction: 'lower' },
  { key: 'diverted_patients', label: 'Sevk Edilen Acil Hasta', unit: 'hasta', better_direction: 'lower' },
  { key: 'affected_hospitals', label: 'Etkilenen Hastane', unit: 'hastane', better_direction: 'lower' },
  { key: 'affected_schools', label: 'Etkilenen Okul', unit: 'okul', better_direction: 'lower' },
];

function asRecord(val: unknown): Record<string, unknown> {
  return val && typeof val === 'object' && !Array.isArray(val)
    ? (val as Record<string, unknown>)
    : {};
}

function toFiniteNumber(val: unknown): number | null {
  if (typeof val === 'number' && Number.isFinite(val)) return val;
  if (typeof val === 'string' && val.trim() !== '') {
    const parsed = Number(val);
    if (Number.isFinite(parsed)) return parsed;
  }
  return null;
}

export function extractScenarioMetricsMap(sc?: ExtendedScenarioItem): Record<string, number> {
  if (!sc) return {};
  const rs = asRecord(sc.result_summary);
  const params = asRecord(sc.parameters);
  const sources = [
    rs,
    asRecord(rs.totals),
    asRecord(rs.summary),
    params,
    asRecord(params.totals),
    asRecord(params.summary),
  ];

  const pick = (...keys: string[]): number | null => {
    for (const src of sources) {
      for (const k of keys) {
        if (k in src && src[k] !== undefined && src[k] !== null) {
          const num = toFiniteNumber(src[k]);
          if (num !== null) return num;
        }
      }
    }
    return null;
  };

  const out: Record<string, number> = {};
  const affectedPop = pick('total_affected_population', 'affected_population', 'population_affected');
  if (affectedPop !== null) out.affected_population = Math.round(affectedPop);

  const shedMw = pick('total_shed_mw', 'shed_mw', 'energy_shed_mw');
  if (shedMw !== null) out.shed_mw = Number(shedMw.toFixed(1));

  const divertedVph = pick('diverted_vehicles_vph', 'displaced_vph');
  if (divertedVph !== null) out.diverted_vehicles_vph = Math.round(divertedVph);

  const divertedPatients = pick('diverted_patients', 'total_diverted_patients');
  if (divertedPatients !== null) out.diverted_patients = Math.round(divertedPatients);

  const affectedHospitals = pick(
    'affected_hospitals',
    'affected_hospitals_count',
    'diverting_hospitals_count',
  );
  if (affectedHospitals !== null) out.affected_hospitals = Math.round(affectedHospitals);

  const affectedSchools = pick(
    'affected_schools',
    'affected_schools_count',
    'overloaded_schools_count',
  );
  if (affectedSchools !== null) out.affected_schools = Math.round(affectedSchools);

  const explicitRisk = pick('overall_risk_score', 'risk_score');
  if (explicitRisk !== null) {
    out.risk_score = Number(Math.max(0, Math.min(100, explicitRisk)).toFixed(1));
  }

  return out;
}

export function mergeComparisonMetrics(
  apiMetrics: ScenarioCompareMetric[],
  scenarios: ExtendedScenarioItem[],
  scenarioAId: string,
  scenarioBId: string,
): ScenarioCompareMetric[] {
  const scA = scenarios.find((s) => String(s.id) === scenarioAId);
  const scB =
    scenarioBId !== 'live' ? scenarios.find((s) => String(s.id) === scenarioBId) : undefined;

  const fallbackA = extractScenarioMetricsMap(scA);
  const fallbackB = extractScenarioMetricsMap(scB);

  if (apiMetrics.length > 0) {
    return apiMetrics.map((m) => {
      const rawA = safeNum(m.value_a, 0);
      const rawB = safeNum(m.value_b, 0);
      const valA =
        rawA === 0 && typeof fallbackA[m.key] === 'number' && fallbackA[m.key] > 0
          ? fallbackA[m.key]
          : rawA;
      const valB =
        scenarioBId !== 'live' &&
        rawB === 0 &&
        typeof fallbackB[m.key] === 'number' &&
        fallbackB[m.key] > 0
          ? fallbackB[m.key]
          : rawB;
      return { ...m, value_a: valA, value_b: valB, delta: Number((valB - valA).toFixed(2)) };
    });
  }

  if (Object.keys(fallbackA).length > 0 || Object.keys(fallbackB).length > 0) {
    return DEFAULT_METRIC_SPECS.map((spec) => {
      const valA = fallbackA[spec.key] ?? 0;
      const valB = fallbackB[spec.key] ?? 0;
      return { ...spec, value_a: valA, value_b: valB, delta: Number((valB - valA).toFixed(2)) };
    });
  }

  return [];
}

export function formatMetricValue(value: number, unit: string): string {
  const n = safeNum(value, 0);
  const decimals = Math.abs(n) < 100 && !Number.isInteger(n) ? 1 : 0;
  const formatted = formatNumber(n, decimals);
  if (!unit) return formatted;
  if (unit.startsWith('/')) return `${formatted}${unit}`;
  return `${formatted} ${unit}`;
}

export function getDeltaTone(metric: ScenarioCompareMetric): {
  tone: 'good' | 'bad' | 'neutral';
  pctText: string | null;
} {
  const a = safeNum(metric.value_a, 0);
  const delta = safeNum(metric.delta, safeNum(metric.value_b, 0) - a);

  let pctText: string | null = null;
  if (Math.abs(a) > 0.0001) {
    const pct = (delta / Math.abs(a)) * 100;
    if (Number.isFinite(pct)) pctText = `${pct > 0 ? '+' : ''}${safeFixed(pct, 1)}%`;
  }

  if (Math.abs(delta) < 0.0001) return { tone: 'neutral', pctText: '0.0%' };
  if (metric.better_direction === 'lower') return { tone: delta < 0 ? 'good' : 'bad', pctText };
  if (metric.better_direction === 'higher') return { tone: delta > 0 ? 'good' : 'bad', pctText };
  return { tone: 'neutral', pctText };
}

export function buildCompareBarChartOption(
  metrics: ScenarioCompareMetric[],
  labelA: string,
  labelB: string,
): EChartsCoreOption {
  const maxPerMetric = metrics.map((m) =>
    Math.max(Math.abs(safeNum(m.value_a, 0)), Math.abs(safeNum(m.value_b, 0))),
  );

  return {
    backgroundColor: 'transparent',
    animationDuration: 420,
    legend: {
      top: 0,
      right: 8,
      itemWidth: 10,
      itemHeight: 8,
      textStyle: { color: '#cbd5e1', fontSize: 10.5, fontFamily: 'Inter, sans-serif' },
      data: [labelA, labelB],
    },
    grid: { top: 34, right: 18, bottom: 62, left: 48 },
    tooltip: {
      trigger: 'axis',
      axisPointer: { type: 'shadow' },
      backgroundColor: 'rgba(5, 13, 29, 0.96)',
      borderColor: 'rgba(168, 85, 247, 0.45)',
      borderWidth: 1,
      textStyle: { color: '#e2e8f0', fontSize: 11 },
      formatter: (params: unknown) => {
        const arr = Array.isArray(params) ? params : [params];
        const first = arr[0] as { dataIndex?: number };
        const m = first?.dataIndex !== undefined ? metrics[first.dataIndex] : undefined;
        if (!m) return '';
        const valA = safeNum(m.value_a, 0);
        const valB = safeNum(m.value_b, 0);
        const deltaVal = safeNum(m.delta, valB - valA);
        const deltaSign = deltaVal > 0 ? '+' : '';
        return `
          <div style="font-family:Inter,sans-serif">
            <div style="font-weight:700;color:#f8fafc;margin-bottom:4px">${m.label}</div>
            <div><span style="color:#38bdf8">●</span> ${labelA}: <b>${formatMetricValue(valA, m.unit)}</b></div>
            <div><span style="color:#f43f5e">●</span> ${labelB}: <b>${formatMetricValue(valB, m.unit)}</b></div>
            <div style="margin-top:4px;border-top:1px solid rgba(148,163,184,0.22);padding-top:4px">
              Fark (Δ): <b style="color:#fbbf24">${deltaSign}${formatMetricValue(deltaVal, m.unit)}</b>
            </div>
          </div>
        `;
      },
    },
    xAxis: {
      type: 'category',
      data: metrics.map((m) => METRIC_SHORT_AXIS_LABELS[m.key] ?? m.label),
      axisLine: { lineStyle: { color: 'rgba(148, 163, 184, 0.2)' } },
      axisTick: { show: false },
      axisLabel: {
        color: '#cbd5e1',
        fontSize: 10,
        interval: 0,
        rotate: 18,
        margin: 10,
        fontFamily: 'Inter, sans-serif',
      },
    },
    yAxis: {
      type: 'value',
      min: 0,
      max: 100,
      splitNumber: 4,
      axisLine: { show: false },
      axisTick: { show: false },
      splitLine: { lineStyle: { color: 'rgba(148, 163, 184, 0.12)', type: 'dashed' } },
      axisLabel: {
        color: '#64748b',
        fontSize: 9.5,
        fontFamily: 'JetBrains Mono, monospace',
        formatter: '%{value}',
      },
    },
    series: [
      {
        name: labelA,
        type: 'bar',
        barMaxWidth: 18,
        data: metrics.map((m, i) => {
          const maxVal = maxPerMetric[i];
          return maxVal > 0 ? Number(((Math.abs(safeNum(m.value_a, 0)) / maxVal) * 100).toFixed(1)) : 0;
        }),
        itemStyle: { color: '#38bdf8', borderRadius: [4, 4, 0, 0] },
      },
      {
        name: labelB,
        type: 'bar',
        barMaxWidth: 18,
        data: metrics.map((m, i) => {
          const maxVal = maxPerMetric[i];
          return maxVal > 0 ? Number(((Math.abs(safeNum(m.value_b, 0)) / maxVal) * 100).toFixed(1)) : 0;
        }),
        itemStyle: { color: '#f43f5e', borderRadius: [4, 4, 0, 0] },
      },
    ],
  };
}

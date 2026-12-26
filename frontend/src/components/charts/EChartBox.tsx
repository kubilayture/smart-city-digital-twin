import { useEffect, useRef } from 'react';
import * as echarts from 'echarts/core';
import type { ECharts, EChartsCoreOption } from 'echarts/core';
import { BarChart, LineChart, PieChart, RadarChart } from 'echarts/charts';
import {
  GridComponent,
  LegendComponent,
  MarkLineComponent,
  RadarComponent,
  TitleComponent,
  TooltipComponent,
} from 'echarts/components';
import { CanvasRenderer } from 'echarts/renderers';
import { cn } from '../../lib/utils';

echarts.use([
  LineChart,
  BarChart,
  PieChart,
  RadarChart,
  GridComponent,
  TooltipComponent,
  LegendComponent,
  MarkLineComponent,
  RadarComponent,
  TitleComponent,
  CanvasRenderer,
]);

interface EChartBoxProps {
  option: EChartsCoreOption;
  className?: string;
  notMerge?: boolean;
}

function enhanceTooltipOption(option: EChartsCoreOption): EChartsCoreOption {
  const rawTooltip = (option as Record<string, unknown>).tooltip;
  const patchOne = (tt: unknown): Record<string, unknown> => {
    const obj = tt && typeof tt === 'object' ? (tt as Record<string, unknown>) : {};
    const existingCss = typeof obj.extraCssText === 'string' ? `${obj.extraCssText}; ` : '';
    return {
      ...obj,
      appendToBody: true,
      confine: true,
      extraCssText: `${existingCss}z-index: 9999 !important; pointer-events: none; backdrop-filter: blur(12px);`,
    };
  };

  if (Array.isArray(rawTooltip)) {
    return {
      ...option,
      tooltip: rawTooltip.map(patchOne),
    };
  }
  if (rawTooltip && typeof rawTooltip === 'object') {
    return {
      ...option,
      tooltip: patchOne(rawTooltip),
    };
  }
  return option;
}

export function EChartBox({ option, className, notMerge = false }: EChartBoxProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const chartRef = useRef<ECharts | null>(null);

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;

    const chart = echarts.init(el, undefined, { renderer: 'canvas' });
    chartRef.current = chart;

    const observer = new ResizeObserver(() => {
      if (chartRef.current && !chartRef.current.isDisposed()) {
        chartRef.current.resize();
      }
    });
    observer.observe(el);

    return () => {
      observer.disconnect();
      if (chartRef.current && !chartRef.current.isDisposed()) {
        chartRef.current.dispose();
      }
      chartRef.current = null;
    };
  }, []);

  useEffect(() => {
    if (chartRef.current && !chartRef.current.isDisposed()) {
      chartRef.current.setOption(enhanceTooltipOption(option), { notMerge, lazyUpdate: true });
    }
  }, [option, notMerge]);

  return <div ref={containerRef} className={cn('h-full w-full', className)} />;
}

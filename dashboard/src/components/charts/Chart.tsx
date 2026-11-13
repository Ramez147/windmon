"use client";

import type { EChartsCoreOption, EChartsType } from "echarts/core";
import { memo, useEffect, useMemo, useRef } from "react";

import { chartColors, useTheme } from "@/lib/theme";

import { localizeOption } from "./locale";
import { registerChart, updateChartOption } from "./registry";

/**
 * Thin ECharts wrapper. ECharts is imported dynamically (client only, not in the initial
 * bundle). The chart is only updated when the `option` object changes, so callers memoize
 * it on the data; polls with unchanged data do not redraw. With `exportId` the chart can be
 * saved as PNG/SVG from an export menu (M13).
 */
export const Chart = memo(function Chart({
  option,
  label,
  className,
  exportId,
}: {
  option: EChartsCoreOption;
  label: string;
  className: string;
  exportId?: string;
}) {
  const { theme } = useTheme();
  const background = chartColors(theme).surface;
  const localized = useMemo(() => localizeOption(option), [option]);
  const host = useRef<HTMLDivElement>(null);
  const chart = useRef<EChartsType | null>(null);
  const latest = useRef(localized);
  const skipInit = process.env.NODE_ENV === "test";

  useEffect(() => {
    latest.current = localized;
    chart.current?.setOption(localized, true);
    if (exportId) updateChartOption(exportId, localized);
  }, [localized, exportId]);

  useEffect(() => {
    if (skipInit) return;
    let disposed = false;
    let observer: ResizeObserver | undefined;
    let unregister: (() => void) | undefined;
    void import("./echarts").then(({ echarts }) => {
      if (disposed || !host.current) return;
      const instance = echarts.init(host.current);
      chart.current = instance;
      instance.setOption(latest.current, true);
      if (exportId) unregister = registerChart(exportId, { instance, option: latest.current, background });
      observer = new ResizeObserver(() => instance.resize());
      observer.observe(host.current);
    });
    return () => {
      disposed = true;
      unregister?.();
      observer?.disconnect();
      chart.current?.dispose();
      chart.current = null;
    };
  }, [skipInit, exportId, background]);

  return <div ref={host} className={`chart ${className}`} role="img" aria-label={label} />;
});

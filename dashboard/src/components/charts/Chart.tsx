"use client";

import type { EChartsCoreOption, EChartsType } from "echarts/core";
import { memo, useEffect, useMemo, useRef } from "react";

import { localizeOption } from "./locale";

/**
 * Thin ECharts wrapper. ECharts is imported dynamically (client only, not in the initial
 * bundle). The chart is only updated when the `option` object changes, so callers memoize
 * it on the data; polls with unchanged data do not redraw.
 */
export const Chart = memo(function Chart({
  option,
  label,
  className,
}: {
  option: EChartsCoreOption;
  label: string;
  className: string;
}) {
  const localized = useMemo(() => localizeOption(option), [option]);
  const host = useRef<HTMLDivElement>(null);
  const chart = useRef<EChartsType | null>(null);
  const latest = useRef(localized);
  const skipInit = process.env.NODE_ENV === "test";

  useEffect(() => {
    latest.current = localized;
    chart.current?.setOption(localized, true);
  }, [localized]);

  useEffect(() => {
    if (skipInit) return;
    let disposed = false;
    let observer: ResizeObserver | undefined;
    void import("./echarts").then(({ echarts }) => {
      if (disposed || !host.current) return;
      chart.current = echarts.init(host.current);
      chart.current.setOption(latest.current, true);
      observer = new ResizeObserver(() => chart.current?.resize());
      observer.observe(host.current);
    });
    return () => {
      disposed = true;
      observer?.disconnect();
      chart.current?.dispose();
      chart.current = null;
    };
  }, [skipInit]);

  return <div ref={host} className={`chart ${className}`} role="img" aria-label={label} />;
});

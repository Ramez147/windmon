"use client";

import { useMemo } from "react";

import { Chart } from "@/components/charts/Chart";
import { useConfig } from "@/lib/config";
import { fmtPct } from "@/lib/format";
import { chartColors, useTheme } from "@/lib/theme";

const SCALE_MAX = 50;

/** Deviation gauge with the traffic light zones; the value itself is shown as text below. */
export function DeviationGauge({ name, value }: { name: string; value: number | null | undefined }) {
  const { deviationThresholdPct, severityMediumPct } = useConfig();
  const { theme } = useTheme();
  const option = useMemo(() => {
    const colors = chartColors(theme);
    const clamped = Math.min(Math.max(value ?? 0, 0), SCALE_MAX);
    return {
      animation: false,
      series: [
        {
          type: "gauge",
          min: 0,
          max: SCALE_MAX,
          radius: "95%",
          center: ["50%", "62%"],
          startAngle: 200,
          endAngle: -20,
          splitNumber: 5,
          axisLine: {
            lineStyle: {
              width: 10,
              color: [
                [deviationThresholdPct / SCALE_MAX, colors.green],
                [severityMediumPct / SCALE_MAX, colors.yellow],
                [1, colors.red],
              ],
            },
          },
          pointer: {
            show: value !== null && value !== undefined,
            length: "62%",
            width: 4,
            itemStyle: { color: colors.strong },
          },
          axisTick: { show: false },
          splitLine: { length: 6, lineStyle: { color: colors.grid } },
          axisLabel: { color: colors.text, fontSize: 10, distance: 14 },
          detail: { show: false },
          data: [{ value: clamped }],
        },
      ],
    };
  }, [value, theme, deviationThresholdPct, severityMediumPct]);

  return (
    <Chart
      option={option}
      className="gauge"
      label={`Aktuelle Abweichung von ${name}: ${fmtPct(value)}. Ab ${fmtPct(deviationThresholdPct, 0)} gilt sie als Unterleistung.`}
    />
  );
}

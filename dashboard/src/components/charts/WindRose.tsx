"use client";

import { memo, useMemo } from "react";

import { Chart } from "@/components/charts/Chart";
import { legendStyle, tooltipStyle } from "@/components/charts/style";
import { fmtNumber } from "@/lib/format";
import { COMPASS, WIND_CLASSES, windClassLabel } from "@/lib/measurements";
import { chartColors, useTheme } from "@/lib/theme";

/** Polar stacked bars: share of 10-minute bins per direction sector and wind class (sequential ramp). */
export const WindRose = memo(function WindRose({ shares, counted }: { shares: number[][]; counted: number }) {
  const { theme } = useTheme();

  const option = useMemo(() => {
    const colors = chartColors(theme);
    return {
      animation: false,
      legend: { bottom: 0, ...legendStyle(colors), data: WIND_CLASSES.map((_, i) => windClassLabel(i)) },
      tooltip: {
        trigger: "item",
        ...tooltipStyle(colors),
        formatter: (p: { name: string; seriesName: string; value: number }) =>
          `<strong>${p.name}</strong><br>${p.seriesName}: ${fmtNumber(p.value, 1)} %`,
      },
      polar: { radius: ["6%", "72%"], center: ["50%", "46%"] },
      angleAxis: {
        type: "category",
        data: COMPASS,
        startAngle: 90 + 360 / COMPASS.length / 2,
        clockwise: true,
        axisLabel: { color: colors.text },
        axisLine: { lineStyle: { color: colors.grid } },
        axisTick: { show: false },
      },
      radiusAxis: {
        type: "value",
        axisLabel: { color: colors.text, formatter: (v: number) => `${fmtNumber(v)} %` },
        axisLine: { show: false },
        splitLine: { lineStyle: { color: colors.grid, opacity: 0.5 } },
      },
      series: shares.map((row, i) => ({
        name: windClassLabel(i),
        type: "bar",
        coordinateSystem: "polar",
        stack: "rose",
        data: row,
        itemStyle: { color: colors.windClasses[i], borderColor: colors.tooltip, borderWidth: 1 },
      })),
    };
  }, [shares, theme]);

  return (
    <Chart
      option={option}
      className="chart-rose"
      exportId="wind-rose"
      label={`Windrose aus ${counted} 10-Minuten-Werten: Anteil je Richtungssektor und Windklasse in Prozent.`}
    />
  );
});

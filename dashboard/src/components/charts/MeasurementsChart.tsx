"use client";

import { memo, useMemo } from "react";

import { Chart } from "@/components/charts/Chart";
import { axisStyle, legendStyle, tooltipStyle } from "@/components/charts/style";
import type { TelemetryBin } from "@/lib/api";
import { useConfig } from "@/lib/config";
import { fmtNumber, fmtTime } from "@/lib/format";
import { chartColors, useTheme } from "@/lib/theme";

interface Panel {
  title: string;
  unit: string;
  series: { name: string; pick: (bin: TelemetryBin) => number | null | undefined; validOnly?: boolean }[];
}

/** One panel per unit: no panel ever has two y-scales (dataviz: one axis). */
const PANELS: Panel[] = [
  { title: "Windgeschwindigkeit", unit: "m/s", series: [{ name: "Wind", pick: (b) => b.wind_speed_ms }] },
  {
    title: "Leistung",
    unit: "kW",
    series: [{ name: "Leistung", pick: (b) => b.active_power_kw, validOnly: true }],
  },
  { title: "Abweichung von der Kennlinie", unit: "%", series: [{ name: "Abweichung", pick: (b) => b.deviation_pct }] },
  { title: "Rotordrehzahl", unit: "U/min", series: [{ name: "Rotordrehzahl", pick: (b) => b.rotor_speed_rpm }] },
  { title: "Pitch-Winkel", unit: "°", series: [{ name: "Pitch", pick: (b) => b.pitch_angle_deg }] },
  { title: "Gierfehler", unit: "°", series: [{ name: "Gierfehler", pick: (b) => b.yaw_error_deg }] },
  {
    title: "Temperaturen",
    unit: "°C",
    series: [
      { name: "Generatortemperatur", pick: (b) => b.generator_temp_c },
      { name: "Außentemperatur", pick: (b) => b.ambient_temp_c },
    ],
  },
];

const FILTERED = "Gefiltert (nicht bewertet)";
const TOP = 46;
const PANEL_H = 90; // 7 panels fill .chart-stack (4 × --chart-sm = 960 px)
const GAP = 34;

/**
 * Stacked time-series panels with a shared time axis: one dataZoom and a linked
 * crosshair move all panels together. Filtered bins are drawn grey on the power panel.
 */
export const MeasurementsChart = memo(function MeasurementsChart({ bins }: { bins: TelemetryBin[] }) {
  const { theme } = useTheme();
  const { deviationThresholdPct: threshold } = useConfig();

  const option = useMemo(() => {
    const colors = chartColors(theme);
    const axis = axisStyle(colors);
    const panelTop = (i: number) => TOP + i * (PANEL_H + GAP);
    const indices = PANELS.map((_, i) => i);
    const series: Record<string, unknown>[] = PANELS.flatMap((panel, i) =>
      panel.series.map((s, j) => ({
        name: s.name,
        type: "line",
        xAxisIndex: i,
        yAxisIndex: i,
        showSymbol: false,
        connectNulls: false,
        lineStyle: { width: 2 },
        // panel series reuse slot 1 and 2 of the categorical order; the panel title names them
        itemStyle: { color: colors.series[j] ?? colors.neutral },
        data: bins.map((b) => [b.timestamp, s.validOnly && !b.is_valid ? null : (s.pick(b) ?? null)]),
        ...(panel.unit === "%"
          ? {
              markLine: {
                silent: true,
                symbol: "none",
                lineStyle: { color: colors.red, type: "dashed", width: 1 },
                label: { color: colors.text, formatter: `Schwelle ${fmtNumber(threshold)} %` },
                data: [{ yAxis: threshold }],
              },
            }
          : {}),
      })),
    );
    series.push({
      name: FILTERED,
      type: "scatter",
      xAxisIndex: 1,
      yAxisIndex: 1,
      symbolSize: 8,
      symbol: "diamond",
      itemStyle: { color: colors.filtered },
      data: bins.filter((b) => !b.is_valid).map((b) => [b.timestamp, b.active_power_kw]),
    });

    return {
      animation: false,
      title: PANELS.map((panel, i) => ({
        text: `${panel.title} [${panel.unit}]`,
        top: panelTop(i) - 24,
        left: 8,
        textStyle: { color: colors.strong, fontSize: 12, fontWeight: 600 },
      })),
      legend: {
        top: 0,
        right: 8,
        ...legendStyle(colors),
        data: ["Generatortemperatur", "Außentemperatur", FILTERED],
      },
      axisPointer: { link: [{ xAxisIndex: "all" }], lineStyle: { color: colors.text } },
      tooltip: {
        trigger: "axis",
        ...tooltipStyle(colors),
        valueFormatter: (value: unknown) => (typeof value === "number" ? fmtNumber(value, 1) : "–"),
        axisPointer: { type: "line" },
      },
      dataZoom: [
        { type: "inside", xAxisIndex: indices },
        {
          type: "slider",
          xAxisIndex: indices,
          bottom: 8,
          height: 22,
          textStyle: { color: colors.text },
          borderColor: colors.grid,
          labelFormatter: (value: number) => fmtTime(new Date(value).toISOString()),
        },
      ],
      grid: PANELS.map((_, i) => ({ left: 56, right: 20, top: panelTop(i), height: PANEL_H })),
      xAxis: PANELS.map((_, i) => ({
        type: "time",
        gridIndex: i,
        ...axis,
        axisLabel: { ...axis.axisLabel, show: i === PANELS.length - 1 },
        splitLine: { show: false },
      })),
      yAxis: PANELS.map((panel, i) => ({
        type: "value",
        gridIndex: i,
        scale: panel.unit !== "kW" && panel.unit !== "m/s" && panel.unit !== "U/min",
        splitNumber: 2,
        ...axis,
      })),
      series,
    };
  }, [bins, theme, threshold]);

  return (
    <Chart
      option={option}
      className="chart-stack"
      label={`Zeitreihen von ${bins.length} 10-Minuten-Werten: Wind, Leistung, Abweichung, Rotordrehzahl, Pitch, Gierfehler und Temperaturen. Kennwerte stehen in der Tabelle darunter.`}
    />
  );
});

"use client";

import { memo, useMemo } from "react";

import { Chart } from "@/components/charts/Chart";
import { axisStyle, endLabel, legendStyle, seriesColor, tooltipStyle } from "@/components/charts/style";
import type { ParkDaily } from "@/lib/api";
import { fmtNumber, fmtPct } from "@/lib/format";
import { deviationCells, type TurbineTotals } from "@/lib/measurements";
import { chartColors, useTheme } from "@/lib/theme";

const mwh = (kwh: number) => kwh / 1000;
const dayLabel = (day: string) => `${day.slice(8, 10)}.${day.slice(5, 7)}.`;
/** Colour scale of the deviation heatmap, symmetric around 0 (diverging). */
export const HEAT_LIMIT_PCT = 20;

/** Actual vs expected energy of the valid bins per turbine (grouped bars, one axis). */
export const EnergyBars = memo(function EnergyBars({ totals }: { totals: TurbineTotals[] }) {
  const { theme } = useTheme();
  const option = useMemo(() => {
    const colors = chartColors(theme);
    const bar = { barMaxWidth: 28, barGap: "8%", itemStyle: { borderRadius: [4, 4, 0, 0] } };
    return {
      animation: false,
      legend: { top: 0, ...legendStyle(colors) },
      tooltip: {
        trigger: "axis",
        axisPointer: { type: "shadow" },
        ...tooltipStyle(colors),
        valueFormatter: (v: number) => `${fmtNumber(v, 1)} MWh`,
      },
      grid: { left: 56, right: 16, top: 48, bottom: 28 },
      xAxis: { type: "category", data: totals.map((t) => t.name), ...axisStyle(colors), axisLabel: { color: colors.text, interval: 0, hideOverlap: false }, splitLine: { show: false } },
      yAxis: { type: "value", name: "MWh", ...axisStyle(colors) },
      series: [
        { name: "Erwartet (Kennlinie)", type: "bar", ...bar, itemStyle: { ...bar.itemStyle, color: colors.neutral }, data: totals.map((t) => mwh(t.expectedKwh)) },
        { name: "Ist", type: "bar", ...bar, itemStyle: { ...bar.itemStyle, color: colors.series[0] }, data: totals.map((t) => mwh(t.actualValidKwh)) },
      ],
    };
  }, [totals, theme]);
  return (
    <Chart
      option={option}
      className="chart-mid"
      label="Erwartete und tatsächliche Energie der gültigen Bins je Turbine in MWh. Die Zahlen stehen in der Tabelle."
    />
  );
});

/** Share of operating bins per turbine (single series, so no legend). */
export const AvailabilityBars = memo(function AvailabilityBars({ totals }: { totals: TurbineTotals[] }) {
  const { theme } = useTheme();
  const option = useMemo(() => {
    const colors = chartColors(theme);
    return {
      animation: false,
      tooltip: { trigger: "axis", axisPointer: { type: "shadow" }, ...tooltipStyle(colors), valueFormatter: (v: number) => fmtPct(v) },
      grid: { left: 56, right: 16, top: 16, bottom: 28 },
      xAxis: { type: "category", data: totals.map((t) => t.name), ...axisStyle(colors), axisLabel: { color: colors.text, interval: 0, hideOverlap: false }, splitLine: { show: false } },
      yAxis: { type: "value", min: 0, max: 100, name: "%", ...axisStyle(colors) },
      series: [
        {
          name: "Verfügbarkeit",
          type: "bar",
          barMaxWidth: 28,
          itemStyle: { color: colors.series[0], borderRadius: [4, 4, 0, 0] },
          label: { show: true, position: "top", color: colors.text, formatter: (p: { value: number }) => fmtPct(p.value, 0) },
          data: totals.map((t) => t.availabilityPct),
        },
      ],
    };
  }, [totals, theme]);
  return <Chart option={option} className="chart-mid" label="Technische Verfügbarkeit je Turbine in Prozent." />;
});

/** Mean daily deviation per turbine × UTC day; red = underperformance, blue = above the curve. */
export const DeviationHeatmap = memo(function DeviationHeatmap({ park, days }: { park: ParkDaily; days: string[] }) {
  const { theme } = useTheme();
  const option = useMemo(() => {
    const colors = chartColors(theme);
    const names = park.turbines.map((t) => t.name);
    return {
      animation: false,
      tooltip: {
        trigger: "item",
        ...tooltipStyle(colors),
        formatter: (p: { value: [number, number, number] }) =>
          `<strong>${names[p.value[1]] ?? ""}</strong> · ${dayLabel(days[p.value[0]] ?? "")}<br>Mittlere Abweichung ${fmtPct(p.value[2])}`,
      },
      grid: { left: 64, right: 16, top: 12, bottom: 64 },
      xAxis: { type: "category", data: days.map(dayLabel), ...axisStyle(colors), splitLine: { show: false } },
      yAxis: { type: "category", data: names, inverse: true, ...axisStyle(colors), splitLine: { show: false } },
      visualMap: {
        type: "continuous",
        min: -HEAT_LIMIT_PCT,
        max: HEAT_LIMIT_PCT,
        calculable: false,
        orient: "horizontal",
        left: "center",
        bottom: 0,
        itemHeight: 160,
        text: [`+${HEAT_LIMIT_PCT} %`, `−${HEAT_LIMIT_PCT} %`],
        textStyle: { color: colors.text },
        inRange: { color: colors.diverging },
      },
      series: [
        {
          name: "Mittlere Abweichung",
          type: "heatmap",
          data: deviationCells(park, days),
          itemStyle: { borderColor: colors.tooltip, borderWidth: 2, borderRadius: 4 },
          label: { show: days.length <= 10, color: colors.strong, formatter: (p: { value: number[] }) => fmtNumber(Math.round((p.value[2] ?? 0) * 10) / 10 || 0, 1) },
        },
      ],
    };
  }, [park, days, theme]);
  return (
    <Chart
      option={option}
      className="chart-heat"
      label="Mittlere Abweichung von der Kennlinie je Turbine und Tag. Rot bedeutet Unterleistung. Die Werte stehen in der Tabelle."
    />
  );
});

/** Daily energy per turbine; colour follows the turbine (API order), never its rank. */
export const DailyEnergyLines = memo(function DailyEnergyLines({ park, days }: { park: ParkDaily; days: string[] }) {
  const { theme } = useTheme();
  const option = useMemo(() => {
    const colors = chartColors(theme);
    // up to four lines are named at their end; more need a legend (M13b)
    const direct = park.turbines.length <= 4;
    return {
      animation: false,
      ...(direct ? {} : { legend: { top: 0, type: "scroll", ...legendStyle(colors) } }),
      tooltip: { trigger: "axis", ...tooltipStyle(colors), valueFormatter: (v: number) => `${fmtNumber(v, 1)} MWh` },
      grid: { left: 56, right: direct ? 72 : 16, top: direct ? 16 : 36, bottom: 28 },
      xAxis: { type: "category", data: days.map(dayLabel), boundaryGap: false, ...axisStyle(colors), splitLine: { show: false } },
      yAxis: { type: "value", name: "MWh", min: 0, ...axisStyle(colors) },
      series: park.turbines.map((turbine, i) => {
        const byDay = new Map(turbine.days.map((d) => [d.day, d.energy_kwh]));
        return {
          name: turbine.name,
          type: "line",
          symbolSize: 8,
          lineStyle: { width: 2 },
          itemStyle: { color: seriesColor(colors, i), borderColor: colors.tooltip, borderWidth: 2 },
          ...(direct ? endLabel(colors, turbine.name) : {}),
          data: days.map((day) => {
            const value = byDay.get(day);
            return value === undefined ? null : mwh(value);
          }),
        };
      }),
    };
  }, [park, days, theme]);
  return <Chart option={option} className="chart-mid" label="Tägliche Energie je Turbine in MWh." />;
});

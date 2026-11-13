"use client";

import { memo, useMemo } from "react";

import { Chart } from "@/components/charts/Chart";
import { axisStyle, endLabel, legendStyle, tooltipStyle } from "@/components/charts/style";
import type { TimeCategory, TurbineInsights } from "@/lib/api";
import { fmtNumber, fmtPct } from "@/lib/format";
import { categoryShares, heatCells, HOURS, insightDays, temperaturesNow } from "@/lib/insights";
import { LOSS_CAUSE, TIME_CATEGORY } from "@/lib/labels";
import { chartColors, useTheme, type Theme } from "@/lib/theme";

type Colors = ReturnType<typeof chartColors>;
const dayLabel = (day: string) => `${day.slice(8, 10)}.${day.slice(5, 7)}.`;

/**
 * Fixed colour per time category (never by rank); validated palette slots. Full performance
 * is the normal case and stays quiet, so the deviating shares stand out (M13b).
 */
export function categoryColor(colors: Colors, category: TimeCategory): string {
  const slot: Record<TimeCategory, string | undefined> = {
    full_performance: colors.normal,
    partial_performance: colors.series[3],
    out_of_environmental_spec: colors.series[0],
    curtailment: colors.series[6],
    planned_maintenance: colors.series[1],
    forced_outage: colors.series[7],
    other_stop: colors.neutral,
  };
  return slot[category] ?? colors.neutral;
}

function useColors(): [Colors, Theme] {
  const { theme } = useTheme();
  return [chartColors(theme), theme];
}

/** Current power against rated power. */
export const PowerGauge = memo(function PowerGauge({ insights }: { insights: TurbineInsights }) {
  const [, theme] = useColors();
  const power = insights.latest?.active_power_kw ?? 0;
  const option = useMemo(() => {
    const colors = chartColors(theme);
    return {
      animation: false,
      series: [
        {
          type: "gauge",
          min: 0,
          max: insights.rated_power_kw,
          startAngle: 210,
          endAngle: -30,
          radius: "92%",
          center: ["50%", "58%"],
          progress: { show: true, roundCap: true, width: 16, itemStyle: { color: colors.series[0] } },
          axisLine: { roundCap: true, lineStyle: { width: 16, color: [[1, colors.grid]] } },
          axisTick: { show: false },
          splitLine: { show: false },
          axisLabel: {
            distance: -46,
            color: colors.text,
            fontSize: 11,
            formatter: (v: number) => (v === 0 || v === insights.rated_power_kw ? `${fmtNumber(v)} kW` : ""),
          },
          pointer: { show: false },
          anchor: { show: false },
          title: { show: false },
          detail: {
            offsetCenter: [0, "4%"],
            color: colors.strong,
            fontSize: 30,
            fontWeight: 700,
            formatter: (v: number) => `${fmtNumber(v)} kW`,
          },
          data: [{ value: Math.round(power) }],
        },
      ],
    };
  }, [insights.rated_power_kw, power, theme]);
  return (
    <Chart
      option={option}
      className="chart-gauge"
      label={`Aktuelle Leistung ${fmtNumber(power)} kW von ${fmtNumber(insights.rated_power_kw)} kW Nennleistung.`}
    />
  );
});

/** Latest temperature per component; the dash marks its warning limit. */
export const TemperatureBars = memo(function TemperatureBars({ insights }: { insights: TurbineInsights }) {
  const [, theme] = useColors();
  const temps = useMemo(() => temperaturesNow(insights), [insights]);
  const option = useMemo(() => {
    const colors = chartColors(theme);
    return {
      animation: false,
      legend: { top: 0, ...legendStyle(colors), data: ["Aktuell", "Warngrenze"] },
      tooltip: { trigger: "axis", axisPointer: { type: "shadow" }, ...tooltipStyle(colors), valueFormatter: (v: number | null) => (v === null ? "–" : `${fmtNumber(v, 1)} °C`) },
      grid: { left: 44, right: 12, top: 36, bottom: 28 },
      xAxis: { type: "category", data: temps.map((t) => t.label), ...axisStyle(colors), axisLabel: { color: colors.text, interval: 0 }, splitLine: { show: false } },
      yAxis: { type: "value", name: "°C", min: 0, ...axisStyle(colors) },
      series: [
        {
          name: "Aktuell",
          type: "bar",
          barMaxWidth: 30,
          itemStyle: { borderRadius: [4, 4, 0, 0] },
          label: { show: true, position: "top", color: colors.text, formatter: (p: { value: number | null }) => (p.value === null ? "" : fmtNumber(p.value, 1)) },
          data: temps.map((t) => ({
            value: t.value,
            itemStyle: { color: t.limit !== null && t.value !== null && t.value > t.limit ? colors.red : colors.series[0] },
          })),
        },
        {
          name: "Warngrenze",
          type: "scatter",
          symbol: "rect",
          symbolSize: [34, 3],
          itemStyle: { color: colors.strong },
          data: temps.map((t) => t.limit),
        },
      ],
    };
  }, [temps, theme]);
  return <Chart option={option} className="chart-mid" label="Aktuelle Komponenten-Temperaturen mit Warngrenzen. Die Werte stehen in der Tabelle darunter." />;
});

export const UnderperformanceBars = memo(function UnderperformanceBars({ insights }: { insights: TurbineInsights }) {
  const [, theme] = useColors();
  const option = useMemo(() => {
    const colors = chartColors(theme);
    return {
      animation: false,
      tooltip: { trigger: "axis", axisPointer: { type: "shadow" }, ...tooltipStyle(colors), valueFormatter: (v: number) => `${fmtNumber(v, 1)} h` },
      grid: { left: 40, right: 12, top: 16, bottom: 28 },
      xAxis: { type: "category", data: insights.daily.map((d) => dayLabel(d.day)), ...axisStyle(colors), splitLine: { show: false } },
      yAxis: { type: "value", name: "h", min: 0, ...axisStyle(colors) },
      series: [
        {
          name: "Unterleistung",
          type: "bar",
          barMaxWidth: 22,
          itemStyle: { color: colors.series[1], borderRadius: [4, 4, 0, 0] },
          data: insights.daily.map((d) => d.underperformance_h),
        },
      ],
    };
  }, [insights, theme]);
  return <Chart option={option} className="chart-mid" label="Stunden mit Unterleistung je Tag." />;
});

/** Pareto: energy lost per cause, biggest first. */
export const LossPareto = memo(function LossPareto({ insights }: { insights: TurbineInsights }) {
  const [, theme] = useColors();
  const option = useMemo(() => {
    const colors = chartColors(theme);
    const losses = [...insights.losses].reverse(); // biggest on top
    return {
      animation: false,
      tooltip: { trigger: "axis", axisPointer: { type: "shadow" }, ...tooltipStyle(colors), valueFormatter: (v: number) => `${fmtNumber(v, 2)} MWh` },
      grid: { left: 120, right: 56, top: 8, bottom: 28 },
      // headroom so the value label next to the longest bar is not clipped
      xAxis: { type: "value", name: "MWh", min: 0, max: (v: { max: number }) => Math.ceil(v.max * 1.25 * 10) / 10, ...axisStyle(colors) },
      yAxis: { type: "category", data: losses.map((l) => LOSS_CAUSE[l.cause]), ...axisStyle(colors), splitLine: { show: false } },
      series: [
        {
          name: "Energieverlust",
          type: "bar",
          barMaxWidth: 18,
          itemStyle: { color: colors.series[0], borderRadius: [0, 4, 4, 0] },
          label: { show: true, position: "right", color: colors.text, formatter: (p: { value: number }) => fmtNumber(p.value, 2) },
          data: losses.map((l) => l.kwh / 1000),
        },
      ],
    };
  }, [insights, theme]);
  return <Chart option={option} className="chart-mid" label="Energieverluste nach Ursache in MWh, größter Verlust oben." />;
});

/** Ring of IEC 61400-26 time shares, availability in the centre. */
export const IecDonut = memo(function IecDonut({ insights }: { insights: TurbineInsights }) {
  const [, theme] = useColors();
  const shares = useMemo(() => categoryShares(insights), [insights]);
  const option = useMemo(() => {
    const colors = chartColors(theme);
    return {
      animation: false,
      tooltip: {
        trigger: "item",
        ...tooltipStyle(colors),
        formatter: (p: { name: string; value: number; percent: number }) =>
          `<strong>${p.name}</strong><br>${fmtNumber(p.value, 1)} h · ${fmtNumber(p.percent, 1)} %`,
      },
      title: {
        text: fmtPct(insights.availability_pct, 0),
        subtext: "Verfügbarkeit",
        left: "center",
        top: "38%",
        textStyle: { color: colors.strong, fontSize: 26, fontWeight: 700 },
        subtextStyle: { color: colors.text, fontSize: 12 },
      },
      series: [
        {
          type: "pie",
          radius: ["60%", "82%"],
          center: ["50%", "50%"],
          avoidLabelOverlap: true,
          padAngle: 1,
          itemStyle: { borderColor: colors.tooltip, borderWidth: 2, borderRadius: 4 },
          label: { show: false },
          data: shares.map((s) => ({
            name: TIME_CATEGORY[s.category],
            value: s.hours,
            itemStyle: { color: categoryColor(colors, s.category) },
          })),
        },
      ],
    };
  }, [insights.availability_pct, shares, theme]);
  return <Chart option={option} className="chart-donut" label={`Zeitanteile nach IEC 61400-26, Verfügbarkeit ${fmtPct(insights.availability_pct, 0)}. Die Anteile stehen in der Legende daneben.`} />;
});

const TREND = [
  { name: "Getriebeöl", key: "gearbox_oil_mean_c", limit: "gearbox_oil_warn_c" },
  { name: "Hauptlager", key: "main_bearing_mean_c", limit: "main_bearing_warn_c" },
  { name: "Generator", key: "generator_mean_c", limit: null },
  { name: "Außen", key: "ambient_mean_c", limit: null },
] as const;

/** Daily mean temperatures on one °C axis with dashed warning limits. */
export const TemperatureTrend = memo(function TemperatureTrend({ insights }: { insights: TurbineInsights }) {
  const [, theme] = useColors();
  const option = useMemo(() => {
    const colors = chartColors(theme);
    return {
      animation: false,
      // four lines, named at their end: no legend to look up (M13b)
      tooltip: { trigger: "axis", ...tooltipStyle(colors), valueFormatter: (v: number | null) => (v === null ? "–" : `${fmtNumber(v, 1)} °C`) },
      grid: { left: 44, right: 96, top: 24, bottom: 28 }, // room for the line names
      xAxis: { type: "category", data: insights.daily.map((d) => dayLabel(d.day)), boundaryGap: false, ...axisStyle(colors), splitLine: { show: false } },
      yAxis: { type: "value", name: "°C", scale: true, ...axisStyle(colors) },
      series: TREND.map((t, i) => {
        const color = colors.series[i] ?? colors.neutral;
        return {
          name: t.name,
          type: "line",
          smooth: true,
          symbolSize: 7,
          lineStyle: { width: 2 },
          itemStyle: { color, borderColor: colors.tooltip, borderWidth: 2 },
          ...endLabel(colors, t.name),
          data: insights.daily.map((d) => d[t.key] ?? null),
          ...(t.limit
            ? {
                markLine: {
                  silent: true,
                  symbol: "none",
                  lineStyle: { color, type: "dashed", width: 1 },
                  label: { color: colors.text, fontSize: 11, position: "insideStartTop", formatter: `Grenze ${t.name} ${fmtNumber(insights.limits[t.limit])} °C` },
                  data: [{ yAxis: insights.limits[t.limit] }],
                },
              }
            : {}),
        };
      }),
    };
  }, [insights, theme]);
  return <Chart option={option} className="chart-trend" label="Tagesmittel der Temperaturen von Getriebeöl, Hauptlager, Generator und Außenluft mit Warngrenzen." />;
});

/** Share of assessable bins above the threshold per hour of day and day. */
export const AnomalyHeatmap = memo(function AnomalyHeatmap({ insights }: { insights: TurbineInsights }) {
  const [, theme] = useColors();
  const option = useMemo(() => {
    const colors = chartColors(theme);
    const days = insightDays(insights);
    return {
      animation: false,
      tooltip: {
        trigger: "item",
        ...tooltipStyle(colors),
        formatter: (p: { value: [number, number, number] }) =>
          `<strong>${dayLabel(days[p.value[1]] ?? "")} ${String(p.value[0]).padStart(2, "0")}:00 UTC</strong><br>${fmtNumber(p.value[2], 0)} % der Bins über der Schwelle`,
      },
      // legend on top, axis title at the bottom: the two never share space (M13)
      grid: { left: 48, right: 8, top: 34, bottom: 40 },
      xAxis: { type: "category", data: HOURS.map((h) => String(h)), name: "Stunde (UTC)", nameLocation: "middle", nameGap: 26, ...axisStyle(colors), axisLabel: { color: colors.text, interval: 2 }, splitLine: { show: false } },
      yAxis: { type: "category", data: days.map(dayLabel), inverse: true, ...axisStyle(colors), splitLine: { show: false } },
      visualMap: {
        type: "continuous",
        min: 0,
        max: 100,
        orient: "horizontal",
        right: 8,
        top: 0,
        itemHeight: 120,
        itemWidth: 10,
        text: ["100 %", "0 %"],
        textStyle: { color: colors.text },
        inRange: { color: [colors.diverging[1] ?? colors.grid, colors.diverging[2] ?? colors.red] },
      },
      series: [
        {
          name: "Unterleistung",
          type: "heatmap",
          data: heatCells(insights, days),
          itemStyle: { borderColor: colors.tooltip, borderWidth: 1, borderRadius: 2 },
        },
      ],
    };
  }, [insights, theme]);
  return <Chart option={option} className="chart-trend" label="Anteil der Bins mit Unterleistung je Stunde und Tag. Leere Zellen sind nicht bewertbar." />;
});

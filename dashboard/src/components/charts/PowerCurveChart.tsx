"use client";

import { memo, useMemo } from "react";

import { Chart } from "@/components/charts/Chart";
import { axisStyle, tooltipStyle } from "@/components/charts/style";
import type { FilterReason, PowerCurve } from "@/lib/api";
import { useConfig } from "@/lib/config";
import { fmtNumber, fmtPct, fmtTime, fmtUtc } from "@/lib/format";
import { FILTER_REASON } from "@/lib/labels";
import { chartColors, useTheme } from "@/lib/theme";

interface PointMeta {
  value: [number, number];
  time: string;
  expected: number;
  deviation?: number | null;
  reason?: FilterReason | null;
}

type Point = PowerCurve["points"][number];

/** Valid bins whose deviation exceeds the threshold: the ones the analyzer counts. */
export const isBelowTolerance = (p: Point, thresholdPct: number) =>
  p.is_valid && p.deviation_pct !== null && p.deviation_pct !== undefined && p.deviation_pct > thresholdPct;

function escapeHtml(text: string) {
  return text.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}

function pointTooltip(point: PointMeta) {
  const lines = [
    `<strong>${fmtTime(point.time)}</strong> <span style="opacity:.65">${fmtUtc(point.time)}</span>`,
    `Wind <b>${fmtNumber(point.value[0], 1)} m/s</b>`,
    `Ist <b>${fmtNumber(point.value[1])} kW</b> · Soll ${fmtNumber(point.expected)} kW`,
    point.reason
      ? `Nicht bewertet: ${escapeHtml(FILTER_REASON[point.reason])}`
      : `Abweichung <b>${fmtPct(point.deviation)}</b>`,
  ];
  return lines.join("<br>");
}

/** Rated power plus headroom, rounded up to a readable step. */
const powerAxisMax = (rated: number) => Math.ceil((rated * 1.1) / 250) * 250;

/**
 * About 1,150 scatter points per turbine: plain canvas scatter without animation stays
 * fluid and, unlike the large mode, keeps the per-point tooltip with the filter reason.
 * Memoized on the response object: SWR keeps its identity while the data is unchanged.
 * The legend is HTML above the chart (PowerCurveLegend), so it can carry counts.
 */
export const PowerCurveChart = memo(function PowerCurveChart({ curve }: { curve: PowerCurve }) {
  const { theme } = useTheme();
  const { deviationThresholdPct: band } = useConfig();

  const option = useMemo(() => {
    const colors = chartColors(theme);
    const axis = axisStyle(colors);
    const reference = curve.reference.map((p) => [p.wind_speed_ms, p.power_kw] as [number, number]);
    const lastWind = Math.max(25, ...curve.points.map((p) => Math.ceil(p.wind_speed_ms)));
    const lastReference = reference[reference.length - 1];
    if (lastReference && lastReference[0] < lastWind) reference.push([lastWind, lastReference[1]]);
    const lower = reference.map(([wind, power]) => [wind, power * (1 - band / 100)]);
    const gap = reference.map(([wind, power]) => [wind, (power * band) / 100]);
    const toPoint = (p: Point): PointMeta => ({
      value: [p.wind_speed_ms, p.active_power_kw],
      time: p.timestamp,
      expected: p.expected_power_kw,
      deviation: p.deviation_pct,
      reason: p.filter_reason,
    });
    const valid = curve.points.filter((p) => p.is_valid);
    const scatter = { type: "scatter", symbolSize: 5, emphasis: { scale: 1.8 } } as const;

    return {
      animation: false,
      grid: { left: 8, right: 12, top: 36, bottom: 30, containLabel: true },
      tooltip: { trigger: "item", ...tooltipStyle(colors), formatter: (p: { data: PointMeta }) => pointTooltip(p.data) },
      xAxis: {
        type: "value",
        name: "Windgeschwindigkeit [m/s]",
        nameLocation: "middle",
        nameGap: 30,
        min: 0,
        max: lastWind,
        interval: 5,
        ...axis,
        axisLine: { show: false },
        splitLine: { lineStyle: { color: colors.grid } },
      },
      yAxis: {
        type: "value",
        name: "Leistung [kW]",
        nameGap: 14,
        min: 0,
        max: powerAxisMax(curve.rated_power_kw),
        ...axis,
        nameTextStyle: { color: colors.text, align: "left", padding: [0, 0, 0, -36] },
        splitLine: { lineStyle: { color: colors.grid } },
      },
      series: [
        // tolerance corridor: transparent base up to the threshold, shaded gap up to the curve
        {
          name: "corridor-base",
          type: "line",
          data: lower,
          stack: "corridor",
          silent: true,
          symbol: "none",
          lineStyle: { width: 1.5, type: [5, 4], color: colors.text, opacity: 0.8 },
          tooltip: { show: false },
          z: 1,
        },
        {
          name: "corridor",
          type: "line",
          data: gap,
          stack: "corridor",
          silent: true,
          symbol: "none",
          lineStyle: { width: 0 },
          areaStyle: { color: colors.accent, opacity: theme === "dark" ? 0.1 : 0.07 },
          tooltip: { show: false },
          z: 1,
        },
        {
          name: "Soll-Kennlinie",
          type: "line",
          data: reference,
          silent: true,
          symbol: "none",
          z: 3,
          lineStyle: { color: colors.strong, width: 2 },
          tooltip: { show: false },
        },
        {
          ...scatter,
          name: "Nicht bewertet",
          symbol: "emptyCircle",
          z: 4,
          itemStyle: { color: colors.filtered, borderWidth: 1 },
          data: curve.points.filter((p) => !p.is_valid).map(toPoint),
        },
        {
          ...scatter,
          name: "Im Toleranzband",
          z: 5,
          itemStyle: { color: colors.points, opacity: 0.75 },
          data: valid.filter((p) => !isBelowTolerance(p, band)).map(toPoint),
        },
        {
          ...scatter,
          name: "Unter Toleranz",
          z: 6,
          itemStyle: { color: colors.below, opacity: 0.9 },
          data: valid.filter((p) => isBelowTolerance(p, band)).map(toPoint),
        },
      ],
    };
  }, [curve, theme, band]);

  const valid = curve.points.filter((p) => p.is_valid).length;
  return (
    <Chart
      option={option}
      className="chart-tall"
      exportId="power-curve"
      label={`Leistungskennlinie: ${valid} bewertete und ${curve.points.length - valid} nicht bewertete 10-Minuten-Werte gegen die Soll-Kennlinie mit Toleranzgrenze minus ${band} Prozent. Die Zahlen stehen auch neben dem Diagramm.`}
    />
  );
});

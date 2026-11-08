"use client";

import { memo, useMemo } from "react";

import { Chart } from "@/components/charts/Chart";
import type { FilterReason, PowerCurve } from "@/lib/api";
import { useConfig } from "@/lib/config";
import { fmtNumber, fmtPct, fmtTime, fmtUtc } from "@/lib/format";
import { FILTER_REASON } from "@/lib/labels";
import { chartColors, useTheme } from "@/lib/theme";

interface PointMeta {
  value: [number, number];
  time: string;
  deviation?: number | null;
  reason?: FilterReason | null;
}

function escapeHtml(text: string) {
  return text.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}

function pointTooltip(point: PointMeta) {
  const lines = [
    `<strong>${fmtTime(point.time)}</strong> <span style="opacity:.7">(${fmtUtc(point.time)})</span>`,
    `Wind ${fmtNumber(point.value[0], 1)} m/s · Ist ${fmtNumber(point.value[1])} kW`,
    point.reason
      ? `Gefiltert: ${escapeHtml(FILTER_REASON[point.reason])}`
      : `Abweichung ${fmtPct(point.deviation)}`,
  ];
  return lines.join("<br>");
}

/**
 * About 1,150 scatter points per turbine: plain canvas scatter without animation stays
 * fluid and, unlike the large mode, keeps the per-point tooltip with the filter reason.
 * Memoized on the response object: SWR keeps its identity while the data is unchanged.
 */
export const PowerCurveChart = memo(function PowerCurveChart({ curve }: { curve: PowerCurve }) {
  const { theme } = useTheme();
  const { deviationThresholdPct: band } = useConfig();

  const option = useMemo(() => {
    const colors = chartColors(theme);
    const reference = curve.reference.map((p) => [p.wind_speed_ms, p.power_kw]);
    const lastWind = Math.max(30, ...curve.points.map((p) => p.wind_speed_ms));
    const lastReference = reference[reference.length - 1];
    if (lastReference) reference.push([Math.ceil(lastWind), lastReference[1] ?? 0]);
    const lower = reference.map(([wind = 0, power = 0]) => [wind, power * (1 - band / 100)]);
    const width = reference.map(([wind = 0, power = 0]) => [wind, (power * 2 * band) / 100]);
    const toPoint = (p: PowerCurve["points"][number]): PointMeta => ({
      value: [p.wind_speed_ms, p.active_power_kw],
      time: p.timestamp,
      deviation: p.deviation_pct,
      reason: p.filter_reason,
    });
    return {
      animation: false,
      grid: { left: 58, right: 16, top: 16, bottom: 84 },
      legend: {
        bottom: 0,
        textStyle: { color: colors.text },
        data: ["Soll-Kennlinie", `Band ±${band} %`, "Ist (gültig)", "Gefiltert (nicht bewertet)"],
      },
      tooltip: {
        trigger: "item",
        backgroundColor: colors.tooltip,
        borderColor: colors.grid,
        textStyle: { color: colors.strong, fontSize: 12 },
        formatter: (params: { seriesType: string; data: PointMeta | number[]; seriesName: string }) =>
          params.seriesType === "scatter"
            ? pointTooltip(params.data as PointMeta)
            : params.seriesName,
      },
      xAxis: {
        type: "value",
        name: "Windgeschwindigkeit [m/s]",
        nameLocation: "middle",
        nameGap: 28,
        min: 0,
        nameTextStyle: { color: colors.text },
        axisLabel: { color: colors.text },
        splitLine: { lineStyle: { color: colors.grid, opacity: 0.5 } },
      },
      yAxis: {
        type: "value",
        name: "Leistung [kW]",
        nameTextStyle: { color: colors.text },
        min: 0,
        axisLabel: { color: colors.text },
        splitLine: { lineStyle: { color: colors.grid, opacity: 0.5 } },
      },
      series: [
        {
          name: "band-base",
          type: "line",
          data: lower,
          stack: "band",
          silent: true,
          symbol: "none",
          lineStyle: { width: 0 },
          tooltip: { show: false },
        },
        {
          name: `Band ±${band} %`,
          type: "line",
          data: width,
          stack: "band",
          silent: true,
          symbol: "none",
          lineStyle: { width: 0 },
          itemStyle: { color: colors.accent },
          areaStyle: { color: colors.accent, opacity: 0.16 },
          tooltip: { show: false },
        },
        {
          name: "Soll-Kennlinie",
          type: "line",
          data: reference,
          symbol: "none",
          z: 3,
          itemStyle: { color: colors.accent },
          lineStyle: { color: colors.accent, width: 3 },
          tooltip: { show: false },
        },
        {
          name: "Gefiltert (nicht bewertet)",
          type: "scatter",
          symbol: "diamond",
          symbolSize: 5,
          z: 4,
          itemStyle: { color: colors.filtered },
          data: curve.points.filter((p) => !p.is_valid).map(toPoint),
        },
        {
          name: "Ist (gültig)",
          type: "scatter",
          symbolSize: 5,
          z: 5,
          itemStyle: { color: colors.points, opacity: 0.8 },
          data: curve.points.filter((p) => p.is_valid).map(toPoint),
        },
      ],
    };
  }, [curve, theme, band]);

  const valid = curve.points.filter((p) => p.is_valid).length;
  return (
    <Chart
      option={option}
      className="chart-tall"
      label={`Leistungskennlinie: ${valid} gültige und ${curve.points.length - valid} gefilterte 10-Minuten-Werte gegen die Soll-Kennlinie mit Band plus minus ${band} Prozent. Die Zahlen stehen auch in der Kachel Bins.`}
    />
  );
});

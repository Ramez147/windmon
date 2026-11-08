// German number format and the app font for every chart. ECharts formats value-axis labels
// with English separators ("2,500"); this fills in a German formatter wherever a chart does
// not bring its own.
import type { EChartsCoreOption } from "echarts/core";

const german = new Intl.NumberFormat("de-DE", { maximumFractionDigits: 2 });
export const axisNumber = (value: number) => german.format(value);

type Axis = { type?: string; axisLabel?: { formatter?: unknown } & Record<string, unknown> } & Record<string, unknown>;

function localizeAxis(axis: unknown, defaultType: string): unknown {
  if (Array.isArray(axis)) return axis.map((a) => localizeAxis(a, defaultType));
  if (!axis || typeof axis !== "object") return axis;
  const typed = axis as Axis;
  if ((typed.type ?? defaultType) !== "value" || typed.axisLabel?.formatter) return axis;
  return { ...typed, axisLabel: { ...typed.axisLabel, formatter: axisNumber } };
}

export function localizeOption(option: EChartsCoreOption): EChartsCoreOption {
  const o = option as Record<string, unknown>;
  return {
    ...o,
    textStyle: { fontFamily: '"Inter Variable", system-ui, sans-serif', ...(o.textStyle as object | undefined) },
    ...("xAxis" in o ? { xAxis: localizeAxis(o.xAxis, "category") } : {}),
    ...("yAxis" in o ? { yAxis: localizeAxis(o.yAxis, "value") } : {}),
  };
}

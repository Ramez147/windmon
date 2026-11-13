// Shared ECharts styling (M10, quieter in M13b): one look for every chart. Axes recede (no
// ticks, hairline baseline, dashed grid), text uses the text tokens, one tooltip style.
import type { chartColors } from "@/lib/theme";

type Colors = ReturnType<typeof chartColors>;

const SMALL = 11; // --fs-xs
const BODY = 12; // --fs-sm

export const axisStyle = (colors: Colors) => ({
  nameTextStyle: { color: colors.text, fontSize: SMALL },
  axisLabel: { color: colors.text, fontSize: SMALL },
  axisTick: { show: false },
  axisLine: { lineStyle: { color: colors.grid } },
  splitLine: { lineStyle: { color: colors.grid, type: [3, 3] as number[] } },
});

export const tooltipStyle = (colors: Colors) => ({
  backgroundColor: colors.tooltip,
  borderColor: colors.grid,
  borderWidth: 1,
  padding: [8, 12],
  confine: true,
  textStyle: { color: colors.strong, fontSize: BODY },
  extraCssText: "border-radius: 8px; box-shadow: 0 8px 24px rgb(0 0 0 / 0.24);",
});

export const legendStyle = (colors: Colors) => ({
  textStyle: { color: colors.text, fontSize: BODY },
  icon: "roundRect",
  itemWidth: 12,
  itemHeight: 4,
  itemGap: 16,
});

/** Direct label at the end of a line (instead of a legend, for up to four series). */
export const endLabel = (colors: Colors, name: string) => ({
  endLabel: { show: true, formatter: name, color: colors.text, fontSize: SMALL, distance: 6 },
  labelLayout: { moveOverlap: "shiftY" as const },
});

/** Categorical colour of the n-th entity; beyond the palette everything is neutral (SPEC §8). */
export const seriesColor = (colors: Colors, index: number) => colors.series[index] ?? colors.neutral;

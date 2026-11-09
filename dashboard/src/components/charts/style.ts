// Shared ECharts styling for the M10 charts: recessive axes and grid, text in text tokens.
import type { chartColors } from "@/lib/theme";

type Colors = ReturnType<typeof chartColors>;

export const axisStyle = (colors: Colors) => ({
  nameTextStyle: { color: colors.text },
  axisLabel: { color: colors.text },
  axisLine: { lineStyle: { color: colors.grid } },
  splitLine: { lineStyle: { color: colors.grid, opacity: 0.5 } },
});

export const tooltipStyle = (colors: Colors) => ({
  backgroundColor: colors.tooltip,
  borderColor: colors.grid,
  textStyle: { color: colors.strong, fontSize: 12 },
});

export const legendStyle = (colors: Colors) => ({
  textStyle: { color: colors.text },
  itemWidth: 14,
  itemHeight: 8,
});

/** Categorical colour of the n-th entity; beyond the palette everything is neutral (SPEC §8). */
export const seriesColor = (colors: Colors, index: number) => colors.series[index] ?? colors.neutral;

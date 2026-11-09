// Pure helpers for the turbine cockpit (SPEC §8 page 8, M11).
import type { TimeCategory, TurbineInsights } from "./api";

export const TIME_CATEGORY_ORDER: TimeCategory[] = [
  "full_performance",
  "partial_performance",
  "out_of_environmental_spec",
  "curtailment",
  "planned_maintenance",
  "forced_outage",
  "other_stop",
];

export interface CategoryShare {
  category: TimeCategory;
  hours: number;
  pct: number;
}

/** Shares in % of all categorized hours, in the fixed category order (colour follows category). */
export function categoryShares(insights: TurbineInsights): CategoryShare[] {
  const total = insights.time_categories.reduce((sum, c) => sum + c.hours, 0);
  const byCategory = new Map(insights.time_categories.map((c) => [c.category, c.hours]));
  return TIME_CATEGORY_ORDER.filter((c) => byCategory.has(c)).map((category) => {
    const hours = byCategory.get(category) ?? 0;
    return { category, hours, pct: total ? (hours / total) * 100 : 0 };
  });
}

export interface TemperatureNow {
  key: "ambient" | "main_bearing" | "gearbox" | "generator";
  label: string;
  value: number | null;
  limit: number | null;
}

/** Latest temperatures with their warning limits (ambient has none). */
export function temperaturesNow(insights: TurbineInsights): TemperatureNow[] {
  const latest = insights.latest;
  const { limits } = insights;
  return [
    { key: "ambient", label: "Außen", value: latest?.ambient_temp_c ?? null, limit: null },
    { key: "main_bearing", label: "Hauptlager", value: latest?.main_bearing_temp_c ?? null, limit: limits.main_bearing_warn_c },
    { key: "gearbox", label: "Getriebeöl", value: latest?.gearbox_oil_temp_c ?? null, limit: limits.gearbox_oil_warn_c },
    { key: "generator", label: "Generator", value: latest?.generator_temp_c ?? null, limit: limits.generator_warn_c },
  ];
}

export const HOURS = Array.from({ length: 24 }, (_, h) => h);

/** Heatmap cells [hour, dayIndex, share]; hours without an assessable bin are left out. */
export function heatCells(insights: TurbineInsights, days: string[]): [number, number, number][] {
  const index = new Map(days.map((d, i) => [d, i]));
  const cells: [number, number, number][] = [];
  for (const cell of insights.heatmap) {
    const row = index.get(cell.day);
    if (row === undefined || cell.share_pct === null || cell.share_pct === undefined) continue;
    cells.push([cell.hour, row, cell.share_pct]);
  }
  return cells;
}

export const insightDays = (insights: TurbineInsights) => insights.daily.map((d) => d.day);

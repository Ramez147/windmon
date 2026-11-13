// Pure building blocks of the operator report (SPEC §8 page 9, M13): periods, splitting into
// API-sized ranges, merging the parts, event selection and the power curve bin table.
import type { EventSummary, LossCause, ParkDaily, PowerCurvePoint, TimeCategory, TurbineInsights } from "./api";

export type PeriodKey = "7d" | "month" | "last-month" | "last-quarter" | "custom";

export const PERIODS: { key: PeriodKey; label: string }[] = [
  { key: "7d", label: "Letzte 7 Tage" },
  { key: "month", label: "Laufender Monat" },
  { key: "last-month", label: "Letzter Monat" },
  { key: "last-quarter", label: "Letztes Quartal" },
  { key: "custom", label: "Benutzerdefiniert" },
];

/** Whole UTC days: `from` inclusive, `to` exclusive (ISO 8601). */
export interface Period {
  from: string;
  to: string;
}

const DAY = 86_400_000;
const utc = (y: number, m: number, d: number) => new Date(Date.UTC(y, m, d)).toISOString();

/** The range of a preset relative to `now`; custom days are "YYYY-MM-DD", both inclusive. */
export function periodRange(key: PeriodKey, now: number, custom?: { from: string; to: string }): Period | null {
  const today = new Date(now);
  const y = today.getUTCFullYear();
  const m = today.getUTCMonth();
  const d = today.getUTCDate();
  const tomorrow = utc(y, m, d + 1);
  switch (key) {
    case "7d":
      return { from: utc(y, m, d - 6), to: tomorrow };
    case "month":
      return { from: utc(y, m, 1), to: tomorrow };
    case "last-month":
      return { from: utc(y, m - 1, 1), to: utc(y, m, 1) };
    case "last-quarter": {
      const quarter = Math.floor(m / 3);
      return { from: utc(y, (quarter - 1) * 3, 1), to: utc(y, quarter * 3, 1) };
    }
    case "custom": {
      if (!custom || !/^\d{4}-\d{2}-\d{2}$/.test(custom.from) || !/^\d{4}-\d{2}-\d{2}$/.test(custom.to)) return null;
      const from = Date.parse(`${custom.from}T00:00:00Z`);
      const to = Date.parse(`${custom.to}T00:00:00Z`) + DAY;
      if (!Number.isFinite(from) || !Number.isFinite(to) || to <= from) return null;
      return { from: new Date(from).toISOString(), to: new Date(to).toISOString() };
    }
  }
}

export const periodDays = (period: Period) => Math.round((Date.parse(period.to) - Date.parse(period.from)) / DAY);

/** Consecutive pieces of at most `maxDays` days that together cover the period. */
export function splitRange(period: Period, maxDays: number): Period[] {
  const parts: Period[] = [];
  const end = Date.parse(period.to);
  const step = Math.max(1, Math.floor(maxDays)) * DAY;
  for (let start = Date.parse(period.from); start < end; start += step) {
    parts.push({ from: new Date(start).toISOString(), to: new Date(Math.min(start + step, end)).toISOString() });
  }
  return parts;
}

/** Joins the days of several /park/daily responses (same turbines, consecutive ranges). */
export function mergeParkDaily(parts: ParkDaily[]): ParkDaily | null {
  const first = parts[0];
  if (!first) return null;
  const turbines = new Map<string, ParkDaily["turbines"][number]>();
  for (const part of parts) {
    for (const turbine of part.turbines) {
      const known = turbines.get(turbine.turbine_id);
      if (known) known.days = [...known.days, ...turbine.days];
      else turbines.set(turbine.turbine_id, { ...turbine, days: [...turbine.days] });
    }
  }
  for (const turbine of turbines.values()) turbine.days.sort((a, b) => a.day.localeCompare(b.day));
  return { start: first.start, end: parts[parts.length - 1]!.end, turbines: [...turbines.values()] };
}

export interface InsightTotals {
  turbineId: string;
  name: string;
  hours: number;
  energyKwh: number;
  /** Time-weighted over the parts, as the API computes it per part. */
  availabilityPct: number | null;
  categories: Map<TimeCategory, number>;
  losses: Map<LossCause, number>;
}

/** Sums hours and kWh of several /insights responses of one turbine. */
export function sumInsights(parts: TurbineInsights[]): InsightTotals | null {
  const first = parts[0];
  if (!first) return null;
  const categories = new Map<TimeCategory, number>();
  const losses = new Map<LossCause, number>();
  let hours = 0;
  let availableHours = 0;
  let energyKwh = 0;
  for (const part of parts) {
    const partHours = part.time_categories.reduce((sum, c) => sum + c.hours, 0);
    hours += partHours;
    if (part.availability_pct !== null) availableHours += (part.availability_pct / 100) * partHours;
    energyKwh += part.energy_kwh;
    for (const c of part.time_categories) categories.set(c.category, (categories.get(c.category) ?? 0) + c.hours);
    for (const l of part.losses) losses.set(l.cause, (losses.get(l.cause) ?? 0) + l.kwh);
  }
  return {
    turbineId: first.turbine_id,
    name: first.name,
    hours,
    energyKwh,
    availabilityPct: hours ? (availableHours / hours) * 100 : null,
    categories,
    losses,
  };
}

/** Events that overlap the period (open events count up to now). */
export function eventsInPeriod(events: EventSummary[], period: Period, now: number): EventSummary[] {
  const from = Date.parse(period.from);
  const to = Date.parse(period.to);
  return events.filter((e) => Date.parse(e.start_time) < to && (e.end_time ? Date.parse(e.end_time) : now) >= from);
}

/** Largest deviation first; ties by the earlier start. */
export function topEvents(events: EventSummary[], count: number): EventSummary[] {
  return [...events]
    .sort((a, b) => b.deviation_pct - a.deviation_pct || a.start_time.localeCompare(b.start_time))
    .slice(0, count);
}

export interface CurveBin {
  /** Lower bound of the wind class in m/s; the class is [wind, wind + width). */
  wind: number;
  count: number;
  actualKw: number;
  expectedKw: number;
  /** (expected - actual) / expected in %; positive = less power than the curve. */
  deviationPct: number | null;
}

/** Method of bins over the assessed (valid) points only. */
export function curveBins(points: PowerCurvePoint[], width: number): CurveBin[] {
  const bins = new Map<number, { n: number; actual: number; expected: number }>();
  for (const p of points) {
    if (!p.is_valid) continue;
    const key = Math.floor(p.wind_speed_ms / width) * width;
    const bin = bins.get(key) ?? { n: 0, actual: 0, expected: 0 };
    bin.n += 1;
    bin.actual += p.active_power_kw;
    bin.expected += p.expected_power_kw;
    bins.set(key, bin);
  }
  return [...bins]
    .sort((a, b) => a[0] - b[0])
    .map(([wind, b]) => {
      const actualKw = b.actual / b.n;
      const expectedKw = b.expected / b.n;
      return {
        wind,
        count: b.n,
        actualKw,
        expectedKw,
        deviationPct: expectedKw > 0 ? ((expectedKw - actualKw) / expectedKw) * 100 : null,
      };
    });
}

/**
 * Small print-friendly SVG of a bin table: expected curve as a dark line, measured means as
 * dots. Pure string so it works in the preview, the print view and the HTML file of the ZIP.
 */
export function curveSvg(bins: CurveBin[], ratedKw: number, width: number, height: number, title: string): string {
  const pad = { l: 40, r: 8, t: 8, b: 22 };
  const maxWind = Math.max(1, ...bins.map((b) => b.wind + 1));
  const maxKw = Math.max(ratedKw, ...bins.map((b) => Math.max(b.actualKw, b.expectedKw))) * 1.05;
  const x = (wind: number) => pad.l + (wind / maxWind) * (width - pad.l - pad.r);
  const y = (kw: number) => height - pad.b - (kw / maxKw) * (height - pad.t - pad.b);
  const mid = (b: CurveBin) => b.wind + 0.5;
  const line = bins.map((b, i) => `${i ? "L" : "M"}${x(mid(b)).toFixed(1)},${y(b.expectedKw).toFixed(1)}`).join("");
  const dots = bins
    .map((b) => `<circle cx="${x(mid(b)).toFixed(1)}" cy="${y(b.actualKw).toFixed(1)}" r="2.6" fill="#1f6feb"/>`)
    .join("");
  const ticks = [0, 0.5, 1].map((f) => {
    const kw = ratedKw * f;
    return `<line x1="${pad.l}" x2="${width - pad.r}" y1="${y(kw).toFixed(1)}" y2="${y(kw).toFixed(1)}" stroke="#e2e7ee"/><text x="${pad.l - 4}" y="${(y(kw) + 3).toFixed(1)}" text-anchor="end">${Math.round(kw).toLocaleString("de-DE")}</text>`;
  });
  const windTicks = Array.from({ length: Math.floor(maxWind / 5) + 1 }, (_, i) => i * 5).map(
    (w) => `<text x="${x(w).toFixed(1)}" y="${height - 6}" text-anchor="middle">${w}</text>`,
  );
  const safeTitle = title.replace(/[<>&]/g, "");
  return (
    `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${width} ${height}" width="${width}" height="${height}" role="img" aria-label="${safeTitle}" font-family="Inter, Arial, sans-serif" font-size="9" fill="#586273">` +
    ticks.join("") +
    windTicks.join("") +
    `<path d="${line}" fill="none" stroke="#111827" stroke-width="1.5"/>` +
    dots +
    "</svg>"
  );
}

/** Mean deviation over days, weighted by the number of assessed bins of each day. */
export function meanDeviation(days: { mean_deviation_pct: number | null; valid_bins: number }[]): number | null {
  let sum = 0;
  let weight = 0;
  for (const day of days) {
    if (day.mean_deviation_pct === null || day.valid_bins <= 0) continue;
    sum += day.mean_deviation_pct * day.valid_bins;
    weight += day.valid_bins;
  }
  return weight ? sum / weight : null;
}

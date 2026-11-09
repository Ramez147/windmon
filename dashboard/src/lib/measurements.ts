// Pure helpers for the measurements page (SPEC §8 page 6, M10) and the park page (page 7).
import type { ParkDaily, TelemetryBin } from "./api";

/** Wind classes of the wind rose in m/s, lower bounds; the last one is open-ended. */
export const WIND_CLASSES = [0, 4, 8, 12, 16] as const;
export const SECTOR_COUNT = 12;
export const COMPASS = ["N", "NNO", "ONO", "O", "OSO", "SSO", "S", "SSW", "WSW", "W", "WNW", "NNW"];

export function windClassLabel(index: number): string {
  const low = WIND_CLASSES[index];
  const high = WIND_CLASSES[index + 1];
  return high === undefined ? `> ${low} m/s` : `${low}–${high} m/s`;
}

/** Sector index for a direction: sector 0 is centred on north (345°–15°). */
export function sectorOf(directionDeg: number): number {
  const width = 360 / SECTOR_COUNT;
  return Math.floor((((directionDeg + width / 2) % 360) + 360) % 360 / width) % SECTOR_COUNT;
}

function classOf(windMs: number): number {
  let index = 0;
  WIND_CLASSES.forEach((low, i) => {
    if (windMs >= low) index = i;
  });
  return index;
}

/**
 * Share of bins in % per wind class (outer) and sector (inner). Bins without a
 * direction are left out; `counted` says how many were used.
 */
export function windRose(bins: TelemetryBin[]): { shares: number[][]; counted: number } {
  const counts = WIND_CLASSES.map(() => Array<number>(SECTOR_COUNT).fill(0));
  let counted = 0;
  for (const bin of bins) {
    if (bin.wind_direction_deg === null || bin.wind_direction_deg === undefined) continue;
    const row = counts[classOf(bin.wind_speed_ms)];
    if (!row) continue;
    row[sectorOf(bin.wind_direction_deg)] = (row[sectorOf(bin.wind_direction_deg)] ?? 0) + 1;
    counted += 1;
  }
  const shares = counts.map((row) => row.map((n) => (counted ? (n / counted) * 100 : 0)));
  return { shares, counted };
}

export interface Quantity {
  key: keyof TelemetryBin;
  label: string;
  unit: string;
  digits: number;
}

export const QUANTITIES: Quantity[] = [
  { key: "wind_speed_ms", label: "Windgeschwindigkeit", unit: "m/s", digits: 1 },
  { key: "active_power_kw", label: "Leistung", unit: "kW", digits: 0 },
  { key: "deviation_pct", label: "Abweichung von der Kennlinie", unit: "%", digits: 1 },
  { key: "rotor_speed_rpm", label: "Rotordrehzahl", unit: "U/min", digits: 1 },
  { key: "pitch_angle_deg", label: "Pitch-Winkel", unit: "°", digits: 1 },
  { key: "yaw_error_deg", label: "Gierfehler", unit: "°", digits: 1 },
  { key: "generator_temp_c", label: "Generatortemperatur", unit: "°C", digits: 1 },
  { key: "ambient_temp_c", label: "Außentemperatur", unit: "°C", digits: 1 },
];

export interface QuantityStats {
  quantity: Quantity;
  count: number;
  min: number | null;
  mean: number | null;
  max: number | null;
}

/** Min / mean / max per quantity over the bins that carry a value. */
export function quantityStats(bins: TelemetryBin[]): QuantityStats[] {
  return QUANTITIES.map((quantity) => {
    const values = bins
      .map((bin) => bin[quantity.key])
      .filter((value): value is number => typeof value === "number");
    if (!values.length) return { quantity, count: 0, min: null, mean: null, max: null };
    return {
      quantity,
      count: values.length,
      min: Math.min(...values),
      mean: values.reduce((sum, v) => sum + v, 0) / values.length,
      max: Math.max(...values),
    };
  });
}

export interface TurbineTotals {
  id: string;
  name: string;
  energyKwh: number;
  expectedKwh: number;
  actualValidKwh: number;
  lostKwh: number;
  bins: number;
  operatingBins: number;
  availabilityPct: number | null;
  /** Lost energy relative to the expected energy of the valid bins. */
  lossPct: number | null;
}

export function turbineTotals(park: ParkDaily): TurbineTotals[] {
  return park.turbines.map((turbine) => {
    const sum = (pick: (day: ParkDaily["turbines"][number]["days"][number]) => number) =>
      turbine.days.reduce((total, day) => total + pick(day), 0);
    const bins = sum((d) => d.bins);
    const operatingBins = sum((d) => d.operating_bins);
    const expectedKwh = sum((d) => d.expected_kwh);
    const lostKwh = sum((d) => d.lost_kwh);
    return {
      id: turbine.turbine_id,
      name: turbine.name,
      energyKwh: sum((d) => d.energy_kwh),
      expectedKwh,
      actualValidKwh: sum((d) => d.actual_valid_kwh),
      lostKwh,
      bins,
      operatingBins,
      availabilityPct: bins ? (operatingBins / bins) * 100 : null,
      lossPct: expectedKwh > 0 ? (lostKwh / expectedKwh) * 100 : null,
    };
  });
}

export function parkTotals(totals: TurbineTotals[]) {
  const sum = (pick: (t: TurbineTotals) => number) => totals.reduce((s, t) => s + pick(t), 0);
  const bins = sum((t) => t.bins);
  const expected = sum((t) => t.expectedKwh);
  const lost = sum((t) => t.lostKwh);
  return {
    energyKwh: sum((t) => t.energyKwh),
    expectedKwh: expected,
    lostKwh: lost,
    lossPct: expected > 0 ? (lost / expected) * 100 : null,
    availabilityPct: bins ? (sum((t) => t.operatingBins) / bins) * 100 : null,
  };
}

/** Sorted list of all UTC days that occur in the response. */
export function parkDays(park: ParkDaily): string[] {
  return [...new Set(park.turbines.flatMap((t) => t.days.map((d) => d.day)))].sort();
}

/** Heatmap cells [dayIndex, turbineIndex, deviation]; days without a value are omitted. */
export function deviationCells(park: ParkDaily, days: string[]): [number, number, number][] {
  const cells: [number, number, number][] = [];
  park.turbines.forEach((turbine, row) => {
    for (const day of turbine.days) {
      if (day.mean_deviation_pct === null || day.mean_deviation_pct === undefined) continue;
      cells.push([days.indexOf(day.day), row, day.mean_deviation_pct]);
    }
  });
  return cells;
}

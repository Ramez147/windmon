import type { Turbine, TrafficLight } from "./api";

/** Newest sample time over all turbines ("Datenstand"). */
export function latestSample(turbines: Turbine[]): string | null {
  let latest: string | null = null;
  for (const turbine of turbines) {
    const value = turbine.latest_sample_at;
    if (value && (!latest || new Date(value) > new Date(latest))) latest = value;
  }
  return latest;
}

export function countByLight(turbines: Turbine[]): Record<TrafficLight, number> {
  const counts: Record<TrafficLight, number> = { green: 0, yellow: 0, red: 0, grey: 0 };
  for (const turbine of turbines) counts[turbine.traffic_light] += 1;
  return counts;
}

/** Mean of the current deviations, ignoring turbines without an assessable bin. */
export function meanDeviation(turbines: Turbine[]): number | null {
  const values = turbines
    .map((turbine) => turbine.current_deviation_pct)
    .filter((value): value is number => value !== null && value !== undefined);
  return values.length ? values.reduce((sum, value) => sum + value, 0) / values.length : null;
}

export function countOpenEvents(turbines: Turbine[]): number {
  return turbines.filter((turbine) => turbine.open_event).length;
}

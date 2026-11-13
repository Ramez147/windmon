// Column sets of the page exports (SPEC §8 "Exporte", M13). Headers name the unit; values stay
// raw numbers (the CSV writer sets the decimal comma), timestamps stay ISO 8601 UTC.
import type { EventDetail, EventSummary, PowerCurvePoint, TelemetryBin } from "./api";
import type { Column } from "./export";
import { FILTER_REASON, SEVERITY, STATUS } from "./labels";
import type { TurbineTotals } from "./measurements";

export const TELEMETRY_COLUMNS: Column<TelemetryBin>[] = [
  { header: "Zeitstempel (UTC)", value: (b) => b.timestamp },
  { header: "Wind [m/s]", value: (b) => b.wind_speed_ms },
  { header: "Windrichtung [°]", value: (b) => b.wind_direction_deg },
  { header: "Leistung [kW]", value: (b) => b.active_power_kw },
  { header: "Abweichung [%]", value: (b) => b.deviation_pct },
  { header: "Rotordrehzahl [U/min]", value: (b) => b.rotor_speed_rpm },
  { header: "Pitch-Winkel [°]", value: (b) => b.pitch_angle_deg },
  { header: "Gierfehler [°]", value: (b) => b.yaw_error_deg },
  { header: "Generator [°C]", value: (b) => b.generator_temp_c },
  { header: "Hauptlager [°C]", value: (b) => b.main_bearing_temp_c },
  { header: "Getriebeöl [°C]", value: (b) => b.gearbox_oil_temp_c },
  { header: "Außen [°C]", value: (b) => b.ambient_temp_c },
  { header: "Statusflag", value: (b) => b.status_flag },
  { header: "Messwerte im Bin", value: (b) => b.sample_count },
  { header: "Bewertet", value: (b) => b.is_valid },
  { header: "Filtergrund", value: (b) => (b.filter_reason ? FILTER_REASON[b.filter_reason] : null) },
];

export function powerCurveColumns(belowTolerance: (p: PowerCurvePoint) => boolean): Column<PowerCurvePoint>[] {
  return [
    { header: "Zeitstempel (UTC)", value: (p) => p.timestamp },
    { header: "Wind [m/s]", value: (p) => p.wind_speed_ms },
    { header: "Ist-Leistung [kW]", value: (p) => p.active_power_kw },
    { header: "Soll-Leistung [kW]", value: (p) => p.expected_power_kw },
    { header: "Abweichung [%]", value: (p) => p.deviation_pct },
    { header: "Bewertet", value: (p) => p.is_valid },
    { header: "Unter Toleranz", value: (p) => (p.is_valid ? belowTolerance(p) : null) },
    { header: "Filtergrund", value: (p) => (p.filter_reason ? FILTER_REASON[p.filter_reason] : null) },
  ];
}

export const TOTALS_COLUMNS: Column<TurbineTotals>[] = [
  { header: "Turbine", value: (t) => t.name },
  { header: "Energie [MWh]", value: (t) => round(t.energyKwh / 1000, 3) },
  { header: "Erwartet [MWh]", value: (t) => round(t.expectedKwh / 1000, 3) },
  { header: "Ist gültig [MWh]", value: (t) => round(t.actualValidKwh / 1000, 3) },
  { header: "Verlust [MWh]", value: (t) => round(t.lostKwh / 1000, 3) },
  { header: "Verlust [%]", value: (t) => (t.lossPct === null ? null : round(t.lossPct, 2)) },
  { header: "Verfügbarkeit [%]", value: (t) => (t.availabilityPct === null ? null : round(t.availabilityPct, 2)) },
  { header: "Bins", value: (t) => t.bins },
  { header: "Bins in Betrieb", value: (t) => t.operatingBins },
];

export interface DailyRow {
  turbine: string;
  day: string;
  bins: number;
  operating_bins: number;
  availability_pct: number;
  energy_kwh: number;
  expected_kwh: number;
  lost_kwh: number;
  mean_deviation_pct: number | null;
}

export const DAILY_COLUMNS: Column<DailyRow>[] = [
  { header: "Turbine", value: (d) => d.turbine },
  { header: "Tag (UTC)", value: (d) => d.day },
  { header: "Energie [MWh]", value: (d) => round(d.energy_kwh / 1000, 3) },
  { header: "Erwartet [MWh]", value: (d) => round(d.expected_kwh / 1000, 3) },
  { header: "Verlust [MWh]", value: (d) => round(d.lost_kwh / 1000, 3) },
  { header: "Mittlere Abweichung [%]", value: (d) => (d.mean_deviation_pct === null ? null : round(d.mean_deviation_pct, 2)) },
  { header: "Verfügbarkeit [%]", value: (d) => round(d.availability_pct, 2) },
  { header: "Bins", value: (d) => d.bins },
  { header: "Bins in Betrieb", value: (d) => d.operating_bins },
];

export type EventRow = EventSummary & { diagnoses?: EventDetail["diagnoses"] };

export const EVENT_COLUMNS: Column<EventRow>[] = [
  { header: "Turbine", value: (e) => e.turbine_name },
  { header: "Beginn (UTC)", value: (e) => e.start_time },
  { header: "Ende (UTC)", value: (e) => e.end_time },
  { header: "Status", value: (e) => STATUS[e.status] },
  { header: "Schwere", value: (e) => SEVERITY[e.severity] },
  { header: "Max. Abweichung [%]", value: (e) => round(e.deviation_pct, 2) },
  { header: "Unterbrechungen", value: (e) => e.reopen_count },
  { header: "Hauptursache", value: (e) => e.diagnoses?.[0]?.root_cause ?? null },
  { header: "Konfidenz [%]", value: (e) => (e.diagnoses?.[0] ? round(e.diagnoses[0].confidence_score * 100, 0) : null) },
  { header: "Event-ID", value: (e) => e.id },
];

export function round(value: number, digits: number): number {
  const factor = 10 ** digits;
  return Math.round(value * factor) / factor;
}

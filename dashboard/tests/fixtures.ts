// Shared API responses for unit tests and mocked browser tests.
import type {
  EventDetail,
  EventSummary,
  ParkDaily,
  PipelineStatus,
  PowerCurve,
  TelemetryBin,
  TelemetryPage,
  Turbine,
  TurbineInsights,
  TurbineList,
} from "../src/lib/api";

export const T1 = "00000000-0000-4000-8000-000000000001";
export const T2 = "00000000-0000-4000-8000-000000000002";
export const EVENT_ID = "11111111-1111-4111-8111-111111111111";

export const EVENT: EventSummary = {
  id: EVENT_ID,
  turbine_id: T2,
  turbine_name: "T2",
  start_time: "2026-10-31T16:10:00Z",
  end_time: null,
  status: "open",
  severity: "medium",
  deviation_pct: 21.7,
  reopen_count: 2,
};

const turbine = (
  id: string,
  name: string,
  light: Turbine["traffic_light"],
  event: EventSummary | null,
  position: [number, number] | null,
): Turbine => ({
  id,
  name,
  latitude: position?.[0] ?? null,
  longitude: position?.[1] ?? null,
  location: `Demo-Windpark (simuliert), Standort ${name.slice(1)}`,
  rated_power_kw: 2000,
  traffic_light: light,
  latest_sample_at: "2026-11-03T12:00:00Z",
  latest_received_at: "2026-11-03T12:00:05Z",
  latest_bin_at: "2026-11-03T11:50:00Z",
  current_deviation_pct: event ? 17.4 : 0.8,
  open_event: event,
});

export const TURBINES: TurbineList = {
  items: [
    turbine(T1, "T1", "green", null, [54.05, 8.95]),
    turbine(T2, "T2", "red", EVENT, [54.0512, 8.9569]),
    turbine("00000000-0000-4000-8000-000000000003", "T3", "green", null, [54.05, 8.9638]),
    // no position: listed below the map
    turbine("00000000-0000-4000-8000-000000000004", "T4", "green", null, null),
  ],
  backfill_running: false,
};

export const EVENT_DETAIL: EventDetail = {
  ...EVENT,
  diagnoses: [
    {
      root_cause: "Fehlausrichtung der Gondel (Yaw-Error)",
      confidence_score: 1,
      indicator_details: "Mittlerer Yaw-Fehler 20,0° (Schwelle 8°) über 3 Messintervalle.",
      created_at: "2026-11-03T12:00:10Z",
    },
  ],
};

export const EVENTS = { items: [EVENT], total: 1, limit: 500, offset: 0 };
export const NO_EVENTS = { items: [], total: 0, limit: 500, offset: 0 };

export const POWER_CURVE: PowerCurve = {
  turbine_id: T1,
  rated_power_kw: 2000,
  reference: [
    { wind_speed_ms: 3, power_kw: 25 },
    { wind_speed_ms: 8, power_kw: 910 },
    { wind_speed_ms: 12, power_kw: 2000 },
  ],
  points: [
    { timestamp: "2026-11-03T11:40:00Z", wind_speed_ms: 8.1, active_power_kw: 930, expected_power_kw: 944, is_valid: true, filter_reason: null, deviation_pct: 1.5 },
    { timestamp: "2026-11-03T11:50:00Z", wind_speed_ms: 27, active_power_kw: 0, expected_power_kw: 2000, is_valid: false, filter_reason: "storm", deviation_pct: null },
    { timestamp: "2026-11-03T12:00:00Z", wind_speed_ms: 2, active_power_kw: 0, expected_power_kw: 0, is_valid: false, filter_reason: "low_wind", deviation_pct: null },
  ],
  truncated: false,
};

export const TELEMETRY: TelemetryPage = { items: [], total: 0, limit: 2000, offset: 0 };

export const PIPELINE: PipelineStatus = {
  broker_available: true,
  broker_error: null,
  queue: { name: "telemetry.raw", messages: 12 },
  dead_letter_queue: { name: "telemetry.dlq", messages: 5565 },
  turbines: [
    { turbine_id: T1, name: "T1", latest_bin_at: "2026-11-03T11:50:00Z", latest_received_at: "2026-11-03T12:00:05Z" },
  ],
};

export const PIPELINE_NO_BROKER: PipelineStatus = {
  ...PIPELINE,
  broker_available: false,
  broker_error: "ConnectError: refused",
  queue: { name: "telemetry.raw", messages: null },
  dead_letter_queue: { name: "telemetry.dlq", messages: null },
};

export const bin = (overrides: Partial<TelemetryBin> = {}): TelemetryBin => ({
  timestamp: "2026-11-03T11:50:00Z",
  wind_speed_ms: 8,
  active_power_kw: 900,
  pitch_angle_deg: 0,
  generator_temp_c: 55,
  yaw_error_deg: 1,
  status_flag: "OPERATING",
  sample_count: 60,
  is_valid: true,
  filter_reason: null,
  deviation_pct: 1.5,
  wind_direction_deg: 240,
  rotor_speed_rpm: 12,
  ambient_temp_c: 9,
  ...overrides,
});

export const TELEMETRY_EXTRAS: TelemetryPage = {
  items: [
    bin({ timestamp: "2026-11-03T11:40:00Z", wind_speed_ms: 6 }),
    bin({ wind_speed_ms: 14, active_power_kw: 2000, is_valid: false, filter_reason: "storm", deviation_pct: null }),
  ],
  total: 2,
  limit: 2000,
  offset: 0,
};

const day = (date: string, energy: number, expected: number, lost: number, deviation: number | null) => ({
  day: date,
  bins: 144,
  operating_bins: 140,
  valid_bins: 130,
  availability_pct: (140 / 144) * 100,
  energy_kwh: energy,
  expected_kwh: expected,
  actual_valid_kwh: expected - lost,
  lost_kwh: lost,
  mean_deviation_pct: deviation,
});

export const PARK_DAILY: ParkDaily = {
  start: "2026-11-02T00:00:00Z",
  end: "2026-11-04T00:00:00Z",
  turbines: [
    { turbine_id: T1, name: "T1", rated_power_kw: 2000, days: [day("2026-11-02", 20000, 19000, 100, 0.5), day("2026-11-03", 22000, 21000, 200, 1)] },
    { turbine_id: T2, name: "T2", rated_power_kw: 2000, days: [day("2026-11-03", 15000, 20000, 4000, 20)] },
  ],
};

export const INSIGHTS: TurbineInsights = {
  turbine_id: T1,
  name: "T1",
  rated_power_kw: 2000,
  start: "2026-11-02T00:00:00Z",
  end: "2026-11-04T00:00:00Z",
  latest: {
    timestamp: "2026-11-03T11:50:00Z",
    wind_speed_ms: 9.2,
    active_power_kw: 1250,
    status_flag: "OPERATING",
    rotor_speed_rpm: 13.4,
    generator_temp_c: 62.1,
    main_bearing_temp_c: 38.5,
    gearbox_oil_temp_c: 71.3,
    ambient_temp_c: 11.2,
  },
  energy_kwh: 42000,
  availability_pct: 93.75,
  time_categories: [
    { category: "full_performance", hours: 36 },
    { category: "forced_outage", hours: 3 },
    { category: "out_of_environmental_spec", hours: 9 },
  ],
  losses: [
    { cause: "forced_outage", kwh: 2400 },
    { cause: "underperformance", kwh: 350 },
  ],
  daily: [
    {
      day: "2026-11-02",
      energy_kwh: 20000,
      underperformance_h: 0.5,
      generator_mean_c: 58,
      generator_max_c: 66,
      main_bearing_mean_c: 33,
      main_bearing_max_c: 40,
      gearbox_oil_mean_c: 55,
      gearbox_oil_max_c: 66,
      ambient_mean_c: 10,
    },
    {
      day: "2026-11-03",
      energy_kwh: 22000,
      underperformance_h: 1,
      generator_mean_c: 60,
      generator_max_c: 67,
      main_bearing_mean_c: 34,
      main_bearing_max_c: 41,
      gearbox_oil_mean_c: 58,
      gearbox_oil_max_c: 72,
      ambient_mean_c: 11,
    },
  ],
  heatmap: [
    { day: "2026-11-02", hour: 0, share_pct: 50, assessable_bins: 6 },
    { day: "2026-11-03", hour: 5, share_pct: null, assessable_bins: 0 },
    { day: "2026-11-03", hour: 6, share_pct: 0, assessable_bins: 6 },
  ],
  components: [
    { component: "blades", status: "ok", reason: "Rotorblätter: kein Befund in der Diagnose." },
    { component: "gearbox", status: "warning", reason: "Getriebe: Maximum 72,0 °C über der Warngrenze 70 °C." },
    { component: "yaw", status: "critical", reason: "Gierantrieb: Hauptursache des offenen Events." },
  ],
  limits: { deviation_threshold_pct: 12, generator_warn_c: 95, main_bearing_warn_c: 60, gearbox_oil_warn_c: 70 },
};

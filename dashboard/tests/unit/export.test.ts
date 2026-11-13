// @vitest-environment node
import { strFromU8, unzipSync } from "fflate";
import { describe, expect, it } from "vitest";

import { columnName, exportName, toCsv, toXlsx, toZip, utcDay, type Column } from "@/lib/export";
import { EVENT_COLUMNS, TELEMETRY_COLUMNS } from "@/lib/export-columns";
import {
  curveBins,
  curveSvg,
  eventsInPeriod,
  meanDeviation,
  mergeParkDaily,
  periodDays,
  periodRange,
  splitRange,
  sumInsights,
  topEvents,
} from "@/lib/report";

import { EVENTS, INSIGHTS, PARK_DAILY, POWER_CURVE, TELEMETRY_EXTRAS } from "../fixtures";

describe("CSV export", () => {
  const columns: Column<{ name: string; value: number | null; ok: boolean }>[] = [
    { header: "Name", value: (r) => r.name },
    { header: "Wert [kW]", value: (r) => r.value },
    { header: "OK", value: (r) => r.ok },
  ];

  it("writes Excel-friendly German CSV: BOM, semicolons, decimal comma, CRLF", () => {
    const text = toCsv([{ name: "T1", value: 1234.5, ok: true }], columns);
    expect(text.startsWith("﻿")).toBe(true);
    expect(text).toBe("﻿Name;Wert [kW];OK\r\nT1;1234,5;ja\r\n");
  });

  it("quotes cells with separators, quotes or line breaks and leaves empty values empty", () => {
    const text = toCsv([{ name: 'Nord-1; "neu"', value: null, ok: false }], columns);
    expect(text.split("\r\n")[1]).toBe('"Nord-1; ""neu""";;nein');
  });

  it("exports every 10-min bin with ISO timestamps and the German filter reason", () => {
    const text = toCsv(TELEMETRY_EXTRAS.items, TELEMETRY_COLUMNS);
    const lines = text.trim().split("\r\n");
    expect(lines).toHaveLength(TELEMETRY_EXTRAS.items.length + 1);
    expect(lines[0]).toContain("Zeitstempel (UTC);Wind [m/s]");
    expect(lines[1]).toContain(TELEMETRY_EXTRAS.items[0]!.timestamp);
    expect(text).toContain("Sturm-Schutzabschaltung");
  });

  it("puts the main cause of an event into its row", () => {
    const row = { ...EVENTS.items[0]!, diagnoses: [{ root_cause: "Pitch-Fehlstellung", confidence_score: 0.8, indicator_details: "", created_at: "" }] };
    const line = toCsv([row], EVENT_COLUMNS).split("\r\n")[1]!;
    expect(line).toContain("Pitch-Fehlstellung;80;");
  });
});

describe("file names", () => {
  it("builds windmon_<content>_<turbine>_<from>_<to>.<ext> with safe characters", () => {
    expect(exportName({ content: "Messwerte", turbine: "Nord 1/Ä", from: "2026-11-05T13:20:00Z", to: "2026-11-13T00:00:00Z", ext: "csv" })).toBe(
      "windmon_messwerte_nord-1-a_2026-11-05_2026-11-13.csv",
    );
    expect(exportName({ content: "park-vergleich", ext: "xlsx" })).toBe("windmon_park-vergleich.xlsx");
    expect(utcDay("2026-11-05T23:50:00+00:00")).toBe("2026-11-05");
  });
});

describe("XLSX and ZIP", () => {
  it("names spreadsheet columns like Excel", () => {
    expect([0, 25, 26, 27, 701, 702].map(columnName)).toEqual(["A", "Z", "AA", "AB", "ZZ", "AAA"]);
  });

  it("writes a workbook with one worksheet per sheet, numbers as numbers and escaped text", () => {
    const files = unzipSync(
      toXlsx([
        { name: "Turbinen", rows: [["Turbine", "Energie [MWh]"], ["T1 <&>", 12.5]] },
        { name: "Tageswerte", rows: [["Tag"]] },
      ]),
    );
    expect(Object.keys(files)).toEqual(
      expect.arrayContaining(["[Content_Types].xml", "xl/workbook.xml", "xl/worksheets/sheet1.xml", "xl/worksheets/sheet2.xml", "xl/styles.xml"]),
    );
    const workbook = strFromU8(files["xl/workbook.xml"]!);
    expect(workbook).toContain('name="Turbinen"');
    expect(workbook).toContain('name="Tageswerte"');
    const sheet = strFromU8(files["xl/worksheets/sheet1.xml"]!);
    expect(sheet).toContain('<c r="B2"><v>12.5</v></c>');
    expect(sheet).toContain("T1 &lt;&amp;&gt;");
    expect(sheet).toContain('<c r="A1" t="inlineStr" s="1">');
  });

  it("packs text and bytes into a ZIP", () => {
    const files = unzipSync(toZip({ "a.csv": "x;y", "b.bin": new Uint8Array([1, 2]) }));
    expect(strFromU8(files["a.csv"]!)).toBe("x;y");
    expect([...files["b.bin"]!]).toEqual([1, 2]);
  });
});

describe("report periods", () => {
  const now = Date.parse("2026-11-13T09:30:00Z");

  it("uses whole UTC days, `to` exclusive", () => {
    expect(periodRange("7d", now)).toEqual({ from: "2026-11-07T00:00:00.000Z", to: "2026-11-14T00:00:00.000Z" });
    expect(periodRange("month", now)).toEqual({ from: "2026-11-01T00:00:00.000Z", to: "2026-11-14T00:00:00.000Z" });
    expect(periodRange("last-month", now)).toEqual({ from: "2026-10-01T00:00:00.000Z", to: "2026-11-01T00:00:00.000Z" });
    expect(periodRange("last-quarter", now)).toEqual({ from: "2026-07-01T00:00:00.000Z", to: "2026-10-01T00:00:00.000Z" });
  });

  it("handles the year boundary for last month and last quarter", () => {
    const january = Date.parse("2027-01-10T00:00:00Z");
    expect(periodRange("last-month", january)?.from).toBe("2026-12-01T00:00:00.000Z");
    expect(periodRange("last-quarter", january)).toEqual({ from: "2026-10-01T00:00:00.000Z", to: "2027-01-01T00:00:00.000Z" });
  });

  it("accepts custom days inclusive and rejects invalid ones", () => {
    expect(periodRange("custom", now, { from: "2026-11-01", to: "2026-11-03" })).toEqual({
      from: "2026-11-01T00:00:00.000Z",
      to: "2026-11-04T00:00:00.000Z",
    });
    expect(periodRange("custom", now, { from: "2026-11-05", to: "2026-11-01" })).toBeNull();
    expect(periodRange("custom", now, { from: "", to: "2026-11-01" })).toBeNull();
  });

  it("splits a quarter into API-sized pieces without gaps", () => {
    const quarter = periodRange("last-quarter", now)!;
    const parts = splitRange(quarter, 31);
    expect(periodDays(quarter)).toBe(92);
    expect(parts).toHaveLength(3);
    expect(parts[0]!.from).toBe(quarter.from);
    expect(parts.at(-1)!.to).toBe(quarter.to);
    parts.slice(1).forEach((part, i) => expect(part.from).toBe(parts[i]!.to));
    expect(parts.map(periodDays)).toEqual([31, 31, 30]);
  });
});

describe("report aggregation", () => {
  it("merges park parts per turbine in day order", () => {
    const [first, second] = [PARK_DAILY, { ...PARK_DAILY, turbines: PARK_DAILY.turbines.map((t) => ({ ...t, days: t.days.map((d) => ({ ...d, day: "2026-12-01" })) })) }];
    const merged = mergeParkDaily([second, first])!;
    expect(merged.turbines).toHaveLength(PARK_DAILY.turbines.length);
    const days = merged.turbines[0]!.days.map((d) => d.day);
    expect(days).toEqual([...days].sort());
    expect(days).toHaveLength(PARK_DAILY.turbines[0]!.days.length * 2);
    expect(mergeParkDaily([])).toBeNull();
  });

  it("sums hours and kWh and weights the availability by time", () => {
    const half = { ...INSIGHTS, availability_pct: 50, time_categories: [{ category: "full_performance" as const, hours: 10 }], losses: [{ cause: "forced_outage" as const, kwh: 100 }], energy_kwh: 5 };
    const full = { ...INSIGHTS, availability_pct: 100, time_categories: [{ category: "full_performance" as const, hours: 30 }], losses: [{ cause: "forced_outage" as const, kwh: 50 }], energy_kwh: 7 };
    const total = sumInsights([half, full])!;
    expect(total.hours).toBe(40);
    expect(total.availabilityPct).toBeCloseTo(87.5);
    expect(total.categories.get("full_performance")).toBe(40);
    expect(total.losses.get("forced_outage")).toBe(150);
    expect(total.energyKwh).toBe(12);
  });

  it("weights the mean deviation by assessed bins and skips days without a value", () => {
    expect(meanDeviation([
      { mean_deviation_pct: 10, valid_bins: 1 },
      { mean_deviation_pct: 20, valid_bins: 3 },
      { mean_deviation_pct: null, valid_bins: 5 },
    ])).toBeCloseTo(17.5);
    expect(meanDeviation([])).toBeNull();
  });

  it("keeps events that overlap the period, open ones up to now, biggest deviation first", () => {
    const base = EVENTS.items[0]!;
    const events = [
      { ...base, id: "a", start_time: "2026-11-01T00:00:00Z", end_time: "2026-11-02T00:00:00Z", deviation_pct: 30 },
      { ...base, id: "b", start_time: "2026-10-20T00:00:00Z", end_time: "2026-11-03T00:00:00Z", deviation_pct: 15 },
      { ...base, id: "c", start_time: "2026-10-01T00:00:00Z", end_time: "2026-10-05T00:00:00Z", deviation_pct: 50 },
      { ...base, id: "d", start_time: "2026-11-05T00:00:00Z", end_time: null, deviation_pct: 20 },
    ];
    const period = { from: "2026-11-01T00:00:00.000Z", to: "2026-11-08T00:00:00.000Z" };
    const inside = eventsInPeriod(events, period, Date.parse("2026-11-07T00:00:00Z"));
    expect(inside.map((e) => e.id)).toEqual(["a", "b", "d"]);
    expect(topEvents(inside, 2).map((e) => e.id)).toEqual(["a", "d"]);
  });

  it("bins assessed points into wind classes with mean actual and expected power", () => {
    const point = POWER_CURVE.points[0]!;
    const bins = curveBins(
      [
        { ...point, is_valid: true, wind_speed_ms: 6.2, active_power_kw: 400, expected_power_kw: 500 },
        { ...point, is_valid: true, wind_speed_ms: 6.8, active_power_kw: 600, expected_power_kw: 500 },
        { ...point, is_valid: true, wind_speed_ms: 9.1, active_power_kw: 900, expected_power_kw: 1000 },
        { ...point, is_valid: false, wind_speed_ms: 6.5, active_power_kw: 0, expected_power_kw: 500 },
      ],
      1,
    );
    expect(bins).toEqual([
      { wind: 6, count: 2, actualKw: 500, expectedKw: 500, deviationPct: 0 },
      { wind: 9, count: 1, actualKw: 900, expectedKw: 1000, deviationPct: 10 },
    ]);
    const svg = curveSvg(bins, 2000, 320, 150, "Kennlinie <T1>");
    expect(svg.startsWith("<svg")).toBe(true);
    expect(svg).toContain('aria-label="Kennlinie T1"');
    expect(svg.match(/<circle/g)).toHaveLength(2);
  });
});

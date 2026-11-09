import { describe, expect, it } from "vitest";

import {
  deviationCells,
  parkDays,
  parkTotals,
  quantityStats,
  sectorOf,
  turbineTotals,
  windClassLabel,
  windRose,
} from "@/lib/measurements";

import { categoryShares, heatCells, insightDays, temperaturesNow } from "@/lib/insights";

import { bin, INSIGHTS, PARK_DAILY } from "../fixtures";

describe("wind rose", () => {
  it("centres sector 0 on north", () => {
    expect(sectorOf(0)).toBe(0);
    expect(sectorOf(14.9)).toBe(0);
    expect(sectorOf(15)).toBe(1);
    expect(sectorOf(345)).toBe(0);
    expect(sectorOf(344.9)).toBe(11);
    expect(sectorOf(240)).toBe(8);
  });

  it("bins shares in percent per class and sector, skipping missing directions", () => {
    const { shares, counted } = windRose([
      bin({ wind_speed_ms: 3, wind_direction_deg: 0 }),
      bin({ wind_speed_ms: 9, wind_direction_deg: 240 }),
      bin({ wind_speed_ms: 9, wind_direction_deg: 245 }),
      bin({ wind_speed_ms: 20, wind_direction_deg: 90 }),
      bin({ wind_direction_deg: null }),
    ]);
    expect(counted).toBe(4);
    expect(shares[0]?.[0]).toBe(25);
    expect(shares[2]?.[8]).toBe(50);
    expect(shares[4]?.[3]).toBe(25);
    expect(shares.flat().reduce((a, b) => a + b, 0)).toBeCloseTo(100);
  });

  it("is all zero without directions", () => {
    const { shares, counted } = windRose([bin({ wind_direction_deg: null })]);
    expect(counted).toBe(0);
    expect(shares.flat().every((v) => v === 0)).toBe(true);
  });

  it("labels classes, the last one open-ended", () => {
    expect(windClassLabel(0)).toBe("0–4 m/s");
    expect(windClassLabel(4)).toBe("> 16 m/s");
  });
});

describe("quantity stats", () => {
  it("computes min, mean and max and ignores missing values", () => {
    const stats = quantityStats([
      bin({ wind_speed_ms: 4, ambient_temp_c: null, deviation_pct: null }),
      bin({ wind_speed_ms: 10, ambient_temp_c: 6, deviation_pct: null }),
    ]);
    const wind = stats.find((s) => s.quantity.key === "wind_speed_ms");
    expect(wind).toMatchObject({ count: 2, min: 4, mean: 7, max: 10 });
    expect(stats.find((s) => s.quantity.key === "ambient_temp_c")).toMatchObject({ count: 1, mean: 6 });
    expect(stats.find((s) => s.quantity.key === "deviation_pct")).toMatchObject({ count: 0, mean: null });
  });
});

describe("park totals", () => {
  it("sums the days per turbine and over the park", () => {
    const totals = turbineTotals(PARK_DAILY);
    expect(totals[0]).toMatchObject({ name: "T1", energyKwh: 42000, expectedKwh: 40000, lostKwh: 300, bins: 288 });
    expect(totals[1]?.lossPct).toBeCloseTo(20);
    const park = parkTotals(totals);
    expect(park.energyKwh).toBe(57000);
    expect(park.lossPct).toBeCloseTo((4300 / 60000) * 100);
    expect(park.availabilityPct).toBeCloseTo((140 / 144) * 100);
  });

  it("returns no ratios without data", () => {
    const empty = { ...PARK_DAILY, turbines: [{ ...PARK_DAILY.turbines[0]!, days: [] }] };
    const totals = turbineTotals(empty);
    expect(totals[0]).toMatchObject({ availabilityPct: null, lossPct: null });
    expect(parkTotals(totals)).toMatchObject({ availabilityPct: null, lossPct: null });
  });

  it("builds heatmap cells on the sorted day axis", () => {
    const days = parkDays(PARK_DAILY);
    expect(days).toEqual(["2026-11-02", "2026-11-03"]);
    expect(deviationCells(PARK_DAILY, days)).toEqual([
      [0, 0, 0.5],
      [1, 0, 1],
      [1, 1, 20],
    ]);
  });
});

describe("cockpit helpers", () => {
  it("orders time categories fixed and computes shares", () => {
    const shares = categoryShares(INSIGHTS);
    expect(shares.map((s) => s.category)).toEqual(["full_performance", "out_of_environmental_spec", "forced_outage"]);
    expect(shares[0]?.pct).toBeCloseTo(75);
  });

  it("pairs the latest temperatures with their limits", () => {
    const temps = temperaturesNow(INSIGHTS);
    expect(temps.find((t) => t.key === "gearbox")).toMatchObject({ value: 71.3, limit: 70 });
    expect(temps.find((t) => t.key === "ambient")?.limit).toBeNull();
  });

  it("maps heatmap cells to hour and day index, skipping unassessable hours", () => {
    expect(heatCells(INSIGHTS, insightDays(INSIGHTS))).toEqual([
      [0, 0, 50],
      [6, 1, 0],
    ]);
  });
});

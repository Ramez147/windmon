import { describe, expect, it, vi } from "vitest";

import { ApiError, apiGet, query } from "@/lib/api";
import { fmtAge, fmtCoordinates, fmtNumber, fmtPct, fmtUtc } from "@/lib/format";
import { countByLight, countOpenEvents, latestSample, meanDeviation } from "@/lib/park";

import { TURBINES } from "../fixtures";

describe("api client", () => {
  it("calls the relative API path and returns JSON", async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response('{"status":"ok"}'));
    vi.stubGlobal("fetch", fetchMock);

    await expect(apiGet("/health", 1000)).resolves.toEqual({ status: "ok" });
    expect(fetchMock.mock.calls[0]?.[0]).toBe("/api/v1/health");
  });

  it("reports an unreachable backend in German", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("failed")));

    await expect(apiGet("/health", 1000)).rejects.toThrow("Das Backend ist nicht erreichbar.");
  });

  it("reports a timeout with the configured duration", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new DOMException("t", "TimeoutError")));

    await expect(apiGet("/health", 5000)).rejects.toThrow("innerhalb von 5 s");
  });

  it("maps HTTP errors and keeps the status", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response("", { status: 502 })));

    const error = await apiGet("/health", 1000).catch((e: ApiError) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect((error as ApiError).status).toBe(502);
    expect((error as ApiError).message).toContain("Fehler 502");
  });

  it("maps 404 to a not-found message", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response("", { status: 404 })));

    await expect(apiGet("/events/x", 1000)).rejects.toThrow("nicht gefunden");
  });

  it("builds query strings from defined values only", () => {
    expect(query({ a: "1", b: null, c: undefined, d: "", e: 5 })).toBe("?a=1&e=5");
    expect(query({ a: null })).toBe("");
  });
});

describe("formatting", () => {
  it("uses German numbers", () => {
    expect(fmtPct(17.68)).toBe("17,7 %");
    expect(fmtPct(null)).toBe("–");
    expect(fmtNumber(5565)).toBe("5.565");
  });

  it("formats coordinates with hemisphere", () => {
    expect(fmtCoordinates(54.05, 8.95)).toBe("54,05000° N, 8,95000° O");
    expect(fmtCoordinates(-33.9, -70.65)).toBe("33,90000° S, 70,65000° W");
  });

  it("shows UTC for tooltips", () => {
    expect(fmtUtc("2026-11-03T12:05:00Z")).toBe("03.11.2026, 12:05 UTC");
    expect(fmtUtc(null)).toBe("");
  });

  it("describes the age of a timestamp", () => {
    const now = Date.parse("2026-11-03T12:00:00Z");
    expect(fmtAge("2026-11-03T11:59:30Z", now)).toBe("vor 30 s");
    expect(fmtAge("2026-11-03T11:30:00Z", now)).toBe("vor 30 min");
    expect(fmtAge(null, now)).toBe("–");
  });
});

describe("park figures", () => {
  it("counts lights and open events and finds the newest sample", () => {
    expect(countByLight(TURBINES.items)).toEqual({ green: 3, yellow: 0, red: 1, grey: 0 });
    expect(countOpenEvents(TURBINES.items)).toBe(1);
    expect(latestSample(TURBINES.items)).toBe("2026-11-03T12:00:00Z");
  });

  it("averages deviations and ignores missing values", () => {
    expect(meanDeviation([])).toBeNull();
    const [first, second] = TURBINES.items;
    expect(meanDeviation([first!, { ...second!, current_deviation_pct: null }])).toBeCloseTo(0.8);
  });
});

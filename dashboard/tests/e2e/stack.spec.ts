// Against the running stack through the gateway: E2E_BASE_URL=http://gateway.
// Tests run in order in one worker; the first waits until the backfill is analysed.
import { expect, test, type APIRequestContext, type Page } from "@playwright/test";

import type { EventDetail, EventPage, PipelineStatus, TelemetryPage, TurbineList } from "../../src/lib/api";

import { signIn } from "./auth";

test.describe.configure({ mode: "serial" });

const SHOTS = "test-results/screenshots";
const PAGES = [
  { path: "/uebersicht", name: "uebersicht", heading: "Übersicht" },
  { path: "/power-curve", name: "power-curve", heading: "Power Curve" },
  { path: "/events", name: "events", heading: "Events & Diagnose" },
  { path: "/pipeline", name: "pipeline", heading: "Pipeline" },
];

const get = async <T>(request: APIRequestContext, path: string): Promise<T> =>
  (await (await request.get(`/api/v1${path}`)).json()) as T;

async function causesByTurbine(request: APIRequestContext) {
  const events = await get<EventPage>(request, "/events?limit=500");
  const causes: Record<string, string[]> = {};
  for (const event of events.items) {
    const detail = await get<EventDetail>(request, `/events/${event.id}`);
    (causes[event.turbine_name] ??= []).push(...detail.diagnoses.map((d) => d.root_cause));
  }
  return causes;
}

function trackConsole(page: Page): string[] {
  const problems: string[] = [];
  page.on("console", (message) => {
    if (message.type() === "error") problems.push(`${message.text()} ${message.location().url}`);
  });
  page.on("pageerror", (error) => problems.push(error.message));
  return problems;
}

test("the backfill is analysed and the scenarios are diagnosed", async ({ request }) => {
  test.setTimeout(20 * 60_000);
  await expect
    .poll(
      async () => {
        const turbines = await get<TurbineList>(request, "/turbines");
        if (turbines.backfill_running) return "backfill";
        const pipeline = await get<PipelineStatus>(request, "/pipeline/status");
        if (pipeline.queue.messages !== 0) return "queue";
        const causes = await causesByTurbine(request);
        return causes.T2?.some((c) => c.includes("Yaw")) &&
          causes.T3?.some((c) => c.includes("Verschmutzung")) &&
          causes.T4?.some((c) => c.includes("Pitch"))
          ? "ready"
          : "diagnosis";
      },
      { timeout: 19 * 60_000, intervals: [10_000] },
    )
    .toBe("ready");
});

test("(a) telemetry arrives", async ({ request }) => {
  const { items } = await get<TurbineList>(request, "/turbines");
  expect(items).toHaveLength(4);
  for (const turbine of items) {
    expect(turbine.latest_bin_at, turbine.name).toBeTruthy();
    expect(turbine.traffic_light, turbine.name).not.toBe("grey");
  }
});

test("(b) the dead letter queue is filled", async ({ request }) => {
  const pipeline = await get<PipelineStatus>(request, "/pipeline/status");
  expect(pipeline.broker_available).toBe(true);
  expect(pipeline.dead_letter_queue.messages ?? 0).toBeGreaterThan(0);
});

test("(c) T2 has a yaw event with diagnosis, T1 has no event", async ({ request }) => {
  const causes = await causesByTurbine(request);
  expect(causes.T2?.[0]).toBe("Fehlausrichtung der Gondel (Yaw-Error)");
  expect(causes.T1).toBeUndefined();
});

test("(d) the storm creates no event", async ({ request }) => {
  const { items } = await get<TurbineList>(request, "/turbines");
  const t1 = items.find((t) => t.name === "T1");
  const bins = await get<TelemetryPage>(request, `/turbines/${t1?.id}/telemetry?limit=5000`);
  const storm = bins.items.filter((b) => b.filter_reason === "storm").map((b) => Date.parse(b.timestamp));
  expect(storm.length).toBeGreaterThan(0);
  const [from, to] = [Math.min(...storm), Math.max(...storm)];

  const events = await get<EventPage>(request, "/events?limit=500");
  const during = events.items.filter((e) => {
    const start = Date.parse(e.start_time);
    return start >= from && start <= to;
  });
  expect(during).toEqual([]);
});

// every page below needs the shared demo sign-in (M14); the API calls above do not
test.beforeEach(async ({ page }) => {
  await signIn(page);
});

test("overview lists every turbine", async ({ page, request }) => {
  const turbines = await get<TurbineList>(request, "/turbines");
  await page.goto("/uebersicht");
  await expect(page.getByRole("region", { name: "Alle Turbinen" }).locator("tbody tr")).toHaveCount(turbines.items.length);
});

test("events page lists an event with diagnosis text", async ({ page }) => {
  await page.goto("/events");
  await page.locator("tbody a").first().click();
  await expect(page.getByText("Messwerte:").first()).toBeVisible();
  await expect(page.getByText("Was bedeutet das?").first()).toBeVisible();
});

for (const { path, name, heading } of PAGES) {
  for (const [label, viewport] of [
    ["desktop", { width: 1440, height: 1000 }],
    ["360", { width: 360, height: 800 }],
  ] as const) {
    test(`${heading} renders at ${label} without console errors`, async ({ page }) => {
      const problems = trackConsole(page);
      await page.setViewportSize(viewport);
      await page.goto(path);
      await expect(page.getByRole("heading", { level: 1, name: heading })).toBeVisible();
      await page.waitForTimeout(3_000); // charts are loaded on demand
      await expect(page.locator(".state-error")).toHaveCount(0);
      await page.screenshot({ path: `${SHOTS}/${name}-${label}.png`, fullPage: true });
      const overflow = await page.evaluate(
        () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
      );
      expect(overflow, "no horizontal page scroll").toBeLessThanOrEqual(0);
      expect(problems).toEqual([]);
    });
  }
}

test("event detail screenshot", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/events");
  await page.locator("tbody a").first().click();
  await expect(page.getByText("Was bedeutet das?").first()).toBeVisible();
  await page.waitForTimeout(2_000);
  await page.screenshot({ path: `${SHOTS}/event-detail-desktop.png`, fullPage: true });
});

// The four pages in a real browser with /api/v1 intercepted; needs only the built frontend.
import { expect, test, type Page } from "@playwright/test";

import { EVENT_DETAIL, EVENT_ID, EVENTS, NO_EVENTS, PIPELINE, POWER_CURVE, TELEMETRY, TURBINES } from "../fixtures";

import { LOGIN, signIn } from "./auth";

async function mockApi(page: Page, overrides: Record<string, unknown> = {}) {
  const routes: Record<string, unknown> = {
    "/health": { status: "ok" },
    "/turbines": TURBINES,
    [`/events/${EVENT_ID}`]: EVENT_DETAIL,
    "/events": EVENTS,
    "/pipeline/status": PIPELINE,
    ...overrides,
  };
  await page.route("**/api/v1/**", (route) => {
    const path = new URL(route.request().url()).pathname.replace("/api/v1", "");
    if (path.endsWith("/power-curve")) return route.fulfill({ json: POWER_CURVE });
    if (path.endsWith("/telemetry")) return route.fulfill({ json: TELEMETRY });
    const body = routes[path];
    return body ? route.fulfill({ json: body }) : route.fulfill({ status: 404, body: "" });
  });
}

function trackProblems(page: Page): string[] {
  const problems: string[] = [];
  page.on("pageerror", (error) => problems.push(error.message));
  page.on("console", (message) => {
    if (message.type() === "error" && !message.text().includes("Failed to load resource")) {
      problems.push(message.text());
    }
  });
  return problems;
}

test("landing page is public and shows the park's live state", async ({ page }) => {
  const problems = trackProblems(page);
  await mockApi(page);
  await page.goto("/");

  await expect(page.getByRole("heading", { level: 1, name: /Unterleistung erkennen/ })).toBeVisible();
  await expect(page.getByRole("region", { name: "Park jetzt" })).toContainText(`von ${TURBINES.items.length} normal`);
  await expect(page.getByRole("region", { name: /Abweichung von der Kennlinie/ }).locator("li")).toHaveCount(TURBINES.items.length);

  // sections below the hero: one small turbine per turbine, four diagnosis causes
  await page.getByRole("link", { name: "Park live" }).click();
  await expect(page.getByRole("list", { name: "Turbinen im Park" }).getByRole("listitem")).toHaveCount(TURBINES.items.length);
  await expect(page.locator(".lp-causes > li")).toHaveCount(4);
  await expect(page.getByRole("heading", { name: "Bereit für einen Blick in den Park?" })).toBeVisible();
  expect(problems).toEqual([]);
});

test("dashboard pages need the sign-in and return to the requested page", async ({ page }) => {
  await mockApi(page);
  await page.goto("/events");
  await expect(page).toHaveURL(/\/anmelden\?next=%2Fevents$/);

  await page.getByLabel("Benutzername").fill(LOGIN.user);
  await page.getByLabel("Passwort").fill(`${LOGIN.password}-falsch`);
  await page.getByRole("button", { name: "Anmelden" }).click();
  await expect(page.getByRole("alert").filter({ hasText: /\S/ })).toHaveText("Benutzername oder Passwort ist falsch.");

  await page.getByLabel("Passwort").fill(LOGIN.password);
  await page.getByRole("button", { name: "Anmelden" }).click();
  await expect(page).toHaveURL(/\/events$/);
  await expect(page.getByRole("heading", { level: 1, name: "Events & Diagnose" })).toBeVisible();

  await page.getByRole("button", { name: "Abmelden" }).click();
  await expect(page).toHaveURL(/\/$/);
  await page.goto("/uebersicht");
  await expect(page).toHaveURL(/\/anmelden/);
});

test.describe("signed in", () => {
  test.beforeEach(async ({ page }) => {
    await mockApi(page);
    await signIn(page);
  });

  test("overview answers which turbine needs attention", async ({ page }) => {
    const problems = trackProblems(page);
    await page.goto("/uebersicht");

    await expect(page.getByRole("heading", { name: /brauch(t|en) Aufmerksamkeit/ })).toBeVisible();
    await expect(page.getByRole("region", { name: "Alle Turbinen" }).locator("tbody tr")).toHaveCount(TURBINES.items.length);
    await expect(page.getByText("Fehlausrichtung der Gondel (Yaw-Error)")).toBeVisible();
    await expect(page.getByRole("status", { name: /verbunden/ })).toBeVisible();
    expect(problems).toEqual([]);
  });

  test("clicking a turbine opens its details through a stable URL", async ({ page }) => {
    await page.goto("/uebersicht");
    await page.getByRole("link", { name: /^T2:/ }).click();

    await expect(page).toHaveURL(/\?turbine=/);
    await expect(page.getByRole("region", { name: "Details T2" })).toBeVisible();
  });

  test("power curve keeps turbine and period in the URL", async ({ page }) => {
    const problems = trackProblems(page);
    await page.goto("/power-curve");

    await expect(page.locator("canvas").first()).toBeVisible();
    await page.getByLabel("Zeitraum").selectOption("3");
    await expect(page).toHaveURL(/range=3/);
    await page.reload();
    await expect(page.getByLabel("Zeitraum")).toHaveValue("3");
    expect(problems).toEqual([]);
  });

  test("events: filter in the URL and detail with a deep link", async ({ page }) => {
    await page.goto("/events");

    await page.getByRole("link", { name: "T2" }).click();
    await expect(page).toHaveURL(new RegExp(`/events/${EVENT_ID}$`));
    await expect(page.getByText("Was bedeutet das?")).toBeVisible();
    await expect(page.getByText(/Event wurde 2× kurz unterbrochen/)).toBeVisible();

    await page.goto("/events");
    await page.getByLabel("Status").selectOption("open");
    await expect(page).toHaveURL(/status=open/);
  });

  test("events: empty state", async ({ page }) => {
    await mockApi(page, { "/events": NO_EVENTS });
    await page.goto("/events");

    await expect(page.getByText("Keine Events für diese Auswahl.")).toBeVisible();
  });

  test("pipeline shows the data flow", async ({ page }) => {
    await page.goto("/pipeline");

    await expect(page.getByRole("list", { name: "Datenfluss von links nach rechts" })).toBeVisible();
    await expect(page.getByText("5.565")).toBeVisible();
  });

  test("a failing API shows the error, and the page recovers without a reload", async ({ page }) => {
    let down = true;
    await page.route("**/api/v1/pipeline/status", (route) =>
      down ? route.abort() : route.fulfill({ json: PIPELINE }),
    );
    await page.goto("/pipeline");

    await expect(page.getByText("Daten derzeit nicht verfügbar.")).toBeVisible();
    await expect(page.getByRole("button", { name: "Erneut versuchen" })).toBeVisible();

    down = false;
    await expect(page.getByText("5.565")).toBeVisible({ timeout: 30_000 });
    await expect(page.getByText("Daten derzeit nicht verfügbar.")).toHaveCount(0);
  });

  test("the theme switch is remembered in the browser", async ({ page }) => {
    await page.goto("/uebersicht");
    await page.getByRole("button", { name: "Helles Design aktivieren" }).click();
    await expect(page.locator("html")).toHaveAttribute("data-theme", "light");

    await page.reload();
    await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
  });

  test("usable at 360 px without horizontal page scroll", async ({ page }) => {
    await page.setViewportSize({ width: 360, height: 800 });
    for (const path of ["/", "/uebersicht", "/power-curve", "/events", "/pipeline"]) {
      await page.goto(path);
      await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
      const overflow = await page.evaluate(
        () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
      );
      expect(overflow, path).toBeLessThanOrEqual(0);
    }
  });
});

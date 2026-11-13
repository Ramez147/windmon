// Sign-in for the browser tests (M14): the dashboard pages need the shared demo account.
import { expect, type Page } from "@playwright/test";

export const LOGIN = {
  user: process.env.DASHBOARD_LOGIN_USER || "admin",
  password: process.env.DASHBOARD_LOGIN_PASSWORD || "admin",
};

export async function signIn(page: Page, next = "/uebersicht") {
  await page.goto(`/anmelden?next=${encodeURIComponent(next)}`);
  await page.getByLabel("Benutzername").fill(LOGIN.user);
  await page.getByLabel("Passwort").fill(LOGIN.password);
  await page.getByRole("button", { name: "Anmelden" }).click();
  await expect(page).toHaveURL(new RegExp(`${next.replace(/[?]/g, "\\?")}$`));
}

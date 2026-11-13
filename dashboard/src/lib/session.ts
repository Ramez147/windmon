// Demo sign-in in front of the dashboard (M14): one shared account from the environment
// (DASHBOARD_LOGIN_USER / DASHBOARD_LOGIN_PASSWORD). The cookie holds the user name plus an
// HMAC, so it cannot be forged without DASHBOARD_SESSION_SECRET. This only gates the UI; the
// API behind the gateway stays open (SPEC §8).
import { createHmac, randomBytes, timingSafeEqual } from "node:crypto";

export const SESSION_COOKIE = "windmon_session";

/** Where a signed-in user lands, and where /anmelden sends them by default. */
export const HOME = "/uebersicht";

// Without a configured secret: random per process, sessions end with a restart. Kept on
// globalThis because the proxy and the server actions are separate bundles in one process.
const holder = globalThis as { __windmonSessionSecret?: string };
const fallbackSecret = (holder.__windmonSessionSecret ??= randomBytes(32).toString("hex"));

export interface AuthEnv {
  user: string;
  password: string;
  secret: string;
}

export function authEnv(env: NodeJS.ProcessEnv = process.env): AuthEnv {
  return {
    user: env.DASHBOARD_LOGIN_USER || "admin",
    password: env.DASHBOARD_LOGIN_PASSWORD || "admin",
    secret: env.DASHBOARD_SESSION_SECRET || fallbackSecret,
  };
}

function same(a: string, b: string): boolean {
  const left = Buffer.from(a);
  const right = Buffer.from(b);
  return left.length === right.length && timingSafeEqual(left, right);
}

export function credentialsOk(user: string, password: string, auth: AuthEnv): boolean {
  // evaluate both, so the answer time does not tell which one was wrong
  const userOk = same(user, auth.user);
  const passwordOk = same(password, auth.password);
  return userOk && passwordOk;
}

const sign = (user: string, secret: string) => createHmac("sha256", secret).update(user).digest("hex");

export const sessionToken = (user: string, auth: AuthEnv) => `${encodeURIComponent(user)}.${sign(user, auth.secret)}`;

export function sessionValid(token: string | undefined, auth: AuthEnv): boolean {
  if (!token) return false;
  const dot = token.lastIndexOf(".");
  if (dot < 1) return false;
  let user: string;
  try {
    user = decodeURIComponent(token.slice(0, dot));
  } catch {
    return false;
  }
  return same(user, auth.user) && same(token.slice(dot + 1), sign(user, auth.secret));
}

/** Only same-site paths as redirect target ("/x", not "//host" or "https://…"). */
export function safeNext(value: unknown): string {
  return typeof value === "string" && value.startsWith("/") && !value.startsWith("//") && !value.startsWith("/\\")
    ? value
    : HOME;
}

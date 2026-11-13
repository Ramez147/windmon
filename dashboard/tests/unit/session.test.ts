// @vitest-environment node
import { describe, expect, it } from "vitest";

import { authEnv, credentialsOk, HOME, safeNext, sessionToken, sessionValid } from "@/lib/session";

const auth = { user: "admin", password: "admin", secret: "test-secret" };

describe("demo sign-in", () => {
  it("accepts exactly the configured account", () => {
    expect(credentialsOk("admin", "admin", auth)).toBe(true);
    expect(credentialsOk("admin", "Admin", auth)).toBe(false);
    expect(credentialsOk("root", "admin", auth)).toBe(false);
    expect(credentialsOk("", "", auth)).toBe(false);
  });

  it("reads the account from the environment, admin/admin when unset", () => {
    expect(authEnv({ DASHBOARD_LOGIN_USER: "leitwarte", DASHBOARD_LOGIN_PASSWORD: "x" } as unknown as NodeJS.ProcessEnv)).toMatchObject({
      user: "leitwarte",
      password: "x",
    });
    const defaults = authEnv({} as unknown as NodeJS.ProcessEnv);
    expect(defaults).toMatchObject({ user: "admin", password: "admin" });
    // without a configured secret every call in the process uses the same random one
    expect(defaults.secret).toHaveLength(64);
    expect(authEnv({} as unknown as NodeJS.ProcessEnv).secret).toBe(defaults.secret);
  });

  it("issues a session cookie that cannot be forged or reused with another secret", () => {
    const token = sessionToken("admin", auth);
    expect(sessionValid(token, auth)).toBe(true);
    expect(sessionValid(undefined, auth)).toBe(false);
    expect(sessionValid("admin", auth)).toBe(false);
    expect(sessionValid(`${token.slice(0, -1)}0`, auth)).toBe(false);
    expect(sessionValid(token, { ...auth, secret: "other" })).toBe(false);
    // a valid signature for another user name is no session either
    expect(sessionValid(sessionToken("gast", auth), auth)).toBe(false);
  });

  it("redirects only to paths on this site", () => {
    expect(safeNext("/cockpit?turbine=1")).toBe("/cockpit?turbine=1");
    expect(safeNext("//evil.example")).toBe(HOME);
    expect(safeNext("/\\evil.example")).toBe(HOME);
    expect(safeNext("https://evil.example")).toBe(HOME);
    expect(safeNext(undefined)).toBe(HOME);
    expect(safeNext(["/a", "/b"])).toBe(HOME);
  });
});

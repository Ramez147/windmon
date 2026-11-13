"use server";

import { cookies } from "next/headers";
import { redirect } from "next/navigation";

import { authEnv, credentialsOk, safeNext, SESSION_COOKIE, sessionToken } from "@/lib/session";

export interface SignInState {
  error: string | null;
  user: string;
}

const COOKIE = { httpOnly: true, sameSite: "lax", path: "/" } as const;

export async function signIn(_previous: SignInState, form: FormData): Promise<SignInState> {
  const user = String(form.get("user") ?? "").trim();
  const password = String(form.get("password") ?? "");
  const auth = authEnv();
  if (!user || !password) return { error: "Bitte Benutzername und Passwort eingeben.", user };
  if (!credentialsOk(user, password, auth)) return { error: "Benutzername oder Passwort ist falsch.", user };
  // session cookie: ends with the browser session
  (await cookies()).set(SESSION_COOKIE, sessionToken(user, auth), COOKIE);
  redirect(safeNext(form.get("next")));
}

export async function signOut(): Promise<void> {
  (await cookies()).delete(SESSION_COOKIE);
  redirect("/");
}

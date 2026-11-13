import "../landing.css";

import { Wind } from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";

import { SignInForm } from "@/components/landing/SignInForm";
import { authEnv, safeNext } from "@/lib/session";

export const metadata: Metadata = { title: "Anmelden · WindMon" };

export default async function SignInPage({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  const next = safeNext((await searchParams).next);
  const auth = authEnv();
  // the hint only while the shared demo account is unchanged
  const demo = auth.user === "admin" && auth.password === "admin";
  return (
    <div className="landing lp-signin">
      <main className="lp-signin-card">
        <Link href="/" className="lp-brand" aria-label="WindMon, Startseite">
          <Wind size={22} aria-hidden="true" /> WindMon
        </Link>
        <h1>Anmelden</h1>
        <p className="lp-signin-sub">Zum Dashboard des Windparks.</p>
        <SignInForm next={next} />
        {demo ? <p className="lp-signin-hint">Demo-Zugang: Benutzername und Passwort jeweils „admin“.</p> : null}
        <Link href="/" className="lp-back">Zurück zur Startseite</Link>
      </main>
    </div>
  );
}

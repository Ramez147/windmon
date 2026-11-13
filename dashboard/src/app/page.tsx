import "./landing.css";

import { ArrowRight, BellRing, FileText, Gauge, Microscope, Wind } from "lucide-react";
import type { Metadata } from "next";
import { cookies } from "next/headers";
import Link from "next/link";

import { LiveCards } from "@/components/landing/LiveCards";
import { TurbineArt } from "@/components/landing/TurbineArt";
import { authEnv, HOME, SESSION_COOKIE, sessionValid } from "@/lib/session";

export const metadata: Metadata = { title: "WindMon · Unterleistung erkennen, Ursachen verstehen" };

const FEATURES = [
  { icon: Gauge, title: "Echtzeit-Überwachung", text: "10-Minuten-Werte jeder Anlage gegen ihre Soll-Kennlinie." },
  { icon: Microscope, title: "Erklärbare Diagnose", text: "Regeln mit Konfidenz statt Blackbox: Yaw, Pitch, Temperatur, Verschmutzung." },
  { icon: FileText, title: "Berichte & Export", text: "Betriebsbericht als PDF, Daten als CSV, XLSX oder ZIP-Paket." },
];

const STEPS = [
  { title: "Messen", text: "Der Simulator liefert SCADA-Telemetrie; ungültige Werte landen in einer Fehler-Queue statt in der Auswertung." },
  { title: "Bewerten", text: "Gefilterte 10-Minuten-Bins werden mit der Soll-Kennlinie verglichen; anhaltende Unterleistung wird zum Event." },
  { title: "Erklären", text: "Die Diagnose nennt die wahrscheinlichste Ursache mit den Messwerten, die sie stützen, und einer Handlungsempfehlung." },
];

export default async function LandingPage() {
  const signedIn = sessionValid((await cookies()).get(SESSION_COOKIE)?.value, authEnv());
  const start = signedIn ? HOME : "/anmelden";

  return (
    <div className="landing">
      <div className="lp-frame">
        <header className="lp-nav">
          <Link href="/" className="lp-brand" aria-label="WindMon, Startseite">
            <Wind size={22} aria-hidden="true" /> WindMon
          </Link>
          <nav className="lp-links" aria-label="Seitenbereiche">
            <a href="#funktionen">Funktionen</a>
            <a href="#ablauf">So funktioniert es</a>
            <Link href={start}>Dashboard</Link>
          </nav>
          <div className="lp-actions">
            {signedIn ? null : (
              <Link href="/anmelden" className="lp-login">Anmelden</Link>
            )}
            <Link href={start} className="lp-pill">
              {signedIn ? "Zum Dashboard" : "Jetzt starten"} <ArrowRight size={16} aria-hidden="true" />
            </Link>
          </div>
        </header>

        <section className="lp-hero" aria-labelledby="lp-title">
          <TurbineArt />
          <div className="lp-shade" aria-hidden="true" />
          <div className="lp-copy">
            <p className="lp-overline">Erklärbares Monitoring für Windparks</p>
            <h1 id="lp-title" className="lp-title">
              Unterleistung erkennen.
              <span className="lp-gradient">Ursachen verstehen.</span>
            </h1>
            <p className="lp-lead">
              WindMon vergleicht jede Anlage laufend mit ihrer Soll-Kennlinie, meldet anhaltende Abweichungen und
              erklärt, woran es liegt.
            </p>
            <Link href={start} className="lp-cta">
              <span className="lp-cta-icon"><ArrowRight size={18} aria-hidden="true" /></span>
              {signedIn ? "Zum Dashboard" : "Dashboard öffnen"}
            </Link>
          </div>
          <div className="lp-cards">
            <LiveCards />
          </div>
          <ul className="lp-features" id="funktionen">
            {FEATURES.map(({ icon: Icon, title, text }) => (
              <li key={title}>
                <Icon size={20} aria-hidden="true" />
                <div>
                  <strong>{title}</strong>
                  <span>{text}</span>
                </div>
              </li>
            ))}
          </ul>
        </section>
      </div>

      <section className="lp-steps" id="ablauf" aria-labelledby="lp-steps-title">
        <h2 id="lp-steps-title">So funktioniert es</h2>
        <ol>
          {STEPS.map((step, i) => (
            <li key={step.title}>
              <span className="lp-step-no">{String(i + 1).padStart(2, "0")}</span>
              <strong>{step.title}</strong>
              <p>{step.text}</p>
            </li>
          ))}
        </ol>
        <p className="lp-note">
          <BellRing size={16} aria-hidden="true" /> Demo mit simulierten SCADA-Daten eines Windparks.
        </p>
      </section>
    </div>
  );
}

import "./landing.css";

import {
  Activity,
  ArrowRight,
  BarChart3,
  Fan,
  FileText,
  Gauge,
  Microscope,
  Siren,
  Waves,
  Wind,
} from "lucide-react";
import type { Metadata } from "next";
import { cookies } from "next/headers";
import Link from "next/link";

import { CauseIcon, CurveSketch, DataFlow } from "@/components/landing/Diagrams";
import { LiveCards } from "@/components/landing/LiveCards";
import { ParkStrip } from "@/components/landing/ParkStrip";
import { Reveal } from "@/components/landing/Reveal";
import { TurbineArt } from "@/components/landing/TurbineArt";
import { WindLines } from "@/components/landing/WindLines";
import { EXPLANATIONS } from "@/lib/labels";
import { authEnv, HOME, SESSION_COOKIE, sessionValid } from "@/lib/session";

export const metadata: Metadata = { title: "WindMon · Unterleistung erkennen, Ursachen verstehen" };

const HIGHLIGHTS = [
  { icon: Gauge, title: "Echtzeit-Überwachung", text: "10-Minuten-Werte jeder Anlage gegen ihre Soll-Kennlinie." },
  { icon: Microscope, title: "Erklärbare Diagnose", text: "Regeln mit Konfidenz statt Blackbox." },
  { icon: FileText, title: "Berichte & Export", text: "PDF, CSV, XLSX oder ZIP-Paket." },
];

// the four diagnosis rules (SPEC §6), texts shared with the event detail page
const CAUSES = [
  { kind: "yaw", title: "Fehlausrichtung der Gondel (Yaw-Error)" },
  { kind: "pitch", title: "Pitch-Fehlstellung" },
  { kind: "heat", title: "Generator-Überhitzung / Leistungsreduzierung" },
  { kind: "soiling", title: "Verschmutzung / Rotorblatt-Ineffizienz" },
] as const;

const PAGES = [
  { icon: Gauge, href: "/uebersicht", title: "Übersicht", text: "Welche Turbine braucht jetzt Aufmerksamkeit? Liste nach Dringlichkeit, Karte, alle Anlagen." },
  { icon: Fan, href: "/cockpit", title: "Anlagen-Cockpit", text: "Leistung, Temperaturen, Komponenten und Zeitanteile nach IEC 61400-26 einer Turbine." },
  { icon: Waves, href: "/measurements", title: "Messwerte", text: "Zeitreihen der 10-Minuten-Werte, Windrose und Kennwerte, als CSV oder JSON exportierbar." },
  { icon: BarChart3, href: "/park", title: "Park-Vergleich", text: "Energie, Verfügbarkeit und Abweichung aller Turbinen Tag für Tag nebeneinander." },
  { icon: Siren, href: "/events", title: "Events & Diagnose", text: "Unterleistungs-Phasen mit Ursache, Messwerten und empfohlener Prüfung." },
  { icon: Activity, href: "/pipeline", title: "Pipeline", text: "Datenfluss, Warteschlangen und Aktualität je Turbine auf einen Blick." },
];

const STACK = ["Next.js", "FastAPI", "PostgreSQL", "RabbitMQ", "Celery", "ECharts", "Leaflet", "Nginx", "Docker Compose"];

export default async function LandingPage() {
  const signedIn = sessionValid((await cookies()).get(SESSION_COOKIE)?.value, authEnv());
  const start = signedIn ? HOME : "/anmelden";
  const startLabel = signedIn ? "Zum Dashboard" : "Dashboard öffnen";

  return (
    <div className="landing">
      <div className="lp-frame">
        <header className="lp-nav">
          <Link href="/" className="lp-brand" aria-label="WindMon, Startseite">
            <Wind size={22} aria-hidden="true" /> WindMon
          </Link>
          <nav className="lp-links" aria-label="Seitenbereiche">
            <a href="#park">Park live</a>
            <a href="#ablauf">So funktioniert es</a>
            <a href="#ursachen">Diagnose</a>
            <a href="#funktionen">Funktionen</a>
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
          <WindLines />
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
              {startLabel}
            </Link>
          </div>
          <div className="lp-cards">
            <LiveCards />
          </div>
          <ul className="lp-features">
            {HIGHLIGHTS.map(({ icon: Icon, title, text }) => (
              <li key={title}>
                <Icon size={20} aria-hidden="true" />
                <div>
                  <strong>{title}</strong>
                  <span>{text}</span>
                </div>
              </li>
            ))}
          </ul>
          <a href="#park" className="lp-scroll" aria-label="Weiter nach unten">
            <span aria-hidden="true" />
          </a>
        </section>
      </div>

      <main className="lp-main">
        <Reveal as="section" className="lp-section" >
          <div id="park" className="lp-anchor" />
          <p className="lp-kicker">Park live</p>
          <h2>Jede Anlage, gerade jetzt</h2>
          <p className="lp-section-lead">
            Direkt aus der API: Status und aktuelle Abweichung von der Soll-Kennlinie. Eine Anlage ohne aktuelle Daten
            steht still.
          </p>
          <ParkStrip />
        </Reveal>

        <Reveal as="section" className="lp-section">
          <div id="ablauf" className="lp-anchor" />
          <p className="lp-kicker">So funktioniert es</p>
          <h2>Vom Windstoß zur Diagnose</h2>
          <p className="lp-section-lead">
            Jeder Messwert läuft durch dieselbe Kette. Ungültige Daten landen in einer Fehler-Queue statt in der
            Auswertung, damit kein Ausreißer einen Fehlalarm auslöst.
          </p>
          <DataFlow />
        </Reveal>

        <Reveal as="section" className="lp-section lp-split">
          <div>
            <p className="lp-kicker">Die Physik dahinter</p>
            <h2>Was die Kennlinie verrät</h2>
            <p className="lp-section-lead">
              Jede Anlage hat eine Soll-Kennlinie: wie viel Leistung sie bei welcher Windgeschwindigkeit liefern
              sollte. Liegen die gemessenen 10-Minuten-Werte über längere Zeit deutlich darunter, wird daraus ein
              Event.
            </p>
            <ul className="lp-checks">
              <li>Sturm, Schwachwind, Wartung und Störungen werden vorher herausgefiltert.</li>
              <li>Erst anhaltende Abweichung zählt, kurze Böen nicht.</li>
              <li>Schwere nach Höhe der Abweichung: niedrig, mittel, hoch.</li>
            </ul>
          </div>
          <CurveSketch />
        </Reveal>

        <Reveal as="section" className="lp-section">
          <div id="ursachen" className="lp-anchor" />
          <p className="lp-kicker">Erklärbare Diagnose</p>
          <h2>Vier typische Ursachen, klar begründet</h2>
          <p className="lp-section-lead">
            Regeln statt Blackbox: Jede Diagnose nennt die Messwerte, die sie stützen, eine Konfidenz und was vor Ort
            zu prüfen ist.
          </p>
          <ul className="lp-causes">
            {CAUSES.map(({ kind, title }) => (
              <li key={kind}>
                <CauseIcon kind={kind} />
                <strong>{title}</strong>
                <p>{EXPLANATIONS[title]?.meaning}</p>
                <p className="lp-cause-action">{EXPLANATIONS[title]?.action}</p>
              </li>
            ))}
          </ul>
        </Reveal>

        <Reveal as="section" className="lp-section">
          <div id="funktionen" className="lp-anchor" />
          <p className="lp-kicker">Funktionen</p>
          <h2>Alles für den Blick auf den Park</h2>
          <ul className="lp-pages">
            {PAGES.map(({ icon: Icon, href, title, text }) => (
              <li key={href}>
                <Link href={href}>
                  <Icon size={20} aria-hidden="true" />
                  <strong>{title}</strong>
                  <span>{text}</span>
                  <ArrowRight size={16} className="lp-pages-arrow" aria-hidden="true" />
                </Link>
              </li>
            ))}
          </ul>
        </Reveal>

        <Reveal as="section" className="lp-section lp-stack">
          <p className="lp-kicker">Technik</p>
          <ul>
            {STACK.map((name) => <li key={name}>{name}</li>)}
          </ul>
        </Reveal>

        <section className="lp-final" aria-labelledby="lp-final-title">
          <WindLines className="lp-wind-soft" />
          <h2 id="lp-final-title">Bereit für einen Blick in den Park?</h2>
          <p>Demo mit simulierten SCADA-Daten eines Windparks.</p>
          <Link href={start} className="lp-cta">
            <span className="lp-cta-icon"><ArrowRight size={18} aria-hidden="true" /></span>
            {startLabel}
          </Link>
        </section>
      </main>

      <footer className="lp-footer">
        <span><Wind size={16} aria-hidden="true" /> WindMon</span>
        <span>Erklärbares Underperformance-Monitoring · simulierte Daten</span>
      </footer>
    </div>
  );
}

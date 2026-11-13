"use client";

import { Activity, BarChart3, Fan, FileText, Gauge, LineChart, ListPlus, LogOut, Moon, Siren, Sun, Waves, Wind } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useSyncExternalStore, type ReactNode } from "react";

import { signOut } from "@/app/anmelden/actions";
import { DataAge } from "@/components/ui";
import { useHealth, useTurbines } from "@/lib/hooks";
import { latestSample } from "@/lib/park";
import { useTheme } from "@/lib/theme";

const NAV = [
  { href: "/uebersicht", label: "Übersicht", icon: Gauge },
  { href: "/power-curve", label: "Power Curve", icon: LineChart },
  { href: "/cockpit", label: "Anlagen-Cockpit", icon: Fan },
  { href: "/measurements", label: "Messwerte", icon: Waves },
  { href: "/park", label: "Park-Vergleich", icon: BarChart3 },
  { href: "/events", label: "Events & Diagnose", icon: Siren },
  { href: "/reports", label: "Berichte & Export", icon: FileText },
  { href: "/pipeline", label: "Pipeline", icon: Activity },
  { href: "/turbines", label: "Turbinen", icon: ListPlus },
];

function subscribeClock(onTick: () => void) {
  const timer = setInterval(onTick, 1_000);
  return () => clearInterval(timer);
}

const minuteNow = () => Math.floor(Date.now() / 60_000) * 60_000;

function Clock() {
  // null on the server: the local time is only known in the browser
  const minute = useSyncExternalStore<number | null>(subscribeClock, minuteNow, () => null);
  if (minute === null) return <span aria-hidden="true">&nbsp;</span>;
  const now = new Date(minute);
  return (
    <span>
      {now.toLocaleDateString("de-DE")}{" "}
      {now.toLocaleTimeString("de-DE", { hour: "2-digit", minute: "2-digit", hourCycle: "h23" })}
    </span>
  );
}

function Connection() {
  const { data, error, isLoading } = useHealth();
  const connected = Boolean(data) && !error;
  const text = isLoading && !data ? "prüfe …" : connected ? "verbunden" : "getrennt";
  return (
    <span className="conn" role="status" aria-label={`Verbindung zur API: ${text}`}>
      <span className={`dot ${connected ? "on" : isLoading ? "" : "off"}`} aria-hidden="true" />
      {text}
    </span>
  );
}

function DataFreshness() {
  const { data } = useTurbines();
  return <DataAge value={data ? latestSample(data.items) : null} label="Datenstand" />;
}

function ThemeToggle() {
  const { theme, toggle } = useTheme();
  const label = theme === "dark" ? "Helles Design aktivieren" : "Dunkles Design aktivieren";
  return (
    <button type="button" className="icon-btn" onClick={toggle} aria-label={label} title={label}>
      {theme === "dark" ? <Sun size={16} aria-hidden="true" /> : <Moon size={16} aria-hidden="true" />}
    </button>
  );
}

export function AppShell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  return (
    <div className="shell">
      <header className="topbar">
        <Link href="/uebersicht" className="brand" aria-label="WindMon, zur Übersicht">
          <span className="brand-mark" aria-hidden="true"><Wind size={17} /></span>
          WindMon
          <span className="brand-sub">Demo-Windpark · simulierte SCADA-Daten</span>
        </Link>
        <div className="topbar-right">
          <DataFreshness />
          <Connection />
          <Clock />
          <ThemeToggle />
          <form action={signOut}>
            <button type="submit" className="icon-btn" aria-label="Abmelden" title="Abmelden">
              <LogOut size={16} aria-hidden="true" />
            </button>
          </form>
        </div>
      </header>
      <nav className="sidenav" aria-label="Hauptnavigation">
        <ul>
          <li className="sidenav-label" aria-hidden="true">Monitoring</li>
          {NAV.map(({ href, label, icon: Icon }) => {
            const active = pathname.startsWith(href);
            return (
              <li key={href}>
                <Link href={href} aria-current={active ? "page" : undefined}>
                  <Icon size={16} aria-hidden="true" /> {label}
                </Link>
              </li>
            );
          })}
        </ul>
      </nav>
      <main className="content">{children}</main>
    </div>
  );
}

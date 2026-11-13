"use client";

import { AlertTriangle, OctagonAlert, WifiOff } from "lucide-react";
import { useSyncExternalStore, type ReactNode } from "react";

import type { Severity, TrafficLight } from "@/lib/api";
import { fmtAge, fmtTime, fmtUtc } from "@/lib/format";
import { LIGHT, SEVERITY } from "@/lib/labels";

export function Tile({
  title,
  className = "span-12",
  menu,
  children,
}: {
  title: string;
  className?: string;
  menu?: ReactNode;
  children: ReactNode;
}) {
  return (
    <section className={`tile ${className}`} aria-label={title}>
      <header className="tile-head">
        <h2 className="tile-title">{title}</h2>
        {menu}
      </header>
      <div className="tile-body">{children}</div>
    </section>
  );
}

/**
 * Sticky page bar (M13): title on the left, filters in the middle, actions (export) on the
 * right. No lead text: the page itself answers its question (M13b).
 */
export function PageHeader({
  title,
  actions,
  children,
}: {
  title: string;
  actions?: ReactNode;
  children?: ReactNode;
}) {
  return (
    <header className="page-bar">
      <h1 className="page-title">{title}</h1>
      {children ? <div className="page-bar-filters">{children}</div> : null}
      {actions ? <div className="page-bar-actions">{actions}</div> : null}
    </header>
  );
}

/** Compact select for the page bar. */
export function BarSelect({
  label,
  value,
  onChange,
  options,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  options: { value: string; label: string }[];
}) {
  return (
    <label className="bar-field">
      <span>{label}</span>
      <select value={value} onChange={(e) => onChange(e.target.value)}>
        {options.map((o) => (
          <option key={o.value} value={o.value}>
            {o.label}
          </option>
        ))}
      </select>
    </label>
  );
}

/** Number with its unit set smaller and muted right behind it. */
export function Num({ value, unit }: { value: ReactNode; unit?: string }) {
  return (
    <span className="num-value">
      {value}
      {unit ? <span className="unit">{unit}</span> : null}
    </span>
  );
}

export function Kpi({ value, unit, label }: { value: ReactNode; unit?: string; label: string }) {
  return (
    <div>
      <div className="kpi-value">
        <Num value={value} unit={unit} />
      </div>
      <div className="kpi-label">{label}</div>
    </div>
  );
}

export function TimeStamp({ value }: { value: string | null | undefined }) {
  if (!value) return <span>–</span>;
  return (
    <time dateTime={value} title={fmtUtc(value)}>
      {fmtTime(value)}
    </time>
  );
}

const LIGHT_ICON = {
  yellow: AlertTriangle,
  red: OctagonAlert,
  grey: WifiOff,
};

/**
 * Status word (M13b): only deviations get colour and an icon. "Normal" is plain neutral
 * text, "Offline" neutral with an icon; the detail as tooltip and for screen readers.
 */
export function LightBadge({ light }: { light: TrafficLight }) {
  if (light === "green") {
    return (
      <span className="status-word" title={LIGHT.green.detail}>
        <span>{LIGHT.green.label}</span>
        <span className="sr-only">: {LIGHT.green.detail}</span>
      </span>
    );
  }
  const Icon = LIGHT_ICON[light];
  return (
    <span className={`badge tone-${light}`} title={LIGHT[light].detail}>
      <Icon size={12} aria-hidden="true" /> <span>{LIGHT[light].label}</span>
      <span className="sr-only">: {LIGHT[light].detail}</span>
    </span>
  );
}

/**
 * Event severity in the same visual language: low = Warnung (yellow), else Kritisch (red).
 * A closed event needs no attention any more: same words, no colour (M13b).
 */
export function SeverityBadge({ severity, prefix = "", closed = false }: { severity: Severity; prefix?: string; closed?: boolean }) {
  if (closed) return <span className="status-word">{prefix}{SEVERITY[severity]}</span>;
  const light = severity === "low" ? "yellow" : "red";
  const Icon = LIGHT_ICON[light];
  return (
    <span className={`badge tone-${light}`}>
      <Icon size={12} aria-hidden="true" /> {prefix}
      {SEVERITY[severity]}
    </span>
  );
}

export function Skeleton({ height = 16, label = "Daten werden geladen" }: { height?: number; label?: string }) {
  return (
    <div role="status" aria-label={label}>
      <div className="skeleton" style={{ height }} />
    </div>
  );
}

export function ErrorState({ message, onRetry }: { message: string; onRetry: () => void }) {
  return (
    <div className="state state-error" role="alert">
      <div>
        <strong>Daten derzeit nicht verfügbar.</strong> {message}
      </div>
      <div>Die Seite versucht es automatisch weiter und erholt sich von selbst.</div>
      <button type="button" className="btn" onClick={onRetry}>
        Erneut versuchen
      </button>
    </div>
  );
}

export function EmptyState({ children }: { children: ReactNode }) {
  return <div className="state state-empty">{children}</div>;
}

function subscribeAgeClock(onTick: () => void) {
  const timer = setInterval(onTick, 15_000);
  return () => clearInterval(timer);
}

const ageNow = () => Math.floor(Date.now() / 15_000) * 15_000;

/** "Stand: vor 2 min" (M13b): age of the newest data, exact time as tooltip; ticks by itself. */
export function DataAge({ value, label = "Stand" }: { value: string | null | undefined; label?: string }) {
  // null on the server: the age depends on the browser's clock
  const now = useSyncExternalStore<number | null>(subscribeAgeClock, ageNow, () => null);
  return (
    <span className="data-age">
      {label}{" "}
      {value && now !== null ? (
        <time dateTime={value} title={`${fmtTime(value)} (${fmtUtc(value)})`}>
          {/* the clock ticks in 15 s steps: below a minute, seconds would only flicker */}
          {now - new Date(value).getTime() < 60_000 ? "vor < 1 min" : fmtAge(value, now)}
        </time>
      ) : (
        "–"
      )}
    </span>
  );
}

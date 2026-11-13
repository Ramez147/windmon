"use client";

import { AlertTriangle, CheckCircle2, Inbox, OctagonAlert, WifiOff } from "lucide-react";
import type { ReactNode } from "react";

import type { Severity, TrafficLight } from "@/lib/api";
import { fmtTime, fmtUtc } from "@/lib/format";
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
 * right. The lead text scrolls away with the page; the bar stays.
 */
export function PageHeader({
  title,
  lead,
  actions,
  children,
}: {
  title: string;
  lead?: ReactNode;
  actions?: ReactNode;
  children?: ReactNode;
}) {
  return (
    <>
      <header className="page-bar">
        <h1 className="page-title">{title}</h1>
        {children ? <div className="page-bar-filters">{children}</div> : null}
        {actions ? <div className="page-bar-actions">{actions}</div> : null}
      </header>
      {lead ? <p className="page-lead">{lead}</p> : null}
    </>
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
  green: CheckCircle2,
  yellow: AlertTriangle,
  red: OctagonAlert,
  grey: WifiOff,
};

/** Traffic light: colour plus icon plus word, never colour alone; the detail as tooltip. */
export function LightBadge({ light }: { light: TrafficLight }) {
  const Icon = LIGHT_ICON[light];
  return (
    <span className={`badge tone-${light}`} title={LIGHT[light].detail}>
      <Icon size={13} aria-hidden="true" /> {LIGHT[light].label}
      <span className="sr-only">: {LIGHT[light].detail}</span>
    </span>
  );
}

/** Event severity in the same visual language: low = Warnung (yellow), else Kritisch (red). */
export function SeverityBadge({ severity, prefix = "" }: { severity: Severity; prefix?: string }) {
  const light = severity === "low" ? "yellow" : "red";
  const Icon = LIGHT_ICON[light];
  return (
    <span className={`badge tone-${light}`}>
      <Icon size={13} aria-hidden="true" /> {prefix}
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
  return (
    <div className="state">
      <Inbox size={20} aria-hidden="true" />
      <div>{children}</div>
    </div>
  );
}

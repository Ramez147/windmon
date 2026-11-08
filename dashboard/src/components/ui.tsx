"use client";

import { AlertTriangle, CheckCircle2, CircleHelp, Inbox, OctagonAlert } from "lucide-react";
import type { ReactNode } from "react";

import type { TrafficLight } from "@/lib/api";
import { fmtTime, fmtUtc } from "@/lib/format";
import { LIGHT } from "@/lib/labels";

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

export function Kpi({ value, unit, label }: { value: ReactNode; unit?: string; label: string }) {
  return (
    <div>
      <div className="kpi-value">
        {value}
        {unit ? <span className="kpi-unit">{unit}</span> : null}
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
  grey: CircleHelp,
};

/** Traffic light: colour plus icon plus text, never colour alone. */
export function LightBadge({ light }: { light: TrafficLight }) {
  const Icon = LIGHT_ICON[light];
  return (
    <span className={`badge tone-${light}`}>
      <Icon size={13} aria-hidden="true" /> {LIGHT[light].label}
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

"use client";

import type { ComponentStatus, TurbineInsights } from "@/lib/api";
import { COMPONENT, COMPONENT_STATUS } from "@/lib/labels";

/** Node positions in the schematic (viewBox 360 × 210). */
const NODES: Record<string, { x: number; y: number; dx: number; dy: number }> = {
  blades: { x: 34, y: 34, dx: 14, dy: -2 },
  pitch: { x: 62, y: 96, dx: 0, dy: 30 },
  main_bearing: { x: 128, y: 96, dx: 0, dy: -20 },
  gearbox: { x: 196, y: 96, dx: 0, dy: -20 },
  generator: { x: 268, y: 96, dx: 0, dy: -20 },
  yaw: { x: 200, y: 150, dx: 22, dy: 4 },
};

const SYMBOL: Record<ComponentStatus, string> = { ok: "✓", warning: "!", critical: "×", unknown: "?" };

/**
 * Schematic nacelle with one marker per component. State is shown by colour, symbol and
 * the list below, never by colour alone.
 */
export function NacelleView({ insights }: { insights: TurbineInsights }) {
  const byKey = new Map(insights.components.map((c) => [c.component, c]));
  const counts = insights.components.reduce<Record<string, number>>((acc, c) => {
    acc[c.status] = (acc[c.status] ?? 0) + 1;
    return acc;
  }, {});
  const summary = Object.entries(counts)
    .map(([status, n]) => `${n} × ${COMPONENT_STATUS[status as ComponentStatus]}`)
    .join(", ");

  return (
    <div className="nacelle">
      <svg viewBox="0 0 360 210" role="img" aria-label={`Komponenten-Schema der Gondel: ${summary}. Details in der Liste darunter.`}>
        <g className="nacelle-frame">
          {/* tower */}
          <path d="M188 150 L176 208 M212 150 L224 208" />
          <ellipse cx="200" cy="150" rx="34" ry="7" />
          {/* nacelle housing */}
          <rect x="96" y="70" width="210" height="58" rx="14" />
          {/* drivetrain */}
          <line x1="62" y1="96" x2="268" y2="96" className="shaft" />
          <rect x="176" y="80" width="40" height="32" rx="5" />
          <rect x="246" y="78" width="44" height="36" rx="6" />
          <circle cx="128" cy="96" r="10" />
          {/* hub and blades */}
          <circle cx="62" cy="96" r="14" />
          <path d="M62 82 L34 14 M50 104 L10 160 M74 104 L100 180" className="blade" />
        </g>
        {Object.entries(NODES).map(([key, pos]) => {
          const component = byKey.get(key);
          const status = component?.status ?? "unknown";
          return (
            <g key={key} className={`node node-${status}`}>
              <circle cx={pos.x} cy={pos.y} r="9" />
              <text x={pos.x} y={pos.y + 4} textAnchor="middle" className="node-symbol">
                {SYMBOL[status]}
              </text>
              <text x={pos.x + pos.dx} y={pos.y + pos.dy} textAnchor={pos.dx > 0 ? "start" : "middle"} className="node-label">
                {COMPONENT[key] ?? key}
              </text>
            </g>
          );
        })}
      </svg>
      <ul className="component-list">
        {insights.components.map((c) => (
          <li key={c.component} className={`component-${c.status}`}>
            <span className="component-badge" aria-hidden="true">{SYMBOL[c.status]}</span>
            <span>
              <strong>{COMPONENT[c.component] ?? c.component}</strong> · {COMPONENT_STATUS[c.status]}
              <span className="component-reason">{c.reason}</span>
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}

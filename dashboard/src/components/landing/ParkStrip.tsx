"use client";

import type { CSSProperties } from "react";

import type { Turbine } from "@/lib/api";
import { fmtPct } from "@/lib/format";
import { useTurbines } from "@/lib/hooks";
import { LIGHT } from "@/lib/labels";

/** A small turbine; the rotor turns unless the turbine is offline (no current data). */
function MiniTurbine({ turbine, index }: { turbine: Turbine; index: number }) {
  const offline = turbine.traffic_light === "grey";
  // a slightly different pace per turbine so the row does not move in lockstep (decoration only)
  const style = { "--spin": `${6 + (index % 3) * 1.4}s` } as CSSProperties;
  const blade = "M0,0 C 4,-8 4,-40 1.5,-78 L -0.5,-78 C -3,-42 -3,-10 -3,-1 Z";
  return (
    <li className={`lp-mini tone-${turbine.traffic_light}`} style={style}>
      <svg viewBox="-90 -100 180 260" aria-hidden="true">
        <path d="M-4,0 L4,0 L8,150 L-8,150 Z" className="lp-mini-tower" />
        <g className={offline ? "lp-mini-rotor is-still" : "lp-mini-rotor"}>
          <path d={blade} />
          <path d={blade} transform="rotate(120)" />
          <path d={blade} transform="rotate(240)" />
        </g>
        <circle r="7" className="lp-mini-hub" />
      </svg>
      <strong>{turbine.name}</strong>
      <span className="lp-mini-status">{LIGHT[turbine.traffic_light].label}</span>
      <span className="lp-mini-dev">{fmtPct(turbine.current_deviation_pct)} Abweichung</span>
    </li>
  );
}

/** Every turbine of the park, live from the open API (M14b). */
export function ParkStrip() {
  const { data, error } = useTurbines();
  if (error && !data) return <p className="lp-muted-note">Live-Daten derzeit nicht erreichbar.</p>;
  if (!data) return <p className="lp-muted-note" role="status">Live-Daten werden geladen …</p>;
  return (
    <ul className="lp-park" aria-label="Turbinen im Park">
      {data.items.map((turbine, i) => (
        <MiniTurbine key={turbine.id} turbine={turbine} index={i} />
      ))}
    </ul>
  );
}

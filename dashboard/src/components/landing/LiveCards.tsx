"use client";

import { useConfig } from "@/lib/config";
import { fmtNumber, fmtPct } from "@/lib/format";
import { useTurbines } from "@/lib/hooks";
import { countByLight } from "@/lib/park";

/** Share ring: normal turbines out of all, drawn as one arc. */
function Ring({ share }: { share: number }) {
  const r = 26;
  const length = 2 * Math.PI * r;
  return (
    <svg className="lp-ring" viewBox="0 0 64 64" aria-hidden="true">
      <defs>
        <linearGradient id="lp-ring-grad" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#4f9dff" />
          <stop offset="1" stopColor="#3ee0b0" />
        </linearGradient>
      </defs>
      <circle cx="32" cy="32" r={r} fill="none" stroke="rgb(255 255 255 / 0.1)" strokeWidth="6" />
      <circle
        cx="32"
        cy="32"
        r={r}
        fill="none"
        stroke="url(#lp-ring-grad)"
        strokeWidth="6"
        strokeLinecap="round"
        strokeDasharray={`${length * share} ${length}`}
        transform="rotate(-90 32 32)"
      />
    </svg>
  );
}

/**
 * Two glass cards over the hero with the park's real state from the open API: share of
 * turbines in normal operation and the current deviation per turbine (M14). No made-up values.
 */
export function LiveCards() {
  const { data, error } = useTurbines();
  const { deviationThresholdPct } = useConfig();

  if (error && !data) {
    return (
      <div className="lp-card lp-card-status" role="status">
        Live-Daten derzeit nicht erreichbar.
      </div>
    );
  }
  if (!data) {
    return <div className="lp-card lp-card-status" role="status" aria-label="Live-Daten werden geladen" />;
  }
  const turbines = data.items;
  const counts = countByLight(turbines);
  const attention = counts.red + counts.yellow + counts.grey;
  const max = Math.max(deviationThresholdPct * 2, ...turbines.map((t) => t.current_deviation_pct ?? 0));
  const scale = (value: number) => `${Math.max(2, (Math.max(0, value) / max) * 100)}%`;

  return (
    <>
      <section className="lp-card lp-card-park" aria-label="Park jetzt">
        <Ring share={turbines.length ? counts.green / turbines.length : 0} />
        <div>
          <div className="lp-card-label">Park jetzt</div>
          <div className="lp-card-figure">
            {counts.green} <span>von {turbines.length} normal</span>
          </div>
          <div className={`lp-card-note${attention ? " lp-attention" : ""}`}>
            {attention ? `${attention} ${attention === 1 ? "braucht" : "brauchen"} Aufmerksamkeit` : "keine Auffälligkeit"}
          </div>
        </div>
      </section>
      <section className="lp-card lp-card-dev" aria-label="Abweichung von der Kennlinie je Turbine">
        <div className="lp-card-head">
          <span className="lp-card-label">Abweichung von der Soll-Kennlinie</span>
          <span className="lp-live">Live</span>
        </div>
        <ul className="lp-bars" style={{ ["--threshold" as string]: scale(deviationThresholdPct) }}>
          {turbines.map((t) => (
            <li key={t.id} className={`lp-bar tone-${t.traffic_light}`}>
              <span className="lp-bar-name">{t.name}</span>
              <span className="lp-bar-track">
                <span className="lp-bar-fill" style={{ width: scale(t.current_deviation_pct ?? 0) }} />
              </span>
              <span className="lp-bar-value">{fmtPct(t.current_deviation_pct)}</span>
            </li>
          ))}
        </ul>
        <div className="lp-card-foot">Schwelle {fmtNumber(deviationThresholdPct)} % · gestrichelte Linie</div>
      </section>
    </>
  );
}

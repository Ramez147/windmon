/**
 * Explanatory drawings for the landing page (M14b). Schematic on purpose: no axis values,
 * so nothing here pretends to be measured data.
 */

/** The data path as a line of stations with packets travelling along it. */
const STATIONS = [
  { name: "Simulator", detail: "SCADA-Telemetrie" },
  { name: "RabbitMQ", detail: "Queue + Fehler-Queue" },
  { name: "Ingestion", detail: "Validierung" },
  { name: "Aggregation", detail: "10-Minuten-Bins" },
  { name: "Analyse", detail: "Soll-Kennlinie" },
  { name: "Diagnose", detail: "Ursache + Konfidenz" },
];

export function DataFlow() {
  return (
    <div className="lp-flow">
      <svg className="lp-flow-line" viewBox="0 0 1000 40" preserveAspectRatio="none" aria-hidden="true">
        <line x1="40" y1="20" x2="960" y2="20" className="lp-flow-track" />
        <line x1="40" y1="20" x2="960" y2="20" className="lp-flow-packets" />
      </svg>
      <ol>
        {STATIONS.map((station, i) => (
          <li key={station.name} style={{ transitionDelay: `${i * 90}ms` }}>
            <span className="lp-flow-dot" aria-hidden="true" />
            <strong>{station.name}</strong>
            <span>{station.detail}</span>
          </li>
        ))}
      </ol>
    </div>
  );
}

/** Power curve as a sketch: the line draws itself, measured points follow, a few fall short. */
export function CurveSketch() {
  // smooth S-shape: still below cut-in, cubic rise, flat at rated power
  const curve = "M40,260 L110,260 C 180,258 230,200 270,130 C 300,80 330,58 380,52 L560,52";
  const points: [number, number, boolean][] = [
    [140, 255, false], [175, 246, false], [200, 228, false], [222, 206, false], [244, 176, true],
    [252, 160, false], [266, 140, false], [282, 118, true], [292, 98, false], [306, 84, true],
    [320, 72, false], [345, 60, false], [372, 55, false], [410, 53, false], [450, 70, true], [490, 53, false], [530, 54, false],
  ];
  return (
    <svg className="lp-curve" viewBox="0 0 600 300" role="img" aria-label="Skizze einer Leistungskennlinie: Messpunkte liegen auf der Soll-Kurve, einige deutlich darunter.">
      <line x1="40" y1="270" x2="580" y2="270" className="lp-curve-axis" />
      <line x1="40" y1="270" x2="40" y2="20" className="lp-curve-axis" />
      <text x="580" y="292" textAnchor="end" className="lp-curve-label">Windgeschwindigkeit</text>
      <text x="48" y="24" className="lp-curve-label">Leistung</text>
      <path d={curve} className="lp-curve-tolerance" />
      <path d={curve} className="lp-curve-line" pathLength={1} />
      {points.map(([x, y, low], i) => (
        <circle
          key={i}
          cx={x}
          cy={low ? y + 34 : y}
          r={low ? 5 : 4}
          className={low ? "lp-curve-point is-low" : "lp-curve-point"}
          style={{ transitionDelay: `${700 + i * 45}ms` }}
        />
      ))}
      <text x="300" y="218" className="lp-curve-note">unter der Toleranz → Unterleistung</text>
    </svg>
  );
}

/** Small animated icon per diagnosis rule. */
export function CauseIcon({ kind }: { kind: "yaw" | "pitch" | "heat" | "soiling" }) {
  if (kind === "yaw") {
    // top view: wind arrows from the left, nacelle swings off the wind direction
    return (
      <svg viewBox="0 0 80 80" className="lp-icon" aria-hidden="true">
        {[24, 40, 56].map((y) => <path key={y} d={`M6,${y} H26 m-5,-4 l5,4 l-5,4`} className="lp-icon-wind" />)}
        <g className="lp-icon-yaw">
          <rect x="40" y="34" width="30" height="12" rx="5" className="lp-icon-body" />
          <line x1="40" y1="18" x2="40" y2="62" className="lp-icon-blade" />
        </g>
      </svg>
    );
  }
  if (kind === "pitch") {
    // blade profile turning out of the wind
    return (
      <svg viewBox="0 0 80 80" className="lp-icon" aria-hidden="true">
        {[24, 40, 56].map((y) => <path key={y} d={`M4,${y} H22 m-5,-4 l5,4 l-5,4`} className="lp-icon-wind" />)}
        <path d="M30,40 C 38,32 58,32 72,38 C 58,44 40,46 30,40 Z" className="lp-icon-body lp-icon-pitch" />
      </svg>
    );
  }
  if (kind === "heat") {
    return (
      <svg viewBox="0 0 80 80" className="lp-icon" aria-hidden="true">
        <rect x="34" y="10" width="12" height="46" rx="6" className="lp-icon-glass" />
        <rect x="37" y="20" width="6" height="36" rx="3" className="lp-icon-heat" />
        <circle cx="40" cy="62" r="10" className="lp-icon-bulb" />
      </svg>
    );
  }
  return (
    <svg viewBox="0 0 80 80" className="lp-icon" aria-hidden="true">
      <path d="M8,48 C 24,30 52,26 74,34 C 52,40 26,48 8,48 Z" className="lp-icon-body" />
      {[[26, 41], [36, 37], [46, 36], [56, 35], [31, 44], [62, 37]].map(([x, y], i) => (
        <circle key={i} cx={x} cy={y} r="1.8" className="lp-icon-dirt" style={{ animationDelay: `${i * 0.4}s` }} />
      ))}
    </svg>
  );
}

/**
 * Wind as moving streamlines (M14b): thin dashed curves drift from left to right over the
 * hero and the closing band. Pure CSS animation; it stops with reduced motion (landing.css).
 */
const LINES = [
  { d: "M-40,120 C 160,80 320,170 520,120 S 860,60 1040,120 S 1340,170 1480,110", delay: 0, dur: 9 },
  { d: "M-40,220 C 180,190 340,260 560,215 S 900,170 1100,225 S 1360,260 1480,210", delay: 1.5, dur: 11 },
  { d: "M-40,330 C 140,300 300,370 500,330 S 820,280 1020,335 S 1320,380 1480,320", delay: 0.7, dur: 10 },
  { d: "M-40,450 C 200,420 360,490 600,445 S 940,400 1140,455 S 1380,490 1480,440", delay: 2.4, dur: 12 },
  { d: "M-40,560 C 160,530 320,600 540,560 S 880,510 1080,565 S 1340,600 1480,550", delay: 1.1, dur: 10.5 },
  { d: "M-40,660 C 220,630 380,700 620,655 S 960,610 1160,665 S 1400,700 1480,650", delay: 3, dur: 13 },
];

export function WindLines({ className = "" }: { className?: string }) {
  return (
    <svg className={`lp-wind ${className}`} viewBox="0 0 1440 760" preserveAspectRatio="none" aria-hidden="true">
      <defs>
        <linearGradient id="lp-wind-grad" x1="0" y1="0" x2="1" y2="0">
          <stop offset="0" stopColor="#4f9dff" stopOpacity="0" />
          <stop offset="0.3" stopColor="#4f9dff" stopOpacity="0.55" />
          <stop offset="0.7" stopColor="#3ee0b0" stopOpacity="0.45" />
          <stop offset="1" stopColor="#3ee0b0" stopOpacity="0" />
        </linearGradient>
      </defs>
      {LINES.map((line, i) => (
        <path
          key={i}
          d={line.d}
          className="lp-wind-line"
          style={{ animationDelay: `-${line.delay}s`, animationDuration: `${line.dur}s` }}
        />
      ))}
    </svg>
  );
}

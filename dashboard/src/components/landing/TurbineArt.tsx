/**
 * Hero illustration (M14): a turbine against a dusk sky, drawn as SVG so the page needs no
 * photo. The rotor turns slowly; with reduced motion it stands still (landing.css).
 */
export function TurbineArt() {
  const blade = "M0,0 C 14,-30 16,-150 6,-300 L -2,-300 C -10,-160 -12,-40 -10,-4 Z";
  return (
    <svg className="lp-art" viewBox="0 0 640 720" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
      <defs>
        <linearGradient id="lp-sky" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#0b1220" />
          <stop offset="0.55" stopColor="#1b2a44" />
          <stop offset="0.8" stopColor="#6b4a46" />
          <stop offset="1" stopColor="#d98a4e" />
        </linearGradient>
        <radialGradient id="lp-sun" cx="0.82" cy="0.86" r="0.35">
          <stop offset="0" stopColor="#ffd9a0" stopOpacity="0.95" />
          <stop offset="0.25" stopColor="#f3a55f" stopOpacity="0.55" />
          <stop offset="1" stopColor="#f3a55f" stopOpacity="0" />
        </radialGradient>
        <linearGradient id="lp-steel" x1="0" y1="0" x2="1" y2="0">
          <stop offset="0" stopColor="#5d6b80" />
          <stop offset="0.45" stopColor="#dfe6ef" />
          <stop offset="1" stopColor="#8794a8" />
        </linearGradient>
        <linearGradient id="lp-blade" x1="0" y1="0" x2="1" y2="0">
          <stop offset="0" stopColor="#9aa7ba" />
          <stop offset="0.5" stopColor="#eef2f7" />
          <stop offset="1" stopColor="#a9b5c6" />
        </linearGradient>
        <linearGradient id="lp-ground" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#1a2233" />
          <stop offset="1" stopColor="#090d16" />
        </linearGradient>
        <filter id="lp-glow" x="-50%" y="-50%" width="200%" height="200%">
          <feGaussianBlur stdDeviation="6" />
        </filter>
      </defs>

      <rect width="640" height="720" fill="url(#lp-sky)" />
      <rect width="640" height="720" fill="url(#lp-sun)" />
      {/* distant hills and a far turbine */}
      <path d="M0,590 C 90,560 170,575 250,560 C 340,545 420,575 500,560 C 560,550 610,560 640,555 L640,720 L0,720 Z" fill="#2a3346" opacity="0.8" />
      <g opacity="0.55" stroke="#c9d2de" strokeWidth="2" strokeLinecap="round">
        <line x1="120" y1="565" x2="120" y2="500" />
        <line x1="120" y1="500" x2="104" y2="478" />
        <line x1="120" y1="500" x2="146" y2="503" />
        <line x1="120" y1="500" x2="111" y2="526" />
      </g>
      <path d="M0,640 C 120,610 260,630 380,615 C 480,603 580,625 640,615 L640,720 L0,720 Z" fill="url(#lp-ground)" />

      {/* tower and nacelle */}
      <path d="M368,300 L392,300 L408,720 L352,720 Z" fill="url(#lp-steel)" />
      <rect x="330" y="262" width="140" height="44" rx="18" fill="url(#lp-steel)" />
      <rect x="440" y="248" width="4" height="16" fill="#c9d2de" />

      {/* rotor */}
      <g transform="translate(330 284)">
        <g className="lp-rotor">
          <path d={blade} fill="url(#lp-blade)" />
          <path d={blade} fill="url(#lp-blade)" transform="rotate(120)" />
          <path d={blade} fill="url(#lp-blade)" transform="rotate(240)" />
        </g>
        <circle r="30" fill="none" stroke="#4f9dff" strokeWidth="6" filter="url(#lp-glow)" opacity="0.9" />
        <circle r="26" fill="url(#lp-steel)" />
        <circle r="26" fill="none" stroke="#6fb2ff" strokeWidth="2" />
      </g>
    </svg>
  );
}

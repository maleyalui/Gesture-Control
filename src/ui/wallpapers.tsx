// Wavvy's own layered wallpapers. `back` sits behind the clock, `front` in front of it.
const W = 1600, H = 900;

function Layer({ children }: { children: React.ReactNode }) {
  return (
    <svg aria-hidden="true" viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="xMidYMid slice"
      className="pointer-events-none absolute inset-0 h-full w-full">
      {children}
    </svg>
  );
}

// A Nairobi skyline at golden hour: KICC in front, with Times, Britam and UAP style towers.
const tower = (x: number, y: number, w: number, fill: string) => (
  <g>
    <rect x={x} y={y} width={w} height={H - y} fill={fill} />
    <rect x={x + 6} y={y + 10} width={w - 12} height={H - y} fill="url(#lights)" />
  </g>
);

const nairobiBack = (
  <Layer>
    <defs>
      <linearGradient id="evening" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0" stopColor="#1b3a6b" />
        <stop offset="0.5" stopColor="#e0867a" />
        <stop offset="0.8" stopColor="#ffd08a" />
      </linearGradient>
    </defs>
    <rect width={W} height={H} fill="url(#evening)" />
    <circle cx="330" cy="520" r="62" fill="#fff0c9" />
    <path d="M0 700V610H90V560H150V630H230V590H300V650H420V570H470V610H560V640H650V560H700V620H1010V590H1090V640H1180V550H1240V610H1330V580H1420V630H1500V570H1600V900H0Z" fill="#7d5a78" />
  </Layer>
);

const nairobiFront = (
  <Layer>
    <defs>
      <pattern id="lights" width="18" height="22" patternUnits="userSpaceOnUse">
        <rect x="3" y="4" width="8" height="11" fill="#ffd98f" opacity="0.28" />
      </pattern>
    </defs>
    {/* Britam-style prism with mast */}
    <path d="M205 900V450L262 385L300 440V900Z" fill="#332a52" />
    <rect x="259" y="300" width="5" height="90" fill="#332a52" />
    {tower(420, 520, 110, "#2c2447")}
    {/* Times Tower */}
    {tower(1150, 330, 108, "#2a2344")}
    <rect x="1168" y="300" width="72" height="34" fill="#2a2344" />
    <rect x="1201" y="248" width="6" height="55" fill="#2a2344" />
    {/* UAP-style tapered glass */}
    <path d="M1330 900L1345 420L1425 390L1440 900Z" fill="#3a3160" />
    <path d="M1345 420L1425 390L1440 900H1385Z" fill="#4a3f74" />
    {/* KICC: conference cone, ribbed tower, saucer top */}
    <path d="M520 900V690L645 590L770 690V900Z" fill="#3b2038" />
    <rect x="757" y="372" width="112" height="528" fill="#4a2842" />
    {[770, 788, 806, 824, 842].map((x) => <rect key={x} x={x} y="380" width="7" height="520" fill="#8a5560" opacity="0.7" />)}
    {Array.from({ length: 16 }, (_, i) => <rect key={i} x="757" y={400 + i * 30} width="112" height="3" fill="#2d1830" />)}
    <path d="M722 352H904L880 380H746Z" fill="#3b2038" />
    <rect x="744" y="322" width="138" height="30" fill="#4a2842" />
    <path d="M760 322L813 298L866 322Z" fill="#3b2038" />
    <rect x="811" y="262" width="4" height="40" fill="#3b2038" />
    {tower(900, 560, 90, "#2c2447")}
    {tower(1035, 610, 80, "#332a52")}
    {tower(60, 640, 100, "#2c2447")}
    {tower(1490, 600, 110, "#2c2447")}
    {/* acacias and the park */}
    {[[150, 790, 1], [1045, 800, 0.8], [1350, 780, 1.1], [420, 815, 0.7]].map(([x, y, k]) => (
      <g key={x} transform={`translate(${x} ${y}) scale(${k})`} fill="#121a1c">
        <path d="M-6 100L-3 30L-40 6L-32 2L0 20L30 0L38 4L5 32L7 100Z" />
        <ellipse cx="0" cy="0" rx="95" ry="20" />
        <ellipse cx="-30" cy="-14" rx="55" ry="15" />
      </g>
    ))}
    <path d="M0 850C300 815 600 870 900 845S1350 825 1600 855V900H0Z" fill="#121a1c" />
  </Layer>
);

export const wallpapers = {
  nairobi: { name: "Nairobi", back: nairobiBack, front: nairobiFront },
  ridge: {
    name: "Ridge",
    back: (
      <Layer>
        <defs>
          <linearGradient id="dusk" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0" stopColor="#1d2b64" />
            <stop offset="0.6" stopColor="#c96b8a" />
            <stop offset="1" stopColor="#f8cda0" />
          </linearGradient>
        </defs>
        <rect width={W} height={H} fill="url(#dusk)" />
        <circle cx="1190" cy="260" r="70" fill="#ffe7c2" />
        <path d="M0 640 L220 520 L380 590 L620 470 L880 600 L1120 500 L1360 590 L1600 480 V900 H0Z" fill="#7a5279" />
      </Layer>
    ),
    front: (
      <Layer>
        <path d="M0 720 L260 560 L400 610 L760 300 L860 390 L930 350 L1240 640 L1420 560 L1600 650 V900 H0Z" fill="#2b2148" />
        <path d="M760 300 L860 390 L930 350 L1010 430 L930 415 L870 455 L820 405 L740 430 L660 385Z" fill="#f4e4ee" />
        <path d="M0 800 C300 700 520 830 820 770 S1300 700 1600 780 V900 H0Z" fill="#15102b" />
      </Layer>
    ),
  },
  tide: {
    name: "Tide",
    back: (
      <Layer>
        <defs>
          <linearGradient id="morning" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0" stopColor="#4d9fe8" />
            <stop offset="1" stopColor="#f3e7c4" />
          </linearGradient>
        </defs>
        <rect width={W} height={H} fill="url(#morning)" />
        <path d="M0 600 C300 500 520 690 850 570 S1360 500 1600 560 V900 H0Z" fill="#8cc6f2" />
      </Layer>
    ),
    front: (
      <Layer>
        <path d="M0 760 C360 700 600 650 880 500 C1100 370 1330 280 1600 300 V900 H0Z" fill="#1f74d6" />
        <path d="M0 850 C420 760 760 780 1040 650 C1250 550 1420 500 1600 520 V900 H0Z" fill="#0b3f94" />
      </Layer>
    ),
  },
};

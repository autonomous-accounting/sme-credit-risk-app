import { TIERS, tierMeta } from "@/components/tier";
import { pct } from "@/lib/format";

/** PD meter: four tier bands of equal width (status colours, labelled boundaries), marker interpolated inside the band. */
export default function Gauge({ pd, tier }: { pd: number; tier: string }) {
  const cx = 120, cy = 112, r = 92, w = 14;
  const gap = 0.02; // radians between bands
  const band = Math.PI / TIERS.length;
  const pos = (() => {
    const i = TIERS.findIndex((t) => pd >= t.lo && pd < t.hi);
    const k = i < 0 ? TIERS.length - 1 : i;
    const t = TIERS[k];
    const f = Math.min(1, Math.max(0, (pd - t.lo) / (t.hi - t.lo)));
    return (k + f) * band;
  })();
  const pt = (theta: number, rad = r) => [cx - rad * Math.cos(theta), cy - rad * Math.sin(theta)] as const;
  const arc = (a0: number, a1: number) => {
    const [x0, y0] = pt(a0);
    const [x1, y1] = pt(a1);
    return `M${x0},${y0} A${r},${r} 0 0 1 ${x1},${y1}`;
  };
  const [mx, my] = pt(pos);
  const t = tierMeta(tier);
  return (
    <svg viewBox="0 0 240 132" className="w-full max-w-[300px]" role="img" aria-label={`Probability of default ${pct(pd)}, ${t.short} risk`}>
      {TIERS.map((tt, i) => (
        <path
          key={tt.key}
          d={arc(i * band + (i ? gap / 2 : 0), (i + 1) * band - (i < TIERS.length - 1 ? gap / 2 : 0))}
          stroke={tt.color}
          strokeOpacity={tt.key === t.key ? 1 : 0.28}
          strokeWidth={w}
          fill="none"
        />
      ))}
      {[0.05, 0.15, 0.35].map((b, i) => {
        const [lx, ly] = pt((i + 1) * band, r + w / 2 + 9);
        return (
          <text key={b} x={lx} y={ly} textAnchor="middle" dominantBaseline="middle" className="fill-[#666] text-[9px]">
            {b * 100}%
          </text>
        );
      })}
      <circle cx={mx} cy={my} r={8.5} fill="#fff" stroke="#191919" strokeWidth={2.5} />
      <circle cx={mx} cy={my} r={3.5} fill={t.color} />
    </svg>
  );
}

"use client";

import { useRef, useState } from "react";
import { monthLabel } from "@/lib/format";

/** Single-series trend. Gaps mark months with no published value (carried forward by the model). */
export default function Sparkline({
  values,
  periods,
  height = 56,
  decimals = 1,
  suffix = "",
  label,
}: {
  values: (number | null)[];
  periods: string[];
  height?: number;
  decimals?: number;
  suffix?: string;
  label: string;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const [hover, setHover] = useState<number | null>(null);
  const n = values.length;
  const finite = values.filter((v): v is number => v != null);
  if (n < 2 || finite.length === 0) return <div className="text-xs text-slate-400">No history</div>;
  const min = Math.min(...finite);
  const max = Math.max(...finite);
  const span = max - min || Math.abs(max) || 1;
  const xp = (i: number) => (i / (n - 1)) * 100;
  const yp = (v: number) => 92 - ((v - min) / span) * 84; // percent from top, 8% padding
  let d = "";
  let pen = false;
  values.forEach((v, i) => {
    if (v == null) {
      pen = false;
      return;
    }
    d += `${pen ? "L" : "M"}${xp(i).toFixed(2)},${yp(v).toFixed(2)}`;
    pen = true;
  });
  const lastIdx = values.map((v, i) => (v == null ? -1 : i)).reduce((a, b) => Math.max(a, b), -1);
  const shown = hover ?? lastIdx;
  const fmt = (v: number) => `${v.toLocaleString("en-US", { maximumFractionDigits: decimals, minimumFractionDigits: decimals })}${suffix}`;

  function move(e: React.PointerEvent) {
    const r = ref.current!.getBoundingClientRect();
    let i = Math.round(((e.clientX - r.left) / r.width) * (n - 1));
    i = Math.max(0, Math.min(n - 1, i));
    // snap to the nearest month with a value
    for (let k = 0; k < n; k++) {
      if (values[i - k] != null) {
        i = i - k;
        break;
      }
      if (values[i + k] != null) {
        i = i + k;
        break;
      }
    }
    setHover(i);
  }

  return (
    <div
      ref={ref}
      className="relative select-none"
      style={{ height }}
      onPointerMove={move}
      onPointerLeave={() => setHover(null)}
      role="img"
      aria-label={`${label}: ${periods[0]} to ${periods[n - 1]}, latest ${values[lastIdx] != null ? fmt(values[lastIdx]!) : "n/a"}`}
    >
      <svg viewBox="0 0 100 100" preserveAspectRatio="none" className="absolute inset-0 h-full w-full overflow-visible">
        <line x1="0" x2="100" y1="100" y2="100" stroke="#e7e7e7" strokeWidth="1" vectorEffect="non-scaling-stroke" />
        <path d={d} fill="none" stroke="#257de0" strokeWidth="2" strokeLinejoin="round" strokeLinecap="round" vectorEffect="non-scaling-stroke" />
      </svg>
      {hover != null && (
        <div className="pointer-events-none absolute inset-y-0 w-px bg-slate-300" style={{ left: `${xp(hover)}%` }} aria-hidden />
      )}
      {values[shown] != null && (
        <span
          className="pointer-events-none absolute h-2.5 w-2.5 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-white bg-brand-500 shadow"
          style={{ left: `${xp(shown)}%`, top: `${yp(values[shown]!)}%` }}
          aria-hidden
        />
      )}
      {hover != null && values[hover] != null && (
        <div
          className="pointer-events-none absolute -top-9 z-10 -translate-x-1/2 whitespace-nowrap rounded-md bg-ink px-2 py-1 text-[11px] text-white shadow-lg"
          style={{ left: `${Math.min(88, Math.max(12, xp(hover)))}%` }}
        >
          <span className="text-slate-300">{monthLabel(periods[hover])}</span> <span className="font-medium tabular">{fmt(values[hover]!)}</span>
        </div>
      )}
    </div>
  );
}

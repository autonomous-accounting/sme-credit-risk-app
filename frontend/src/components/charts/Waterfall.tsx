"use client";

import { useState } from "react";
import type { Factor } from "@/lib/api";
import { logit, pct, sigmoid, signed } from "@/lib/format";

const TICKS = [0.002, 0.005, 0.01, 0.02, 0.05, 0.1, 0.2, 0.35, 0.5, 0.7, 0.9];

/**
 * How the score was built: from the model's average borrower to this borrower, one factor at a time.
 * Contributions add in log-odds (exact TreeSHAP), so the axis is log-odds labelled in probability.
 */
export default function Waterfall({ base, pd, factors, top = 10 }: { base: number; pd: number; factors: Factor[]; top?: number }) {
  const [active, setActive] = useState<number | null>(null);
  const end = logit(pd);
  const shown = factors.slice(0, top);
  const otherSum = end - base - shown.reduce((s, f) => s + f.contribution, 0);
  type Row = { label: string; value?: string; from: number; to: number; kind: "start" | "step" | "end"; category?: string };
  const rows: Row[] = [{ label: "Average borrower (model baseline)", from: base, to: base, kind: "start" }];
  let cur = base;
  for (const f of shown) {
    rows.push({ label: f.label, value: f.value, from: cur, to: cur + f.contribution, kind: "step", category: f.category });
    cur += f.contribution;
  }
  if (factors.length > top) {
    rows.push({ label: `${factors.length - top} other factors`, from: cur, to: cur + otherSum, kind: "step" });
    cur += otherSum;
  }
  rows.push({ label: "This borrower", from: end, to: end, kind: "end" });

  const pts = rows.flatMap((r) => [r.from, r.to]);
  let lo = Math.min(...pts), hi = Math.max(...pts);
  const pad = Math.max(0.25, (hi - lo) * 0.08);
  lo -= pad;
  hi += pad;
  const x = (z: number) => ((z - lo) / (hi - lo)) * 100;
  const ticks = TICKS.filter((p) => logit(p) > lo && logit(p) < hi);
  const a = active != null ? rows[active] : null;

  return (
    <div>
      <div className="mb-3 min-h-10 rounded-lg bg-slate-50 px-3 py-2 text-sm text-slate-700" aria-live="polite">
        {a == null ? (
          <span className="text-slate-500">
            Starts at the average borrower ({pct(sigmoid(base))}) and adds each factor in turn to reach this borrower ({pct(pd)}). Hover or
            focus a row for details.
          </span>
        ) : a.kind === "step" ? (
          <>
            <span className="font-medium text-ink">{a.label}</span>
            {a.value && <> ({a.value})</>} {a.to > a.from ? "raised" : "lowered"} the estimate from{" "}
            <span className="tabular">{pct(sigmoid(a.from))}</span> to <span className="tabular font-medium">{pct(sigmoid(a.to))}</span>{" "}
            <span className="text-slate-500">({signed(a.to - a.from)} log-odds)</span>
          </>
        ) : (
          <>
            <span className="font-medium text-ink">{a.label}</span>: <span className="tabular font-medium">{pct(sigmoid(a.to))}</span>
          </>
        )}
      </div>

      <div className="relative" onPointerLeave={() => setActive(null)}>
        {rows.map((r, i) => {
          const left = x(Math.min(r.from, r.to));
          const width = Math.max(0.6, Math.abs(x(r.to) - x(r.from)));
          const up = r.to > r.from;
          return (
            <div
              key={i}
              tabIndex={0}
              onPointerEnter={() => setActive(i)}
              onFocus={() => setActive(i)}
              onBlur={() => setActive(null)}
              className={`grid grid-cols-[minmax(0,15rem)_1fr_4rem] items-center gap-3 rounded-md px-1 text-sm outline-none ${
                active === i ? "bg-slate-50" : ""
              } ${r.kind !== "step" ? "font-medium" : ""}`}
            >
              <div className="truncate py-1.5 text-slate-700" title={r.label}>
                {r.label}
                {r.value && <span className="ml-1.5 text-xs font-normal text-slate-400">{r.value}</span>}
              </div>
              <div className="relative h-8">
                {ticks.map((p) => (
                  <div key={p} className="absolute inset-y-0 w-px bg-grid" style={{ left: `${x(logit(p))}%` }} />
                ))}
                {r.kind === "step" ? (
                  <div
                    className={`absolute top-2 h-4 rounded-[4px] ${up ? "bg-up" : "bg-down"} ${active === i ? "opacity-100" : "opacity-90"}`}
                    style={{ left: `${left}%`, width: `${width}%` }}
                  />
                ) : (
                  <span
                    className="absolute top-1/2 h-3.5 w-3.5 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-white bg-ink shadow"
                    style={{ left: `${x(r.to)}%` }}
                  />
                )}
              </div>
              <div className="text-right text-xs tabular text-ink-2">{r.kind === "step" ? signed(r.to - r.from) : pct(sigmoid(r.to))}</div>
            </div>
          );
        })}
        <div className="grid grid-cols-[minmax(0,15rem)_1fr_4rem] gap-3 px-1">
          <span />
          <div className="relative h-5 border-t border-axis">
            {ticks.map((p) => (
              <span key={p} className="absolute top-1 -translate-x-1/2 text-[10px] text-ink-2 tabular" style={{ left: `${x(logit(p))}%` }}>
                {p < 0.01 ? (p * 100).toFixed(1) : Math.round(p * 100)}%
              </span>
            ))}
          </div>
          <span />
        </div>
      </div>
      <div className="mt-3 flex flex-wrap items-center gap-4 text-xs text-ink-2">
        <span className="flex items-center gap-1.5">
          <span className="h-2.5 w-4 rounded-[3px] bg-up" /> raises risk
        </span>
        <span className="flex items-center gap-1.5">
          <span className="h-2.5 w-4 rounded-[3px] bg-down" /> lowers risk
        </span>
        <span>Axis: probability of default (log-odds scale). Values on the right are log-odds.</span>
      </div>
    </div>
  );
}

"use client";

import { useState } from "react";
import { pct } from "@/lib/format";

type Point = { date: string; count: number; mean_pd: number };

/** Assessments per day, single series. Hover a day for its count and average PD; a table view sits below. */
export default function ActivityBars({ points }: { points: Point[] }) {
  const [hover, setHover] = useState<number | null>(null);
  const max = Math.max(1, ...points.map((p) => p.count));
  const top = Math.max(2, Math.ceil(max / 2) * 2);
  const day = (d: string) => new Date(d + "T00:00:00").toLocaleDateString("en-GB", { day: "numeric", month: "short" });
  const h = hover != null ? points[hover] : null;
  return (
    <div>
      <div className="mb-2 h-5 text-xs text-slate-600" aria-live="polite">
        {h ? (
          <>
            <span className="font-medium text-ink">{day(h.date)}</span> · {h.count} assessment{h.count === 1 ? "" : "s"}
            {h.count > 0 && <> · average PD {pct(h.mean_pd)}</>}
          </>
        ) : (
          <span className="text-slate-400">Hover a day for details</span>
        )}
      </div>
      <div className="relative h-40">
        {[1, 0.5].map((f) => (
          <div key={f} className="absolute inset-x-0 border-t border-grid" style={{ top: `${(1 - f) * 100}%` }}>
            <span className="absolute -top-2.5 right-0 bg-white pl-1 text-[10px] text-ink-2 tabular">{top * f}</span>
          </div>
        ))}
        <div className="absolute inset-x-0 bottom-0 border-t border-axis" />
        <div className="absolute inset-0 right-6 flex items-end gap-[2px]" onPointerLeave={() => setHover(null)}>
          {points.map((p, i) => (
            <button
              key={p.date}
              type="button"
              className="group relative flex h-full flex-1 items-end focus:outline-none"
              onPointerEnter={() => setHover(i)}
              onFocus={() => setHover(i)}
              aria-label={`${day(p.date)}: ${p.count} assessments`}
            >
              <span
                className={`block w-full rounded-t-[4px] transition-colors ${
                  p.count ? (hover === i ? "bg-brand-700" : "bg-brand-500") : "bg-slate-200"
                }`}
                style={{ height: p.count ? `${(p.count / top) * 100}%` : 2 }}
              />
            </button>
          ))}
        </div>
      </div>
      <div className="mt-1.5 flex justify-between pr-6 text-[10px] text-ink-2">
        <span>{day(points[0].date)}</span>
        <span>{day(points[Math.floor(points.length / 2)].date)}</span>
        <span>{day(points[points.length - 1].date)}</span>
      </div>
      <details className="mt-2 text-xs text-slate-600">
        <summary className="cursor-pointer select-none text-slate-500 hover:text-slate-700">View as table</summary>
        <table className="mt-2 w-full tabular">
          <thead className="text-left text-slate-500">
            <tr>
              <th className="py-1 font-medium">Day</th>
              <th className="font-medium">Assessments</th>
              <th className="font-medium">Average PD</th>
            </tr>
          </thead>
          <tbody>
            {points
              .filter((p) => p.count)
              .map((p) => (
                <tr key={p.date} className="border-t border-slate-100">
                  <td className="py-1">{day(p.date)}</td>
                  <td>{p.count}</td>
                  <td>{pct(p.mean_pd)}</td>
                </tr>
              ))}
          </tbody>
        </table>
      </details>
    </div>
  );
}

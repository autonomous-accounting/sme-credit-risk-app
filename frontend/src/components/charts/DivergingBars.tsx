import { signed } from "@/lib/format";

/** Contribution by category around zero: blue lowers risk (left), red raises risk (right). */
export default function DivergingBars({ rows }: { rows: { label: string; value: number }[] }) {
  const m = Math.max(0.05, ...rows.map((r) => Math.abs(r.value)));
  return (
    <div className="space-y-1.5">
      {rows.map((r) => {
        const w = (Math.abs(r.value) / m) * 50;
        const neg = r.value < 0;
        return (
          <div key={r.label} className="grid grid-cols-[minmax(0,9.5rem)_1fr_3.25rem] items-center gap-3 text-sm">
            <span className="truncate text-slate-700">{r.label}</span>
            <div className="relative h-5">
              <div className="absolute inset-y-0 left-1/2 w-px bg-axis" />
              {Math.abs(r.value) >= 0.005 && (
                <div
                  className={`absolute top-1 h-3 ${neg ? "rounded-l-[4px] bg-down" : "rounded-r-[4px] bg-up"}`}
                  style={neg ? { right: "50%", width: `${w}%` } : { left: "50%", width: `${w}%` }}
                />
              )}
            </div>
            <span className="text-right text-xs text-ink-2 tabular">{Math.abs(r.value) < 0.005 ? "≈0" : signed(r.value)}</span>
          </div>
        );
      })}
      <div className="flex items-center gap-4 pt-1 text-[11px] text-ink-2">
        <span className="flex items-center gap-1.5">
          <span className="h-2 w-3 rounded-[2px] bg-down" /> lowers risk
        </span>
        <span className="flex items-center gap-1.5">
          <span className="h-2 w-3 rounded-[2px] bg-up" /> raises risk
        </span>
      </div>
    </div>
  );
}

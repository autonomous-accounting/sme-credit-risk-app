"use client";

import { CircleAlert, CircleCheck, CircleDot, CirclePause, Clock, OctagonAlert, TriangleAlert, type LucideIcon } from "lucide-react";
import type { RepaymentMonth } from "@/lib/api";

type State = { key: string; label: string; color: string; icon: LucideIcon };
const STATES: Record<string, State> = {
  paid: { key: "paid", label: "Paid in full", color: "#0aac23", icon: CircleCheck },
  late: { key: "late", label: "Paid in full, late", color: "#0aac23", icon: Clock },
  partial: { key: "partial", label: "Part paid", color: "#fbb315", icon: CircleDot },
  arrears: { key: "arrears", label: "In arrears", color: "#f18a59", icon: TriangleAlert },
  severe: { key: "severe", label: "90+ days past due", color: "#dc3c3d", icon: OctagonAlert },
  moratorium: { key: "moratorium", label: "Moratorium", color: "#94a3b8", icon: CirclePause },
};

function stateOf(m: RepaymentMonth): State {
  const dpd = m.days_past_due ?? 0;
  if (m.on_moratorium && m.paid_share == null) return STATES.moratorium;
  if (dpd >= 90) return STATES.severe;
  if (dpd > 0 && dpd <= 30 && (m.paid_share ?? 1) >= 1 - TOLERANCE) return STATES.late;
  if (dpd > 0) return STATES.arrears;
  if ((m.paid_share ?? 1) < 0.999) return STATES.partial;
  return STATES.paid;
}

const monthName = (i: number) => (i === 11 ? "Latest" : `−${11 - i}`);

/** An instalment at least 95% paid counts as paid in full (same rule as the backend). */
const TOLERANCE = 0.05;
const rowLabel = (back: number) => (back === 0 ? "Latest month" : `${back} month${back === 1 ? "" : "s"} before`);

/** Records that cannot happen, so the model has never seen them. Mirrors backend history_problems().
 *  `used` is how many recent months count (months before disbursement are ignored). */
export function historyProblems(history: RepaymentMonth[], used = 12): { index: number; message: string }[] {
  const start = Math.max(0, history.length - Math.min(12, Math.max(used, 1)));
  const out: { index: number; message: string }[] = [];
  for (let i = start; i < history.length; i++) {
    const m = history[i];
    if (m.on_moratorium) continue;
    const dpd = m.days_past_due ?? 0;
    const label = rowLabel(history.length - 1 - i);
    if (m.paid_share != null && m.paid_share < 1 - TOLERANCE - 1e-9 && dpd === 0)
      out.push({ index: i, message: `${label}: ${Math.round(m.paid_share * 100)}% paid but 0 days past due. Enter the days past due at month end.` });
    if (dpd > 30 && i > start) {
      const prev = history[i - 1];
      if (!prev.on_moratorium && (prev.days_past_due ?? 0) === 0)
        out.push({ index: i, message: `${label}: ${dpd} days past due, but the month before shows nothing overdue. An instalment more than 30 days late was already overdue a month earlier.` });
    }
  }
  return out;
}

const PRESETS: { label: string; make: () => RepaymentMonth[] }[] = [
  { label: "All paid on time", make: () => Array.from({ length: 12 }, () => ({ paid_share: 1, days_past_due: 0, on_moratorium: false })) },
  {
    label: "Recent arrears",
    make: () => [
      ...Array.from({ length: 9 }, () => ({ paid_share: 1, days_past_due: 0, on_moratorium: false })),
      { paid_share: 0.6, days_past_due: 15, on_moratorium: false },
      { paid_share: 0.3, days_past_due: 45, on_moratorium: false },
      { paid_share: 0, days_past_due: 75, on_moratorium: false },
    ],
  },
  {
    label: "Moratorium, then repaying",
    make: () => [
      ...Array.from({ length: 6 }, () => ({ paid_share: null, days_past_due: 0, on_moratorium: true })),
      ...Array.from({ length: 6 }, () => ({ paid_share: 1, days_past_due: 0, on_moratorium: false })),
    ],
  },
];

export default function RepaymentEditor({
  history,
  setHistory,
  monthsUsed = 12,
}: {
  history: RepaymentMonth[];
  setHistory: (h: RepaymentMonth[]) => void;
  monthsUsed?: number;
}) {
  const update = (i: number, patch: Partial<RepaymentMonth>) => setHistory(history.map((m, j) => (j === i ? { ...m, ...patch } : m)));
  const problems = historyProblems(history, monthsUsed);
  const badRows = new Set(problems.map((p) => p.index));
  const used = new Set(history.map((m) => stateOf(m).key));
  return (
    <div className="space-y-5">
      <div>
        <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
          <span className="text-sm font-medium text-slate-800">Last 12 months</span>
          <div className="flex flex-wrap gap-1.5">
            {PRESETS.map((p) => (
              <button key={p.label} type="button" onClick={() => setHistory(p.make())} className="rounded-full bg-slate-100 px-3 py-1 text-xs text-slate-700 hover:bg-slate-200">
                {p.label}
              </button>
            ))}
          </div>
        </div>
        <div className="grid grid-cols-12 gap-[2px]" role="list" aria-label="Repayment status by month">
          {history.map((m, i) => {
            const s = stateOf(m);
            const Icon = s.icon;
            return (
              <div key={i} role="listitem" className="flex flex-col items-center gap-1" title={`${monthName(i)}: ${s.label}`}>
                <div className="flex h-10 w-full items-center justify-center rounded-[4px]" style={{ background: `${s.color}22` }}>
                  <Icon className="h-4 w-4" style={{ color: s.color }} aria-label={s.label} strokeWidth={2.25} />
                </div>
                <span className="text-[10px] text-ink-2">{monthName(i)}</span>
              </div>
            );
          })}
        </div>
        <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-[11px] text-ink-2">
          {Object.values(STATES)
            .filter((s) => used.has(s.key))
            .map((s) => (
              <span key={s.key} className="flex items-center gap-1">
                <s.icon className="h-3.5 w-3.5" style={{ color: s.color }} aria-hidden /> {s.label}
              </span>
            ))}
        </div>
      </div>

      <div className="overflow-x-auto rounded-xl border border-slate-100">
        <table className="w-full text-sm">
          <thead className="bg-slate-50/70 text-left text-xs text-slate-500">
            <tr>
              <th className="px-4 py-2 font-medium">Month</th>
              <th className="px-3 py-2 font-medium">Share of instalment paid</th>
              <th className="px-3 py-2 font-medium">Days past due at month end</th>
              <th className="px-3 py-2 font-medium">On moratorium</th>
            </tr>
          </thead>
          <tbody>
            {history.map((m, i) => (
              <tr key={i} className={`border-t border-slate-100 ${badRows.has(i) ? "bg-red-50/70" : ""}`}>
                <td className="px-4 py-1.5 text-slate-600">{i === 11 ? "Latest month" : `${11 - i} month${11 - i === 1 ? "" : "s"} before`}</td>
                <td className="px-3 py-1.5">
                  <div className="relative w-32">
                    <input
                      type="number"
                      step="5"
                      min={0}
                      max={150}
                      className="input tabular !py-1.5 pr-8"
                      aria-label={`Share paid, ${monthName(i)}`}
                      value={m.paid_share == null ? "" : Math.round(m.paid_share * 100)}
                      placeholder="–"
                      onChange={(e) => update(i, { paid_share: e.target.value === "" ? null : Number(e.target.value) / 100 })}
                    />
                    <span className="pointer-events-none absolute inset-y-0 right-3 flex items-center text-xs text-slate-400">%</span>
                  </div>
                </td>
                <td className="px-3 py-1.5">
                  <input
                    type="number"
                    step="1"
                    min={0}
                    max={120}
                    className="input tabular !w-28 !py-1.5"
                    aria-label={`Days past due, ${monthName(i)}`}
                    value={m.days_past_due ?? 0}
                    onChange={(e) => update(i, { days_past_due: Math.min(120, Math.max(0, Number(e.target.value || 0))) })}
                  />
                </td>
                <td className="px-3 py-1.5">
                  <input
                    type="checkbox"
                    className="h-4 w-4 accent-brand-600"
                    aria-label={`On moratorium, ${monthName(i)}`}
                    checked={m.on_moratorium ?? false}
                    onChange={(e) => update(i, { on_moratorium: e.target.checked, paid_share: e.target.checked ? null : 1 })}
                  />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {problems.length > 0 && (
        <div role="alert" className="rounded-xl bg-red-50 px-4 py-3 text-sm text-red-900 ring-1 ring-inset ring-red-200">
          <div className="flex items-center gap-2 font-medium">
            <CircleAlert className="h-4 w-4" aria-hidden /> These months cannot happen as entered
          </div>
          <ul className="mt-1 list-disc space-y-0.5 pl-6">
            {problems.map((p, k) => (
              <li key={k}>{p.message}</li>
            ))}
          </ul>
        </div>
      )}
      <p className="text-xs text-slate-500">
        Paid in full means at least 95% of the instalment; paying it in full a few days late is not a missed instalment. Share paid is the amount paid against the instalment due that month. Ticking moratorium clears the share, as no instalment was due.
        Months before disbursement are ignored automatically.
      </p>
    </div>
  );
}

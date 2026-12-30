import { CircleAlert } from "lucide-react";
import { TierBadge } from "@/components/tier";
import { Callout } from "@/components/ui";
import type { Performance } from "@/lib/api";
import { kindLabel, pct } from "@/lib/format";

/** Predicted against actual defaults for assessments whose 12-month outcome is known. */
export default function PerformanceCard({ kind, p }: { kind: string; p: Performance }) {
  const tiles: [string, string][] = [
    ["Outcomes known", `${p.matured} of ${p.assessments}`],
    ["Mean predicted PD", pct(p.mean_pd)],
    ["Actual default rate", pct(p.default_rate)],
    ["Ranking (ROC-AUC)", p.auc == null ? "–" : p.auc.toFixed(3)],
    ["Decisions recorded", String(p.decided)],
    ["Overrides", p.decided ? `${p.overrides} (${pct(p.overrides / p.decided, 0)})` : "–"],
  ];
  return (
    <section className="card">
      <h2 className="text-base font-semibold">{kindLabel(kind)}: predicted against actual</h2>
      <div className="mt-4 grid grid-cols-2 gap-px overflow-hidden rounded-xl bg-slate-100 ring-1 ring-slate-100 sm:grid-cols-3">
        {tiles.map(([label, value]) => (
          <div key={label} className="bg-white p-3">
            <div className="text-[11px] text-slate-500">{label}</div>
            <div className="mt-0.5 text-lg font-semibold tabular">{value}</div>
          </div>
        ))}
      </div>
      {!p.enough_data && (
        <div className="mt-4">
          <Callout tone="amber" icon={CircleAlert} title="Not enough outcomes to judge the model">
            Needs at least {p.min_loans} known outcomes including {p.min_defaults} defaults. There are {p.matured} and {p.defaults} so far.
          </Callout>
        </div>
      )}
      {p.matured > 0 && (
        <table className="mt-4 w-full text-sm">
          <thead className="text-left text-xs text-slate-500">
            <tr>
              <th className="py-2 font-medium">Tier</th>
              <th className="py-2 text-right font-medium">Loans</th>
              <th className="py-2 text-right font-medium">Predicted</th>
              <th className="py-2 text-right font-medium">Actual</th>
            </tr>
          </thead>
          <tbody>
            {p.by_tier.map((t) => (
              <tr key={t.tier} className="border-t border-slate-100">
                <td className="py-2">
                  <TierBadge tier={t.tier} />
                </td>
                <td className="text-right tabular">{t.matured}</td>
                <td className="text-right tabular">{pct(t.mean_pd)}</td>
                <td className="text-right tabular">{pct(t.default_rate)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}

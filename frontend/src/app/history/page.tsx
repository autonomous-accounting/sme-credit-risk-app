import { ChevronRight, Inbox, Search } from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";
import { TIERS, TierBadge } from "@/components/tier";
import { EmptyState, KindBadge, PageHeader } from "@/components/ui";
import { unwrap } from "@/lib/api";
import { DECISION_LABELS, OUTCOME_LABELS } from "@/lib/decisions";
import { dateTime, monthLabel, pct } from "@/lib/format";
import { serverApi } from "@/lib/server-api";

export const dynamic = "force-dynamic";
export const metadata: Metadata = { title: "Assessments" };

type SP = { q?: string; kind?: string; tier?: string };

export default async function HistoryPage({ searchParams }: { searchParams: Promise<SP> }) {
  const sp = await searchParams;
  const kind = sp.kind === "application" || sp.kind === "behavioural" ? sp.kind : undefined;
  const rows = await unwrap(
    serverApi().GET("/assessments", { params: { query: { limit: 200, kind, tier: sp.tier || undefined, q: sp.q || undefined } } }),
  );
  const href = (patch: Partial<SP>) => {
    const p = new URLSearchParams(Object.entries({ ...sp, ...patch }).filter(([, v]) => v) as [string, string][]);
    return `/history${p.size ? `?${p}` : ""}`;
  };
  return (
    <>
      <PageHeader title="Assessments" subtitle="Every assessment is stored with its inputs, economic data, model version and result." />
      <div className="card !p-0">
        <div className="flex flex-wrap items-center gap-3 border-b border-slate-100 p-4">
          <form className="relative min-w-60 flex-1" action="/history">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" aria-hidden />
            <input name="q" defaultValue={sp.q} className="input !pl-9" placeholder="Search loan reference, sector, district, officer or ID" aria-label="Search assessments" />
            {kind && <input type="hidden" name="kind" value={kind} />}
            {sp.tier && <input type="hidden" name="tier" value={sp.tier} />}
          </form>
          <div className="inline-flex rounded-[10px] bg-slate-100 p-1 text-sm">
            {[
              [undefined, "All"],
              ["application", "Applications"],
              ["behavioural", "Existing"],
            ].map(([k, l]) => (
              <Link key={l} href={href({ kind: k })} className={`rounded-lg px-3 py-1 ${kind === k ? "bg-white font-medium shadow-sm" : "text-slate-600 hover:text-ink"}`}>
                {l}
              </Link>
            ))}
          </div>
          <div className="flex flex-wrap gap-1.5">
            {TIERS.map((t) => (
              <Link
                key={t.key}
                href={href({ tier: sp.tier === t.key ? undefined : t.key })}
                className={`rounded-full transition ${sp.tier && sp.tier !== t.key ? "opacity-40 hover:opacity-80" : ""}`}
                aria-pressed={sp.tier === t.key}
              >
                <TierBadge tier={t.key} />
              </Link>
            ))}
          </div>
        </div>
        {rows.length === 0 ? (
          <EmptyState icon={Inbox} title="No assessments found">
            {sp.q || kind || sp.tier ? "Try clearing the filters." : "Run an assessment to see it here."}
          </EmptyState>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="bg-slate-50/60 text-left text-xs text-slate-500">
                <tr>
                  <th className="px-5 py-2.5 font-medium">Date</th>
                  <th className="px-3 py-2.5 font-medium">Borrower</th>
                  <th className="px-3 py-2.5 font-medium">Type</th>
                  <th className="px-3 py-2.5 font-medium">PD</th>
                  <th className="px-3 py-2.5 font-medium">Tier</th>
                  <th className="px-3 py-2.5 font-medium">Decision</th>
                  <th className="px-3 py-2.5 font-medium">Officer</th>
                  <th className="px-3 py-2.5 font-medium">Data month</th>
                  <th className="px-5 py-2.5" />
                </tr>
              </thead>
              <tbody>
                {rows.map((a) => (
                  <tr key={a.id} className="group border-t border-slate-100 hover:bg-slate-50/70">
                    <td className="whitespace-nowrap px-5 py-3 text-slate-600">
                      {dateTime(a.created_at)}
                      <div className="font-mono text-[11px] text-slate-400">{a.id.slice(0, 8)}</div>
                    </td>
                    <td className="px-3">
                      <Link href={`/report/${a.id}`} className="font-medium text-ink group-hover:text-brand-700">
                        {a.sector ?? "–"}
                      </Link>
                      <div className="text-xs text-slate-500">{[a.district, a.loan_ref].filter(Boolean).join(" · ")}</div>
                    </td>
                    <td className="px-3">
                      <KindBadge kind={a.kind} />
                    </td>
                    <td className="px-3">
                      <div className="flex items-center gap-2">
                        <span className="w-12 text-right font-medium tabular">{pct(a.pd)}</span>
                        <span className="h-1.5 w-16 rounded-full bg-slate-100">
                          <span className="block h-1.5 rounded-full bg-brand-500" style={{ width: `${Math.min(100, (a.pd / 0.5) * 100)}%` }} />
                        </span>
                      </div>
                    </td>
                    <td className="px-3">
                      <TierBadge tier={a.tier} />
                    </td>
                    <td className="px-3 text-slate-600">
                      {a.decision ? DECISION_LABELS[a.decision] : <span className="text-slate-400">Not recorded</span>}
                      {a.outcome && <div className="text-xs text-slate-500">{OUTCOME_LABELS[a.outcome]}</div>}
                    </td>
                    <td className="px-3 text-slate-600">{a.assessed_by ?? "–"}</td>
                    <td className="px-3 text-slate-600">{monthLabel(a.scoring_period)}</td>
                    <td className="px-5 text-right">
                      <Link href={`/report/${a.id}`} className="inline-flex text-slate-400 group-hover:text-brand-600" aria-label="Open report">
                        <ChevronRight className="h-4 w-4" />
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <div className="border-t border-slate-100 px-5 py-3 text-xs text-slate-500">
          {rows.length} shown{rows.length === 200 && " (latest 200)"}. PD bar scale: 0–50%.
        </div>
      </div>
    </>
  );
}

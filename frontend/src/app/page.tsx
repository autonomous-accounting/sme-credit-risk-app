import Link from "next/link";
import { api, pct } from "@/lib/api";
import { TIER_STYLE } from "@/lib/fields";

export const dynamic = "force-dynamic";

export default async function Home() {
  let health, macro, recent;
  try {
    [health, macro, recent] = await Promise.all([api.health(), api.macroStatus(), api.recent(8)]);
  } catch {
    return (
      <div className="card text-sm text-red-700">
        Cannot reach the API. Start the backend with <code>uvicorn app.main:app --port 8000</code> from <code>backend/</code>.
      </div>
    );
  }
  const behind = macro.behind_latest.length;
  return (
    <div className="space-y-8">
      <section>
        <h1 className="text-2xl font-semibold tracking-tight">Credit assessment</h1>
        <p className="mt-1 text-sm text-slate-600">
          12-month probability of default (90+ days past due), risk tier and the reasons behind it.
        </p>
      </section>
      <section className="grid gap-4 md:grid-cols-2">
        <Link href="/assess/application" className="card transition hover:border-slate-400">
          <h2 className="font-medium">New loan application</h2>
          <p className="mt-1 text-sm text-slate-600">Business profile, latest accounts, CRIB score and proposed terms.</p>
        </Link>
        <Link href="/assess/behavioural" className="card transition hover:border-slate-400">
          <h2 className="font-medium">Existing borrower</h2>
          <p className="mt-1 text-sm text-slate-600">Adds 12 months of repayment behaviour: monitoring, renewal or top-up.</p>
        </Link>
      </section>
      <section className="grid gap-4 md:grid-cols-3">
        <div className="card">
          <div className="text-xs uppercase tracking-wide text-slate-500">Model bundle</div>
          <div className="mt-1 font-mono text-lg">{health.bundle_version}</div>
        </div>
        <div className="card">
          <div className="text-xs uppercase tracking-wide text-slate-500">Scoring month (macro complete to)</div>
          <div className="mt-1 font-mono text-lg">{health.macro_complete}</div>
        </div>
        <Link href="/macro" className="card hover:border-slate-400">
          <div className="text-xs uppercase tracking-wide text-slate-500">Series behind {macro.latest_period}</div>
          <div className={`mt-1 text-lg ${behind ? "text-amber-700" : "text-emerald-700"}`}>
            {behind} of {macro.series.length}
          </div>
        </Link>
      </section>
      <section className="card">
        <div className="mb-3 flex items-center justify-between">
          <h2 className="font-medium">Recent assessments</h2>
          <Link href="/history" className="text-sm text-slate-600 hover:text-slate-900">
            All
          </Link>
        </div>
        {recent.length === 0 ? (
          <p className="text-sm text-slate-500">None yet.</p>
        ) : (
          <table className="w-full text-sm">
            <tbody>
              {recent.map((a) => (
                <tr key={a.id} className="border-t border-slate-100">
                  <td className="py-2 text-slate-500">{new Date(a.created_at).toLocaleString()}</td>
                  <td>{a.kind === "application" ? "Application" : "Existing borrower"}</td>
                  <td className="font-mono">{pct(a.pd)}</td>
                  <td>
                    <span className={`rounded px-2 py-0.5 text-xs ring-1 ${TIER_STYLE[a.tier] ?? ""}`}>{a.tier}</span>
                  </td>
                  <td className="text-right">
                    <Link href={`/report/${a.id}`} className="text-slate-600 hover:text-slate-900">
                      Report
                    </Link>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
    </div>
  );
}

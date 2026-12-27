import Link from "next/link";
import { api, pct } from "@/lib/api";
import { TIER_STYLE } from "@/lib/fields";

export const dynamic = "force-dynamic";

export default async function History() {
  const rows = await api.recent(200);
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold tracking-tight">Assessments</h1>
      <p className="text-sm text-slate-600">Every assessment is stored with its inputs, macro data, model version and result.</p>
      <div className="card overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="text-left text-xs text-slate-500">
            <tr>
              <th className="py-1">When</th>
              <th>Type</th>
              <th>Macro as of</th>
              <th>PD</th>
              <th>Tier</th>
              <th>Model</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {rows.map((a) => (
              <tr key={a.id} className="border-t border-slate-100">
                <td className="py-2">{new Date(a.created_at).toLocaleString()}</td>
                <td>{a.kind === "application" ? "Application" : "Existing borrower"}</td>
                <td>{a.scoring_period}</td>
                <td className="font-mono">{pct(a.pd)}</td>
                <td>
                  <span className={`rounded px-2 py-0.5 text-xs ring-1 ${TIER_STYLE[a.tier] ?? ""}`}>{a.tier}</span>
                </td>
                <td className="font-mono text-xs">{a.model_version}</td>
                <td className="text-right">
                  <Link href={`/report/${a.id}`} className="text-slate-600 hover:text-slate-900">
                    Report
                  </Link>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {rows.length === 0 && <p className="text-sm text-slate-500">No assessments yet.</p>}
      </div>
    </div>
  );
}

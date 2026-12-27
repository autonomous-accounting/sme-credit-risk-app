import Link from "next/link";
import type { Assessment, Factor } from "@/lib/api";
import { pct } from "@/lib/api";
import { FIELDS, REPORT_LABELS, TIER_STYLE } from "@/lib/fields";
import PrintButton from "./PrintButton";

const TIER_BAR = ["bg-emerald-500", "bg-amber-500", "bg-orange-500", "bg-red-600"];
const TIER_EDGES = [0, 0.05, 0.15, 0.35, 1];

export default function Report({ a }: { a: Assessment }) {
  const maxAbs = Math.max(0.05, ...a.factors.map((f) => Math.abs(f.contribution)));
  return (
    <article className="space-y-6">
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="text-xs uppercase tracking-wide text-slate-500">
            {a.kind === "application" ? "New loan application" : "Existing borrower"} · credit risk assessment
          </div>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight">
            {String(a.inputs.sme_sector ?? "")} · {String(a.inputs.district ?? "")}
          </h1>
          <div className="mt-1 text-xs text-slate-500">
            Assessment {a.id.slice(0, 8)} · {new Date(a.created_at).toLocaleString()} · macro data as of {a.scoring_period}
          </div>
        </div>
        <div className="flex gap-2">
          <Link href={`/assess/${a.kind}`} className="btn-secondary no-print">
            New assessment
          </Link>
          <PrintButton />
        </div>
      </header>

      <section className="grid gap-4 md:grid-cols-3">
        <div className="card md:col-span-1">
          <div className="text-xs uppercase tracking-wide text-slate-500">Probability of default, 12 months</div>
          <div className="mt-2 font-mono text-4xl font-semibold">{pct(a.pd)}</div>
          <span className={`mt-3 inline-block rounded px-2 py-1 text-sm font-medium ring-1 ${TIER_STYLE[a.tier] ?? ""}`}>{a.tier}</span>
          <TierScale p={a.pd} />
        </div>
        <div className="card md:col-span-2">
          <div className="text-xs uppercase tracking-wide text-slate-500">Suggested action</div>
          <p className="mt-2 text-slate-800">{a.suggested_action}</p>
          <div className="mt-4 text-xs uppercase tracking-wide text-slate-500">Where the risk comes from</div>
          <ul className="mt-2 space-y-1 text-sm">
            {a.explanation.by_category.map((c) => (
              <li key={c.category} className="flex justify-between">
                <span>{c.category}</span>
                {Math.abs(c.contribution) < 0.01 ? (
                  <span className="text-slate-400">negligible</span>
                ) : (
                  <span className={c.contribution > 0 ? "text-red-700" : "text-emerald-700"}>
                    {c.contribution > 0 ? "raises risk" : "lowers risk"} ({c.contribution > 0 ? "+" : ""}
                    {c.contribution.toFixed(2)})
                  </span>
                )}
              </li>
            ))}
          </ul>
        </div>
      </section>

      {a.warnings.length > 0 && (
        <section className="rounded-md border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">
          <div className="font-medium">Points to check</div>
          <ul className="mt-1 list-disc space-y-1 pl-5">
            {a.warnings.map((w, i) => (
              <li key={i}>{w}</li>
            ))}
          </ul>
        </section>
      )}

      <section className="grid gap-4 md:grid-cols-2">
        <FactorList title="Main reasons risk is higher" factors={a.explanation.risk_up} maxAbs={maxAbs} up />
        <FactorList title="Main reasons risk is lower" factors={a.explanation.risk_down} maxAbs={maxAbs} />
      </section>

      <section className="card">
        <h2 className="font-medium">Economic conditions used</h2>
        <p className="mt-1 text-xs text-slate-500">
          Values at {a.scoring_period}. Series marked stale were carried forward from their last published month.
        </p>
        <table className="mt-3 w-full text-sm">
          <thead className="text-left text-xs text-slate-500">
            <tr>
              <th className="py-1">Series</th>
              <th>Value</th>
              <th>Month</th>
              <th>Source</th>
            </tr>
          </thead>
          <tbody>
            {a.macro.map((m) => (
              <tr key={m.series} className="border-t border-slate-100">
                <td className="py-1.5">{m.label}</td>
                <td className="font-mono">{m.value.toLocaleString(undefined, { maximumFractionDigits: 2 })}</td>
                <td>
                  {m.period}
                  {m.stale && <span className="ml-2 rounded bg-amber-100 px-1.5 text-xs text-amber-800">stale</span>}
                </td>
                <td className="text-xs text-slate-500">{m.source}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>

      <section className="card">
        <h2 className="font-medium">Inputs</h2>
        <dl className="mt-3 grid gap-x-6 gap-y-1 text-sm sm:grid-cols-2 lg:grid-cols-3">
          {Object.entries(a.inputs)
            .filter(([k]) => !k.startsWith("repayment_score_m"))
            .map(([k, v]) => (
              <div key={k} className="flex justify-between border-b border-slate-100 py-1">
                <dt className="text-slate-500">{FIELDS[k]?.label ?? REPORT_LABELS[k] ?? k.replaceAll("_", " ")}</dt>
                <dd className="font-mono">{v === null ? "-" : String(v)}</dd>
              </div>
            ))}
        </dl>
      </section>

      <footer className="text-xs text-slate-500">
        Model: {a.model.family} ({a.model.name}), bundle {a.model.version}. Contributions are exact TreeSHAP values in log-odds; they show
        how each factor moved this borrower&apos;s score relative to the average borrower. {a.disclaimer}
      </footer>
    </article>
  );
}

function TierScale({ p }: { p: number }) {
  const pos = Math.min(1, p / 0.5) * 100;
  return (
    <div className="mt-4">
      <div className="relative flex h-2 overflow-hidden rounded">
        {TIER_BAR.map((c, i) => (
          <div key={c} className={c} style={{ width: `${((Math.min(TIER_EDGES[i + 1], 0.5) - TIER_EDGES[i]) / 0.5) * 100}%` }} />
        ))}
      </div>
      <div className="relative h-3">
        <div className="absolute -top-1 h-3 w-0.5 bg-slate-900" style={{ left: `${pos}%` }} />
      </div>
      <div className="flex justify-between text-[10px] text-slate-400">
        <span>0%</span>
        <span>5%</span>
        <span>15%</span>
        <span>35%</span>
        <span>50%+</span>
      </div>
    </div>
  );
}

function FactorList({ title, factors, maxAbs, up = false }: { title: string; factors: Factor[]; maxAbs: number; up?: boolean }) {
  return (
    <div className="card">
      <h2 className="font-medium">{title}</h2>
      {factors.length === 0 ? (
        <p className="mt-2 text-sm text-slate-500">None of note.</p>
      ) : (
        <ul className="mt-3 space-y-3">
          {factors.map((f) => (
            <li key={f.key}>
              <div className="flex justify-between gap-3 text-sm">
                <span>
                  {f.label} <span className="text-slate-500">· {f.value}</span>
                </span>
                <span className="font-mono text-xs text-slate-500">
                  {f.contribution > 0 ? "+" : ""}
                  {f.contribution.toFixed(2)}
                </span>
              </div>
              <div className="mt-1 h-1.5 rounded bg-slate-100">
                <div
                  className={`h-1.5 rounded ${up ? "bg-red-500" : "bg-emerald-500"}`}
                  style={{ width: `${(Math.abs(f.contribution) / maxAbs) * 100}%` }}
                />
              </div>
              <div className="mt-0.5 text-xs text-slate-500">{f.category}</div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

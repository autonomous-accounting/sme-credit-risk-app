import { ArrowDownRight, ArrowUpRight, CircleAlert, Info, Lightbulb } from "lucide-react";
import DivergingBars from "@/components/charts/DivergingBars";
import Gauge from "@/components/charts/Gauge";
import Waterfall from "@/components/charts/Waterfall";
import FollowUp from "@/components/FollowUp";
import ReportActions from "@/components/ReportActions";
import { tierMeta, TierBadge } from "@/components/tier";
import { Callout, KindBadge, PageHeader } from "@/components/ui";
import type { Assessment, Factor } from "@/lib/api";
import { FIELDS, REPORT_LABELS } from "@/lib/fields";
import { dateTime, kindLabel, logit, monthLabel, num, pct, sigmoid, signed } from "@/lib/format";

function FactorList({ title, factors, tone }: { title: string; factors: Factor[]; tone: "up" | "down" }) {
  const max = Math.max(0.01, ...factors.map((f) => Math.abs(f.contribution)));
  const Icon = tone === "up" ? ArrowUpRight : ArrowDownRight;
  return (
    <section className="card">
      <h2 className="card-title mb-4 flex items-center gap-2">
        <span className={`flex h-6 w-6 items-center justify-center rounded-md ${tone === "up" ? "bg-red-50 text-up" : "bg-brand-50 text-down"}`}>
          <Icon className="h-4 w-4" aria-hidden />
        </span>
        {title}
      </h2>
      {factors.length === 0 ? (
        <p className="text-sm text-slate-500">None of note.</p>
      ) : (
        <ol className="space-y-3">
          {factors.map((f) => (
            <li key={f.key}>
              <div className="flex items-baseline justify-between gap-3 text-sm">
                <span className="min-w-0 truncate text-slate-800">
                  {f.label} <span className="text-slate-400">· {f.value}</span>
                </span>
                <span className="shrink-0 text-xs text-ink-2 tabular">{signed(f.contribution)}</span>
              </div>
              <div className="mt-1 flex items-center gap-2">
                <div className="h-1.5 flex-1 rounded-full bg-slate-100">
                  <div className={`h-1.5 rounded-full ${tone === "up" ? "bg-up" : "bg-down"}`} style={{ width: `${(Math.abs(f.contribution) / max) * 100}%` }} />
                </div>
                <span className="w-32 shrink-0 truncate text-right text-[11px] text-slate-400">{f.category}</span>
              </div>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}

export default function Report({ a, canRecordOutcome }: { a: Assessment; canRecordOutcome: boolean }) {
  const t = tierMeta(a.tier);
  const base = a.base_log_odds ?? logit(a.pd) - a.factors.reduce((s, f) => s + f.contribution, 0);
  const avg = sigmoid(base);
  const ratio = a.pd / avg;
  const inputs = Object.entries(a.inputs).filter(([k]) => !k.startsWith("repayment_score_m"));
  const sector = String(a.inputs.sme_sector ?? "");
  const district = String(a.inputs.district ?? "");
  const topUp = a.explanation.risk_up.slice(0, 3);
  const topDown = a.explanation.risk_down.slice(0, 3);

  return (
    <>
      <PageHeader
        crumbs={[{ href: "/history", label: "Assessments" }, { label: a.id.slice(0, 8) }]}
        title={
          <span>
            {sector} <span className="text-slate-400">·</span> {district}
          </span>
        }
        subtitle={
          <span className="flex flex-wrap items-center gap-x-3 gap-y-1">
            <KindBadge kind={a.kind} />
            <span>{kindLabel(a.kind)} assessment</span>
            {a.loan_ref && (
              <>
                <span className="text-slate-300">|</span>
                <span>ref {a.loan_ref}</span>
              </>
            )}
            <span className="text-slate-300">|</span>
            <span>{dateTime(a.created_at)}</span>
            {a.assessed_by?.name && (
              <>
                <span className="text-slate-300">|</span>
                <span>by {a.assessed_by.name}</span>
              </>
            )}
            <span className="text-slate-300">|</span>
            <span>economic data {monthLabel(a.scoring_period)}</span>
          </span>
        }
        actions={<ReportActions kind={a.kind} />}
      />

      <div className="grid gap-4 lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)]">
        <section className="card flex flex-col items-center text-center">
          <div className="eyebrow self-start">Probability of default, 12 months</div>
          <div className="relative mt-2 w-full max-w-[300px]">
            <Gauge pd={a.pd} tier={a.tier} />
            <div className="absolute inset-x-0 bottom-1 flex flex-col items-center">
              <div className="text-5xl font-semibold leading-none tracking-tight text-ink tabular">{pct(a.pd)}</div>
            </div>
          </div>
          <div className="mt-3">
            <TierBadge tier={a.tier} size="lg" />
          </div>
          <p className="mt-4 text-sm text-slate-600">
            {ratio >= 1.15 ? (
              <>
                <span className="font-medium text-ink">{ratio.toFixed(1)}×</span> the average borrower ({pct(avg)})
              </>
            ) : ratio <= 0.87 ? (
              <>
                <span className="font-medium text-ink">{(1 / ratio).toFixed(1)}× lower</span> than the average borrower ({pct(avg)})
              </>
            ) : (
              <>About the same as the average borrower ({pct(avg)})</>
            )}
          </p>
        </section>

        <section className="card">
          <div className="flex items-start gap-3 rounded-xl p-4 ring-1 ring-inset" style={{ background: `${t.color}10`, boxShadow: `inset 0 0 0 1px ${t.color}40` }}>
            <Lightbulb className="mt-0.5 h-5 w-5 shrink-0" style={{ color: t.color }} aria-hidden />
            <div>
              <div className="eyebrow">Suggested action</div>
              <p className="mt-1 text-[15px] font-medium text-ink">{a.suggested_action}</p>
            </div>
          </div>
          <div className="mt-5 grid gap-5 sm:grid-cols-2">
            <div>
              <div className="eyebrow mb-2">In short</div>
              <ul className="space-y-1.5 text-sm text-slate-700">
                {topUp.map((f) => (
                  <li key={f.key} className="flex gap-2">
                    <ArrowUpRight className="mt-0.5 h-4 w-4 shrink-0 text-up" aria-label="raises risk" />
                    <span>
                      {f.label} <span className="text-slate-400">({f.value})</span>
                    </span>
                  </li>
                ))}
                {topDown.map((f) => (
                  <li key={f.key} className="flex gap-2">
                    <ArrowDownRight className="mt-0.5 h-4 w-4 shrink-0 text-down" aria-label="lowers risk" />
                    <span>
                      {f.label} <span className="text-slate-400">({f.value})</span>
                    </span>
                  </li>
                ))}
              </ul>
            </div>
            <div>
              <div className="eyebrow mb-2">Where the risk comes from</div>
              <DivergingBars rows={a.explanation.by_category.map((c) => ({ label: c.category, value: c.contribution }))} />
            </div>
          </div>
        </section>
      </div>

      <FollowUp a={a} canRecordOutcome={canRecordOutcome} />

      {a.warnings.length > 0 && (
        <div className="mt-4">
          <Callout tone="amber" icon={CircleAlert} title="Points to check">
            <ul className="list-disc space-y-0.5 pl-4">
              {a.warnings.map((w, i) => (
                <li key={i}>{w}</li>
              ))}
            </ul>
          </Callout>
        </div>
      )}

      <section className="card mt-4">
        <div className="mb-3 flex flex-wrap items-baseline justify-between gap-2">
          <h2 className="card-title">How the score was built</h2>
          <span className="text-xs text-slate-500">Exact TreeSHAP contributions from the {a.model.family} model</span>
        </div>
        <Waterfall base={base} pd={a.pd} factors={a.factors} />
      </section>

      <div className="mt-4 grid gap-4 lg:grid-cols-2">
        <FactorList title="Main reasons risk is higher" factors={a.explanation.risk_up} tone="up" />
        <FactorList title="Main reasons risk is lower" factors={a.explanation.risk_down} tone="down" />
      </div>

      <section className="card mt-4 !p-0">
        <div className="px-5 pb-3 pt-5">
          <h2 className="card-title">Economic conditions used</h2>
          <p className="mt-0.5 text-xs text-slate-500">
            Values used for {monthLabel(a.scoring_period)}. Series not yet published for that month are estimated and marked.
          </p>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="border-y border-slate-100 bg-slate-50/60 text-left text-xs text-slate-500">
              <tr>
                <th className="px-5 py-2 font-medium">Series</th>
                <th className="px-3 py-2 text-right font-medium">Value</th>
                <th className="px-3 py-2 font-medium">Last published</th>
                <th className="px-3 py-2 font-medium">Status</th>
                <th className="px-5 py-2 font-medium">Source</th>
              </tr>
            </thead>
            <tbody>
              {a.macro.map((m) => (
                <tr key={m.series} className="border-b border-slate-100 last:border-0">
                  <td className="px-5 py-2 text-slate-800">{m.label}</td>
                  <td className="px-3 text-right font-medium tabular">{num(m.value)}</td>
                  <td className="px-3 text-slate-600">
                    {monthLabel(m.period)}
                    {m.estimated && <span className="text-xs text-slate-400"> ({num(m.published_value)})</span>}
                  </td>
                  <td className="px-3">
                    {m.estimated ? (
                      <span
                        className="inline-flex items-center gap-1 whitespace-nowrap rounded-md bg-amber-50 px-1.5 py-0.5 text-[11px] text-amber-800 ring-1 ring-inset ring-amber-200"
                        title={`Not yet published for ${monthLabel(a.scoring_period)}; ${m.estimate_method ?? "estimated"} from ${monthLabel(m.period)}`}
                      >
                        <Info className="h-3 w-3" aria-hidden /> Estimated · {m.estimate_method}
                      </span>
                    ) : (
                      <span className="text-[11px] text-slate-400">Published</span>
                    )}
                  </td>
                  <td className="max-w-[22rem] truncate px-5 text-xs text-slate-500" title={m.source}>
                    {m.publisher} · {m.source}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <details className="card group mt-4">
        <summary className="card-title flex cursor-pointer list-none items-center justify-between">
          Inputs used
          <span className="text-xs font-normal text-slate-500 group-open:hidden">Show {inputs.length}</span>
          <span className="hidden text-xs font-normal text-slate-500 group-open:inline">Hide</span>
        </summary>
        <dl className="mt-4 grid gap-x-8 gap-y-2 text-sm sm:grid-cols-2 lg:grid-cols-3">
          {inputs.map(([k, v]) => (
            <div key={k} className="flex justify-between gap-3 border-b border-dashed border-slate-100 pb-1.5">
              <dt className="text-slate-500">{FIELDS[k]?.label ?? REPORT_LABELS[k] ?? k.replaceAll("_", " ")}</dt>
              <dd className="text-right tabular text-ink">
                {v == null ? "–" : typeof v === "number" ? (FIELDS[k]?.yesNo ? (v ? "Yes" : "No") : num(v)) : v}
              </dd>
            </div>
          ))}
        </dl>
      </details>

      <p className="mt-6 text-xs leading-relaxed text-slate-500">
        Model {a.model.family} ({a.model.name}), bundle {a.model.version}. Assessment {a.id}. Contributions are in log-odds and show how each
        factor moved this borrower&apos;s score away from the average borrower. {a.disclaimer}
      </p>
    </>
  );
}

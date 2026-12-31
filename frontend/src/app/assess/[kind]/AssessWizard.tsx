"use client";

import {
  ArrowLeft,
  ArrowRight,
  Building2,
  CalendarDays,
  Check,
  CircleAlert,
  ClipboardCheck,
  Coins,
  FileSpreadsheet,
  History as HistoryIcon,
  Landmark,
  Loader2,
  ShieldCheck,
  Sparkles,
  Wallet,
  type LucideIcon,
} from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import { useApi } from "@/components/ApiProvider";
import { Callout } from "@/components/ui";
import { unwrap, type FieldSpec, type FormSpec, type InputValue, type Kind, type RepaymentMonth } from "@/lib/api";
import { loanRefError } from "@/lib/decisions";
import { FIELDS, SECTIONS } from "@/lib/fields";
import { monthLabel, num } from "@/lib/format";
import RepaymentEditor, { historyProblems } from "./RepaymentEditor";

type Values = Record<string, string>;
type Step = { id: string; title: string; icon: LucideIcon; description: string };

const SECTION_META: Record<string, { icon: LucideIcon; description: (k: Kind) => string }> = {
  Business: { icon: Building2, description: () => "Who the borrower is and where they operate." },
  "Financial statements": { icon: FileSpreadsheet, description: () => "From the latest accounts. Optional ratios can be left blank if not available." },
  "Credit history": { icon: Landmark, description: () => "From the CRIB report and the bank's own records." },
  "Loan terms": { icon: Coins, description: (k) => (k === "application" ? "The facility being requested." : "The current facility.") },
  Collateral: { icon: ShieldCheck, description: () => "Security offered against the loan." },
  "Account behaviour": { icon: Wallet, description: () => "How the account has been running since disbursement." },
};

const blankMonth = (): RepaymentMonth => ({ paid_share: 1, days_past_due: 0, on_moratorium: false });

/** Months available for scoring, from the current month back to 2016 (where the training data starts). */
function monthsBack() {
  const now = new Date();
  const [y, m] = [now.getUTCFullYear(), now.getUTCMonth() + 1];
  const out: string[] = [];
  for (let i = 0; i <= 132; i++) {
    const d = new Date(Date.UTC(y, m - 1 - i, 1));
    if (d.getUTCFullYear() < 2016) break;
    out.push(`${d.getUTCFullYear()}-${String(d.getUTCMonth() + 1).padStart(2, "0")}`);
  }
  return out;
}

function isRequired(f: FieldSpec) {
  return f.type === "category" || (!f.missing_allowed && f.name !== "months_since_restructure");
}

export default function AssessWizard({ kind }: { kind: Kind }) {
  const api = useApi();
  const router = useRouter();
  const [spec, setSpec] = useState<FormSpec | null>(null);
  const [latest, setLatest] = useState<string | null>(null);
  const [values, setValues] = useState<Values>({});
  const [loanRef, setLoanRef] = useState("");
  const [history, setHistory] = useState<RepaymentMonth[]>(() => Array.from({ length: 12 }, blankMonth));
  const [period, setPeriod] = useState("");
  const [step, setStep] = useState(0);
  const [touched, setTouched] = useState<Set<string>>(new Set());
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [exampleIdx, setExampleIdx] = useState(0);

  useEffect(() => {
    unwrap(api.GET("/forms/{kind}", { params: { path: { kind } } }))
      .then(setSpec)
      .catch((e: Error) => setError(e.message));
    unwrap(api.GET("/health"))
      .then((h) => setLatest(h.scoring_period))
      .catch(() => undefined);
  }, [api, kind]);

  const bySection = useMemo(() => {
    const g: Record<string, FieldSpec[]> = {};
    for (const f of spec?.fields ?? []) (g[FIELDS[f.name]?.section ?? "Business"] ??= []).push(f);
    return g;
  }, [spec]);

  const steps: Step[] = useMemo(() => {
    const s: Step[] = SECTIONS.filter((x) => bySection[x]).map((x) => ({
      id: x,
      title: x,
      icon: SECTION_META[x]?.icon ?? Building2,
      description: SECTION_META[x]?.description(kind) ?? "",
    }));
    if (spec?.repayment_history)
      s.push({ id: "history", title: "Repayment history", icon: HistoryIcon, description: "The last 12 months of the current loan, oldest first." });
    s.push({ id: "review", title: "Review", icon: ClipboardCheck, description: "Check the inputs, then run the assessment." });
    return s;
  }, [bySection, spec, kind]);

  const missing = (section: string) => (bySection[section] ?? []).filter((f) => isRequired(f) && !values[f.name]);
  const allMissing = steps.flatMap((s) => missing(s.id).map((f) => ({ section: s.id, field: f })));
  const refError = loanRefError(loanRef);
  const refStep = steps[0].id;
  const monthsUsed = Number(values.months_since_disbursement) || 12;
  const histProblems = spec?.repayment_history ? historyProblems(history, monthsUsed) : [];
  const incomplete = (id: string) =>
    missing(id).length > 0 || (id === refStep && refError !== null) || (id === "history" && histProblems.length > 0);
  const stepDone = (s: Step) => s.id !== "review" && !incomplete(s.id) && touched.has(s.id);

  function set(name: string, v: string) {
    setValues((prev) => {
      const next = { ...prev, [name]: v };
      if (name === "loan_amount_lkr_mn" || name === "collateral_value_lkr_mn") {
        const amount = parseFloat(next.loan_amount_lkr_mn);
        const coll = parseFloat(next.collateral_value_lkr_mn);
        next.loan_to_value_ratio = amount > 0 && coll > 0 ? (amount / coll).toFixed(3) : "";
      }
      return next;
    });
  }

  async function loadExample() {
    setError(null);
    const ex = await unwrap(api.GET("/examples/{kind}", { params: { path: { kind }, query: { index: exampleIdx } } }));
    setExampleIdx((i) => i + 1);
    const v: Values = {};
    for (const [k, val] of Object.entries(ex)) if (val != null) v[k] = String(val);
    setValues(v);
    setTouched(new Set(steps.map((s) => s.id)));
    if (kind === "behavioural") {
      // Rebuild a monthly table from the example's recorded scores (score = 100 x share paid - 15 per 30 days late).
      const names = [
        "repayment_score_m01_oldest",
        ...Array.from({ length: 10 }, (_, i) => `repayment_score_m${String(i + 2).padStart(2, "0")}`),
        "repayment_score_m12_latest",
      ];
      const dpdNow = Number(ex.days_past_due_at_snapshot ?? 0);
      setHistory(
        names.map((n, i) => {
          const s = ex[n];
          const last = i === 11;
          return s == null
            ? { paid_share: null, days_past_due: 0, on_moratorium: true }
            : {
                paid_share: Math.min(1, Number(s) / 100 + (last ? (15 * Math.ceil(dpdNow / 30)) / 100 : 0)),
                days_past_due: last ? dpdNow : 0,
                on_moratorium: false,
              };
        }),
      );
    }
  }

  function go(i: number) {
    setTouched((t) => new Set(t).add(steps[step].id));
    setStep(Math.max(0, Math.min(steps.length - 1, i)));
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  async function submit() {
    if (!spec) return;
    if (refError) {
      setTouched(new Set(steps.map((s) => s.id)));
      setError(`Loan reference: ${refError}`);
      return;
    }
    if (allMissing.length) {
      setTouched(new Set(steps.map((s) => s.id)));
      setError(`Complete the required fields first: ${allMissing.map((m) => FIELDS[m.field.name]?.label ?? m.field.name).join(", ")}.`);
      return;
    }
    if (histProblems.length) {
      setTouched(new Set(steps.map((s) => s.id)));
      setError(`Repayment history: ${histProblems.map((p) => p.message).join(" ")}`);
      return;
    }
    setBusy(true);
    setError(null);
    const inputs: Record<string, InputValue> = {};
    for (const f of spec.fields) {
      const raw = values[f.name];
      if (raw === undefined || raw === "") continue;
      inputs[f.name] = f.type === "number" ? Number(raw) : raw;
    }
    try {
      const r = await unwrap(
        api.POST("/assess/{kind}", {
          params: { path: { kind } },
          body: { loan_ref: loanRef, inputs, repayment_history: spec.repayment_history ? history : undefined, scoring_period: period || undefined },
        }),
      );
      router.push(`/report/${r.id}`);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
      setBusy(false);
    }
  }

  const current = steps[step];

  return (
    <div>
      <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
        <div>
          <div className="mb-3 inline-flex rounded-xl bg-slate-200/70 p-1 text-sm">
            {(["application", "behavioural"] as const).map((k) => (
              <Link
                key={k}
                href={`/assess/${k}`}
                className={`rounded-lg px-3 py-1.5 transition ${k === kind ? "bg-white font-medium text-ink shadow-sm" : "text-slate-600 hover:text-ink"}`}
              >
                {k === "application" ? "New application" : "Existing borrower"}
              </Link>
            ))}
          </div>
          <h1 className="text-2xl font-semibold tracking-tight">{kind === "application" ? "Assess a new application" : "Review an existing borrower"}</h1>
          <p className="mt-1 text-sm text-slate-600">
            {kind === "application"
              ? "Uses only what is known at the decision date."
              : "Uses the current loan, the latest accounts and the last 12 months of repayment."}
          </p>
        </div>
        <div className="flex flex-wrap items-end gap-2">
          <label className="text-xs text-slate-600">
            <span className="mb-1 flex items-center gap-1">
              <CalendarDays className="h-3.5 w-3.5" aria-hidden /> Scoring month
            </span>
            <select className="input !w-60 !py-2" value={period} onChange={(e) => setPeriod(e.target.value)} aria-describedby="period-help">
              <option value="">Latest{latest ? ` (${monthLabel(latest)})` : ""}</option>
              {monthsBack().map((m) => (
                <option key={m} value={m}>
                  {monthLabel(m)}
                </option>
              ))}
            </select>
            <span id="period-help" className="mt-1 block text-[11px] text-slate-500">
              {period ? "Uses economic data for that month" : "Last full month"}; unpublished series are estimated and flagged
            </span>
          </label>
          <button type="button" className="btn btn-secondary mb-5" onClick={loadExample} disabled={!spec}>
            <Sparkles className="h-4 w-4" aria-hidden /> Load example
          </button>
        </div>
      </div>

      {!spec ? (
        <div className="card flex items-center gap-3 text-sm text-slate-500">
          {error ? (
            <>
              <CircleAlert className="h-4 w-4 text-critical" aria-hidden /> {error}
            </>
          ) : (
            <>
              <Loader2 className="h-4 w-4 animate-spin" aria-hidden /> Loading form…
            </>
          )}
        </div>
      ) : (
        <div className="grid gap-6 lg:grid-cols-[250px_minmax(0,1fr)]">
          <nav className="card h-fit !p-2 lg:sticky lg:top-6" aria-label="Steps">
            <ol>
              {steps.map((s, i) => {
                const done = stepDone(s);
                const warn = touched.has(s.id) && incomplete(s.id);
                const Icon = s.icon;
                return (
                  <li key={s.id}>
                    <button
                      type="button"
                      onClick={() => go(i)}
                      className={`flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-left text-sm transition ${
                        i === step ? "bg-brand-50 text-brand-800" : "text-slate-600 hover:bg-slate-50"
                      }`}
                      aria-current={i === step ? "step" : undefined}
                    >
                      <span
                        className={`flex h-7 w-7 shrink-0 items-center justify-center rounded-full text-xs font-semibold ring-1 ring-inset ${
                          done
                            ? "bg-emerald-50 text-emerald-700 ring-emerald-200"
                            : warn
                              ? "bg-amber-50 text-amber-700 ring-amber-200"
                              : i === step
                                ? "bg-brand-600 text-white ring-brand-600"
                                : "bg-white text-slate-500 ring-slate-200"
                        }`}
                      >
                        {done ? <Check className="h-3.5 w-3.5" aria-label="complete" /> : warn ? <CircleAlert className="h-3.5 w-3.5" aria-label="incomplete" /> : <Icon className="h-3.5 w-3.5" aria-hidden />}
                      </span>
                      <span className={i === step ? "font-medium" : ""}>{s.title}</span>
                    </button>
                  </li>
                );
              })}
            </ol>
          </nav>

          <div className="card !p-0">
            <div className="border-b border-slate-100 px-6 py-5">
              <div className="eyebrow">
                Step {step + 1} of {steps.length}
              </div>
              <h2 className="mt-1 text-lg font-semibold tracking-tight">{current.title}</h2>
              <p className="mt-0.5 text-sm text-slate-600">{current.description}</p>
              <div className="mt-4 h-1 rounded-full bg-slate-100">
                <div className="h-1 rounded-full bg-brand-500 transition-all" style={{ width: `${((step + 1) / steps.length) * 100}%` }} />
              </div>
            </div>

            <div className="px-6 py-6">
              {current.id === "history" ? (
                <RepaymentEditor history={history} setHistory={setHistory} monthsUsed={monthsUsed} />
              ) : current.id === "review" ? (
                <Review steps={steps} bySection={bySection} values={values} history={spec.repayment_history ? history : null} loanRef={loanRef} missing={allMissing} historyIssues={histProblems.length} go={go} formSpec={spec} />
              ) : (
                <div className="grid gap-x-5 gap-y-5 sm:grid-cols-2">
                  {current.id === refStep && (
                    <LoanRefField value={loanRef} onChange={setLoanRef} error={touched.has(refStep) || loanRef ? refError : null} />
                  )}
                  {bySection[current.id].map((f) => (
                    <Field
                      key={f.name}
                      spec={f}
                      formSpec={spec}
                      value={values[f.name] ?? ""}
                      onChange={(v) => set(f.name, v)}
                      invalid={touched.has(current.id) && isRequired(f) && !values[f.name]}
                    />
                  ))}
                </div>
              )}
              {error && (
                <div className="mt-6">
                  <Callout tone="red" icon={CircleAlert} title="The assessment could not run">
                    {error}
                  </Callout>
                </div>
              )}
            </div>

            <div className="flex items-center justify-between gap-3 rounded-b-2xl border-t border-slate-100 bg-slate-50/60 px-6 py-4">
              <button type="button" className="btn btn-ghost" onClick={() => go(step - 1)} disabled={step === 0}>
                <ArrowLeft className="h-4 w-4" aria-hidden /> Back
              </button>
              {current.id === "review" ? (
                <button type="button" className="btn btn-primary min-w-40" onClick={submit} disabled={busy}>
                  {busy ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden /> : <ShieldCheck className="h-4 w-4" aria-hidden />}
                  {busy ? "Scoring…" : "Run assessment"}
                </button>
              ) : (
                <button type="button" className="btn btn-primary" onClick={() => go(step + 1)}>
                  Next <ArrowRight className="h-4 w-4" aria-hidden />
                </button>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

function LoanRefField({ value, onChange, error }: { value: string; onChange: (v: string) => void; error: string | null }) {
  return (
    <div className="sm:col-span-2">
      <label htmlFor="loan-ref" className="mb-1.5 block text-sm font-medium text-slate-800">
        Loan or application reference
      </label>
      <input
        id="loan-ref"
        className="input"
        maxLength={40}
        autoComplete="off"
        value={value}
        onChange={(e) => onChange(e.target.value.trim())}
        aria-invalid={error !== null}
        aria-describedby="loan-ref-help"
      />
      <p id="loan-ref-help" className={`mt-1.5 text-xs ${error ? "text-critical" : "text-slate-500"}`}>
        {error ?? "The bank's own number, so this assessment can be traced to the loan. Never a name or NIC number."}
      </p>
    </div>
  );
}

function Field({
  spec,
  formSpec,
  value,
  onChange,
  invalid,
}: {
  spec: FieldSpec;
  formSpec: FormSpec;
  value: string;
  onChange: (v: string) => void;
  invalid: boolean;
}) {
  const meta = FIELDS[spec.name] ?? { label: spec.name, section: "Business" };
  const id = `f-${spec.name}`;
  const x = parseFloat(value);
  const unusual = spec.type === "number" && value !== "" && spec.p01 != null && spec.p99 != null && (x < spec.p01 || x > spec.p99);
  const select = (options: { value: string; label: string }[]) => (
    <select id={id} className="input" value={value} onChange={(e) => onChange(e.target.value)} aria-invalid={invalid}>
      <option value="">Select…</option>
      {options.map((o) => (
        <option key={o.value} value={o.value}>
          {o.label}
        </option>
      ))}
    </select>
  );
  let control: React.ReactNode;
  if (spec.name === "district")
    control = select(Object.keys(formSpec.districts).sort().map((d) => ({ value: d, label: `${d} · ${formSpec.districts[d]}` })));
  else if (spec.name === "sme_sector") control = select(Object.keys(formSpec.sectors).sort().map((s) => ({ value: s, label: s })));
  else if (spec.type === "category") control = select((spec.allowed ?? []).map((o) => ({ value: o, label: o })));
  else if (meta.yesNo)
    control = (
      <div className="inline-flex rounded-[10px] bg-slate-100 p-1" role="radiogroup" aria-labelledby={`${id}-label`}>
        {[
          ["0", "No"],
          ["1", "Yes"],
        ].map(([v, l]) => (
          <button
            key={v}
            type="button"
            role="radio"
            aria-checked={value === v}
            onClick={() => onChange(v)}
            className={`rounded-lg px-5 py-1.5 text-sm transition ${value === v ? "bg-white font-medium shadow-sm" : "text-slate-600"} ${
              invalid ? "ring-1 ring-critical/40" : ""
            }`}
          >
            {l}
          </button>
        ))}
      </div>
    );
  else
    control = (
      <div className="relative">
        <input
          id={id}
          type="number"
          inputMode="decimal"
          className={`input tabular ${meta.unit ? "pr-16" : ""}`}
          step={meta.step ?? "any"}
          value={value}
          placeholder={spec.median != null ? `typical ${num(spec.median)}` : ""}
          onChange={(e) => onChange(e.target.value)}
          aria-invalid={invalid}
          readOnly={spec.name === "loan_to_value_ratio"}
        />
        {meta.unit && <span className="pointer-events-none absolute inset-y-0 right-3 flex items-center text-xs text-slate-400">{meta.unit}</span>}
      </div>
    );
  return (
    <div className={spec.name === "district" || spec.name === "sme_sector" ? "" : ""}>
      <label htmlFor={id} id={`${id}-label`} className="mb-1.5 flex items-baseline justify-between gap-2 text-sm">
        <span className="font-medium text-slate-800">{meta.label}</span>
        {!isRequired(spec) && <span className="text-xs text-slate-400">optional</span>}
      </label>
      {control}
      {unusual ? (
        <p className="mt-1.5 text-xs text-amber-700">
          Unusual value: most loans in training were between {num(spec.p01!)} and {num(spec.p99!)}. Check before continuing.
        </p>
      ) : invalid ? (
        <p className="mt-1.5 text-xs text-critical">Required</p>
      ) : (
        meta.help && <p className="mt-1.5 text-xs text-slate-500">{meta.help}</p>
      )}
    </div>
  );
}

function Review({
  steps,
  bySection,
  values,
  history,
  loanRef,
  missing,
  historyIssues,
  go,
  formSpec,
}: {
  steps: Step[];
  bySection: Record<string, FieldSpec[]>;
  values: Values;
  history: RepaymentMonth[] | null;
  loanRef: string;
  missing: { section: string; field: FieldSpec }[];
  historyIssues: number;
  go: (i: number) => void;
  formSpec: FormSpec;
}) {
  const show = (f: FieldSpec) => {
    const v = values[f.name];
    if (!v) return <span className="text-slate-400">–</span>;
    if (FIELDS[f.name]?.yesNo) return v === "1" ? "Yes" : "No";
    if (f.name === "district") return `${v} · ${formSpec.districts[v] ?? ""}`;
    const u = FIELDS[f.name]?.unit;
    return f.type === "number" ? `${num(Number(v))}${u ? ` ${u}` : ""}` : v;
  };
  return (
    <div className="space-y-5">
      <p className="text-sm text-slate-600">
        Loan reference: <span className="font-medium text-ink">{loanRef || "–"}</span>
      </p>
      {missing.length > 0 && (
        <Callout tone="amber" icon={CircleAlert} title={`${missing.length} required field${missing.length > 1 ? "s" : ""} missing`}>
          <div className="flex flex-wrap gap-1.5 pt-1">
            {missing.map((m) => (
              <button
                key={m.field.name}
                type="button"
                onClick={() => go(steps.findIndex((s) => s.id === m.section))}
                className="rounded-md bg-white px-2 py-0.5 text-xs ring-1 ring-amber-200 hover:bg-amber-100"
              >
                {FIELDS[m.field.name]?.label ?? m.field.name}
              </button>
            ))}
          </div>
        </Callout>
      )}
      {steps
        .filter((s) => bySection[s.id])
        .map((s) => (
          <section key={s.id} className="rounded-xl border border-slate-100">
            <div className="flex items-center justify-between border-b border-slate-100 px-4 py-2.5">
              <h3 className="text-sm font-medium">{s.title}</h3>
              <button type="button" className="text-xs text-brand-600 hover:text-brand-800" onClick={() => go(steps.indexOf(s))}>
                Edit
              </button>
            </div>
            <dl className="grid gap-x-6 gap-y-2 px-4 py-3 text-sm sm:grid-cols-2">
              {bySection[s.id].map((f) => (
                <div key={f.name} className="flex justify-between gap-3 border-b border-dashed border-slate-100 pb-1.5 last:border-0">
                  <dt className="text-slate-500">{FIELDS[f.name]?.label ?? f.name}</dt>
                  <dd className="text-right tabular text-ink">{show(f)}</dd>
                </div>
              ))}
            </dl>
          </section>
        ))}
      {history && (
        <section className="rounded-xl border border-slate-100 px-4 py-3 text-sm">
          <div className="flex items-center justify-between">
            <h3 className="font-medium">Repayment history</h3>
            <button type="button" className="text-xs text-brand-600 hover:text-brand-800" onClick={() => go(steps.findIndex((s) => s.id === "history"))}>
              Edit
            </button>
          </div>
          <p className="mt-1 text-slate-600">
            {history.filter((m) => m.on_moratorium).length} months on moratorium, {history.filter((m) => (m.days_past_due ?? 0) > 0).length} months paid
            late, worst {Math.max(...history.map((m) => m.days_past_due ?? 0))} days past due.
          </p>
          {historyIssues > 0 && (
            <p className="mt-1 flex items-center gap-1.5 text-red-700">
              <CircleAlert className="h-4 w-4" aria-hidden /> {historyIssues} month{historyIssues > 1 ? "s" : ""} cannot happen as entered. Fix
              the repayment history before running the assessment.
            </p>
          )}
        </section>
      )}
    </div>
  );
}

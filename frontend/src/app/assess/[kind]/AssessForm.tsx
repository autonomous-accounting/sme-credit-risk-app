"use client";

import { useRouter } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import { api, type FieldSpec, type FormSpec, type Kind, type RepaymentMonth } from "@/lib/api";
import { FIELDS, SECTIONS } from "@/lib/fields";

type Values = Record<string, string>;

const EMPTY_MONTH: RepaymentMonth = { paid_share: 1, days_past_due: 0, on_moratorium: false };

export default function AssessForm({ kind }: { kind: Kind }) {
  const router = useRouter();
  const [spec, setSpec] = useState<FormSpec | null>(null);
  const [values, setValues] = useState<Values>({});
  const [history, setHistory] = useState<RepaymentMonth[]>(Array.from({ length: 12 }, () => ({ ...EMPTY_MONTH })));
  const [period, setPeriod] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [exampleIdx, setExampleIdx] = useState(0);

  useEffect(() => {
    api.form(kind).then(setSpec).catch((e) => setError(String(e.message ?? e)));
  }, [kind]);

  const bySection = useMemo(() => {
    const groups: Record<string, FieldSpec[]> = {};
    for (const f of spec?.fields ?? []) {
      const section = FIELDS[f.name]?.section ?? "Business";
      (groups[section] ??= []).push(f);
    }
    return groups;
  }, [spec]);

  function set(name: string, v: string) {
    setValues((prev) => {
      const next = { ...prev, [name]: v };
      const amount = parseFloat(next.loan_amount_lkr_mn);
      const coll = parseFloat(next.collateral_value_lkr_mn);
      if ((name === "loan_amount_lkr_mn" || name === "collateral_value_lkr_mn") && amount > 0) {
        next.loan_to_value_ratio = coll > 0 ? (amount / coll).toFixed(3) : "";
      }
      return next;
    });
  }

  async function loadExample() {
    const ex = await api.example(kind, exampleIdx);
    setExampleIdx((i) => i + 1);
    const v: Values = {};
    for (const [k, val] of Object.entries(ex)) v[k] = String(val);
    setValues(v);
    if (kind === "behavioural") {
      // Approximate a monthly table from the example's recorded scores: paid share = score / 100.
      const names = ["repayment_score_m01_oldest", ...Array.from({ length: 10 }, (_, i) => `repayment_score_m${String(i + 2).padStart(2, "0")}`), "repayment_score_m12_latest"];
      const dpdNow = Number(ex.days_past_due_at_snapshot ?? 0);
      setHistory(
        names.map((n, i) => {
          const s = ex[n];
          const last = i === 11;
          return s === undefined
            ? { paid_share: null, days_past_due: 0, on_moratorium: false }
            : { paid_share: Math.min(1, Number(s) / 100 + (last ? (15 * Math.ceil(dpdNow / 30)) / 100 : 0)), days_past_due: last ? dpdNow : 0, on_moratorium: false };
        }),
      );
    }
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!spec) return;
    setBusy(true);
    setError(null);
    const inputs: Record<string, unknown> = {};
    for (const f of spec.fields) {
      const raw = values[f.name];
      if (raw === undefined || raw === "") continue;
      inputs[f.name] = f.type === "number" ? Number(raw) : raw;
    }
    try {
      const r = await api.assess(kind, {
        inputs,
        repayment_history: kind === "behavioural" ? history : undefined,
        scoring_period: period || undefined,
      });
      router.push(`/report/${r.id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
      setBusy(false);
    }
  }

  if (!spec) return <div className="card text-sm text-slate-500">{error ?? "Loading form..."}</div>;

  return (
    <form onSubmit={submit} className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">{kind === "application" ? "New loan application" : "Existing borrower"}</h1>
          <p className="mt-1 text-sm text-slate-600">
            {kind === "application"
              ? "Information available at the decision date."
              : "Current loan, latest accounts and the last 12 months of repayment."}
          </p>
        </div>
        <div className="flex items-end gap-3">
          <label className="text-sm">
            <span className="mb-1 block text-slate-600">Scoring month (optional)</span>
            <input className="input w-36" placeholder="latest" value={period} onChange={(e) => setPeriod(e.target.value)} pattern="\d{4}-\d{2}" />
          </label>
          <button type="button" className="btn-secondary" onClick={loadExample}>
            Load example
          </button>
        </div>
      </div>

      {SECTIONS.filter((s) => bySection[s]).map((section) => (
        <fieldset key={section} className="card">
          <legend className="px-1 text-sm font-medium text-slate-700">{section}</legend>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {bySection[section].map((f) => (
              <Field key={f.name} spec={f} value={values[f.name] ?? ""} onChange={(v) => set(f.name, v)} formSpec={spec} />
            ))}
          </div>
        </fieldset>
      ))}

      {spec.repayment_history && <RepaymentTable history={history} setHistory={setHistory} />}

      {error && <div className="rounded-md border border-red-200 bg-red-50 p-3 text-sm text-red-800">{error}</div>}
      <div className="flex justify-end">
        <button type="submit" className="btn-primary" disabled={busy}>
          {busy ? "Scoring..." : "Assess"}
        </button>
      </div>
    </form>
  );
}

function Field({ spec, value, onChange, formSpec }: { spec: FieldSpec; value: string; onChange: (v: string) => void; formSpec: FormSpec }) {
  const meta = FIELDS[spec.name] ?? { label: spec.name, section: "Business" };
  const id = `f-${spec.name}`;
  let control: React.ReactNode;
  if (spec.name === "district" || spec.name === "sme_sector") {
    const options = spec.name === "district" ? Object.keys(formSpec.districts).sort() : Object.keys(formSpec.sectors).sort();
    control = (
      <select id={id} className="input" value={value} onChange={(e) => onChange(e.target.value)} required>
        <option value="">Select...</option>
        {options.map((o) => (
          <option key={o} value={o}>
            {o}
            {spec.name === "district" ? ` (${formSpec.districts[o]})` : ""}
          </option>
        ))}
      </select>
    );
  } else if (spec.type === "category") {
    control = (
      <select id={id} className="input" value={value} onChange={(e) => onChange(e.target.value)} required>
        <option value="">Select...</option>
        {spec.allowed?.map((o) => (
          <option key={o} value={o}>
            {o}
          </option>
        ))}
      </select>
    );
  } else if (meta.yesNo) {
    control = (
      <select id={id} className="input" value={value} onChange={(e) => onChange(e.target.value)} required>
        <option value="">Select...</option>
        <option value="0">No</option>
        <option value="1">Yes</option>
      </select>
    );
  } else {
    control = (
      <input
        id={id}
        type="number"
        className="input"
        step={meta.step ?? "any"}
        value={value}
        placeholder={spec.median !== undefined ? `typical ${fmt(spec.median)}` : ""}
        onChange={(e) => onChange(e.target.value)}
        required={!spec.missing_allowed}
      />
    );
  }
  return (
    <label htmlFor={id} className="text-sm">
      <span className="mb-1 block text-slate-700">
        {meta.label}
        {meta.unit && <span className="text-slate-400"> ({meta.unit})</span>}
        {spec.missing_allowed && <span className="text-slate-400"> · optional</span>}
      </span>
      {control}
      {meta.help && <span className="mt-1 block text-xs text-slate-500">{meta.help}</span>}
    </label>
  );
}

function RepaymentTable({ history, setHistory }: { history: RepaymentMonth[]; setHistory: (h: RepaymentMonth[]) => void }) {
  const label = (i: number) => (i === 11 ? "Latest month" : `${11 - i} month${11 - i === 1 ? "" : "s"} before`);
  function update(i: number, patch: Partial<RepaymentMonth>) {
    setHistory(history.map((m, j) => (j === i ? { ...m, ...patch } : m)));
  }
  return (
    <fieldset className="card">
      <legend className="px-1 text-sm font-medium text-slate-700">Repayment history (last 12 months, oldest first)</legend>
      <p className="mb-3 text-xs text-slate-500">
        Share paid = amount paid / instalment due that month. For a month under a full moratorium, leave the share blank and tick the box.
        Months before disbursement are ignored automatically.
      </p>
      <table className="w-full text-sm">
        <thead className="text-left text-xs text-slate-500">
          <tr>
            <th className="py-1">Month</th>
            <th>Share of instalment paid</th>
            <th>Days past due at month end</th>
            <th>On moratorium</th>
          </tr>
        </thead>
        <tbody>
          {history.map((m, i) => (
            <tr key={i} className="border-t border-slate-100">
              <td className="py-1.5 text-slate-600">{label(i)}</td>
              <td>
                <input
                  type="number"
                  step="0.01"
                  min={0}
                  max={1.5}
                  className="input w-28"
                  value={m.paid_share ?? ""}
                  onChange={(e) => update(i, { paid_share: e.target.value === "" ? null : Number(e.target.value) })}
                />
              </td>
              <td>
                <input
                  type="number"
                  step="1"
                  min={0}
                  max={120}
                  className="input w-28"
                  value={m.days_past_due}
                  onChange={(e) => update(i, { days_past_due: Number(e.target.value || 0) })}
                />
              </td>
              <td>
                <input type="checkbox" checked={m.on_moratorium} onChange={(e) => update(i, { on_moratorium: e.target.checked })} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </fieldset>
  );
}

function fmt(x: number) {
  return Math.abs(x) >= 1000 ? Math.round(x).toLocaleString() : Number(x.toPrecision(3)).toString();
}

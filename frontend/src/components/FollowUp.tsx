"use client";

import { CircleAlert, ClipboardCheck, Flag, Loader2 } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { useApi } from "@/components/ApiProvider";
import { Callout } from "@/components/ui";
import { unwrap, type Assessment, type Decision, type OutcomeStatus } from "@/lib/api";
import { DECISION_LABELS, DECISIONS, OUTCOME_LABELS } from "@/lib/decisions";
import { dateTime } from "@/lib/format";

/** What happened after the score: the officer's decision and, later, the loan's outcome. Entries are never edited:
 * a correction is a new entry, and the earlier ones stay listed. */
export default function FollowUp({ a, canRecordOutcome }: { a: Assessment; canRecordOutcome: boolean }) {
  return (
    <div className="mt-4 grid gap-4 lg:grid-cols-2">
      <DecisionCard a={a} />
      <OutcomeCard a={a} canRecord={canRecordOutcome} />
    </div>
  );
}

/** Runs a save, then reloads the page data so every part of the report shows the stored state. */
function useSave() {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  async function save(call: () => Promise<unknown>, done: () => void) {
    setBusy(true);
    setError(null);
    try {
      await call();
      done();
      router.refresh();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }
  return { busy, error, save };
}

function DecisionCard({ a }: { a: Assessment }) {
  const api = useApi();
  const { busy, error, save } = useSave();
  const [decision, setDecision] = useState<Decision | "">("");
  const [reason, setReason] = useState("");
  const override = decision !== "" && !a.in_line_decisions.includes(decision);
  const ready = decision !== "" && (!override || reason.trim().length >= 10);

  return (
    <section className="card">
      <h2 className="card-title mb-3 flex items-center gap-2">
        <ClipboardCheck className="h-4 w-4 text-brand-600" aria-hidden /> Decision
      </h2>
      {a.decisions.length === 0 && <p className="mb-3 text-sm text-slate-500">No decision recorded yet.</p>}
      <ol className="mb-4 space-y-2 empty:hidden" aria-label="Recorded decisions">
        {a.decisions.map((d, i) => (
          <li key={d.recorded_at} className={`text-sm ${i ? "text-slate-500" : "text-ink"}`}>
            <span className="font-medium">{DECISION_LABELS[d.decision]}</span>
            {d.override && <span className="ml-2 rounded-md bg-amber-50 px-1.5 py-0.5 text-[11px] text-amber-800 ring-1 ring-inset ring-amber-200">Override</span>}
            {i > 0 && <span className="ml-2 text-xs">(replaced)</span>}
            <div className="text-xs text-slate-500">
              {dateTime(d.recorded_at)}
              {d.recorded_by && ` · ${d.recorded_by}`}
            </div>
            {d.reason && <p className="mt-0.5 text-slate-600">{d.reason}</p>}
          </li>
        ))}
      </ol>
      <form
        className="no-print space-y-3 border-t border-slate-100 pt-4"
        onSubmit={(e) => {
          e.preventDefault();
          if (!ready) return;
          save(
            () =>
              unwrap(
                api.POST("/assessments/{assessment_id}/decision", {
                  params: { path: { assessment_id: a.id } },
                  body: { decision, reason: reason.trim() || null },
                }),
              ),
            () => {
              setDecision("");
              setReason("");
            },
          );
        }}
      >
        <label className="block text-sm">
          <span className="mb-1.5 block font-medium text-slate-800">{a.decisions.length ? "Change the decision" : "Your decision"}</span>
          <select className="input" value={decision} onChange={(e) => setDecision(e.target.value as Decision | "")}>
            <option value="">Select…</option>
            {DECISIONS[a.kind].map((d) => (
              <option key={d} value={d}>
                {DECISION_LABELS[d]}
              </option>
            ))}
          </select>
        </label>
        {decision !== "" && (
          <label className="block text-sm">
            <span className="mb-1.5 block font-medium text-slate-800">
              {override ? "Reason for the override" : "Note"} {!override && <span className="text-xs font-normal text-slate-400">optional</span>}
            </span>
            <textarea className="input min-h-20" maxLength={1000} value={reason} onChange={(e) => setReason(e.target.value)} aria-describedby="reason-help" />
            <span id="reason-help" className={`mt-1 block text-xs ${override ? "text-amber-700" : "text-slate-500"}`}>
              {override && "This differs from the suggested action, so a reason of at least 10 characters is required. "}
              Do not enter names, NIC numbers or contact details.
            </span>
          </label>
        )}
        {error && (
          <Callout tone="red" icon={CircleAlert} title="Not saved">
            {error}
          </Callout>
        )}
        <button type="submit" className="btn btn-primary" disabled={!ready || busy}>
          {busy && <Loader2 className="h-4 w-4 animate-spin" aria-hidden />} Save decision
        </button>
      </form>
    </section>
  );
}

function OutcomeCard({ a, canRecord }: { a: Assessment; canRecord: boolean }) {
  const api = useApi();
  const { busy, error, save } = useSave();
  const [status, setStatus] = useState<OutcomeStatus | "">("");
  const [observed, setObserved] = useState("");
  const [defaulted, setDefaulted] = useState("");
  const [note, setNote] = useState("");
  const ready = status !== "" && observed !== "" && (status !== "defaulted" || defaulted !== "");

  return (
    <section className="card">
      <h2 className="card-title mb-3 flex items-center gap-2">
        <Flag className="h-4 w-4 text-brand-600" aria-hidden /> Loan outcome
      </h2>
      {a.outcomes.length === 0 && (
        <p className="mb-3 text-sm text-slate-500">
          Not known yet. Record it about 12 months after the scoring month, so the score can be compared with what happened.
        </p>
      )}
      <ol className="mb-4 space-y-2 empty:hidden" aria-label="Recorded outcomes">
        {a.outcomes.map((o, i) => (
          <li key={o.recorded_at} className={`text-sm ${i ? "text-slate-500" : "text-ink"}`}>
            <span className="font-medium">{OUTCOME_LABELS[o.status]}</span>
            {i > 0 && <span className="ml-2 text-xs">(replaced)</span>}
            <div className="text-xs text-slate-500">
              Checked {o.observed_on}
              {o.default_date && ` · defaulted ${o.default_date}`}
              {o.recorded_by && ` · ${o.recorded_by}`}
            </div>
            {o.note && <p className="mt-0.5 text-slate-600">{o.note}</p>}
          </li>
        ))}
      </ol>
      {!canRecord ? (
        <p className="no-print text-xs text-slate-500">A manager or administrator records the outcome.</p>
      ) : (
        <form
          className="no-print space-y-3 border-t border-slate-100 pt-4"
          onSubmit={(e) => {
            e.preventDefault();
            if (!ready) return;
            save(
              () =>
                unwrap(
                  api.POST("/assessments/{assessment_id}/outcome", {
                    params: { path: { assessment_id: a.id } },
                    body: { status, observed_on: observed, default_date: status === "defaulted" ? defaulted : null, note: note.trim() || null },
                  }),
                ),
              () => {
                setStatus("");
                setObserved("");
                setDefaulted("");
                setNote("");
              },
            );
          }}
        >
          <div className="grid gap-3 sm:grid-cols-2">
            <label className="block text-sm">
              <span className="mb-1.5 block font-medium text-slate-800">Status</span>
              <select className="input" value={status} onChange={(e) => setStatus(e.target.value as OutcomeStatus | "")}>
                <option value="">Select…</option>
                {(Object.keys(OUTCOME_LABELS) as OutcomeStatus[]).map((s) => (
                  <option key={s} value={s}>
                    {OUTCOME_LABELS[s]}
                  </option>
                ))}
              </select>
            </label>
            <label className="block text-sm">
              <span className="mb-1.5 block font-medium text-slate-800">Date checked</span>
              <input type="date" className="input" value={observed} onChange={(e) => setObserved(e.target.value)} />
            </label>
            {status === "defaulted" && (
              <label className="block text-sm">
                <span className="mb-1.5 block font-medium text-slate-800">Date it reached 90 days past due</span>
                <input type="date" className="input" value={defaulted} onChange={(e) => setDefaulted(e.target.value)} />
              </label>
            )}
          </div>
          <label className="block text-sm">
            <span className="mb-1.5 block font-medium text-slate-800">
              Note <span className="text-xs font-normal text-slate-400">optional</span>
            </span>
            <input className="input" maxLength={1000} value={note} onChange={(e) => setNote(e.target.value)} />
          </label>
          {error && (
            <Callout tone="red" icon={CircleAlert} title="Not saved">
              {error}
            </Callout>
          )}
          <button type="submit" className="btn btn-secondary" disabled={!ready || busy}>
            {busy && <Loader2 className="h-4 w-4 animate-spin" aria-hidden />} Save outcome
          </button>
        </form>
      )}
    </section>
  );
}

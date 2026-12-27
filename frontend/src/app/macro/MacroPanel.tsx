"use client";

import { CalendarCheck2, CircleAlert, CircleCheck, Clock, Database, Loader2, Lock, PenLine, RefreshCw } from "lucide-react";
import { useState } from "react";
import { useApi } from "@/components/ApiProvider";
import Sparkline from "@/components/charts/Sparkline";
import { Callout, PageHeader, StatTile } from "@/components/ui";
import { unwrap, type MacroHistory, type MacroStatus, type RefreshResponse } from "@/lib/api";
import { monthLabel, num } from "@/lib/format";

const AUTO = new Set(["usd_lkr"]);
const DECIMALS: Record<string, number> = { tourist_arrivals: 0, usd_lkr: 1, awpr_pct: 2, power_cut_hours: 1 };

export default function MacroPanel({ initialStatus, initialHistory, isAdmin }: { initialStatus: MacroStatus; initialHistory: MacroHistory; isAdmin: boolean }) {
  const api = useApi();
  const [status, setStatus] = useState(initialStatus);
  const [history, setHistory] = useState(initialHistory);
  const [refresh, setRefresh] = useState<RefreshResponse | null>(null);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [form, setForm] = useState({ series: initialStatus.behind_latest[0]?.series ?? "ccpi_yoy_pct", period: "", value: "", source: "" });

  async function reload() {
    const [s, h] = await Promise.all([unwrap(api.GET("/macro/status")), unwrap(api.GET("/macro/history", { params: { query: { months: 48 } } }))]);
    setStatus(s);
    setHistory(h);
  }

  async function runRefresh() {
    setBusy(true);
    setMsg(null);
    try {
      setRefresh(await unwrap(api.POST("/macro/refresh")));
      await reload();
    } catch (e) {
      setMsg({ ok: false, text: e instanceof Error ? e.message : String(e) });
    } finally {
      setBusy(false);
    }
  }

  async function save(e: React.FormEvent) {
    e.preventDefault();
    setMsg(null);
    try {
      await unwrap(api.PUT("/macro/national", { body: { series: form.series, period: form.period, value: Number(form.value), source: form.source } }));
      setMsg({ ok: true, text: `Saved ${form.series} for ${monthLabel(form.period)}.` });
      setForm((f) => ({ ...f, value: "" }));
      await reload();
    } catch (err) {
      setMsg({ ok: false, text: err instanceof Error ? err.message : String(err) });
    }
  }

  const prefill = (series: string, last: string) => {
    const [y, m] = last.split("-").map(Number);
    const next = new Date(Date.UTC(y, m, 1));
    setForm((f) => ({ ...f, series, period: `${next.getUTCFullYear()}-${String(next.getUTCMonth() + 1).padStart(2, "0")}` }));
    document.getElementById("manual-entry")?.scrollIntoView({ behavior: "smooth" });
  };

  return (
    <>
      <PageHeader
        title="Economic data"
        subtitle="The real Sri Lankan series the models use, with source and month for every value."
        actions={
          isAdmin && (
            <button className="btn btn-primary" onClick={runRefresh} disabled={busy}>
              {busy ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden /> : <RefreshCw className="h-4 w-4" aria-hidden />}
              Refresh live sources
            </button>
          )
        }
      />

      <div className="grid gap-4 sm:grid-cols-3">
        <StatTile label="Assessments use" icon={CalendarCheck2} value={monthLabel(status.complete_period)} sub="Latest month in which every series is published" />
        <StatTile label="Latest data" icon={Database} value={monthLabel(status.latest_period)} sub="Newest month of any series" />
        <StatTile
          label="Series to update"
          icon={Clock}
          value={status.behind_latest.length}
          sub={status.behind_latest.length ? `Needed to move assessments to ${monthLabel(status.latest_period)}` : "Everything is current"}
        />
      </div>

      {status.behind_latest.length > 0 && (
        <div className="mt-4">
          <Callout tone="amber" icon={CircleAlert} title={`To score at ${monthLabel(status.latest_period)}, enter these series from official releases`}>
            <div className="flex flex-wrap gap-1.5 pt-1">
              {status.behind_latest.map((b) => (
                <button
                  key={b.series}
                  type="button"
                  disabled={!isAdmin}
                  onClick={() => prefill(b.series, b.last)}
                  className="rounded-md bg-white px-2 py-0.5 text-xs ring-1 ring-amber-200 enabled:hover:bg-amber-100"
                >
                  {b.label} <span className="text-amber-700/70">last {monthLabel(b.last)}</span>
                </button>
              ))}
            </div>
            <p className="pt-1 text-xs text-amber-800/80">
              Scoring stops at the last complete month on purpose: carrying old values forward would make the model&apos;s 12-month change
              features invent movements that never happened.
            </p>
          </Callout>
        </div>
      )}

      {refresh && (
        <div className="mt-4 space-y-2">
          {refresh.results.map((r, i) => (
            <Callout key={i} tone={r.ok ? "blue" : "red"} icon={r.ok ? CircleCheck : CircleAlert} title={r.ok ? `Updated ${r.series}` : `Failed: ${r.source}`}>
              {r.ok ? (r.months ? `${r.months} · ${r.values_written} values` : `${monthLabel(r.period ?? "")}: ${num(r.value ?? 0)}`) : r.error}
            </Callout>
          ))}
        </div>
      )}

      <div className="mt-4 grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
        {status.series.map((s) => (
          <section key={s.series} className="card">
            <div className="flex items-start justify-between gap-2">
              <div className="min-w-0">
                <h2 className="truncate text-sm font-medium text-ink" title={s.label}>
                  {s.label}
                </h2>
                <div className="text-[11px] text-slate-500">{s.publisher}</div>
              </div>
              {AUTO.has(s.series) ? (
                <span className="shrink-0 rounded-md bg-brand-50 px-1.5 py-0.5 text-[10px] font-medium text-brand-700 ring-1 ring-inset ring-brand-100">Live</span>
              ) : s.stale ? (
                <span className="inline-flex shrink-0 items-center gap-1 rounded-md bg-amber-50 px-1.5 py-0.5 text-[10px] font-medium text-amber-800 ring-1 ring-inset ring-amber-200">
                  <Clock className="h-3 w-3" aria-hidden /> {s.months_stale} mo old
                </span>
              ) : (
                <span className="shrink-0 rounded-md bg-slate-50 px-1.5 py-0.5 text-[10px] text-slate-500 ring-1 ring-inset ring-slate-200">Manual</span>
              )}
            </div>
            <div className="mt-3 flex items-baseline gap-2">
              <span className="text-2xl font-semibold tracking-tight tabular">{num(s.value)}</span>
              <span className="text-xs text-slate-500">{monthLabel(s.period)}</span>
            </div>
            <div className="mt-3">
              <Sparkline label={s.label} values={history.series[s.series] ?? []} periods={history.periods} decimals={DECIMALS[s.series] ?? 1} height={48} />
            </div>
            <div className="mt-2 truncate text-[11px] text-slate-400" title={s.source}>
              {s.source}
            </div>
          </section>
        ))}
      </div>
      <p className="mt-2 text-xs text-slate-500">Last 48 months. Gaps are months with no published value. District rainfall (25 districts) refreshes with the live sources.</p>

      <section id="manual-entry" className="card mt-6">
        <h2 className="card-title flex items-center gap-2">
          <PenLine className="h-4 w-4 text-slate-500" aria-hidden /> Enter an official value
        </h2>
        {!isAdmin ? (
          <p className="mt-2 flex items-center gap-2 text-sm text-slate-600">
            <Lock className="h-4 w-4 text-slate-400" aria-hidden /> Only administrators can change economic data.
          </p>
        ) : (
          <form onSubmit={save} className="mt-4 grid gap-4 sm:grid-cols-2 lg:grid-cols-[1.4fr_0.8fr_0.8fr_1.6fr_auto] lg:items-end">
            <label className="text-sm">
              <span className="mb-1.5 block font-medium text-slate-800">Series</span>
              <select className="input" value={form.series} onChange={(e) => setForm({ ...form, series: e.target.value })}>
                {status.series.map((s) => (
                  <option key={s.series} value={s.series}>
                    {s.label}
                  </option>
                ))}
              </select>
            </label>
            <label className="text-sm">
              <span className="mb-1.5 block font-medium text-slate-800">Month</span>
              <input type="month" className="input" required value={form.period} onChange={(e) => setForm({ ...form, period: e.target.value })} />
            </label>
            <label className="text-sm">
              <span className="mb-1.5 block font-medium text-slate-800">Value</span>
              <input type="number" step="any" className="input tabular" required value={form.value} onChange={(e) => setForm({ ...form, value: e.target.value })} />
            </label>
            <label className="text-sm">
              <span className="mb-1.5 block font-medium text-slate-800">Source</span>
              <input className="input" required minLength={3} placeholder="e.g. CBSL press release, 30 Jan 2026" value={form.source} onChange={(e) => setForm({ ...form, source: e.target.value })} />
            </label>
            <button className="btn btn-primary">Save value</button>
          </form>
        )}
        {msg && (
          <div className="mt-4">
            <Callout tone={msg.ok ? "blue" : "red"} icon={msg.ok ? CircleCheck : CircleAlert}>
              {msg.text}
            </Callout>
          </div>
        )}
        <p className="mt-4 text-xs text-slate-500">For quarterly series (GDP, sector growth, unemployment), enter the latest quarterly figure for each month of the quarter.</p>
      </section>
    </>
  );
}

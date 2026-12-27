"use client";

import { CalendarCheck2, CircleAlert, CircleCheck, Clock, Loader2, Lock, PenLine, RefreshCw, Wand2 } from "lucide-react";
import { useState } from "react";
import { useApi } from "@/components/ApiProvider";
import Sparkline from "@/components/charts/Sparkline";
import { Callout, PageHeader, StatTile } from "@/components/ui";
import { unwrap, type MacroHistory, type MacroStatus, type RefreshResponse } from "@/lib/api";
import { dateTime, monthLabel, num } from "@/lib/format";

/** Series refreshed automatically from public APIs (IMF, Ceylon Petroleum Corporation, open.er-api). */
const AUTO = new Set(["ccpi_yoy_pct", "usd_lkr", "gdp_growth_total", "exports_usd_mn", "diesel_rs_l", "petrol92_rs_l"]);
const DECIMALS: Record<string, number> = { tourist_arrivals: 0, usd_lkr: 1, awpr_pct: 2, power_cut_hours: 1 };

export default function MacroPanel({ initialStatus, initialHistory, isAdmin }: { initialStatus: MacroStatus; initialHistory: MacroHistory; isAdmin: boolean }) {
  const api = useApi();
  const [status, setStatus] = useState(initialStatus);
  const [history, setHistory] = useState(initialHistory);
  const [refresh, setRefresh] = useState<RefreshResponse | null>(initialStatus.last_refresh ?? null);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const firstManual = initialStatus.estimated.find((e) => !AUTO.has(e.series))?.series ?? "awpr_pct";
  const [form, setForm] = useState({ series: firstManual, period: "", value: "", source: "" });
  const labelOf = (series?: string | null) =>
    series === "rainfall" ? "District rainfall" : (status.series.find((x) => x.series === series)?.label ?? series ?? "Source");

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
        <StatTile
          label="Assessments use"
          icon={CalendarCheck2}
          value={monthLabel(status.scoring_period)}
          sub="Last full month with published data"
        />
        <StatTile
          label="Estimated series"
          icon={Wand2}
          value={`${status.estimated.length} of ${status.series.length}`}
          sub={status.estimated.length ? `Not yet published for ${monthLabel(status.scoring_period)}` : "Every series published"}
        />
        <StatTile
          label="Last automatic update"
          icon={RefreshCw}
          value={refresh?.at ? dateTime(refresh.at) : "Not run yet"}
          sub={`${AUTO.size} series and rainfall update every 12 hours`}
        />
      </div>

      {status.estimated.length > 0 && (
        <div className="mt-4">
          <Callout tone="amber" icon={Wand2} title={`Estimated for ${monthLabel(status.scoring_period)}`}>
            <div className="flex flex-wrap gap-1.5 pt-1">
              {status.estimated.map((b) => {
                const manual = !AUTO.has(b.series);
                return (
                  <button
                    key={b.series}
                    type="button"
                    disabled={!isAdmin || !manual}
                    onClick={() => prefill(b.series, b.last)}
                    title={manual ? "Enter the official figure" : "Updates automatically when the source publishes it"}
                    className="rounded-md bg-white px-2 py-0.5 text-xs ring-1 ring-amber-200 enabled:hover:bg-amber-100"
                  >
                    {b.label}{" "}
                    <span className="text-amber-700/70">
                      {b.method}, last {monthLabel(b.last)}
                    </span>
                  </button>
                );
              })}
            </div>
            <p className="pt-1 text-xs text-amber-800/80">
              Seasonal series (tourist arrivals, exports, remittances) use the same month last year times their recent growth; the others are
              interpolated or carry their last published value. Reports mark every estimate. Entering the official figure replaces it.
            </p>
          </Callout>
        </div>
      )}

      {refresh && (
        <section className="card mt-4">
          <h2 className="card-title">
            {refresh.automatic ? "Last automatic update" : "Update results"}
            {refresh.at && <span className="ml-2 text-xs font-normal text-slate-500">{dateTime(refresh.at)}</span>}
          </h2>
          <ul className="mt-3 divide-y divide-slate-100 text-sm">
            {refresh.results.map((r, i) => (
              <li key={i} className="flex items-start gap-2 py-1.5">
                {r.ok ? (
                  <CircleCheck className="mt-0.5 h-4 w-4 shrink-0 text-[#0aac23]" aria-label="ok" />
                ) : (
                  <CircleAlert className="mt-0.5 h-4 w-4 shrink-0 text-[#dc3c3d]" aria-label="failed" />
                )}
                <span className="w-56 shrink-0 text-slate-800">{labelOf(r.series)}</span>
                <span className="min-w-0 text-slate-600">
                  {r.ok
                    ? r.values_written
                      ? `${r.months ?? monthLabel(r.period ?? "")} · ${r.values_written} value${r.values_written === 1 ? "" : "s"}`
                      : "No new values"
                    : r.error}
                  {r.source && <span className="block truncate text-[11px] text-slate-400">{r.source}</span>}
                </span>
              </li>
            ))}
          </ul>
        </section>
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
              <div className="flex shrink-0 gap-1">
                {s.estimated && (
                  <span
                    className="inline-flex items-center gap-1 rounded-md bg-amber-50 px-1.5 py-0.5 text-[10px] font-medium text-amber-800 ring-1 ring-inset ring-amber-200"
                    title={`${monthLabel(status.scoring_period)} uses ${num(s.value)} (${s.estimate_method})`}
                  >
                    <Clock className="h-3 w-3" aria-hidden /> Estimated
                  </span>
                )}
                {AUTO.has(s.series) ? (
                  <span className="rounded-md bg-brand-50 px-1.5 py-0.5 text-[10px] font-medium text-brand-700 ring-1 ring-inset ring-brand-100">Auto</span>
                ) : (
                  <span className="rounded-md bg-slate-50 px-1.5 py-0.5 text-[10px] text-slate-500 ring-1 ring-inset ring-slate-200">Manual</span>
                )}
              </div>
            </div>
            <div className="mt-3 flex items-baseline gap-2">
              <span className="text-2xl font-semibold tracking-tight tabular">{num(s.published_value)}</span>
              <span className="text-xs text-slate-500">{monthLabel(s.period)}</span>
            </div>
            {s.estimated && (
              <div className="text-[11px] text-amber-800">
                {monthLabel(status.scoring_period)} estimate: {num(s.value)} ({s.estimate_method})
              </div>
            )}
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

"use client";

import { useState } from "react";
import { api, type MacroSeries } from "@/lib/api";

type Behind = { series: string; label: string; last: string }[];

export default function MacroPanel({ initial, latest, complete, behind }: { initial: MacroSeries[]; latest: string; complete: string; behind: Behind }) {
  const [series, setSeries] = useState(initial);
  const [latestPeriod, setLatest] = useState(latest);
  const [completePeriod, setComplete] = useState(complete);
  const [behindList, setBehind] = useState(behind);
  const [token, setToken] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const [form, setForm] = useState({ series: initial[0]?.series ?? "", period: "", value: "", source: "" });
  const [busy, setBusy] = useState(false);

  async function reload() {
    const s = await api.macroStatus();
    setSeries(s.series);
    setLatest(s.latest_period);
    setComplete(s.complete_period);
    setBehind(s.behind_latest);
  }

  async function refresh() {
    setBusy(true);
    setMsg(null);
    try {
      const r = await api.macroRefresh(token || undefined);
      setMsg(
        r.results
          .map((x) => (x.ok ? `${x.series}: updated (${x.period ?? x.months})` : `${x.source}: failed (${x.error})`))
          .join(" · "),
      );
      await reload();
    } catch (e) {
      setMsg(e instanceof Error ? e.message : String(e));
    }
    setBusy(false);
  }

  async function save(e: React.FormEvent) {
    e.preventDefault();
    setMsg(null);
    try {
      await api.macroSet({ series: form.series, period: form.period, value: Number(form.value), source: form.source }, token || undefined);
      setMsg(`Saved ${form.series} for ${form.period}.`);
      setForm({ ...form, value: "" });
      await reload();
    } catch (err) {
      setMsg(err instanceof Error ? err.message : String(err));
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Macro data</h1>
          <p className="mt-1 text-sm text-slate-600">
            Assessments use <span className="font-mono">{completePeriod}</span>, the latest month in which every series is published. USD/LKR
            and district rainfall refresh automatically from public sources; enter the other series from official releases. For quarterly
            series (GDP, unemployment), enter the latest quarterly figure for each month.
          </p>
        </div>
        <div className="flex items-end gap-2">
          <input className="input w-44" type="password" placeholder="Admin token (if set)" value={token} onChange={(e) => setToken(e.target.value)} />
          <button className="btn-primary" onClick={refresh} disabled={busy}>
            {busy ? "Refreshing..." : "Refresh live sources"}
          </button>
        </div>
      </div>
      {msg && <div className="rounded-md border border-slate-200 bg-white p-3 text-sm">{msg}</div>}
      {behindList.length > 0 && (
        <div className="rounded-md border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900">
          To move assessments to <span className="font-mono">{latestPeriod}</span>, enter: {behindList.map((b) => `${b.label} (last ${b.last})`).join(", ")}.
        </div>
      )}

      <div className="card overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="text-left text-xs text-slate-500">
            <tr>
              <th className="py-1">Series</th>
              <th>Publisher</th>
              <th>Value</th>
              <th>Month</th>
              <th>Source</th>
            </tr>
          </thead>
          <tbody>
            {series.map((m) => (
              <tr key={m.series} className="border-t border-slate-100">
                <td className="py-1.5">{m.label}</td>
                <td className="text-slate-500">{m.publisher}</td>
                <td className="font-mono">{m.value.toLocaleString(undefined, { maximumFractionDigits: 2 })}</td>
                <td>
                  {m.period}
                  {m.stale && <span className="ml-2 rounded bg-amber-100 px-1.5 text-xs text-amber-800">{m.months_stale} months old</span>}
                </td>
                <td className="text-xs text-slate-500">{m.source}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <form onSubmit={save} className="card grid gap-3 sm:grid-cols-5">
        <div className="sm:col-span-5 text-sm font-medium">Enter a published value</div>
        <select className="input" value={form.series} onChange={(e) => setForm({ ...form, series: e.target.value })}>
          {series.map((m) => (
            <option key={m.series} value={m.series}>
              {m.label}
            </option>
          ))}
        </select>
        <input className="input" placeholder="YYYY-MM" pattern="\d{4}-\d{2}" required value={form.period} onChange={(e) => setForm({ ...form, period: e.target.value })} />
        <input className="input" type="number" step="any" placeholder="Value" required value={form.value} onChange={(e) => setForm({ ...form, value: e.target.value })} />
        <input className="input" placeholder="Source, e.g. CBSL press release 31 Jan" required minLength={3} value={form.source} onChange={(e) => setForm({ ...form, source: e.target.value })} />
        <button className="btn-primary" type="submit">
          Save
        </button>
      </form>
    </div>
  );
}

import { Activity, ArrowRight, CalendarClock, FilePlus2, Gauge as GaugeIcon, Inbox, ShieldAlert, UserRoundCheck } from "lucide-react";
import Link from "next/link";
import ActivityBars from "@/components/charts/ActivityBars";
import Sparkline from "@/components/charts/Sparkline";
import { TIERS, TierBadge } from "@/components/tier";
import { EmptyState, KindBadge, PageHeader, StatTile } from "@/components/ui";
import { unwrap } from "@/lib/api";
import { dateTime, monthLabel, num, pct } from "@/lib/format";
import { serverApi } from "@/lib/server-api";

export const dynamic = "force-dynamic";

const ECONOMY = [
  { key: "ccpi_yoy_pct", label: "Inflation", unit: "CCPI, % y/y", decimals: 1, suffix: "%" },
  { key: "awpr_pct", label: "Lending rate", unit: "AWPR, %", decimals: 2, suffix: "%" },
  { key: "usd_lkr", label: "USD/LKR", unit: "rupees per dollar", decimals: 1, suffix: "" },
  { key: "tourist_arrivals", label: "Tourist arrivals", unit: "per month", decimals: 0, suffix: "" },
];

export default async function Dashboard() {
  const api = serverApi();
  const [stats, recent, macro, history] = await Promise.all([
    unwrap(api.GET("/stats")),
    unwrap(api.GET("/assessments", { params: { query: { limit: 8 } } })),
    unwrap(api.GET("/macro/status")),
    unwrap(api.GET("/macro/history", { params: { query: { months: 36 } } })),
  ]);
  const highShare = stats.total ? stats.by_tier.filter((t) => t.tier.startsWith("High") || t.tier.startsWith("Critical")).reduce((s, t) => s + t.count, 0) / stats.total : null;
  const maxTier = Math.max(1, ...stats.by_tier.map((t) => t.count));
  const last30 = stats.last_30_days.reduce((s, d) => s + d.count, 0);

  return (
    <>
      <PageHeader
        title="Dashboard"
        subtitle="Credit risk assessments and the economic data behind them."
        actions={
          <>
            <Link href="/assess/behavioural" className="btn btn-secondary">
              <UserRoundCheck className="h-4 w-4" aria-hidden /> Existing borrower
            </Link>
            <Link href="/assess/application" className="btn btn-primary">
              <FilePlus2 className="h-4 w-4" aria-hidden /> New application
            </Link>
          </>
        }
      />

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatTile
          label="Assessments"
          icon={Activity}
          value={stats.total.toLocaleString()}
          sub={`${stats.by_kind.application ?? 0} applications · ${stats.by_kind.behavioural ?? 0} existing · ${last30} in 30 days`}
          href="/history"
        />
        <StatTile label="Average PD" icon={GaugeIcon} value={pct(stats.mean_pd)} sub="Mean 12-month probability of default" />
        <StatTile label="High or critical" icon={ShieldAlert} value={pct(highShare, 0)} sub="Share of assessments at 15% PD or more" />
        <StatTile
          label="Scoring month"
          icon={CalendarClock}
          value={monthLabel(macro.complete_period)}
          sub={
            macro.behind_latest.length ? (
              <span className="text-amber-700">
                {macro.behind_latest.length} series behind {monthLabel(macro.latest_period)}
              </span>
            ) : (
              "All series up to date"
            )
          }
          href="/macro"
        />
      </div>

      <div className="mt-4 grid gap-4 xl:grid-cols-3">
        <section className="card xl:col-span-2">
          <div className="mb-3 flex items-baseline justify-between">
            <h2 className="card-title">Activity, last 30 days</h2>
            <span className="text-xs text-slate-500">assessments per day</span>
          </div>
          <ActivityBars points={stats.last_30_days} />
        </section>
        <section className="card">
          <h2 className="card-title mb-4">Risk mix</h2>
          <div className="space-y-3.5">
            {TIERS.map((t) => {
              const c = stats.by_tier.find((x) => x.tier === t.key)?.count ?? 0;
              return (
                <div key={t.key}>
                  <div className="mb-1.5 flex items-center justify-between">
                    <TierBadge tier={t.key} />
                    <span className="text-sm tabular text-ink">
                      {c} <span className="text-xs text-slate-400">{stats.total ? pct(c / stats.total, 0) : ""}</span>
                    </span>
                  </div>
                  <div className="h-2 rounded-full bg-slate-100">
                    <div className="h-2 rounded-full" style={{ width: `${(c / maxTier) * 100}%`, background: t.color }} />
                  </div>
                </div>
              );
            })}
          </div>
          <p className="mt-4 text-xs text-slate-500">Tiers follow the model card: Low under 5%, Watch 5–15%, High 15–35%, Critical 35% and above.</p>
        </section>
      </div>

      <div className="mt-4 grid gap-4 xl:grid-cols-3">
        <section className="card xl:col-span-2 !p-0">
          <div className="flex items-center justify-between px-5 pb-3 pt-5">
            <h2 className="card-title">Recent assessments</h2>
            <Link href="/history" className="flex items-center gap-1 text-sm text-brand-600 hover:text-brand-800">
              View all <ArrowRight className="h-3.5 w-3.5" aria-hidden />
            </Link>
          </div>
          {recent.length === 0 ? (
            <EmptyState icon={Inbox} title="No assessments yet">
              Start with a new application or an existing borrower.
            </EmptyState>
          ) : (
            <table className="w-full text-sm">
              <thead className="border-y border-slate-100 bg-slate-50/60 text-left text-xs text-slate-500">
                <tr>
                  <th className="px-5 py-2 font-medium">Borrower</th>
                  <th className="px-3 py-2 font-medium">Type</th>
                  <th className="px-3 py-2 text-right font-medium">PD</th>
                  <th className="px-3 py-2 font-medium">Tier</th>
                  <th className="px-5 py-2 text-right font-medium">When</th>
                </tr>
              </thead>
              <tbody>
                {recent.map((a) => (
                  <tr key={a.id} className="group border-b border-slate-100 last:border-0 hover:bg-slate-50/70">
                    <td className="px-5 py-2.5">
                      <Link href={`/report/${a.id}`} className="font-medium text-ink group-hover:text-brand-700">
                        {a.sector ?? "–"}
                      </Link>
                      <div className="text-xs text-slate-500">{a.district ?? ""}</div>
                    </td>
                    <td className="px-3">
                      <KindBadge kind={a.kind} />
                    </td>
                    <td className="px-3 text-right font-medium tabular">{pct(a.pd)}</td>
                    <td className="px-3">
                      <TierBadge tier={a.tier} />
                    </td>
                    <td className="px-5 text-right text-xs text-slate-500">{dateTime(a.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </section>

        <section className="card">
          <div className="mb-1 flex items-baseline justify-between">
            <h2 className="card-title">Economy at a glance</h2>
            <Link href="/macro" className="text-xs text-brand-600 hover:text-brand-800">
              All series
            </Link>
          </div>
          <p className="mb-4 text-xs text-slate-500">Last 36 months. Model inputs use {monthLabel(macro.complete_period)}.</p>
          <div className="space-y-5">
            {ECONOMY.map((e) => {
              const s = macro.series.find((x) => x.series === e.key);
              return (
                <div key={e.key}>
                  <div className="mb-1 flex items-baseline justify-between">
                    <span className="text-sm text-slate-700">
                      {e.label} <span className="text-xs text-slate-400">{e.unit}</span>
                    </span>
                    <span className="text-sm font-medium tabular">
                      {s ? `${num(s.value)}${e.suffix}` : "–"}
                      {s && <span className="ml-1 text-[11px] font-normal text-slate-400">{monthLabel(s.period)}</span>}
                    </span>
                  </div>
                  <Sparkline label={e.label} values={history.series[e.key] ?? []} periods={history.periods} decimals={e.decimals} suffix={e.suffix} height={44} />
                </div>
              );
            })}
          </div>
        </section>
      </div>
    </>
  );
}

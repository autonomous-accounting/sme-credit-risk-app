"use client";

import { UserButton } from "@clerk/nextjs";
import { BarChart3, Boxes, FilePlus2, Globe2, History, LayoutDashboard, ShieldHalf, UserRoundCheck } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import type { Health, Me } from "@/lib/api";
import { CLERK_ENABLED } from "@/lib/auth";
import { monthLabel } from "@/lib/format";

const NAV = [
  { href: "/", label: "Dashboard", icon: LayoutDashboard },
  { href: "/assess/application", label: "New application", icon: FilePlus2 },
  { href: "/assess/behavioural", label: "Existing borrower", icon: UserRoundCheck },
  { href: "/history", label: "Assessments", icon: History },
  { href: "/macro", label: "Economic data", icon: Globe2 },
  { href: "/models", label: "Models", icon: Boxes },
];

export default function Sidebar({ health, me }: { health: Health | null; me: Me | null }) {
  const path = usePathname();
  const active = (href: string) => (href === "/" ? path === "/" : path.startsWith(href) || (href === "/history" && path.startsWith("/report")));
  return (
    <>
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-64 flex-col bg-navy text-slate-300 lg:flex">
        <div className="flex items-center gap-2.5 px-5 pb-6 pt-6">
          <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-brand-400 to-brand-700 text-white shadow-lg shadow-brand-900/40">
            <ShieldHalf className="h-5 w-5" aria-hidden />
          </span>
          <div className="leading-tight">
            <div className="text-[15px] font-semibold text-white">SME Credit Risk</div>
            <div className="text-[11px] text-slate-400">Decision support · pilot</div>
          </div>
        </div>
        <nav className="flex-1 space-y-0.5 px-3" aria-label="Main">
          {NAV.map(({ href, label, icon: Icon }) => (
            <Link
              key={href}
              href={href}
              className={`group flex items-center gap-3 rounded-lg px-3 py-2 text-sm transition-colors ${
                active(href) ? "bg-white/10 font-medium text-white" : "hover:bg-white/5 hover:text-white"
              }`}
              aria-current={active(href) ? "page" : undefined}
            >
              <Icon className={`h-[18px] w-[18px] ${active(href) ? "text-brand-400" : "text-slate-500 group-hover:text-slate-300"}`} aria-hidden />
              {label}
            </Link>
          ))}
        </nav>
        <div className="space-y-3 p-4">
          {health && (
            <Link href="/macro" className="block rounded-xl bg-white/5 p-3 ring-1 ring-white/10 transition hover:bg-white/10">
              <div className="flex items-center gap-2 text-[11px] uppercase tracking-wider text-slate-400">
                <BarChart3 className="h-3.5 w-3.5" aria-hidden /> Scoring month
              </div>
              <div className="mt-1 text-sm font-medium text-white">{monthLabel(health.scoring_period)}</div>
              <div className="text-[11px] text-slate-400">
                Model {health.bundle_version}
                {health.estimated_count > 0 && <> · {health.estimated_count} series estimated</>}
              </div>
            </Link>
          )}
          <div className="flex items-center gap-3 rounded-xl px-1 py-1">
            {CLERK_ENABLED ? (
              <UserButton appearance={{ elements: { avatarBox: "h-8 w-8" } }} />
            ) : (
              <span className="flex h-8 w-8 items-center justify-center rounded-full bg-slate-700 text-xs font-semibold text-white">LD</span>
            )}
            <div className="min-w-0 leading-tight">
              <div className="truncate text-sm text-white">{me?.name ?? me?.email ?? "Signed in"}</div>
              <div className="text-[11px] text-slate-400">
                {me ? { admin: "Administrator", manager: "Manager", officer: "Credit officer" }[me.role] : "–"}
                {me?.branch && ` · ${me.branch}`}
                {me && !me.auth_enabled && " · sign-in off"}
              </div>
            </div>
          </div>
        </div>
      </aside>

      {/* Small screens: compact top bar */}
      <header className="app-topbar sticky top-0 z-30 flex items-center gap-3 overflow-x-auto bg-navy px-4 py-3 text-slate-300 lg:hidden">
        <ShieldHalf className="h-5 w-5 shrink-0 text-brand-400" aria-hidden />
        {NAV.map(({ href, label }) => (
          <Link key={href} href={href} className={`shrink-0 rounded-md px-2 py-1 text-sm ${active(href) ? "bg-white/10 text-white" : ""}`}>
            {label}
          </Link>
        ))}
        {CLERK_ENABLED && (
          <span className="ml-auto shrink-0">
            <UserButton />
          </span>
        )}
      </header>
    </>
  );
}

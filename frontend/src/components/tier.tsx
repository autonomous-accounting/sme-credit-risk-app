import { Eye, OctagonAlert, ShieldCheck, TriangleAlert, type LucideIcon } from "lucide-react";

export interface TierMeta {
  key: string;
  short: string;
  range: string;
  color: string;
  tint: string;
  text: string;
  icon: LucideIcon;
  lo: number;
  hi: number;
}

/** Risk tiers use the reserved status palette and always appear with an icon and a label, never colour alone. */
export const TIERS: TierMeta[] = [
  { key: "Low (<5%)", short: "Low", range: "under 5%", color: "#0aac23", tint: "bg-emerald-50 ring-emerald-200", text: "text-emerald-800", icon: ShieldCheck, lo: 0, hi: 0.05 },
  { key: "Watch (5-15%)", short: "Watch", range: "5–15%", color: "#fbb315", tint: "bg-amber-50 ring-amber-200", text: "text-amber-800", icon: Eye, lo: 0.05, hi: 0.15 },
  { key: "High (15-35%)", short: "High", range: "15–35%", color: "#f18a59", tint: "bg-orange-50 ring-orange-200", text: "text-orange-800", icon: TriangleAlert, lo: 0.15, hi: 0.35 },
  { key: "Critical (>=35%)", short: "Critical", range: "35% and above", color: "#dc3c3d", tint: "bg-red-50 ring-red-200", text: "text-red-800", icon: OctagonAlert, lo: 0.35, hi: 1 },
];

export const tierMeta = (key: string) => TIERS.find((t) => t.key === key) ?? TIERS[0];

export function TierBadge({ tier, size = "sm" }: { tier: string; size?: "sm" | "lg" }) {
  const t = tierMeta(tier);
  const Icon = t.icon;
  return (
    <span
      className={`inline-flex items-center gap-1.5 whitespace-nowrap rounded-full ring-1 ring-inset font-medium ${t.tint} ${t.text} ${
        size === "lg" ? "px-3 py-1 text-sm" : "px-2 py-0.5 text-xs"
      }`}
    >
      <Icon className={size === "lg" ? "h-4 w-4" : "h-3.5 w-3.5"} aria-hidden style={{ color: t.color }} strokeWidth={2.25} />
      {t.short}
      <span className="font-normal opacity-70">{t.range}</span>
    </span>
  );
}

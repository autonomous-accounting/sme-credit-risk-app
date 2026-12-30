import { Boxes } from "lucide-react";
import type { Metadata } from "next";
import PerformanceCard from "@/components/PerformanceCard";
import { PageHeader } from "@/components/ui";
import { unwrap } from "@/lib/api";
import { kindLabel, pct } from "@/lib/format";
import { serverApi } from "@/lib/server-api";

export const dynamic = "force-dynamic";
export const metadata: Metadata = { title: "Models" };

/** Minimal Markdown for model cards: paragraphs, bullet lists, **bold** and *italic*. */
function Markdown({ text }: { text: string }) {
  const inline = (s: string) =>
    s.split(/(\*\*[^*]+\*\*|\*[^*]+\*)/g).map((p, i) =>
      p.startsWith("**") ? <strong key={i} className="font-semibold text-ink">{p.slice(2, -2)}</strong> : p.startsWith("*") && p.length > 2 ? <em key={i}>{p.slice(1, -1)}</em> : p,
    );
  const blocks = text.trim().split(/\n\s*\n/);
  return (
    <div className="space-y-3 text-sm leading-relaxed text-slate-700">
      {blocks.map((b, i) => {
        const lines = b.split("\n");
        if (lines[0].startsWith("# ")) return null; // title shown in the card header
        if (lines.every((l) => l.trim().startsWith("- ") || !l.trim()))
          return (
            <ul key={i} className="list-disc space-y-1 pl-5">
              {lines.filter((l) => l.trim()).map((l, j) => (
                <li key={j}>{inline(l.trim().slice(2))}</li>
              ))}
            </ul>
          );
        if (lines.some((l) => l.trim().startsWith("- "))) {
          const head = lines.filter((l) => !l.trim().startsWith("- ")).join(" ");
          return (
            <div key={i}>
              <p>{inline(head)}</p>
              <ul className="mt-1 list-disc space-y-1 pl-5">
                {lines.filter((l) => l.trim().startsWith("- ")).map((l, j) => (
                  <li key={j}>{inline(l.trim().slice(2))}</li>
                ))}
              </ul>
            </div>
          );
        }
        return <p key={i}>{inline(lines.join(" "))}</p>;
      })}
    </div>
  );
}

const KEY_METRICS: [string, string, (v: number) => string][] = [
  ["ROC-AUC", "Ranking (ROC-AUC)", (v) => v.toFixed(3)],
  ["PR-AUC", "Precision–recall AUC", (v) => v.toFixed(3)],
  ["Gini", "Gini", (v) => v.toFixed(3)],
  ["KS", "KS", (v) => pct(v, 0)],
  ["mean PD", "Mean predicted PD", (v) => pct(v)],
  ["default rate", "Observed default rate", (v) => pct(v)],
];

export default async function ModelsPage() {
  const api = serverApi();
  const [models, me] = await Promise.all([unwrap(api.GET("/models")), unwrap(api.GET("/me"))]);
  const performance = me.role === "officer" ? null : await unwrap(api.GET("/performance"));
  return (
    <>
      <PageHeader title="Models" subtitle="The two models behind the assessments, with their test results and known limitations." />
      <div className="grid gap-4 xl:grid-cols-2">
        {Object.entries(models).map(([kind, m]) => {
          const metrics = m.metrics as Record<string, unknown>;
          return (
            <section key={kind} className="card">
              <div className="flex items-start justify-between gap-3">
                <div className="flex items-center gap-3">
                  <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-brand-50 text-brand-600">
                    <Boxes className="h-5 w-5" aria-hidden />
                  </span>
                  <div>
                    <h2 className="text-base font-semibold">{kindLabel(kind)} model</h2>
                    <div className="text-xs text-slate-500">
                      {m.family} · {m.inputs} inputs · bundle {m.version}
                    </div>
                  </div>
                </div>
              </div>
              <div className="mt-5 grid grid-cols-3 gap-px overflow-hidden rounded-xl bg-slate-100 ring-1 ring-slate-100">
                {KEY_METRICS.filter(([k]) => typeof metrics[k] === "number").map(([k, label, f]) => (
                  <div key={k} className="bg-white p-3">
                    <div className="text-[11px] text-slate-500">{label}</div>
                    <div className="mt-0.5 text-lg font-semibold tabular">{f(metrics[k] as number)}</div>
                  </div>
                ))}
              </div>
              {typeof metrics.check === "string" && <p className="mt-2 text-xs text-slate-500">Out-of-time check: {metrics.check}.</p>}
              <div className="mt-5 border-t border-slate-100 pt-5">
                <Markdown text={m.model_card} />
              </div>
            </section>
          );
        })}
      </div>
      {performance && (
        <div className="mt-4 grid gap-4 xl:grid-cols-2">
          {Object.entries(performance).map(([kind, p]) => (
            <PerformanceCard key={kind} kind={kind} p={p} />
          ))}
        </div>
      )}
    </>
  );
}

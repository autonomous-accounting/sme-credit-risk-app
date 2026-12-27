import { api } from "@/lib/api";

export const dynamic = "force-dynamic";

export default async function Models() {
  const m = await api.models();
  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold tracking-tight">Models</h1>
      {(["application", "behavioural"] as const).map((k) => (
        <section key={k} className="card">
          <div className="flex items-baseline justify-between">
            <h2 className="font-medium">{k === "application" ? "Application model" : "Behavioural model"}</h2>
            <span className="font-mono text-xs text-slate-500">
              {m[k].family} · {m[k].inputs} inputs · {m[k].version}
            </span>
          </div>
          <pre className="mt-3 whitespace-pre-wrap font-sans text-sm leading-relaxed text-slate-700">{m[k].model_card}</pre>
        </section>
      ))}
    </div>
  );
}

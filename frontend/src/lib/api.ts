export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export type Kind = "application" | "behavioural";

export interface FieldSpec {
  name: string;
  type: "number" | "category";
  allowed?: string[];
  missing_allowed?: boolean;
  p01?: number;
  median?: number;
  p99?: number;
}

export interface FormSpec {
  kind: Kind;
  fields: FieldSpec[];
  districts: Record<string, string>;
  sectors: Record<string, string>;
  repayment_history: boolean;
}

export interface RepaymentMonth {
  paid_share: number | null;
  days_past_due: number;
  on_moratorium: boolean;
}

export interface Factor {
  key: string;
  label: string;
  category: string;
  value: string;
  contribution: number;
  direction: string;
  text: string;
}

export interface MacroSeries {
  series: string;
  label: string;
  publisher: string;
  value: number;
  period: string;
  source: string;
  recorded_at: string;
  months_stale: number;
  stale: boolean;
}

export interface Assessment {
  id: string;
  created_at: string;
  kind: Kind;
  model: { name: string; family: string; version: string };
  scoring_period: string;
  pd: number;
  tier: string;
  suggested_action: string;
  explanation: {
    risk_up: Factor[];
    risk_down: Factor[];
    by_category: { category: string; contribution: number }[];
  };
  factors: Factor[];
  macro: MacroSeries[];
  warnings: string[];
  inputs: Record<string, string | number | null>;
  disclaimer: string;
}

export interface AssessmentSummary {
  id: string;
  created_at: string;
  kind: Kind;
  model_version: string;
  scoring_period: string;
  pd: number;
  tier: string;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_URL}${path}`, {
    ...init,
    headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
    cache: "no-store",
  });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
    } catch {
      /* keep status text */
    }
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

export const api = {
  health: () => request<{ status: string; bundle_version: string; macro_latest: string; macro_complete: string }>("/health"),
  form: (kind: Kind) => request<FormSpec>(`/forms/${kind}`),
  example: (kind: Kind, index = 0) => request<Record<string, string | number>>(`/examples/${kind}?index=${index}`),
  assess: (kind: Kind, body: { inputs: Record<string, unknown>; repayment_history?: RepaymentMonth[]; scoring_period?: string }) =>
    request<Assessment>(`/assess/${kind}`, { method: "POST", body: JSON.stringify(body) }),
  assessment: (id: string) => request<Assessment>(`/assessments/${id}`),
  recent: (limit = 50) => request<AssessmentSummary[]>(`/assessments?limit=${limit}`),
  macroStatus: () =>
    request<{ latest_period: string; complete_period: string; series: MacroSeries[]; behind_latest: { series: string; label: string; last: string }[] }>(
      "/macro/status",
    ),
  macroRefresh: (token?: string) =>
    request<{ results: { ok: boolean; series?: string; source?: string; error?: string; period?: string; months?: string }[]; latest_period: string }>(
      "/macro/refresh",
      { method: "POST", headers: token ? { "X-Admin-Token": token } : {} },
    ),
  macroSet: (body: { period: string; series: string; value: number; source: string }, token?: string) =>
    request<{ ok: boolean }>("/macro/national", { method: "PUT", body: JSON.stringify(body), headers: token ? { "X-Admin-Token": token } : {} }),
  models: () =>
    request<Record<Kind, { family: string; version: string; metrics: Record<string, unknown>; model_card: string; inputs: number }>>("/models"),
};

export function pct(p: number, digits = 1) {
  return `${(100 * p).toFixed(digits)}%`;
}

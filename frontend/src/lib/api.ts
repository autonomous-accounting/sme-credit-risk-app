/**
 * Typed API client. Paths, parameters, request bodies and responses are checked at compile time against
 * api-schema.ts, which is generated from the backend's OpenAPI schema (npm run gen:api). A backend change that
 * the frontend does not follow therefore fails `npm run build`.
 */
import createClient from "openapi-fetch";
import type { components, paths } from "./api-schema";

type Schemas = components["schemas"];
export type Assessment = Schemas["Assessment"];
export type AssessmentSummary = Schemas["AssessmentSummary"];
export type Factor = Schemas["Factor"];
export type FieldSpec = Schemas["FieldSpec"];
export type FormSpec = Schemas["FormSpec"];
export type MacroSeries = Schemas["MacroSeries"];
export type MacroStatus = Schemas["MacroStatus"];
export type MacroHistory = Schemas["MacroHistory"];
export type ModelInfo = Schemas["ModelInfo"];
export type Me = Schemas["Me"];
export type Stats = Schemas["Stats"];
export type Health = Schemas["Health"];
export type RepaymentMonth = Schemas["RepaymentMonth"];
export type RefreshResponse = Schemas["RefreshResponse"];
export type Performance = Schemas["Performance"];
export type Decision = Schemas["DecisionRecord"]["decision"];
export type OutcomeStatus = Schemas["OutcomeRecord"]["status"];
export type Kind = FormSpec["kind"];
export type InputValue = string | number | null;

/** The browser uses the public address. The Next.js server may need another one, e.g. the container's name. */
export const API_URL =
  (typeof window === "undefined" ? process.env.API_URL_INTERNAL : undefined) || process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export type TokenGetter = () => Promise<string | null>;
export type Api = ReturnType<typeof makeApi>;

export class ApiError extends Error {
  constructor(message: string, public status: number) {
    super(message);
  }
}

export function makeApi(getToken?: TokenGetter) {
  const client = createClient<paths>({ baseUrl: API_URL, cache: "no-store" });
  client.use({
    async onRequest({ request }) {
      const token = getToken ? await getToken() : null;
      if (token) request.headers.set("Authorization", `Bearer ${token}`);
      return request;
    },
  });
  return client;
}

/** Turn an openapi-fetch result into data or a readable ApiError (FastAPI `detail` string or validation list). */
export async function unwrap<T>(call: Promise<{ data?: T; error?: unknown; response: Response }>): Promise<T> {
  const { data, error, response } = await call;
  if (response.ok && data !== undefined) return data;
  throw new ApiError(detailOf(error) ?? `${response.status} ${response.statusText}`, response.status);
}

function detailOf(error: unknown): string | null {
  const d = (error as { detail?: unknown } | undefined)?.detail;
  if (typeof d === "string") return d;
  if (Array.isArray(d))
    return d.map((e: { loc?: (string | number)[]; msg?: string }) => `${(e.loc ?? []).slice(1).join(".")}: ${e.msg}`).join("; ");
  return null;
}

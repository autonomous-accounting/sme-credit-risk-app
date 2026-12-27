import type { Metadata } from "next";
import { unwrap } from "@/lib/api";
import { serverApi } from "@/lib/server-api";
import MacroPanel from "./MacroPanel";

export const dynamic = "force-dynamic";
export const metadata: Metadata = { title: "Economic data" };

export default async function MacroPage() {
  const api = serverApi();
  const [status, history, me] = await Promise.all([
    unwrap(api.GET("/macro/status")),
    unwrap(api.GET("/macro/history", { params: { query: { months: 48 } } })),
    unwrap(api.GET("/me")),
  ]);
  return <MacroPanel initialStatus={status} initialHistory={history} isAdmin={me.role === "admin"} />;
}

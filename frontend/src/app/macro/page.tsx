import { api } from "@/lib/api";
import MacroPanel from "./MacroPanel";

export const dynamic = "force-dynamic";

export default async function MacroPage() {
  const s = await api.macroStatus();
  return <MacroPanel initial={s.series} latest={s.latest_period} complete={s.complete_period} behind={s.behind_latest} />;
}

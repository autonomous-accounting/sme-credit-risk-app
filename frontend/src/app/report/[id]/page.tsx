import { notFound } from "next/navigation";
import Report from "@/components/Report";
import { api } from "@/lib/api";

export const dynamic = "force-dynamic";

export default async function ReportPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  try {
    const a = await api.assessment(id);
    return <Report a={a} />;
  } catch {
    notFound();
  }
}

import type { Metadata } from "next";
import { notFound } from "next/navigation";
import Report from "@/components/Report";
import { ApiError, unwrap } from "@/lib/api";
import { serverApi } from "@/lib/server-api";

export const dynamic = "force-dynamic";
export const metadata: Metadata = { title: "Assessment report" };

export default async function ReportPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  try {
    const api = serverApi();
    const [a, me] = await Promise.all([
      unwrap(api.GET("/assessments/{assessment_id}", { params: { path: { assessment_id: id } } })),
      unwrap(api.GET("/me")),
    ]);
    return <Report a={a} canRecordOutcome={me.role !== "officer"} />;
  } catch (e) {
    if (e instanceof ApiError && e.status === 404) notFound();
    throw e;
  }
}

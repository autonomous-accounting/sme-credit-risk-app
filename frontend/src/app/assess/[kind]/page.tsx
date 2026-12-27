import type { Metadata } from "next";
import { notFound } from "next/navigation";
import AssessWizard from "./AssessWizard";

export async function generateMetadata({ params }: { params: Promise<{ kind: string }> }): Promise<Metadata> {
  const { kind } = await params;
  return { title: kind === "application" ? "New application" : "Existing borrower" };
}

export default async function AssessPage({ params }: { params: Promise<{ kind: string }> }) {
  const { kind } = await params;
  if (kind !== "application" && kind !== "behavioural") notFound();
  return <AssessWizard kind={kind} />;
}

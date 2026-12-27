import { notFound } from "next/navigation";
import AssessForm from "./AssessForm";

export default async function AssessPage({ params }: { params: Promise<{ kind: string }> }) {
  const { kind } = await params;
  if (kind !== "application" && kind !== "behavioural") notFound();
  return <AssessForm kind={kind} />;
}

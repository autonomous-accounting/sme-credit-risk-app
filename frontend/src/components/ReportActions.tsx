"use client";

import { Check, Link2, Plus, Printer } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

export default function ReportActions({ kind }: { kind: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <>
      <button
        type="button"
        className="btn btn-ghost"
        onClick={async () => {
          await navigator.clipboard.writeText(window.location.href);
          setCopied(true);
          setTimeout(() => setCopied(false), 1500);
        }}
      >
        {copied ? <Check className="h-4 w-4" aria-hidden /> : <Link2 className="h-4 w-4" aria-hidden />} {copied ? "Copied" : "Copy link"}
      </button>
      <Link href={`/assess/${kind}`} className="btn btn-secondary">
        <Plus className="h-4 w-4" aria-hidden /> New assessment
      </Link>
      <button type="button" className="btn btn-primary" onClick={() => window.print()}>
        <Printer className="h-4 w-4" aria-hidden /> Print / PDF
      </button>
    </>
  );
}

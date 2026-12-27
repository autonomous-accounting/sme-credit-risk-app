"use client";

import { ServerCrash } from "lucide-react";

export default function Error({ error, reset }: { error: Error; reset: () => void }) {
  return (
    <div className="card mx-auto mt-10 max-w-lg text-center">
      <ServerCrash className="mx-auto h-8 w-8 text-slate-400" aria-hidden />
      <h1 className="mt-3 text-lg font-semibold">Something went wrong</h1>
      <p className="mt-1 text-sm text-slate-600">{error.message || "The page could not be loaded."}</p>
      <p className="mt-1 text-xs text-slate-500">If this keeps happening, check that the API is running.</p>
      <button className="btn btn-primary mt-4" onClick={reset}>
        Try again
      </button>
    </div>
  );
}

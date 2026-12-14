"use client";

import { useEffect, useState } from "react";

export default function CircuitBreakerPage() {
  const [state, setState] = useState<Record<string, unknown> | null>(null);

  async function refresh() {
    const res = await fetch("/api/circuit-breaker");
    if (res.ok) setState(await res.json());
  }

  useEffect(() => {
    refresh();
  }, []);

  async function toggleGlobal(mode: "trip" | "reset") {
    await fetch("/api/circuit-breaker", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ mode, scope: "global", target: "*", reason: "operator toggle" }),
    });
    await refresh();
  }

  return (
    <section className="space-y-4">
      <h1 className="text-xl font-semibold">Out-of-Band Circuit Breaker</h1>
      <div className="flex gap-3">
        <button onClick={() => toggleGlobal("trip")} className="rounded bg-rose-600 px-4 py-2 text-xs font-semibold text-white">
          Trip Global Halt
        </button>
        <button onClick={() => toggleGlobal("reset")} className="rounded bg-emerald-600 px-4 py-2 text-xs font-semibold text-white">
          Reset Global Halt
        </button>
      </div>
      {state && <pre className="rounded border border-slate-800 bg-slate-900 p-4 text-xs">{JSON.stringify(state, null, 2)}</pre>}
    </section>
  );
}

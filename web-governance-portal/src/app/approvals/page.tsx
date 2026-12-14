"use client";

import { useEffect, useState } from "react";

interface PendingWorkflow {
  thread_id: string;
  lifecycle_phase?: string;
  extracted_fields?: { payee_name?: string; gross_amount?: number };
}

export default function SignoffQueuePage() {
  const [queue, setQueue] = useState<PendingWorkflow[]>([]);

  async function refresh() {
    const res = await fetch("/api/workflows");
    const data = await res.json();
    setQueue((data.workflows ?? []).filter((w: PendingWorkflow) => w.lifecycle_phase === "pending_human"));
  }

  useEffect(() => {
    refresh();
  }, []);

  async function decide(threadId: string, verdict: "approve" | "reject") {
    await fetch("/api/workflows/resume", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ threadId, verdict }),
    });
    await refresh();
  }

  return (
    <section className="space-y-4">
      <h1 className="text-xl font-semibold">Human Governance Sign-Off Queue</h1>
      {queue.map((item) => (
        <div key={item.thread_id} className="flex items-center justify-between rounded-lg border border-slate-800 bg-slate-900 p-4">
          <div>
            <div className="font-mono text-sm">{item.thread_id}</div>
            <div className="text-xs text-slate-400">
              {item.extracted_fields?.payee_name} — ${item.extracted_fields?.gross_amount}
            </div>
          </div>
          <div className="flex gap-2">
            <button onClick={() => decide(item.thread_id, "approve")} className="rounded bg-emerald-500 px-3 py-1 text-xs font-semibold text-slate-950">
              Approve
            </button>
            <button onClick={() => decide(item.thread_id, "reject")} className="rounded bg-rose-500 px-3 py-1 text-xs font-semibold text-white">
              Reject
            </button>
          </div>
        </div>
      ))}
      {queue.length === 0 && <p className="text-sm text-slate-400">No workflows awaiting human sign-off.</p>}
    </section>
  );
}

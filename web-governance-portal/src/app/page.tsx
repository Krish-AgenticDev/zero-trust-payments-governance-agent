"use client";

import { useEffect, useState } from "react";

interface WorkflowItem {
  thread_id: string;
  lifecycle_phase?: string;
  requires_operator_signoff?: boolean;
  extracted_fields?: { payee_name?: string; gross_amount?: number };
  fraud_assessment?: { severity_band?: string };
}

export default function WorkflowsOverviewPage() {
  const [items, setItems] = useState<WorkflowItem[]>([]);

  useEffect(() => {
    fetch("/api/workflows")
      .then((r) => r.json())
      .then((d) => setItems(d.workflows ?? []))
      .catch(() => {});
  }, []);

  return (
    <section className="space-y-4">
      <h1 className="text-xl font-semibold">Disbursement Workflow Runs</h1>
      <div className="overflow-x-auto rounded-lg border border-slate-800">
        <table className="w-full text-left text-sm">
          <thead className="bg-slate-900 text-xs uppercase text-slate-400">
            <tr>
              <th className="px-4 py-2">Thread ID</th>
              <th className="px-4 py-2">Payee</th>
              <th className="px-4 py-2">Amount</th>
              <th className="px-4 py-2">Fraud Tier</th>
              <th className="px-4 py-2">Lifecycle Phase</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800">
            {items.map((row) => (
              <tr key={row.thread_id}>
                <td className="px-4 py-2 font-mono text-xs">{row.thread_id}</td>
                <td className="px-4 py-2">{row.extracted_fields?.payee_name ?? "—"}</td>
                <td className="px-4 py-2">{row.extracted_fields?.gross_amount ?? "—"}</td>
                <td className="px-4 py-2">{row.fraud_assessment?.severity_band ?? "—"}</td>
                <td className="px-4 py-2">{row.lifecycle_phase ?? "submitted"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

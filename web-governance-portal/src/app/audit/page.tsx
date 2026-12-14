"use client";

import { useEffect, useState } from "react";

export default function WormAuditPage() {
  const [entries, setEntries] = useState<Array<Record<string, unknown>>>([]);
  const [verification, setVerification] = useState<Record<string, unknown> | null>(null);

  useEffect(() => {
    fetch("/api/audit/entries").then((r) => r.json()).then(setEntries).catch(() => {});
    fetch("/api/audit/verify").then((r) => r.json()).then(setVerification).catch(() => {});
  }, []);

  return (
    <section className="space-y-4">
      <h1 className="text-xl font-semibold">Tamper-Evident WORM Audit Chain</h1>
      {verification && (
        <div className="rounded border border-slate-800 bg-slate-900 p-3 text-sm">
          Chain Integrity: <strong>{verification.intact ? "INTACT" : "COMPROMISED"}</strong> | Verified Entries: {String(verification.entries_verified)}
        </div>
      )}
      <div className="space-y-2">
        {entries.map((e) => (
          <div key={String(e.seq_id)} className="rounded border border-slate-800 bg-slate-900 p-3 text-xs">
            <div className="font-semibold">{String(e.event_type)} ({String(e.origin_service)})</div>
            <div className="font-mono text-slate-400">digest={String(e.digest_hex)}</div>
          </div>
        ))}
      </div>
    </section>
  );
}

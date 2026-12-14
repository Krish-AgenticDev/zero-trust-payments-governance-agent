"use client";

import { useEffect, useState } from "react";

export default function TreasuryBalancesPage() {
  const [balances, setBalances] = useState<Array<Record<string, unknown>>>([]);

  useEffect(() => {
    fetch("/api/treasury/balances").then((r) => r.json()).then((d) => setBalances(d.balances ?? [])).catch(() => {});
  }, []);

  return (
    <section className="space-y-4">
      <h1 className="text-xl font-semibold">Double-Entry Treasury Balances</h1>
      <div className="grid gap-4 md:grid-cols-3">
        {balances.map((b) => (
          <div key={String(b.account_code)} className="rounded-lg border border-slate-800 bg-slate-900 p-4">
            <div className="text-xs uppercase text-slate-400">{String(b.account_code)}</div>
            <div className="mt-1 text-2xl font-bold">${String(b.current_balance ?? "0.00")}</div>
          </div>
        ))}
      </div>
    </section>
  );
}

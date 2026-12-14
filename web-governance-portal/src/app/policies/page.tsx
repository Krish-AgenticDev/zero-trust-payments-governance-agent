"use client";

import { useEffect, useState } from "react";

export default function CedarPoliciesPage() {
  const [files, setFiles] = useState<Array<{ name: string; content: string }>>([]);

  useEffect(() => {
    fetch("/api/policies").then((r) => r.json()).then((d) => setFiles(d.files ?? [])).catch(() => {});
  }, []);

  return (
    <section className="space-y-4">
      <h1 className="text-xl font-semibold">Active Cedar Authorization Policies</h1>
      {files.map((f) => (
        <div key={f.name} className="rounded border border-slate-800 bg-slate-900 p-4">
          <h2 className="mb-2 font-mono text-sm text-sky-400">{f.name}</h2>
          <pre className="overflow-auto text-xs text-slate-300">{f.content}</pre>
        </div>
      ))}
    </section>
  );
}

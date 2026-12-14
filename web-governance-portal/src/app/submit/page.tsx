"use client";

import { useState, type FormEvent } from "react";

export default function SubmitInvoicePage() {
  const [docId, setDocId] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [result, setResult] = useState<string>("");

  async function handleSubmit(evt: FormEvent) {
    evt.preventDefault();
    if (!file || !docId) return;
    const form = new FormData();
    form.set("document_id", docId);
    form.set("file", file);
    const res = await fetch("/api/workflows/upload", { method: "POST", body: form });
    setResult(JSON.stringify(await res.json(), null, 2));
  }

  return (
    <section className="space-y-4">
      <h1 className="text-xl font-semibold">Submit Scanned Invoice (Landlock OCR Sandbox)</h1>
      <form onSubmit={handleSubmit} className="space-y-3 rounded-lg border border-slate-800 bg-slate-900 p-4">
        <input
          value={docId}
          onChange={(e) => setDocId(e.target.value)}
          placeholder="Document ID (e.g. INV-2026-001)"
          className="w-full rounded border border-slate-700 bg-slate-950 px-3 py-2 text-sm"
          required
        />
        <input
          type="file"
          accept="image/*"
          onChange={(e) => setFile(e.target.files?.[0] ?? null)}
          className="block text-sm text-slate-300"
          required
        />
        <button type="submit" className="rounded bg-sky-500 px-4 py-2 text-sm font-semibold text-slate-950">
          Run Sandboxed Governance Pipeline
        </button>
      </form>
      {result && <pre className="overflow-auto rounded border border-slate-800 bg-slate-900 p-4 text-xs">{result}</pre>}
    </section>
  );
}

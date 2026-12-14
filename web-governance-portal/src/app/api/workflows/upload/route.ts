import { NextResponse } from "next/server";
import { ORCHESTRATOR_URL } from "@/lib/endpoints";

export async function POST(req: Request) {
  const form = await req.formData();
  const artifact = form.get("file");
  if (!artifact) return NextResponse.json({ error: "Invoice image required" }, { status: 400 });

  const forward = new FormData();
  forward.set("file", artifact);
  forward.set("document_id", String(form.get("document_id") ?? ""));

  const res = await fetch(`${ORCHESTRATOR_URL}/v1/workflows/from-image`, {
    method: "POST",
    body: forward,
  });
  if (!res.ok) return NextResponse.json({ error: await res.text() }, { status: res.status });
  return NextResponse.json(await res.json());
}

import { NextResponse } from "next/server";
import { getServerSession } from "next-auth";
import { portalAuthOptions } from "@/app/api/auth/oidc-handler/route";
import { ORCHESTRATOR_URL } from "@/lib/endpoints";

export async function POST(req: Request) {
  const session = await getServerSession(portalAuthOptions);
  if (!session) return NextResponse.json({ error: "Authentication required" }, { status: 401 });

  const url = new URL(req.url);
  const payload = await req.json();
  const threadId = payload.threadId ?? url.searchParams.get("threadId");
  if (!threadId) {
    return NextResponse.json({ error: "threadId is required" }, { status: 400 });
  }

  const res = await fetch(`${ORCHESTRATOR_URL}/v1/workflows/${encodeURIComponent(String(threadId))}/resume`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      verdict: payload.verdict,
      reviewer: session.user?.email ?? session.user?.name ?? "operator",
    }),
  });
  if (!res.ok) return NextResponse.json({ error: await res.text() }, { status: res.status });
  return NextResponse.json(await res.json());
}

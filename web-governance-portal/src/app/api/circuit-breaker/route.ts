import { NextResponse } from "next/server";
import { getServerSession } from "next-auth";
import { portalAuthOptions } from "@/app/api/auth/oidc-handler/route";
import { BREAKER_URL } from "@/lib/endpoints";

export async function GET() {
  const res = await fetch(`${BREAKER_URL}/v1/kill-switch/state`, { cache: "no-store" });
  if (!res.ok) return NextResponse.json({ error: await res.text() }, { status: res.status });
  return NextResponse.json(await res.json());
}

export async function POST(req: Request) {
  const session = await getServerSession(portalAuthOptions);
  if (!session) return NextResponse.json({ error: "Authentication required" }, { status: 401 });

  const body = await req.json();
  const route = body.mode === "reset" ? "/v1/kill-switch/reset" : "/v1/kill-switch/trip";
  const operator = session.user?.email ?? session.user?.name ?? "operator";
  const payload =
    body.mode === "reset"
      ? { scope: body.scope, target: body.target, operator }
      : { scope: body.scope, target: body.target, reason: body.reason ?? "portal action", operator };

  const res = await fetch(`${BREAKER_URL}${route}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) return NextResponse.json({ error: await res.text() }, { status: res.status });
  return NextResponse.json(await res.json());
}

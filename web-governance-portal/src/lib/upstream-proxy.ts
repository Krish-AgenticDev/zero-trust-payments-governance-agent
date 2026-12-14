import { NextResponse } from "next/server";

/**
 * Forwards uncached server-side GET requests to internal governance microservices
 * and normalizes error payloads for the Next.js portal client.
 */
export async function forwardGovernanceGet(targetUrl: string, headers?: Record<string, string>) {
  try {
    const upstream = await fetch(targetUrl, { cache: "no-store", headers });
    const rawBody = await upstream.text();
    if (!upstream.ok) {
      return NextResponse.json({ upstreamError: rawBody }, { status: upstream.status });
    }
    return new NextResponse(rawBody, {
      status: 200,
      headers: { "Content-Type": "application/json" },
    });
  } catch (err) {
    return NextResponse.json(
      { upstreamError: err instanceof Error ? err.message : "Service unreachable" },
      { status: 502 }
    );
  }
}

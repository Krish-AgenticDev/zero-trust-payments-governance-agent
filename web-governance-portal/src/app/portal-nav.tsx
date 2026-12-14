"use client";

import Link from "next/link";
import { signIn, signOut, useSession } from "next-auth/react";

const NAV_ITEMS = [
  { href: "/", label: "Workflows" },
  { href: "/submit", label: "Submit Invoice" },
  { href: "/approvals", label: "Sign-Off Queue" },
  { href: "/treasury", label: "Treasury" },
  { href: "/audit", label: "WORM Audit" },
  { href: "/policies", label: "Cedar Rules" },
  { href: "/circuit-breaker", label: "Circuit Breaker" },
];

export function PortalNav() {
  const { data: session } = useSession();

  return (
    <header className="border-b border-slate-800 bg-slate-950">
      <div className="mx-auto flex max-w-6xl items-center justify-between px-4 py-3">
        <div className="flex items-center gap-6">
          <Link href="/" className="text-sm font-bold tracking-wide text-sky-400">
            ZTPG Governance Portal
          </Link>
          <nav className="flex flex-wrap gap-4 text-xs text-slate-300">
            {NAV_ITEMS.map((item) => (
              <Link key={item.href} href={item.href} className="hover:text-white">
                {item.label}
              </Link>
            ))}
          </nav>
        </div>
        <div className="text-xs">
          {session ? (
            <button
              onClick={() => signOut()}
              className="rounded border border-slate-700 px-3 py-1 text-slate-200 hover:bg-slate-800"
            >
              Sign Out ({session.user?.name ?? "Operator"})
            </button>
          ) : (
            <button
              onClick={() => signIn("keycloak")}
              className="rounded bg-sky-500 px-3 py-1 font-semibold text-slate-950 hover:bg-sky-400"
            >
              Sign In (Keycloak OIDC)
            </button>
          )}
        </div>
      </div>
    </header>
  );
}

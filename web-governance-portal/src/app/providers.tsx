"use client";

import { SessionProvider } from "next-auth/react";
import type { ReactNode } from "react";

export function PortalSessionProvider({ children }: { children: ReactNode }) {
  return <SessionProvider>{children}</SessionProvider>;
}

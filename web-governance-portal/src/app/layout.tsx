import type { Metadata } from "next";
import type { ReactNode } from "react";
import "./globals.css";
import { PortalNav } from "./portal-nav";
import { PortalSessionProvider } from "./providers";

export const metadata: Metadata = {
  title: "Zero-Trust Payments Governance Agent",
  description: "Six-layer enterprise AI governance portal for autonomous invoice settlement",
};

export default function PortalRootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en" className="h-full antialiased">
      <body className="min-h-full bg-slate-950 text-slate-100">
        <PortalSessionProvider>
          <PortalNav />
          <main className="mx-auto max-w-6xl px-4 py-6">{children}</main>
        </PortalSessionProvider>
      </body>
    </html>
  );
}

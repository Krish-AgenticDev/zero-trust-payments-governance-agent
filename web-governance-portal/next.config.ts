import type { NextConfig } from "next";

// Standalone Next.js bundle configuration for Zero-Trust Payments Governance Portal
const portalConfig: NextConfig = {
  output: "standalone",
  reactStrictMode: true,
  poweredByHeader: false,
  async rewrites() {
    return [
      {
        source: "/api/auth/:path*",
        destination: "/api/auth/oidc-handler",
      },
      {
        source: "/api/workflows/:threadId/resume",
        destination: "/api/workflows/resume?threadId=:threadId",
      },
    ];
  },
};

export default portalConfig;

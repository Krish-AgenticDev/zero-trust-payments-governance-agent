import NextAuth, { type NextAuthOptions } from "next-auth";
import KeycloakProvider from "next-auth/providers/keycloak";

const REALM_PUBLIC = `${process.env.KEYCLOAK_PUBLIC_URL}/realms/ztpg-payments`;
const REALM_INTERNAL = `${process.env.KEYCLOAK_INTERNAL_URL}/realms/ztpg-payments`;
const GOVERNANCE_ROLES = new Set(["ap-analyst", "finance-controller", "cfo-signoff"]);

export const portalAuthOptions: NextAuthOptions = {
  providers: [
    KeycloakProvider({
      clientId: process.env.KEYCLOAK_CLIENT_ID ?? "",
      clientSecret: process.env.KEYCLOAK_CLIENT_SECRET ?? "",
      wellKnown: undefined,
      issuer: REALM_PUBLIC,
      authorization: {
        url: `${REALM_PUBLIC}/protocol/openid-connect/auth`,
        params: { scope: "openid email profile roles" },
      },
      token: `${REALM_INTERNAL}/protocol/openid-connect/token`,
      userinfo: `${REALM_INTERNAL}/protocol/openid-connect/userinfo`,
      jwks_endpoint: `${REALM_INTERNAL}/protocol/openid-connect/certs`,
      checks: ["state"],
    }),
  ],
  callbacks: {
    async jwt({ token, account }) {
      if (account?.id_token) {
        const claims = JSON.parse(Buffer.from(account.id_token.split(".")[1], "base64").toString());
        const realmRoles = (claims.realm_access?.roles as string[] | undefined) ?? [];
        token.governanceRoles = realmRoles.filter((role) => GOVERNANCE_ROLES.has(role));
      }
      return token;
    },
    async session({ session, token }) {
      session.governanceRoles = (token.governanceRoles as string[]) ?? [];
      return session;
    },
  },
  session: { strategy: "jwt" },
};

const authHandler = NextAuth(portalAuthOptions);
export { authHandler as GET, authHandler as POST };

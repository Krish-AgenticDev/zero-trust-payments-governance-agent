import "next-auth";

declare module "next-auth" {
  interface Session {
    governanceRoles: string[];
  }
}

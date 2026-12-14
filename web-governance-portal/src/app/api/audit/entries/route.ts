import { AUDIT_URL } from "@/lib/endpoints";
import { forwardGovernanceGet } from "@/lib/upstream-proxy";

export async function GET() {
  return forwardGovernanceGet(`${AUDIT_URL}/v1/audit/entries`);
}

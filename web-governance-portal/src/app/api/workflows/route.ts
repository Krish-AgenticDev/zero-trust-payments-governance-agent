import { ORCHESTRATOR_URL } from "@/lib/endpoints";
import { forwardGovernanceGet } from "@/lib/upstream-proxy";

export async function GET() {
  return forwardGovernanceGet(`${ORCHESTRATOR_URL}/v1/workflows`);
}

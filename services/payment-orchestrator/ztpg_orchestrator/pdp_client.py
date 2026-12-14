"""Fail-closed Cedar + temporal Policy Decision Point (PDP) client."""

import os
from typing import Dict, Optional
import requests


class PolicyAuthorizationDenied(PermissionError):
    """Raised whenever the Cedar PDP denies an action or is unreachable."""

    def __init__(self, pdp_payload: Dict) -> None:
        self.pdp_payload = pdp_payload
        super().__init__(f"Policy Decision Point denied action: {pdp_payload}")


class PolicyDecisionClient:
    """Queries the external Cedar/temporal policy service under strict default-deny."""

    PDP_ENDPOINT = os.environ.get("POLICY_PDP_URL", "http://cedar-policy-pdp:8000")

    @classmethod
    def enforce(
        cls,
        principal: Dict,
        action: str,
        resource: Dict,
        context: Optional[Dict] = None,
    ) -> Dict:
        try:
            res = requests.post(
                f"{cls.PDP_ENDPOINT}/v1/authorize",
                json={
                    "principal": principal,
                    "action": action,
                    "resource": resource,
                    "context": context or {},
                },
                timeout=10,
            )
            res.raise_for_status()
            verdict = res.json()
        except requests.RequestException as exc:
            verdict = {"decision": "Deny", "error": str(exc)}

        if verdict.get("decision") != "Allow":
            raise PolicyAuthorizationDenied(verdict)
        return verdict

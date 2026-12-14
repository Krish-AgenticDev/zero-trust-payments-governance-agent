"""FastAPI Policy Decision Point combining Cedar rules, temporal limits, and circuit breaker."""

import os
from typing import Dict, Optional
import requests
from fastapi import FastAPI, Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, generate_latest
from pydantic import BaseModel, Field

from ztpg_pdp.cedar_evaluator import cedar_evaluator
from ztpg_pdp.temporal_rate_guard import (
    ensure_decision_history_table,
    evaluate_payee_rate_limit,
    persist_decision_record,
)

pdp_api = FastAPI(title="ztpg-cedar-policy-pdp", version="1.0.0")

CIRCUIT_BREAKER_URL = os.environ.get("CIRCUIT_BREAKER_URL", "http://circuit-breaker-plane:8000")
AUDIT_LEDGER_URL = os.environ.get("AUDIT_LEDGER_URL", "http://immutable-audit-ledger:8000")

PDP_DECISIONS_COUNTER = Counter(
    "ztpg_pdp_decisions_total",
    "Authorization verdicts issued by the Cedar + temporal PDP",
    ["principal_id", "action_name", "decision"],
)


class EntityDescriptor(BaseModel):
    type: str
    id: str
    attrs: Dict = Field(default_factory=dict)


class AuthorizationQuery(BaseModel):
    principal: EntityDescriptor
    action: str
    resource: EntityDescriptor
    context: Dict = Field(default_factory=dict)


def _check_breaker_override(principal: Dict, resource: Dict) -> Optional[str]:
    try:
        res = requests.get(f"{CIRCUIT_BREAKER_URL}/v1/kill-switch/state", timeout=5)
        res.raise_for_status()
        breaker = res.json()
    except requests.RequestException:
        return None

    if breaker.get("global_halt"):
        return "Global circuit breaker active"
    if principal["id"] in breaker.get("suspended_agents", []):
        return f"Agent '{principal['id']}' suspended by circuit breaker"
    tool_id = resource.get("attrs", {}).get("name")
    if tool_id and tool_id in breaker.get("disabled_tools", []):
        return f"Tool '{tool_id}' disabled fleet-wide"
    return None


def _emit_audit(event_type: str, details: Dict) -> None:
    try:
        requests.post(
            f"{AUDIT_LEDGER_URL}/v1/audit/append",
            json={"event_type": event_type, "origin_service": "cedar-policy-pdp", "details": details},
            timeout=5,
        )
    except requests.RequestException:
        pass


@pdp_api.on_event("startup")
def init_pdp() -> None:
    ensure_decision_history_table()


@pdp_api.get("/healthz")
def healthz() -> Dict:
    return {"status": "ok"}


@pdp_api.get("/metrics")
def export_pdp_metrics() -> Response:
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@pdp_api.post("/v1/authorize")
def authorize_request(req: AuthorizationQuery) -> Dict:
    principal = req.principal.model_dump()
    resource = req.resource.model_dump()

    cedar_verdict = cedar_evaluator.evaluate(principal, req.action, resource, req.context)
    final_decision = cedar_verdict["decision"]
    denial_reason = None

    if final_decision == "Allow" and req.action == "AuthorizeDisbursement":
        payee = resource.get("attrs", {}).get("payee")
        within_limit, limit_reason = evaluate_payee_rate_limit(payee)
        if not within_limit:
            final_decision = "Deny"
            denial_reason = limit_reason

    if final_decision == "Allow":
        breaker_reason = _check_breaker_override(principal, resource)
        if breaker_reason:
            final_decision = "Deny"
            denial_reason = breaker_reason

    persist_decision_record(principal, req.action, resource, final_decision, denial_reason)
    PDP_DECISIONS_COUNTER.labels(
        principal_id=principal["id"],
        action_name=req.action,
        decision=final_decision,
    ).inc()
    _emit_audit(
        "pdp_authorization_verdict",
        {
            "principal": principal,
            "action": req.action,
            "resource": resource,
            "decision": final_decision,
            "reason": denial_reason,
        },
    )

    return {
        "decision": final_decision,
        "cedar_decision": cedar_verdict["decision"],
        "matched_policies": cedar_verdict["matched_policies"],
        "denial_reason": denial_reason,
    }


@pdp_api.post("/v1/policies/reload")
def refresh_cedar_rules() -> Dict:
    cedar_evaluator.reload_rules()
    return {"status": "reloaded"}

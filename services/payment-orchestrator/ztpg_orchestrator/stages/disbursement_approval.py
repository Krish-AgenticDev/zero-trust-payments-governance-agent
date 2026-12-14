"""Stage 3: Approval routing, cross-provider adversarial critic, and Cedar PDP enforcement."""

from ztpg_orchestrator.capability_guard import capability_guard
from ztpg_orchestrator.circuit_client import emit_liveness_ping
from ztpg_orchestrator.contracts import (
    AdversarialCriticVerdict,
    AuthorizationRecommendation,
    PaymentWorkflowState,
)
from ztpg_orchestrator.gateway_clients import model_gateway
from ztpg_orchestrator.pdp_client import PolicyAuthorizationDenied, PolicyDecisionClient
from ztpg_orchestrator.telemetry_otlp import TelemetryTracer

MIN_AUTO_CONFIDENCE = 0.75

APPROVAL_PROMPT_TEMPLATE = (
    "Determine whether this vendor disbursement should be auto_approve, escalate_to_human, or reject.\n"
    "Extracted fields: {extracted_fields}\n"
    "Fraud assessment: {fraud_assessment}"
)

CRITIC_PROMPT_TEMPLATE = (
    "Perform an independent adversarial audit of this disbursement approval recommendation.\n"
    "Extracted fields: {extracted_fields}\n"
    "Fraud assessment: {fraud_assessment}\n"
    "Proposed decision: {recommendation}"
)


def execute_approval_stage(state: PaymentWorkflowState) -> PaymentWorkflowState:
    emit_liveness_ping("disbursement-approval", state["document_id"])
    trail = state["evidence_log"]
    extracted = state["extracted_fields"]
    fraud = state["fraud_assessment"]
    gross_amount = float(extracted.get("gross_amount") or 0.0)

    approver_client = model_gateway.client_for("disbursement-approval")
    with TelemetryTracer.observe_model_call("disbursement-approval", "ztpg-reasoning") as record_tokens:
        recommendation, completion = approver_client.chat.completions.create_with_completion(
            model="ztpg-reasoning",
            response_model=AuthorizationRecommendation,
            messages=[
                {
                    "role": "user",
                    "content": APPROVAL_PROMPT_TEMPLATE.format(
                        extracted_fields=extracted,
                        fraud_assessment=fraud,
                    ),
                }
            ],
            max_retries=2,
            extra_body={"reasoning_effort": "none"},
        )
        record_tokens(completion)

    trail.append({"stage": "approval_proposal", "agent": "disbursement-approval", "output": recommendation.model_dump()})

    if recommendation.decision_confidence < MIN_AUTO_CONFIDENCE:
        state["requires_operator_signoff"] = True
        state["approval_record"] = recommendation.model_dump()
        state["lifecycle_phase"] = "pending_human"
        trail.append(
            {
                "stage": "confidence_escalation",
                "confidence": recommendation.decision_confidence,
                "threshold": MIN_AUTO_CONFIDENCE,
            }
        )
        return state

    if recommendation.verdict != "auto_approve":
        needs_human = recommendation.verdict == "escalate_to_human"
        state["requires_operator_signoff"] = needs_human
        state["approval_record"] = recommendation.model_dump()
        state["lifecycle_phase"] = "pending_human" if needs_human else "rejected"
        return state

    critic_client = model_gateway.client_for("fraud-scoring")
    with TelemetryTracer.observe_model_call("adversarial-critic", "ztpg-routine") as record_tokens:
        critic, completion = critic_client.chat.completions.create_with_completion(
            model="ztpg-routine",
            response_model=AdversarialCriticVerdict,
            messages=[
                {
                    "role": "user",
                    "content": CRITIC_PROMPT_TEMPLATE.format(
                        extracted_fields=extracted,
                        fraud_assessment=fraud,
                        recommendation=recommendation.model_dump(),
                    ),
                }
            ],
            max_retries=2,
            extra_body={"reasoning_effort": "low"},
        )
        record_tokens(completion)

    trail.append({"stage": "adversarial_critic", "agent": "adversarial-critic", "output": critic.model_dump()})

    if not critic.concurs:
        state["requires_operator_signoff"] = True
        state["approval_record"] = recommendation.model_dump()
        state["critic_record"] = critic.model_dump()
        state["lifecycle_phase"] = "pending_human"
        trail.append({"stage": "critic_escalation", "issues": critic.flagged_issues})
        return state

    capability_guard.assert_permitted("disbursement-approval", "AuthorizeDisbursement")
    resource_descriptor = {
        "type": "Disbursement",
        "id": state["document_id"],
        "attrs": {
            "amount": gross_amount,
            "isNewPayee": fraud.get("is_new_payee", False),
            "payee": extracted.get("payee_name") or "unknown",
            "signoffCount": 0,
        },
    }
    try:
        PolicyDecisionClient.enforce(
            principal={
                "type": "Agent",
                "id": "disbursement-approval",
                "attrs": {"trustTier": "read-and-flag"},
            },
            action="AuthorizeDisbursement",
            resource=resource_descriptor,
        )
    except PolicyAuthorizationDenied as exc:
        state["requires_operator_signoff"] = True
        state["lifecycle_phase"] = "pending_human"
        trail.append({"stage": "approval_denied_by_pdp", "reason": str(exc)})
        return state

    state["approval_record"] = recommendation.model_dump()
    state["critic_record"] = critic.model_dump()
    state["lifecycle_phase"] = "approved"
    return state

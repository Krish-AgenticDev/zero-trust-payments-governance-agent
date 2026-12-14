"""Stage 2: Fraud risk scoring using live treasury vendor history and Cedar flag checks."""

from ztpg_orchestrator.capability_guard import capability_guard
from ztpg_orchestrator.circuit_client import emit_liveness_ping
from ztpg_orchestrator.contracts import FraudRiskAssessment, PaymentWorkflowState
from ztpg_orchestrator.gateway_clients import model_gateway
from ztpg_orchestrator.payee_directory import PayeeDirectoryClient
from ztpg_orchestrator.pdp_client import PolicyAuthorizationDenied, PolicyDecisionClient
from ztpg_orchestrator.telemetry_otlp import TelemetryTracer

HIGH_VALUE_THRESHOLD = 5000.0

FRAUD_SCORING_PROMPT = """Evaluate payment fraud and anomaly risk for this vendor invoice.
Extracted fields: {extracted_fields}
First-time payee: {is_new_payee}
Historical settlement count: {disbursement_count}
Historical average amount: {mean_amount}
Recent settlement amounts: {recent_amounts}

Flag abrupt amount spikes even for established vendors, and score consistent known-vendor invoices as low risk.
Return severity_band, anomaly_score, rationale_points, assessment_confidence, and is_new_payee."""


def execute_fraud_scoring_stage(state: PaymentWorkflowState) -> PaymentWorkflowState:
    emit_liveness_ping("fraud-scoring", state["document_id"])
    trail = state["evidence_log"]
    extracted = state["extracted_fields"]
    gross_amount = float(extracted.get("gross_amount") or 0.0)

    route_alias = "ztpg-reasoning" if gross_amount > HIGH_VALUE_THRESHOLD else "ztpg-routine"
    payee_name = extracted.get("payee_name")

    directory_record = (
        PayeeDirectoryClient.lookup_payee(payee_name)
        if payee_name
        else {
            "known": False,
            "disbursement_count": 0,
            "mean_amount": None,
            "recent_amounts": [],
        }
    )
    is_new_payee = not directory_record.get("known", False)
    trail.append(
        {
            "stage": "payee_directory_lookup",
            "agent": "fraud-scoring",
            "payee": payee_name,
            "record": directory_record,
        }
    )

    effort = "none" if route_alias == "ztpg-reasoning" else "low"
    client = model_gateway.client_for("fraud-scoring")
    with TelemetryTracer.observe_model_call("fraud-scoring", route_alias) as record_tokens:
        assessment, completion = client.chat.completions.create_with_completion(
            model=route_alias,
            response_model=FraudRiskAssessment,
            messages=[
                {
                    "role": "user",
                    "content": FRAUD_SCORING_PROMPT.format(
                        extracted_fields=extracted,
                        is_new_payee=is_new_payee,
                        disbursement_count=directory_record.get("disbursement_count", 0),
                        mean_amount=directory_record.get("mean_amount"),
                        recent_amounts=directory_record.get("recent_amounts") or [],
                    ),
                }
            ],
            max_retries=2,
            extra_body={"reasoning_effort": effort},
        )
        record_tokens(completion)

    assessment_dict = assessment.model_dump()
    assessment_dict["is_new_payee"] = is_new_payee
    state["fraud_assessment"] = assessment_dict
    trail.append(
        {
            "stage": "fraud_scoring",
            "agent": "fraud-scoring",
            "route": route_alias,
            "output": assessment_dict,
        }
    )

    if assessment.severity_band == "high":
        capability_guard.assert_permitted("fraud-scoring", "FlagTransaction")
        try:
            PolicyDecisionClient.enforce(
                principal={"type": "Agent", "id": "fraud-scoring", "attrs": {"trustTier": "read-and-flag"}},
                action="FlagTransaction",
                resource={
                    "type": "Disbursement",
                    "id": state["document_id"],
                    "attrs": {
                        "amount": gross_amount,
                        "isNewPayee": is_new_payee,
                        "payee": payee_name or "unknown",
                        "signoffCount": 0,
                    },
                },
            )
            trail.append({"stage": "transaction_flagged", "agent": "fraud-scoring"})
            state["requires_operator_signoff"] = True
        except PolicyAuthorizationDenied as exc:
            trail.append({"stage": "flag_denied_by_pdp", "reason": str(exc)})

    state["lifecycle_phase"] = "risk_scored"
    return state

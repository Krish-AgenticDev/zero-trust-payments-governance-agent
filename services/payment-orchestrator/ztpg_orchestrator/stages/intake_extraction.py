"""Stage 1: Guarded OCR ingestion, Presidio audit scrubbing, and MLflow-governed extraction."""

import os

os.environ.setdefault("MLFLOW_HTTP_REQUEST_TIMEOUT", "5")
os.environ.setdefault("MLFLOW_HTTP_REQUEST_MAX_RETRIES", "1")

import mlflow
from ztpg_orchestrator.circuit_client import emit_liveness_ping
from ztpg_orchestrator.contracts import ParsedInvoiceFields, PaymentWorkflowState
from ztpg_orchestrator.gateway_clients import model_gateway
from ztpg_orchestrator.injection_shield import OcrInjectionShield
from ztpg_orchestrator.pii_scrubber import AuditPiiScrubber
from ztpg_orchestrator.telemetry_otlp import TelemetryTracer

MLFLOW_SERVER_URI = os.environ.get("MLFLOW_TRACKING_URI", "http://mlflow:5000")
PROMPT_ALIAS_NAME = "ztpg-invoice-extractor"

DEFAULT_EXTRACTION_PROMPT = (
    "Extract payee_name, invoice_date, payee_address, and numeric gross_amount "
    "strictly from the supplied OCR tokens. Return null for any missing field.\n\n"
    "OCR TEXT:\n{ocr_text}"
)


def _fetch_production_prompt() -> str:
    try:
        mlflow.set_tracking_uri(MLFLOW_SERVER_URI)
        return mlflow.genai.load_prompt(f"prompts:/{PROMPT_ALIAS_NAME}@production").template
    except Exception:
        return DEFAULT_EXTRACTION_PROMPT


ACTIVE_EXTRACTION_PROMPT = _fetch_production_prompt()


def execute_intake_stage(state: PaymentWorkflowState) -> PaymentWorkflowState:
    emit_liveness_ping("intake-extraction", state["document_id"])
    trail = state.setdefault("evidence_log", [])
    raw_text = state["raw_ocr_text"]

    screening = OcrInjectionShield.screen_ocr_payload(raw_text)
    trail.append(
        {
            "stage": "injection_screening",
            "agent": "intake-extraction",
            "permitted": screening.permitted,
            "risk_tier": screening.risk_tier,
            "explanation": screening.explanation,
        }
    )

    scrubbed_text, entity_types = AuditPiiScrubber.sanitize_for_audit(raw_text)
    trail.append(
        {
            "stage": "pii_redaction",
            "agent": "intake-extraction",
            "entities": entity_types,
            "redacted_ocr": scrubbed_text,
        }
    )

    if not screening.permitted:
        state["lifecycle_phase"] = "failed"
        state["requires_operator_signoff"] = True
        trail.append({"stage": "intake_blocked", "reason": "OCR payload failed injection screening"})
        return state

    client = model_gateway.client_for("intake-extraction")
    with TelemetryTracer.observe_model_call("intake-extraction", "ztpg-routine") as record_tokens:
        parsed, completion = client.chat.completions.create_with_completion(
            model="ztpg-routine",
            response_model=ParsedInvoiceFields,
            messages=[
                {
                    "role": "user",
                    "content": ACTIVE_EXTRACTION_PROMPT.replace("{ocr_text}", raw_text),
                }
            ],
            max_retries=2,
            extra_body={"reasoning_effort": "low"},
        )
        record_tokens(completion)

    state["extracted_fields"] = parsed.model_dump()
    state["lifecycle_phase"] = "extracted"
    trail.append({"stage": "intake_extraction", "agent": "intake-extraction", "output": parsed.model_dump()})
    return state

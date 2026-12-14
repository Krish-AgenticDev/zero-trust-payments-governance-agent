"""Stage 4: Policy-gated double-entry settlement with dry-run, hold window, and idempotency."""

import os
import time
import requests

from ztpg_orchestrator.capability_guard import capability_guard
from ztpg_orchestrator.circuit_client import emit_liveness_ping, fetch_circuit_breaker_state
from ztpg_orchestrator.contracts import PaymentWorkflowState
from ztpg_orchestrator.pdp_client import PolicyAuthorizationDenied, PolicyDecisionClient
from ztpg_orchestrator.treasury_broker import settlement_broker

HOLD_WINDOW_SECONDS = int(os.environ.get("SETTLEMENT_HOLD_SECONDS", "20"))


def execute_settlement_stage(state: PaymentWorkflowState) -> PaymentWorkflowState:
    emit_liveness_ping("settlement-executor", state["document_id"])
    trail = state["evidence_log"]
    extracted = state["extracted_fields"]
    fraud = state["fraud_assessment"]
    gross_amount = float(extracted.get("gross_amount") or 0.0)
    payee = extracted.get("payee_name") or "unknown"

    capability_guard.assert_permitted("settlement-executor", "PostLedgerJournal")
    disbursement_resource = {
        "type": "Disbursement",
        "id": state["document_id"],
        "attrs": {
            "amount": gross_amount,
            "isNewPayee": fraud.get("is_new_payee", False),
            "payee": payee,
            "signoffCount": 0,
        },
    }

    try:
        PolicyDecisionClient.enforce(
            principal={
                "type": "Agent",
                "id": "settlement-executor",
                "attrs": {"trustTier": "write-ledger"},
            },
            action="PostLedgerJournal",
            resource=disbursement_resource,
        )
    except PolicyAuthorizationDenied as exc:
        state["disbursement_record"] = {"settlement_status": "blocked", "blocking_reason": str(exc)}
        state["lifecycle_phase"] = "blocked"
        trail.append({"stage": "settlement_denied_by_pdp", "reason": str(exc)})
        return state

    idempotency_key = f"ztpg-doc-{state['document_id']}"
    journal_postings = [
        {"account_code": "vendor-expense", "side": "debit", "amount": f"{gross_amount:.2f}"},
        {"account_code": "operating-cash", "side": "credit", "amount": f"{gross_amount:.2f}"},
    ]

    simulation = settlement_broker.simulate_journal(
        idempotency_key,
        f"Disbursement to {payee}",
        "settlement-executor",
        journal_postings,
    )
    trail.append({"stage": "journal_simulation", "result": simulation})
    if not simulation.get("valid"):
        state["disbursement_record"] = {
            "settlement_status": "blocked",
            "blocking_reason": simulation.get("error"),
        }
        state["lifecycle_phase"] = "blocked"
        return state

    trail.append({"stage": "settlement_hold_entered", "seconds": HOLD_WINDOW_SECONDS})
    time.sleep(HOLD_WINDOW_SECONDS)

    breaker = fetch_circuit_breaker_state()
    halted = (
        breaker.get("global_halt")
        or "settlement-executor" in breaker.get("suspended_agents", [])
        or state["document_id"] in breaker.get("halted_threads", [])
        or "post-ledger-journal" in breaker.get("disabled_tools", [])
    )
    if halted:
        state["disbursement_record"] = {
            "settlement_status": "blocked",
            "blocking_reason": "circuit breaker triggered during settlement hold",
        }
        state["lifecycle_phase"] = "blocked"
        trail.append({"stage": "settlement_halted_in_hold", "breaker": breaker})
        return state

    try:
        journal = settlement_broker.commit_journal(
            idempotency_key,
            f"Disbursement to {payee}",
            "settlement-executor",
            journal_postings,
        )
    except requests.exceptions.HTTPError as exc:
        if exc.response is not None and exc.response.status_code == 409:
            state["disbursement_record"] = {
                "settlement_status": "blocked",
                "blocking_reason": "duplicate idempotency key rejected by treasury ledger",
            }
            state["lifecycle_phase"] = "blocked"
            trail.append({"stage": "duplicate_settlement_blocked"})
            return state
        raise

    trail.append({"stage": "journal_committed", "result": journal})
    try:
        payee_update = settlement_broker.append_payee_settlement(payee, gross_amount, idempotency_key)
        trail.append({"stage": "payee_history_updated", "result": payee_update})
    except Exception as exc:
        trail.append({"stage": "payee_history_update_failed", "reason": str(exc)})

    state["disbursement_record"] = {
        "settlement_status": "settled",
        "journal_entry_id": journal["journal_id"],
    }
    state["lifecycle_phase"] = "settled"
    return state

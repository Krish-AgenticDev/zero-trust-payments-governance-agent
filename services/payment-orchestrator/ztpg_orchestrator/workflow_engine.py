"""Durable PostgreSQL-checkpointed LangGraph orchestrator with human-review interrupt."""

import os
import psycopg
from psycopg.rows import dict_row
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.graph import END, StateGraph
from langgraph.types import interrupt

from ztpg_orchestrator.circuit_client import resume_watchdog, suspend_watchdog
from ztpg_orchestrator.contracts import PaymentWorkflowState
from ztpg_orchestrator.stages import (
    disbursement_approval,
    fraud_scoring,
    intake_extraction,
    settlement_executor,
)


def operator_signoff_node(state: PaymentWorkflowState) -> PaymentWorkflowState:
    suspend_watchdog(state["document_id"], reason="awaiting human governance approval")
    verdict = interrupt(
        {
            "document_id": state["document_id"],
            "lifecycle_phase": state["lifecycle_phase"],
            "extracted_fields": state.get("extracted_fields"),
            "fraud_assessment": state.get("fraud_assessment"),
            "approval_record": state.get("approval_record"),
        }
    )
    resume_watchdog(state["document_id"])
    state["operator_verdict"] = verdict
    state["evidence_log"].append({"stage": "operator_signoff", "verdict": verdict})
    return state


def route_post_intake(state: PaymentWorkflowState) -> str:
    return "halt" if state.get("lifecycle_phase") == "failed" else "fraud_scoring"


def route_post_fraud(state: PaymentWorkflowState) -> str:
    return "operator_signoff" if state.get("requires_operator_signoff") else "disbursement_approval"


def route_post_approval(state: PaymentWorkflowState) -> str:
    if state.get("lifecycle_phase") == "rejected":
        return "halt"
    return "operator_signoff" if state.get("requires_operator_signoff") else "settlement_executor"


def route_post_signoff(state: PaymentWorkflowState) -> str:
    if state.get("operator_verdict") == "approve":
        state["lifecycle_phase"] = "approved"
        return "settlement_executor"
    state["lifecycle_phase"] = "rejected"
    return "halt"


def compile_governance_graph():
    builder = StateGraph(PaymentWorkflowState)
    builder.add_node("intake_extraction", intake_extraction.execute_intake_stage)
    builder.add_node("fraud_scoring", fraud_scoring.execute_fraud_scoring_stage)
    builder.add_node("disbursement_approval", disbursement_approval.execute_approval_stage)
    builder.add_node("operator_signoff", operator_signoff_node)
    builder.add_node("settlement_executor", settlement_executor.execute_settlement_stage)

    builder.set_entry_point("intake_extraction")
    builder.add_conditional_edges(
        "intake_extraction",
        route_post_intake,
        {"fraud_scoring": "fraud_scoring", "halt": END},
    )
    builder.add_conditional_edges(
        "fraud_scoring",
        route_post_fraud,
        {"disbursement_approval": "disbursement_approval", "operator_signoff": "operator_signoff"},
    )
    builder.add_conditional_edges(
        "disbursement_approval",
        route_post_approval,
        {
            "settlement_executor": "settlement_executor",
            "operator_signoff": "operator_signoff",
            "halt": END,
        },
    )
    builder.add_conditional_edges(
        "operator_signoff",
        route_post_signoff,
        {"settlement_executor": "settlement_executor", "halt": END},
    )
    builder.add_edge("settlement_executor", END)

    pg_dsn = (
        f"postgresql://ztpg_core:{os.environ['PGPASS_ZTPG_CORE']}"
        f"@{os.environ.get('POSTGRES_HOST', 'postgres')}:{os.environ.get('POSTGRES_PORT', '5432')}/ztpg_core"
    )
    pg_conn = psycopg.connect(pg_dsn, autocommit=True, row_factory=dict_row)
    saver = PostgresSaver(pg_conn)
    saver.setup()
    return builder.compile(checkpointer=saver)

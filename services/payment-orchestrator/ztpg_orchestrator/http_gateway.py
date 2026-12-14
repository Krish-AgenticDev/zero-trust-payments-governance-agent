"""FastAPI entrypoint for the Zero-Trust Payments Governance Orchestrator."""

import os
import uuid
from typing import Any, Dict

import psycopg
import requests
from fastapi import FastAPI, File, Form, HTTPException, UploadFile, WebSocket
from langgraph.types import Command
from pydantic import BaseModel

from ztpg_orchestrator.circuit_client import (
    TERMINAL_LIFECYCLE_PHASES,
    WorkflowHaltedError,
    assert_thread_active,
    suspend_watchdog,
)
from ztpg_orchestrator.spiffe_attestation import WorkloadIdentityAttestor
from ztpg_orchestrator.telemetry_otlp import TelemetryTracer
from ztpg_orchestrator.workflow_engine import compile_governance_graph

OCR_BROKER_URL = os.environ.get("OCR_SANDBOX_BROKER_URL", "http://ocr-sandbox-broker:8000")
INVOICE_UPLOAD_DIR = "/data/invoices/uploads"

# Fail-closed SPIFFE attestation prior to serving any HTTP requests
WorkloadIdentityAttestor.attest_at_startup()

orchestrator_api = FastAPI(title="ztpg-payment-orchestrator", version="1.0.0")
TelemetryTracer.initialize(orchestrator_api)
_compiled_graph = None


def acquire_graph():
    global _compiled_graph
    if _compiled_graph is None:
        _compiled_graph = compile_governance_graph()
    return _compiled_graph


class SubmitDocumentRequest(BaseModel):
    document_id: str
    raw_ocr_text: str
    ingestion_channel: str = "manual"


class SignoffResumeRequest(BaseModel):
    verdict: str
    reviewer: str


def _suspend_if_terminal(thread_id: str, output_state: Dict) -> None:
    phase = output_state.get("lifecycle_phase")
    if phase in TERMINAL_LIFECYCLE_PHASES:
        suspend_watchdog(thread_id, reason=f"reached terminal phase {phase!r}")


def _invoke_workflow(document_id: str, raw_ocr_text: str, channel: str) -> Dict[str, Any]:
    try:
        assert_thread_active(document_id)
    except WorkflowHaltedError as exc:
        raise HTTPException(status_code=423, detail=str(exc)) from exc

    initial_payload = {
        "document_id": document_id,
        "raw_ocr_text": raw_ocr_text,
        "ingestion_channel": channel,
        "evidence_log": [],
        "lifecycle_phase": "submitted",
    }
    graph = acquire_graph()
    outcome = graph.invoke(initial_payload, config={"configurable": {"thread_id": document_id}})
    _suspend_if_terminal(document_id, outcome)
    return {"thread_id": document_id, "state": outcome}


@orchestrator_api.get("/healthz")
def healthz() -> Dict[str, Any]:
    return {"status": "ok", "spiffe_id": WorkloadIdentityAttestor.active_spiffe_id()}


@orchestrator_api.post("/v1/workflows")
def submit_workflow(req: SubmitDocumentRequest) -> Dict[str, Any]:
    return _invoke_workflow(req.document_id, req.raw_ocr_text, req.ingestion_channel)


@orchestrator_api.post("/v1/workflows/from-image")
async def submit_image_workflow(
    file: UploadFile = File(...),
    document_id: str = Form(...),
) -> Dict[str, Any]:
    try:
        assert_thread_active(document_id)
    except WorkflowHaltedError as exc:
        raise HTTPException(status_code=423, detail=str(exc)) from exc

    os.makedirs(INVOICE_UPLOAD_DIR, exist_ok=True)
    safe_filename = f"{document_id}-{uuid.uuid4().hex[:8]}-{os.path.basename(file.filename or 'invoice.png')}"
    target_path = os.path.join(INVOICE_UPLOAD_DIR, safe_filename)
    with open(target_path, "wb") as handle:
        handle.write(await file.read())

    try:
        ocr_response = requests.post(
            f"{OCR_BROKER_URL}/v1/ocr",
            json={"document_id": document_id, "artifact_path": target_path},
            timeout=60,
        )
        ocr_response.raise_for_status()
    except requests.RequestException as exc:
        raise HTTPException(status_code=502, detail=f"Sandboxed OCR failed: {exc}") from exc

    return _invoke_workflow(document_id, ocr_response.json()["extracted_text"], "image-upload")


@orchestrator_api.get("/v1/workflows")
def list_workflows(limit: int = 50) -> Dict[str, Any]:
    pg_dsn = (
        f"postgresql://ztpg_core:{os.environ['PGPASS_ZTPG_CORE']}"
        f"@{os.environ.get('POSTGRES_HOST', 'postgres')}:{os.environ.get('POSTGRES_PORT', '5432')}/ztpg_core"
    )
    with psycopg.connect(pg_dsn) as conn, conn.cursor() as cur:
        cur.execute(
            "SELECT thread_id, max(checkpoint_id) FROM checkpoints "
            "GROUP BY thread_id ORDER BY max(checkpoint_id) DESC LIMIT %s",
            (limit,),
        )
        thread_ids = [row[0] for row in cur.fetchall()]

    graph = acquire_graph()
    items = []
    for tid in thread_ids:
        snap = graph.get_state({"configurable": {"thread_id": tid}})
        if snap is None:
            continue
        items.append(
            {
                "thread_id": tid,
                "lifecycle_phase": snap.values.get("lifecycle_phase"),
                "document_id": snap.values.get("document_id"),
                "extracted_fields": snap.values.get("extracted_fields"),
                "fraud_assessment": snap.values.get("fraud_assessment"),
                "requires_operator_signoff": snap.values.get("requires_operator_signoff", False),
                "pending_nodes": list(snap.next),
            }
        )
    return {"workflows": items}


@orchestrator_api.get("/v1/workflows/{thread_id}")
def fetch_workflow(thread_id: str) -> Dict[str, Any]:
    snap = acquire_graph().get_state({"configurable": {"thread_id": thread_id}})
    if snap is None:
        raise HTTPException(status_code=404, detail="Workflow not found")
    return {"thread_id": thread_id, "values": snap.values, "pending_nodes": list(snap.next)}


@orchestrator_api.post("/v1/workflows/{thread_id}/resume")
def resume_workflow(thread_id: str, req: SignoffResumeRequest) -> Dict[str, Any]:
    try:
        assert_thread_active(thread_id)
    except WorkflowHaltedError as exc:
        raise HTTPException(status_code=423, detail=str(exc)) from exc

    graph = acquire_graph()
    outcome = graph.invoke(
        Command(resume=req.verdict),
        config={"configurable": {"thread_id": thread_id}},
    )
    _suspend_if_terminal(thread_id, outcome)
    return {"thread_id": thread_id, "state": outcome}


@orchestrator_api.websocket("/v1/workflows/{thread_id}/stream")
async def stream_workflow_state(websocket: WebSocket, thread_id: str):
    await websocket.accept()
    try:
        snap = acquire_graph().get_state({"configurable": {"thread_id": thread_id}})
        if snap is not None:
            await websocket.send_json({"values": snap.values, "pending_nodes": list(snap.next)})
    finally:
        await websocket.close()

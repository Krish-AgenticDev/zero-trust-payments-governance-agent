"""Spawns hardened networkless containers to extract text from untrusted invoice images."""

import os
import time
import uuid
from typing import Dict

import docker
import requests
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

broker_api = FastAPI(title="ztpg-ocr-sandbox-broker", version="1.0.0")
_docker = docker.from_env()

POLICY_PDP_URL = os.environ.get("POLICY_PDP_URL", "http://cedar-policy-pdp:8000")
WORKER_IMAGE = os.environ.get("SANDBOX_OCR_IMAGE", "ztpg-isolated-ocr-worker:latest")
INVOICE_VOLUME = os.environ.get("INVOICE_IMAGES_VOLUME", "ztpg_invoice_artifacts")
EXECUTION_CEILING_SEC = 30


class SandboxOcrRequest(BaseModel):
    document_id: str
    artifact_path: str
    requesting_agent: str = "intake-extraction"


def _authorize_sandbox_spawn(agent_id: str, document_id: str) -> None:
    try:
        res = requests.post(
            f"{POLICY_PDP_URL}/v1/authorize",
            json={
                "principal": {"type": "Agent", "id": agent_id, "attrs": {"trustTier": "read-only"}},
                "action": "InvokeTool",
                "resource": {"type": "Tool", "id": document_id, "attrs": {"name": "sandbox-ocr"}},
                "context": {},
            },
            timeout=10,
        )
        res.raise_for_status()
        decision = res.json()
    except requests.RequestException as exc:
        decision = {"decision": "Deny", "error": str(exc)}

    if decision.get("decision") != "Allow":
        raise HTTPException(status_code=403, detail=f"Cedar PDP denied OCR sandbox spawn: {decision}")


def _extract_output_from_volume(volume_id: str, output_filename: str) -> str:
    raw = _docker.containers.run(
        "alpine:3.22",
        command=["cat", f"/scratch/{output_filename}"],
        volumes={volume_id: {"bind": "/scratch", "mode": "ro"}},
        remove=True,
        network_disabled=True,
    )
    return raw.decode("utf-8", errors="replace") if isinstance(raw, bytes) else str(raw)


@broker_api.get("/healthz")
def healthz() -> Dict:
    return {"status": "ok"}


@broker_api.post("/v1/ocr")
def dispatch_sandboxed_ocr(req: SandboxOcrRequest) -> Dict:
    _authorize_sandbox_spawn(req.requesting_agent, req.document_id)

    if not os.path.exists(req.artifact_path):
        raise HTTPException(status_code=404, detail=f"Artifact not found: {req.artifact_path}")

    rel_path = os.path.relpath(req.artifact_path, "/data/invoices")
    run_uuid = str(uuid.uuid4())
    scratch_vol_name = f"ztpg-ocr-scratch-{run_uuid[:12]}"
    scratch_vol = _docker.volumes.create(name=scratch_vol_name)
    started = time.perf_counter()

    try:
        _docker.containers.run(
            "alpine:3.22",
            command=["chown", "10001:10001", "/scratch"],
            volumes={scratch_vol_name: {"bind": "/scratch", "mode": "rw"}},
            remove=True,
            network_disabled=True,
        )

        worker = _docker.containers.run(
            WORKER_IMAGE,
            name=f"ztpg-ocr-worker-{run_uuid[:8]}",
            environment={"ARTIFACT_INPUT_PATH": f"/input/{rel_path}"},
            remove=True,
            detach=True,
            network_disabled=True,
            read_only=True,
            tmpfs={"/tmp": "size=16m"},
            volumes={
                INVOICE_VOLUME: {"bind": "/input", "mode": "ro"},
                scratch_vol_name: {"bind": "/scratch", "mode": "rw"},
            },
            user="10001:10001",
            cap_drop=["ALL"],
            security_opt=["no-new-privileges"],
            pids_limit=64,
            mem_limit="256m",
            nano_cpus=500_000_000,
        )

        try:
            exit_info = worker.wait(timeout=EXECUTION_CEILING_SEC)
        except Exception as exc:
            worker.kill()
            raise HTTPException(status_code=504, detail="OCR sandbox timed out and was terminated") from exc

        succeeded = exit_info.get("StatusCode", 1) == 0
        extracted_text = _extract_output_from_volume(scratch_vol_name, "extracted.txt") if succeeded else ""
        return {
            "execution_id": run_uuid,
            "success": succeeded,
            "extracted_text": extracted_text,
            "duration_seconds": round(time.perf_counter() - started, 3),
        }
    finally:
        try:
            scratch_vol.remove(force=True)
        except docker.errors.APIError:
            pass

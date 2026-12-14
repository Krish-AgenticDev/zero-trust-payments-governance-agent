"""Hash-chained audit trail backed by MinIO Object Lock (WORM) and PostgreSQL mirror."""

from datetime import datetime, timezone
import hashlib
import json
import logging
import os
import threading
import time
from typing import Dict, List, Set

import boto3
import psycopg2
from fastapi import FastAPI
from pydantic import BaseModel

audit_api = FastAPI(title="ztpg-immutable-audit-ledger", version="1.0.0")
WORM_BUCKET = "ztpg-worm-audit-trail"
INTEGRITY_INTERVAL_SEC = int(os.environ.get("VERIFY_INTERVAL_SECONDS", "30"))

_log = logging.getLogger("ztpg-audit")
_flagged_ids: Set[int] = set()
_state_mutex = threading.Lock()


class AuditAppendPayload(BaseModel):
    event_type: str
    origin_service: str
    details: Dict


def _open_pg():
    return psycopg2.connect(
        host=os.environ.get("POSTGRES_HOST", "postgres"),
        port=int(os.environ.get("POSTGRES_PORT", "5432")),
        dbname="ztpg_core",
        user="ztpg_core",
        password=os.environ["PGPASS_ZTPG_CORE"],
    )


def _create_minio_s3():
    return boto3.client(
        "s3",
        endpoint_url=os.environ.get("MINIO_ENDPOINT", "http://minio:9000"),
        aws_access_key_id=os.environ["MINIO_ROOT_USER"],
        aws_secret_access_key=os.environ["MINIO_ROOT_PASSWORD"],
        region_name="us-east-1",
    )


def _canonical_json(record: Dict) -> str:
    return json.dumps(record, sort_keys=True, separators=(",", ":"), default=str)


def _write_chained_record(event_type: str, origin_service: str, details: Dict) -> Dict:
    conn = _open_pg()
    with conn.cursor() as cur:
        cur.execute("SELECT digest_hex FROM immutable_audit_chain ORDER BY seq_id DESC LIMIT 1")
        tail = cur.fetchone()
        previous_digest = tail[0] if tail else "0" * 64

        recorded_iso = datetime.now(timezone.utc).isoformat()
        envelope = {
            "event_type": event_type,
            "origin_service": origin_service,
            "details": details,
            "previous_digest": previous_digest,
            "recorded_at": recorded_iso,
        }
        digest_hex = hashlib.sha256(_canonical_json(envelope).encode()).hexdigest()
        envelope["digest_hex"] = digest_hex
        object_key = f"{recorded_iso}-{digest_hex[:16]}.json"

        _create_minio_s3().put_object(
            Bucket=WORM_BUCKET,
            Key=object_key,
            Body=_canonical_json(envelope).encode(),
            ContentType="application/json",
        )

        cur.execute(
            """
            INSERT INTO immutable_audit_chain
                (event_type, origin_service, details, previous_digest, digest_hex, worm_object_key, recorded_iso)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            """,
            (event_type, origin_service, json.dumps(details), previous_digest, digest_hex, object_key, recorded_iso),
        )
    conn.commit()
    conn.close()
    return {"digest_hex": digest_hex, "previous_digest": previous_digest, "worm_object_key": object_key}


def _scan_chain_anomalies() -> List[Dict]:
    conn = _open_pg()
    with conn.cursor() as cur:
        cur.execute(
            "SELECT seq_id, event_type, origin_service, details, previous_digest, digest_hex, "
            "worm_object_key, recorded_iso FROM immutable_audit_chain ORDER BY seq_id ASC"
        )
        headers = [col.name for col in cur.description]
        entries = [dict(zip(headers, row)) for row in cur.fetchall()]
    conn.close()

    s3 = _create_minio_s3()
    expected_prev = "0" * 64
    anomalies: List[Dict] = []

    for row in entries:
        envelope = {
            "event_type": row["event_type"],
            "origin_service": row["origin_service"],
            "details": row["details"],
            "previous_digest": row["previous_digest"],
            "recorded_at": row["recorded_iso"],
        }
        computed_digest = hashlib.sha256(_canonical_json(envelope).encode()).hexdigest()
        if computed_digest != row["digest_hex"]:
            anomalies.append({"seq_id": row["seq_id"], "fault": "digest mismatch against stored payload"})
        elif row["previous_digest"] != expected_prev:
            anomalies.append({"seq_id": row["seq_id"], "fault": "broken predecessor hash link"})
        else:
            envelope["digest_hex"] = row["digest_hex"]
            try:
                blob = s3.get_object(Bucket=WORM_BUCKET, Key=row["worm_object_key"])["Body"].read()
                if blob != _canonical_json(envelope).encode():
                    anomalies.append({"seq_id": row["seq_id"], "fault": "WORM object payload mutated"})
            except Exception as exc:
                err_code = getattr(exc, "response", {}).get("Error", {}).get("Code", "")
                if err_code in ("NoSuchKey", "404"):
                    anomalies.append({"seq_id": row["seq_id"], "fault": "WORM object missing or deleted"})
                else:
                    raise
        expected_prev = row["digest_hex"]

    return anomalies


def _integrity_watchdog_tick() -> None:
    found = _scan_chain_anomalies()
    current_map = {item["seq_id"]: item["fault"] for item in found}

    with _state_mutex:
        fresh_breaks = {k: v for k, v in current_map.items() if k not in _flagged_ids}
        cleared_breaks = _flagged_ids - current_map.keys()
        _flagged_ids.clear()
        _flagged_ids.update(current_map.keys())

    for seq_id, fault in fresh_breaks.items():
        _log.warning("Chain tamper detected seq=%s fault=%s", seq_id, fault)
        _write_chained_record(
            "audit_tamper_detected",
            "audit-integrity-watchdog",
            {"seq_id": seq_id, "fault": fault, "observed_at": datetime.now(timezone.utc).isoformat()},
        )
    for seq_id in cleared_breaks:
        _write_chained_record(
            "audit_tamper_cleared",
            "audit-integrity-watchdog",
            {"seq_id": seq_id, "cleared_at": datetime.now(timezone.utc).isoformat()},
        )


def _watchdog_worker() -> None:
    while True:
        try:
            _integrity_watchdog_tick()
        except Exception as exc:
            _log.warning("Audit integrity watchdog error: %s", exc)
        time.sleep(INTEGRITY_INTERVAL_SEC)


@audit_api.on_event("startup")
def init_audit_ledger() -> None:
    conn = _open_pg()
    with conn.cursor() as cur:
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS immutable_audit_chain (
                seq_id BIGSERIAL PRIMARY KEY,
                event_type TEXT NOT NULL,
                origin_service TEXT NOT NULL,
                details JSONB NOT NULL,
                previous_digest TEXT NOT NULL,
                digest_hex TEXT NOT NULL UNIQUE,
                worm_object_key TEXT NOT NULL,
                recorded_iso TEXT NOT NULL,
                created_at TIMESTAMPTZ NOT NULL DEFAULT now()
            )
            """
        )
    conn.commit()
    conn.close()
    threading.Thread(target=_watchdog_worker, daemon=True).start()


@audit_api.get("/healthz")
def healthz() -> Dict:
    return {"status": "ok"}


@audit_api.post("/v1/audit/append")
def append_audit_event(req: AuditAppendPayload) -> Dict:
    return _write_chained_record(req.event_type, req.origin_service, req.details)


@audit_api.get("/v1/audit/entries")
def list_audit_entries(limit: int = 50) -> List[Dict]:
    conn = _open_pg()
    with conn.cursor() as cur:
        cur.execute(
            "SELECT seq_id, event_type, origin_service, details, previous_digest, digest_hex, created_at "
            "FROM immutable_audit_chain ORDER BY seq_id DESC LIMIT %s",
            (limit,),
        )
        headers = [col.name for col in cur.description]
        records = [dict(zip(headers, row)) for row in cur.fetchall()]
    conn.close()
    for rec in records:
        rec["created_at"] = rec["created_at"].isoformat()
    return records


@audit_api.get("/v1/audit/verify")
def verify_audit_integrity() -> Dict:
    anomalies = _scan_chain_anomalies()
    conn = _open_pg()
    with conn.cursor() as cur:
        cur.execute("SELECT count(*) FROM immutable_audit_chain")
        total = cur.fetchone()[0]
    conn.close()
    return {"intact": len(anomalies) == 0, "entries_verified": total, "anomalies": anomalies}

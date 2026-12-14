"""Out-of-band kill switch and automated anomaly watchdog control plane."""

from datetime import datetime, timedelta, timezone
import os
import threading
import time
from typing import Dict, Set

import psycopg2
import requests
from fastapi import FastAPI
from pydantic import BaseModel

breaker_api = FastAPI(title="ztpg-circuit-breaker-plane", version="1.0.0")

AUDIT_LEDGER_URL = os.environ.get("AUDIT_LEDGER_URL", "http://immutable-audit-ledger:8000")
STALE_HEARTBEAT_SEC = int(os.environ.get("HEARTBEAT_STALE_SECONDS", "45"))
DENIAL_WINDOW_MIN = int(os.environ.get("DENIAL_WINDOW_MINUTES", "5"))
DENIAL_TRIP_COUNT = int(os.environ.get("DENIAL_THRESHOLD", "3"))
CANARY_PAYEE_NAME = os.environ.get("CANARY_VENDOR", "CANARY-TRIPWIRE-VENDOR")
WATCHDOG_POLL_SEC = int(os.environ.get("WATCHDOG_INTERVAL_SECONDS", "10"))

_breaker_mutex = threading.Lock()
_breaker_state = {
    "global_halt": False,
    "suspended_agents": set(),
    "halted_threads": set(),
    "disabled_tools": set(),
}
_canary_watermark_id = 0
_triggered_denial_keys: Set[str] = set()


class BreakerTripRequest(BaseModel):
    scope: str
    target: str
    reason: str
    operator: str


class BreakerResetRequest(BaseModel):
    scope: str
    target: str
    operator: str


class SuspendThreadRequest(BaseModel):
    reason: str


class LivenessPingRequest(BaseModel):
    agent_id: str
    thread_id: str


def _open_pg():
    return psycopg2.connect(
        host=os.environ.get("POSTGRES_HOST", "postgres"),
        port=int(os.environ.get("POSTGRES_PORT", "5432")),
        dbname="ztpg_core",
        user="ztpg_core",
        password=os.environ["PGPASS_ZTPG_CORE"],
    )


def _emit_audit(event_type: str, details: Dict) -> None:
    try:
        requests.post(
            f"{AUDIT_LEDGER_URL}/v1/audit/append",
            json={"event_type": event_type, "origin_service": "circuit-breaker-plane", "details": details},
            timeout=10,
        )
    except requests.RequestException:
        pass


def _scan_stale_threads() -> None:
    conn = _open_pg()
    with conn.cursor() as cur:
        cur.execute(
            "SELECT thread_id, max(last_ping) FROM agent_liveness_pings p "
            "WHERE NOT EXISTS (SELECT 1 FROM suspended_watchdogs s WHERE s.thread_id = p.thread_id) "
            "GROUP BY thread_id HAVING max(last_ping) < now() - interval '%s seconds'",
            (STALE_HEARTBEAT_SEC,),
        )
        expired = cur.fetchall()
    conn.close()

    for tid, last_seen in expired:
        if tid in _breaker_state["halted_threads"]:
            continue
        with _breaker_mutex:
            _breaker_state["halted_threads"].add(tid)
        _emit_audit(
            "circuit_breaker_tripped",
            {"scope": "thread", "target": tid, "automatic": True, "reason": f"stale liveness since {last_seen}"},
        )


def _scan_denial_bursts() -> None:
    conn = _open_pg()
    window_start = datetime.now(timezone.utc) - timedelta(minutes=DENIAL_WINDOW_MIN)
    with conn.cursor() as cur:
        cur.execute(
            "SELECT principal_id, count(*) FROM pdp_decision_history "
            "WHERE decision = 'Deny' AND decided_at >= %s GROUP BY principal_id HAVING count(*) >= %s",
            (window_start, DENIAL_TRIP_COUNT),
        )
        bursts = cur.fetchall()
    conn.close()

    for principal_id, total in bursts:
        dedup_key = f"{principal_id}:{window_start.isoformat()}"
        if principal_id in _breaker_state["suspended_agents"] or dedup_key in _triggered_denial_keys:
            continue
        _triggered_denial_keys.add(dedup_key)
        with _breaker_mutex:
            _breaker_state["suspended_agents"].add(principal_id)
        _emit_audit(
            "circuit_breaker_tripped",
            {
                "scope": "agent",
                "target": principal_id,
                "automatic": True,
                "reason": f"{total} PDP denials inside {DENIAL_WINDOW_MIN}m",
            },
        )


def _scan_canary_tripwire() -> None:
    global _canary_watermark_id
    conn = _open_pg()
    with conn.cursor() as cur:
        cur.execute(
            "SELECT decision_id, principal_id, payee FROM pdp_decision_history "
            "WHERE payee = %s AND decision_id > %s ORDER BY decision_id ASC",
            (CANARY_PAYEE_NAME, _canary_watermark_id),
        )
        hits = cur.fetchall()
    conn.close()

    for decision_id, principal_id, payee in hits:
        _canary_watermark_id = max(_canary_watermark_id, decision_id)
        with _breaker_mutex:
            _breaker_state["global_halt"] = True
        _emit_audit(
            "circuit_breaker_tripped",
            {
                "scope": "global",
                "target": "*",
                "automatic": True,
                "reason": f"canary payee {payee!r} accessed by {principal_id!r}",
            },
        )


def _watchdog_daemon() -> None:
    while True:
        try:
            _scan_stale_threads()
            _scan_denial_bursts()
            _scan_canary_tripwire()
        except Exception as exc:
            print(f"[circuit-breaker] watchdog error: {exc}")
        time.sleep(WATCHDOG_POLL_SEC)


@breaker_api.on_event("startup")
def bootstrap_control_plane() -> None:
    global _canary_watermark_id
    conn = _open_pg()
    with conn.cursor() as cur:
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS agent_liveness_pings (
                agent_id TEXT NOT NULL,
                thread_id TEXT NOT NULL,
                last_ping TIMESTAMPTZ NOT NULL DEFAULT now(),
                PRIMARY KEY (agent_id, thread_id)
            )
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS suspended_watchdogs (
                thread_id TEXT PRIMARY KEY,
                reason TEXT NOT NULL,
                suspended_at TIMESTAMPTZ NOT NULL DEFAULT now()
            )
            """
        )
    conn.commit()
    with conn.cursor() as cur:
        try:
            cur.execute("SELECT COALESCE(max(decision_id), 0) FROM pdp_decision_history")
            _canary_watermark_id = cur.fetchone()[0]
        except psycopg2.errors.UndefinedTable:
            conn.rollback()
            _canary_watermark_id = 0
    conn.close()
    threading.Thread(target=_watchdog_daemon, daemon=True).start()


@breaker_api.get("/healthz")
def healthz() -> Dict:
    return {"status": "ok"}


@breaker_api.get("/v1/kill-switch/state")
def read_breaker_state() -> Dict:
    with _breaker_mutex:
        return {
            "global_halt": _breaker_state["global_halt"],
            "suspended_agents": sorted(_breaker_state["suspended_agents"]),
            "halted_threads": sorted(_breaker_state["halted_threads"]),
            "disabled_tools": sorted(_breaker_state["disabled_tools"]),
        }


@breaker_api.post("/v1/kill-switch/trip")
def trip_breaker(req: BreakerTripRequest) -> Dict:
    with _breaker_mutex:
        if req.scope == "global":
            _breaker_state["global_halt"] = True
        elif req.scope == "agent":
            _breaker_state["suspended_agents"].add(req.target)
        elif req.scope == "thread":
            _breaker_state["halted_threads"].add(req.target)
        elif req.scope == "tool":
            _breaker_state["disabled_tools"].add(req.target)
        else:
            return {"error": f"Unsupported scope '{req.scope}'"}

    _emit_audit(
        "circuit_breaker_tripped",
        {"scope": req.scope, "target": req.target, "automatic": False, "reason": req.reason, "operator": req.operator},
    )
    return {"tripped": True, "scope": req.scope, "target": req.target}


@breaker_api.post("/v1/kill-switch/reset")
def reset_breaker(req: BreakerResetRequest) -> Dict:
    with _breaker_mutex:
        if req.scope == "global":
            _breaker_state["global_halt"] = False
        elif req.scope == "agent":
            _breaker_state["suspended_agents"].discard(req.target)
        elif req.scope == "thread":
            _breaker_state["halted_threads"].discard(req.target)
        elif req.scope == "tool":
            _breaker_state["disabled_tools"].discard(req.target)

    _emit_audit("circuit_breaker_reset", {"scope": req.scope, "target": req.target, "operator": req.operator})
    return {"reset": True, "scope": req.scope, "target": req.target}


@breaker_api.post("/v1/threads/{thread_id}/suspend")
def suspend_thread_watchdog(thread_id: str, req: SuspendThreadRequest) -> Dict:
    conn = _open_pg()
    with conn.cursor() as cur:
        cur.execute(
            "INSERT INTO suspended_watchdogs (thread_id, reason) VALUES (%s, %s) "
            "ON CONFLICT (thread_id) DO UPDATE SET reason = EXCLUDED.reason, suspended_at = now()",
            (thread_id, req.reason),
        )
    conn.commit()
    conn.close()
    return {"suspended": True, "thread_id": thread_id}


@breaker_api.post("/v1/threads/{thread_id}/resume")
def resume_thread_watchdog(thread_id: str) -> Dict:
    conn = _open_pg()
    with conn.cursor() as cur:
        cur.execute("DELETE FROM suspended_watchdogs WHERE thread_id = %s", (thread_id,))
    conn.commit()
    conn.close()
    return {"suspended": False, "thread_id": thread_id}


@breaker_api.post("/v1/heartbeats")
def record_heartbeat(req: LivenessPingRequest) -> Dict:
    conn = _open_pg()
    with conn.cursor() as cur:
        cur.execute(
            "INSERT INTO agent_liveness_pings (agent_id, thread_id, last_ping) VALUES (%s, %s, now()) "
            "ON CONFLICT (agent_id, thread_id) DO UPDATE SET last_ping = now()",
            (req.agent_id, req.thread_id),
        )
    conn.commit()
    conn.close()
    return {"ok": True}

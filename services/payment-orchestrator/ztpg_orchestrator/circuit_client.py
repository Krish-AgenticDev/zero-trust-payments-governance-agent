"""Circuit-breaker and heartbeat client for the independent control plane."""

import os
from typing import Dict
import requests

CIRCUIT_BREAKER_URL = os.environ.get("CIRCUIT_BREAKER_URL", "http://circuit-breaker-plane:8000")
TERMINAL_LIFECYCLE_PHASES = {"settled", "rejected", "blocked", "failed"}


class WorkflowHaltedError(RuntimeError):
    """Raised when an operator or watchdog has halted the target workflow thread."""

    def __init__(self, thread_id: str) -> None:
        self.thread_id = thread_id
        super().__init__(f"Workflow thread '{thread_id}' is halted by circuit breaker")


def emit_liveness_ping(agent_id: str, thread_id: str) -> None:
    try:
        requests.post(
            f"{CIRCUIT_BREAKER_URL}/v1/heartbeats",
            json={"agent_id": agent_id, "thread_id": thread_id},
            timeout=5,
        )
    except requests.RequestException:
        pass


def suspend_watchdog(thread_id: str, reason: str) -> None:
    try:
        requests.post(
            f"{CIRCUIT_BREAKER_URL}/v1/threads/{thread_id}/suspend",
            json={"reason": reason},
            timeout=5,
        )
    except requests.RequestException:
        pass


def resume_watchdog(thread_id: str) -> None:
    try:
        requests.post(f"{CIRCUIT_BREAKER_URL}/v1/threads/{thread_id}/resume", timeout=5)
    except requests.RequestException:
        pass


def fetch_circuit_breaker_state() -> Dict:
    try:
        res = requests.get(f"{CIRCUIT_BREAKER_URL}/v1/kill-switch/state", timeout=5)
        res.raise_for_status()
        return res.json()
    except requests.RequestException:
        return {
            "global_halt": False,
            "suspended_agents": [],
            "halted_threads": [],
            "disabled_tools": [],
        }


def assert_thread_active(thread_id: str) -> None:
    if thread_id in fetch_circuit_breaker_state().get("halted_threads", []):
        raise WorkflowHaltedError(thread_id)

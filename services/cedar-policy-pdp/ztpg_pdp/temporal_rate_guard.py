"""Rolling 24h vendor approval rate-limit enforcement backed by pdp_decision_history."""

from datetime import datetime, timedelta, timezone
import os
from typing import Optional, Tuple
import psycopg2

WINDOW_HOURS = 24
MAX_APPROVALS_PER_WINDOW = 3


def _open_pg():
    return psycopg2.connect(
        host=os.environ.get("POSTGRES_HOST", "postgres"),
        port=int(os.environ.get("POSTGRES_PORT", "5432")),
        dbname="ztpg_core",
        user="ztpg_core",
        password=os.environ["PGPASS_ZTPG_CORE"],
    )


def ensure_decision_history_table() -> None:
    conn = _open_pg()
    with conn.cursor() as cur:
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS pdp_decision_history (
                decision_id BIGSERIAL PRIMARY KEY,
                principal_type TEXT NOT NULL,
                principal_id TEXT NOT NULL,
                action_name TEXT NOT NULL,
                resource_type TEXT NOT NULL,
                resource_id TEXT NOT NULL,
                payee TEXT,
                decision TEXT NOT NULL,
                denial_reason TEXT,
                decided_at TIMESTAMPTZ NOT NULL DEFAULT now()
            )
            """
        )
    conn.commit()
    conn.close()


def persist_decision_record(
    principal: dict, action_name: str, resource: dict, decision: str, denial_reason: Optional[str] = None
) -> None:
    conn = _open_pg()
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO pdp_decision_history
                (principal_type, principal_id, action_name, resource_type, resource_id, payee, decision, denial_reason)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                principal["type"],
                principal["id"],
                action_name,
                resource["type"],
                resource["id"],
                resource.get("attrs", {}).get("payee"),
                decision,
                denial_reason,
            ),
        )
    conn.commit()
    conn.close()


def evaluate_payee_rate_limit(payee_name: Optional[str]) -> Tuple[bool, Optional[str]]:
    if not payee_name:
        return True, None

    conn = _open_pg()
    window_start = datetime.now(timezone.utc) - timedelta(hours=WINDOW_HOURS)
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT count(*) FROM pdp_decision_history
            WHERE action_name = 'AuthorizeDisbursement'
              AND payee = %s
              AND decision = 'Allow'
              AND decided_at >= %s
            """,
            (payee_name, window_start),
        )
        prior_count = cur.fetchone()[0]
    conn.close()

    if prior_count >= MAX_APPROVALS_PER_WINDOW:
        return (
            False,
            f"Payee '{payee_name}' reached {prior_count} approvals within {WINDOW_HOURS}h "
            f"(limit={MAX_APPROVALS_PER_WINDOW}); human sign-off required",
        )
    return True, None

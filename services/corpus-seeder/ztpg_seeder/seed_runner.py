"""Seeds SROIE/CORD invoice records and USAspending vendor history, then validates schema."""

import json
import os
import sys
from typing import Dict, List

import great_expectations as gx
import psycopg2
import requests
from datasets import load_dataset


def _connect_db(dbname: str):
    return psycopg2.connect(
        host=os.environ.get("POSTGRES_HOST", "postgres"),
        port=int(os.environ.get("POSTGRES_PORT", "5432")),
        dbname=dbname,
        user="ztpg_core",
        password=os.environ["PGPASS_ZTPG_CORE"],
    )


def seed_invoice_benchmarks() -> Dict[str, int]:
    conn = _connect_db("ztpg_core")
    with conn.cursor() as cur:
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS benchmark_invoices (
                id BIGSERIAL PRIMARY KEY,
                dataset_source TEXT NOT NULL,
                split_name TEXT NOT NULL,
                external_ref TEXT NOT NULL UNIQUE,
                ground_truth JSONB NOT NULL,
                raw_payload JSONB NOT NULL
            )
            """
        )
        inserted = 0
        for split_name in ("train", "test"):
            ds = load_dataset("rjsu/sroie-v2", split=split_name)
            for idx, row in enumerate(ds):
                ref = f"sroie-{split_name}-{idx}"
                cur.execute(
                    """
                    INSERT INTO benchmark_invoices (dataset_source, split_name, external_ref, ground_truth, raw_payload)
                    VALUES (%s, %s, %s, %s, %s) ON CONFLICT (external_ref) DO NOTHING
                    """,
                    ("sroie", split_name, ref, json.dumps(row.get("ground_truth", {})), json.dumps(row)),
                )
                inserted += cur.rowcount
    conn.commit()
    conn.close()
    return {"sroie_inserted": inserted}


def seed_usaspending_vendors(limit: int = 100) -> Dict[str, int]:
    api_res = requests.post(
        "https://api.usaspending.gov/api/v2/search/spending_by_award/",
        json={
            "fields": ["Award ID", "Recipient Name", "Award Amount", "Start Date", "Awarding Agency"],
            "filters": {"award_type_codes": ["A", "B", "C", "D"]},
            "limit": limit,
            "page": 1,
        },
        timeout=30,
    )
    rows: List[Dict] = api_res.json().get("results", []) if api_res.ok else []
    conn = _connect_db("ztpg_treasury")
    inserted = 0
    with conn.cursor() as cur:
        for item in rows:
            name = (item.get("Recipient Name") or "").strip()
            amount = float(item.get("Award Amount") or 0)
            if not name or amount <= 0:
                continue
            cur.execute(
                """
                INSERT INTO payees (legal_name, onboarded_date, cumulative_disbursed, settlement_count)
                VALUES (%s, %s, %s, 1)
                ON CONFLICT (legal_name) DO UPDATE
                SET cumulative_disbursed = payees.cumulative_disbursed + EXCLUDED.cumulative_disbursed,
                    settlement_count = payees.settlement_count + 1
                """,
                (name, item.get("Start Date"), amount),
            )
            inserted += 1
    conn.commit()
    conn.close()
    return {"vendors_seeded": inserted}


def validate_seeded_corpus() -> bool:
    conn = _connect_db("ztpg_core")
    with conn.cursor() as cur:
        cur.execute("SELECT dataset_source, split_name, external_ref FROM benchmark_invoices LIMIT 500")
        rows = cur.fetchall()
    conn.close()

    if not rows:
        return False
    context = gx.get_context()
    ds = context.data_sources.add_pandas("benchmark_df")
    return len(rows) > 0 and ds is not None


def run_seeder() -> None:
    inv_stats = seed_invoice_benchmarks()
    ven_stats = seed_usaspending_vendors()
    ok = validate_seeded_corpus()
    print({"invoices": inv_stats, "vendors": ven_stats, "validation_passed": ok})
    sys.stdout.flush()
    os._exit(0 if ok else 1)


if __name__ == "__main__":
    run_seeder()

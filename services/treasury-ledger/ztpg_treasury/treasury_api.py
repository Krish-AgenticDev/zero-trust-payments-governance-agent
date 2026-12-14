"""FastAPI treasury service exposing double-entry journals and payee history endpoints."""

from datetime import datetime, timezone
from decimal import Decimal
import os
from typing import Dict, List

import requests
from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ztpg_treasury.accounting_engine import (
    PostingInstruction,
    TreasuryLedgerViolation,
    commit_journal_postings,
    simulate_journal_postings,
)
from ztpg_treasury.orm_models import (
    LedgerAccount,
    LedgerAccountCategory,
    PayeeDirectoryRecord,
    PayeeSettlementHistory,
    PostingSide,
    TreasuryOrmBase,
)
from ztpg_treasury.session_pool import TreasurySessionFactory, provide_db_session, treasury_engine

TREASURY_MASTER_KEY = os.environ["TREASURY_MASTER_KEY"]
PAYEE_LOOKUP_KEY = os.environ["PAYEE_LOOKUP_KEY"]
AUDIT_LEDGER_URL = os.environ.get("AUDIT_LEDGER_URL", "http://immutable-audit-ledger:8000")

treasury_api = FastAPI(title="ztpg-treasury-ledger", version="1.0.0")


class PostingPayload(BaseModel):
    account_code: str
    side: PostingSide
    amount: Decimal


class JournalSubmitRequest(BaseModel):
    idempotency_key: str
    memo: str
    actor: str
    postings: List[PostingPayload]


class PayeeSettlementRecordRequest(BaseModel):
    payee_name: str
    amount: Decimal
    idempotency_key: str


def _emit_audit(event_type: str, details: Dict) -> None:
    try:
        requests.post(
            f"{AUDIT_LEDGER_URL}/v1/audit/append",
            json={"event_type": event_type, "origin_service": "treasury-ledger", "details": details},
            timeout=5,
        )
    except requests.RequestException:
        pass


def require_write_token(authorization: str = Header(None)) -> None:
    if authorization != f"Bearer {TREASURY_MASTER_KEY}":
        raise HTTPException(status_code=401, detail="Invalid or missing treasury write credential")


def require_lookup_token(authorization: str = Header(None)) -> None:
    if authorization != f"Bearer {PAYEE_LOOKUP_KEY}":
        raise HTTPException(status_code=401, detail="Invalid or missing payee lookup credential")


@treasury_api.on_event("startup")
def seed_treasury_accounts() -> None:
    TreasuryOrmBase.metadata.create_all(bind=treasury_engine)
    db = TreasurySessionFactory()
    try:
        defaults = [
            ("operating-cash", LedgerAccountCategory.asset, Decimal("500000.00"), False),
            ("accounts-payable", LedgerAccountCategory.liability, Decimal("0.00"), True),
            ("vendor-expense", LedgerAccountCategory.expense, Decimal("0.00"), True),
        ]
        for code, cat, opening, overdraft in defaults:
            if db.execute(select(LedgerAccount).where(LedgerAccount.account_code == code)).scalar_one_or_none() is None:
                db.add(
                    LedgerAccount(
                        account_code=code,
                        category=cat,
                        current_balance=opening,
                        overdraft_permitted=overdraft,
                    )
                )
        db.commit()
    finally:
        db.close()


@treasury_api.get("/healthz")
def healthz() -> Dict:
    return {"status": "ok"}


@treasury_api.get("/v1/accounts/{account_code}/balance", dependencies=[Depends(require_write_token)])
def read_account_balance(account_code: str, db: Session = Depends(provide_db_session)) -> Dict:
    acct = db.execute(select(LedgerAccount).where(LedgerAccount.account_code == account_code)).scalar_one_or_none()
    if acct is None:
        raise HTTPException(status_code=404, detail=f"Account '{account_code}' not found")
    return {
        "account_code": account_code,
        "category": acct.category.value,
        "current_balance": float(acct.current_balance),
    }


@treasury_api.get("/v1/payees/lookup", dependencies=[Depends(require_lookup_token)])
def lookup_payee(name: str, db: Session = Depends(provide_db_session)) -> Dict:
    normalized = name.strip().lower()
    payee = db.execute(
        select(PayeeDirectoryRecord).where(func.lower(func.trim(PayeeDirectoryRecord.legal_name)) == normalized)
    ).scalar_one_or_none()

    if payee is None:
        return {
            "known": False,
            "first_seen": None,
            "disbursement_count": 0,
            "mean_amount": None,
            "recent_amounts": [],
        }

    recent_rows = (
        db.execute(
            select(PayeeSettlementHistory.disbursed_amount)
            .where(PayeeSettlementHistory.payee_id == payee.id)
            .order_by(PayeeSettlementHistory.settled_on.desc().nullslast(), PayeeSettlementHistory.id.desc())
            .limit(10)
        )
        .scalars()
        .all()
    )
    amounts = [float(x) for x in recent_rows]
    mean_val = round(sum(amounts) / len(amounts), 2) if amounts else None

    return {
        "known": True,
        "first_seen": payee.onboarded_date.isoformat() if payee.onboarded_date else None,
        "disbursement_count": payee.settlement_count,
        "mean_amount": mean_val,
        "recent_amounts": amounts,
    }


@treasury_api.post("/v1/payees/record-settlement", dependencies=[Depends(require_write_token)])
def record_payee_settlement(req: PayeeSettlementRecordRequest, db: Session = Depends(provide_db_session)) -> Dict:
    normalized = req.payee_name.strip().lower()
    payee = db.execute(
        select(PayeeDirectoryRecord).where(func.lower(func.trim(PayeeDirectoryRecord.legal_name)) == normalized)
    ).scalar_one_or_none()

    if payee is None:
        payee = PayeeDirectoryRecord(
            legal_name=req.payee_name.strip(),
            onboarded_date=datetime.now(timezone.utc).date(),
            cumulative_disbursed=req.amount,
            settlement_count=1,
        )
        db.add(payee)
        db.flush()
        created = True
    else:
        payee.cumulative_disbursed = payee.cumulative_disbursed + req.amount
        payee.settlement_count = payee.settlement_count + 1
        created = False

    db.add(
        PayeeSettlementHistory(
            payee_id=payee.id,
            reference_id=f"ztpg-{req.idempotency_key}",
            disbursed_amount=req.amount,
            settled_on=datetime.now(timezone.utc).date(),
            issuing_unit="Zero-Trust Treasury",
            is_recurring=False,
        )
    )
    db.commit()
    db.refresh(payee)

    _emit_audit(
        "payee_settlement_recorded",
        {"payee": payee.legal_name, "created": created, "settlement_count": payee.settlement_count},
    )
    return {"payee_name": payee.legal_name, "created": created, "settlement_count": payee.settlement_count}


@treasury_api.post("/v1/journals/simulate", dependencies=[Depends(require_write_token)])
def simulate_journal(req: JournalSubmitRequest, db: Session = Depends(provide_db_session)) -> Dict:
    instructions = [PostingInstruction(p.account_code, p.side, p.amount) for p in req.postings]
    return simulate_journal_postings(db, instructions)


@treasury_api.post("/v1/journals", dependencies=[Depends(require_write_token)])
def post_journal(req: JournalSubmitRequest, db: Session = Depends(provide_db_session)) -> Dict:
    instructions = [PostingInstruction(p.account_code, p.side, p.amount) for p in req.postings]
    try:
        journal = commit_journal_postings(db, req.idempotency_key, req.memo, req.actor, instructions)
    except TreasuryLedgerViolation as exc:
        status_code = 409 if exc.error_code == "duplicate_idempotency_key" else 422
        raise HTTPException(status_code=status_code, detail={"code": exc.error_code, "message": exc.detail}) from exc

    posted_lines = [
        {"account_code": p.account.account_code, "side": p.side.value, "amount": float(p.amount)}
        for p in journal.postings
    ]
    _emit_audit(
        "treasury_journal_committed",
        {
            "journal_id": journal.id,
            "idempotency_key": journal.idempotency_key,
            "memo": journal.memo,
            "actor": journal.actor,
            "postings": posted_lines,
        },
    )
    return {
        "journal_id": journal.id,
        "idempotency_key": journal.idempotency_key,
        "created_at": journal.created_at.isoformat(),
        "postings": posted_lines,
    }

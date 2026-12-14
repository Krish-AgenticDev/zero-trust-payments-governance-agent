"""Double-entry journal validation, dry-run simulation, and atomic commit engine."""

from dataclasses import dataclass
from decimal import Decimal
from typing import Dict, List, Tuple

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ztpg_treasury.orm_models import (
    JournalHeader,
    JournalPosting,
    LedgerAccount,
    LedgerAccountCategory,
    PostingSide,
)

DEBIT_POSITIVE_CATEGORIES = {LedgerAccountCategory.asset, LedgerAccountCategory.expense}


class TreasuryLedgerViolation(Exception):
    def __init__(self, error_code: str, detail: str) -> None:
        self.error_code = error_code
        self.detail = detail
        super().__init__(detail)


@dataclass(frozen=True)
class PostingInstruction:
    account_code: str
    side: PostingSide
    amount: Decimal


def compute_balance_delta(category: LedgerAccountCategory, side: PostingSide, amount: Decimal) -> Decimal:
    normal_debit = category in DEBIT_POSITIVE_CATEGORIES
    increases = (side == PostingSide.debit) if normal_debit else (side == PostingSide.credit)
    return amount if increases else -amount


def _validate_postings(db: Session, postings: List[PostingInstruction]) -> List[Tuple[LedgerAccount, Decimal]]:
    debit_sum = sum((p.amount for p in postings if p.side == PostingSide.debit), Decimal(0))
    credit_sum = sum((p.amount for p in postings if p.side == PostingSide.credit), Decimal(0))
    if debit_sum != credit_sum:
        raise TreasuryLedgerViolation(
            "unbalanced_journal",
            f"Debits ({debit_sum}) must equal credits ({credit_sum})",
        )

    computed: List[Tuple[LedgerAccount, Decimal]] = []
    for item in postings:
        account = db.execute(
            select(LedgerAccount).where(LedgerAccount.account_code == item.account_code).with_for_update()
        ).scalar_one_or_none()
        if account is None:
            raise TreasuryLedgerViolation("unknown_account", f"Account '{item.account_code}' does not exist")

        updated_balance = Decimal(account.current_balance) + compute_balance_delta(
            account.category, item.side, item.amount
        )
        if updated_balance < 0 and not account.overdraft_permitted:
            raise TreasuryLedgerViolation(
                "insufficient_balance",
                f"Account '{item.account_code}' cannot drop below zero ({updated_balance})",
            )
        computed.append((account, updated_balance))
    return computed


def simulate_journal_postings(db: Session, postings: List[PostingInstruction]) -> Dict:
    try:
        projected = _validate_postings(db, postings)
        db.rollback()
        return {
            "valid": True,
            "projected_balances": {acct.account_code: float(bal) for acct, bal in projected},
        }
    except TreasuryLedgerViolation as exc:
        db.rollback()
        return {"valid": False, "error_code": exc.error_code, "error": exc.detail}


def commit_journal_postings(
    db: Session,
    idempotency_key: str,
    memo: str,
    actor: str,
    postings: List[PostingInstruction],
) -> JournalHeader:
    existing = db.execute(
        select(JournalHeader).where(JournalHeader.idempotency_key == idempotency_key)
    ).scalar_one_or_none()
    if existing is not None:
        raise TreasuryLedgerViolation("duplicate_idempotency_key", f"Duplicate key '{idempotency_key}'")

    projected = _validate_postings(db, postings)
    header = JournalHeader(idempotency_key=idempotency_key, memo=memo, actor=actor)
    db.add(header)
    db.flush()

    for (acct, new_bal), line in zip(projected, postings):
        db.add(
            JournalPosting(
                journal_id=header.id,
                account_id=acct.id,
                side=line.side,
                amount=line.amount,
            )
        )
        acct.current_balance = new_bal

    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise TreasuryLedgerViolation("duplicate_idempotency_key", f"Duplicate key '{idempotency_key}'") from exc

    db.refresh(header)
    return header

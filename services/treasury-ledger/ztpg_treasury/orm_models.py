"""SQLAlchemy ORM models for treasury accounts, journals, and historical payees."""

from datetime import date, datetime
import enum
from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Numeric,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class TreasuryOrmBase(DeclarativeBase):
    pass


class PayeeDirectoryRecord(TreasuryOrmBase):
    __tablename__ = "payees"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    legal_name: Mapped[str] = mapped_column(String, unique=True)
    uei_identifier: Mapped[str | None] = mapped_column(String, nullable=True)
    onboarded_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    cumulative_disbursed: Mapped[float] = mapped_column(Numeric(18, 2), default=0)
    settlement_count: Mapped[int] = mapped_column(default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class PayeeSettlementHistory(TreasuryOrmBase):
    __tablename__ = "payee_settlements"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    payee_id: Mapped[int] = mapped_column(ForeignKey("payees.id"))
    reference_id: Mapped[str] = mapped_column(String, unique=True)
    disbursed_amount: Mapped[float] = mapped_column(Numeric(18, 2))
    settled_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    issuing_unit: Mapped[str | None] = mapped_column(String, nullable=True)
    is_recurring: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class LedgerAccountCategory(str, enum.Enum):
    asset = "asset"
    liability = "liability"
    equity = "equity"
    revenue = "revenue"
    expense = "expense"


class PostingSide(str, enum.Enum):
    debit = "debit"
    credit = "credit"


class LedgerAccount(TreasuryOrmBase):
    __tablename__ = "ledger_accounts"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    account_code: Mapped[str] = mapped_column(String(255), unique=True)
    category: Mapped[LedgerAccountCategory] = mapped_column(Enum(LedgerAccountCategory, name="ledger_account_category"))
    current_balance: Mapped[float] = mapped_column(Numeric(18, 2), default=0)
    overdraft_permitted: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    postings: Mapped[list["JournalPosting"]] = relationship(back_populates="account")


class JournalHeader(TreasuryOrmBase):
    __tablename__ = "journal_headers"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    idempotency_key: Mapped[str] = mapped_column(String(255), unique=True)
    memo: Mapped[str] = mapped_column(String(1000))
    actor: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    postings: Mapped[list["JournalPosting"]] = relationship(back_populates="journal")


class JournalPosting(TreasuryOrmBase):
    __tablename__ = "journal_postings"
    __table_args__ = (UniqueConstraint("journal_id", "account_id", "side"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    journal_id: Mapped[int] = mapped_column(ForeignKey("journal_headers.id"))
    account_id: Mapped[int] = mapped_column(ForeignKey("ledger_accounts.id"))
    side: Mapped[PostingSide] = mapped_column(Enum(PostingSide, name="journal_posting_side"))
    amount: Mapped[float] = mapped_column(Numeric(18, 2))

    journal: Mapped[JournalHeader] = relationship(back_populates="postings")
    account: Mapped[LedgerAccount] = relationship(back_populates="postings")

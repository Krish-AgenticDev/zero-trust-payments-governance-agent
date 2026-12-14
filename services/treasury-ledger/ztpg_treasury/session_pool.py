"""SQLAlchemy session management for the treasury ledger PostgreSQL database."""

import os
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

TREASURY_PG_DSN = os.environ.get(
    "TREASURY_DATABASE_URL",
    "postgresql+psycopg://ztpg_core:local@postgres:5432/ztpg_treasury",
)

treasury_engine = create_engine(TREASURY_PG_DSN, pool_pre_ping=True)
TreasurySessionFactory = sessionmaker(autocommit=False, autoflush=False, bind=treasury_engine)


def provide_db_session():
    session = TreasurySessionFactory()
    try:
        yield session
    finally:
        session.close()

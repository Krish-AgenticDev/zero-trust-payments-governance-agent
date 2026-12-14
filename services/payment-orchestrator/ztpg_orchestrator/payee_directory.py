"""Least-privilege payee history lookup client (read-only treasury credential)."""

import os
from typing import Dict
import requests


class PayeeDirectoryClient:
    """Queries historical vendor disbursements without holding ledger-write credentials."""

    TREASURY_URL = os.environ.get("TREASURY_LEDGER_URL", "http://treasury-ledger:8000")
    READONLY_TOKEN = os.environ.get("PAYEE_LOOKUP_KEY", "")

    @classmethod
    def lookup_payee(cls, payee_name: str) -> Dict:
        """Fail closed to first-seen status if the treasury directory cannot be reached."""
        try:
            res = requests.get(
                f"{cls.TREASURY_URL}/v1/payees/lookup",
                params={"name": payee_name},
                headers={"Authorization": f"Bearer {cls.READONLY_TOKEN}"},
                timeout=10,
            )
            res.raise_for_status()
            return res.json()
        except requests.RequestException:
            return {
                "known": False,
                "first_seen": None,
                "disbursement_count": 0,
                "mean_amount": None,
                "recent_amounts": [],
            }

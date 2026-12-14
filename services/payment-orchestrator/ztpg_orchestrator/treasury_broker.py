"""Just-in-time Infisical credential brokering for treasury ledger disbursements."""

import os
import time
from typing import Dict, List, Optional
import requests


class TreasurySettlementBroker:
    """Authenticates via Infisical Universal Auth to fetch short-lived treasury write tokens."""

    def __init__(self) -> None:
        self._vault_url = os.environ.get("INFISICAL_URL", "http://infisical:8080")
        self._treasury_url = os.environ.get("TREASURY_LEDGER_URL", "http://treasury-ledger:8000")
        self._workspace_id = os.environ.get("INFISICAL_PROJECT_ID", "")
        self._vault_token: Optional[str] = None
        self._vault_expiry: float = 0.0

    def _obtain_vault_token(self) -> str:
        if self._vault_token and time.time() < self._vault_expiry - 30:
            return self._vault_token

        res = requests.post(
            f"{self._vault_url}/api/v1/auth/universal-auth/login",
            json={
                "clientId": os.environ["DISBURSEMENT_CLIENT_ID"],
                "clientSecret": os.environ["DISBURSEMENT_CLIENT_SECRET"],
            },
            timeout=10,
        )
        res.raise_for_status()
        body = res.json()
        self._vault_token = body["accessToken"]
        self._vault_expiry = time.time() + float(body["expiresIn"])
        return self._vault_token

    def _fetch_ephemeral_treasury_key(self) -> str:
        bearer = self._obtain_vault_token()
        res = requests.get(
            f"{self._vault_url}/api/v3/secrets/raw/TREASURY_MASTER_KEY",
            params={"workspaceId": self._workspace_id, "environment": "dev", "secretPath": "/"},
            headers={"Authorization": f"Bearer {bearer}"},
            timeout=10,
        )
        res.raise_for_status()
        return res.json()["secret"]["secretValue"]

    def _dispatch_ledger_call(self, http_method: str, route: str, body: Dict) -> Dict:
        write_token = self._fetch_ephemeral_treasury_key()
        try:
            res = requests.request(
                http_method,
                f"{self._treasury_url}{route}",
                headers={"Authorization": f"Bearer {write_token}"},
                json=body,
                timeout=30,
            )
            res.raise_for_status()
            return res.json()
        finally:
            del write_token

    def simulate_journal(
        self, idempotency_key: str, memo: str, actor: str, postings: List[Dict]
    ) -> Dict:
        return self._dispatch_ledger_call(
            "POST",
            "/v1/journals/simulate",
            {
                "idempotency_key": idempotency_key,
                "memo": memo,
                "actor": actor,
                "postings": postings,
            },
        )

    def commit_journal(
        self, idempotency_key: str, memo: str, actor: str, postings: List[Dict]
    ) -> Dict:
        return self._dispatch_ledger_call(
            "POST",
            "/v1/journals",
            {
                "idempotency_key": idempotency_key,
                "memo": memo,
                "actor": actor,
                "postings": postings,
            },
        )

    def append_payee_settlement(
        self, payee_name: str, amount: float, idempotency_key: str
    ) -> Dict:
        return self._dispatch_ledger_call(
            "POST",
            "/v1/payees/record-settlement",
            {
                "payee_name": payee_name,
                "amount": f"{amount:.2f}",
                "idempotency_key": idempotency_key,
            },
        )


settlement_broker = TreasurySettlementBroker()

# Zero-Trust Identity & Ephemeral Secrets

## Fail-Closed SPIFFE Workload Attestation
`WorkloadIdentityAttestor.attest_at_startup()` runs at module import inside `http_gateway.py`. If the SPIRE Workload API socket is unavailable, `payment-orchestrator` terminates immediately rather than serving unauthenticated workflows.

## Credential Separation & Infisical Brokering
- **Read-Only Payee Lookup (`PAYEE_LOOKUP_KEY`)**: Held by `fraud-scoring` solely to query `/v1/payees/lookup`. Cannot authorize ledger writes.
- **Ephemeral Treasury Write Key (`TREASURY_MASTER_KEY`)**: Never stored in orchestrator environment variables. `TreasurySettlementBroker` authenticates via Infisical Universal Auth (`DISBURSEMENT_CLIENT_ID` / `DISBURSEMENT_CLIENT_SECRET`), fetches `TREASURY_MASTER_KEY` just-in-time, sends the `/v1/journals/*` request, and discards the local reference immediately.

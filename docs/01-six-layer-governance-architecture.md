# Six-Layer Governance Architecture

The platform separates payment orchestration from every security control plane so no single agent or LLM call can self-authorize, bypass ledger invariants, or alter audit evidence.

## Layer Responsibilities

1. **Identity**: `WorkloadIdentityAttestor` (`spiffe_attestation.py`) requires a live X.509 SVID from SPIRE before FastAPI binds routes; `portalAuthOptions` verifies Keycloak OIDC JWT roles.
2. **Data**: `AuditPiiScrubber` redacts PII via Presidio prior to WORM logging; `PayeeDirectoryClient` uses a read-only credential (`PAYEE_LOOKUP_KEY`).
3. **Model**: `ScopedModelGateway` enforces per-agent LiteLLM virtual keys; `prompt_promotion_gate.py` promotes prompts to MLflow `@production` only when accuracy meets `PROMOTION_THRESHOLD`.
4. **Policy**: `CapabilityManifestGuard` enforces in-code action boundaries while `PolicyDecisionClient` queries `cedar-policy-pdp` (Cedar + rolling rate limits).
5. **Runtime**: `ocr-sandbox-broker` isolates OCR in a networkless Landlock container; `settlement_executor` runs journal simulation, holds for `SETTLEMENT_HOLD_SECONDS`, re-checks `circuit-breaker-plane`, and commits atomically.
6. **Operations**: `immutable-audit-ledger` chains SHA-256 digests across MinIO WORM objects and PostgreSQL rows with a 30-second tamper-detection watchdog.

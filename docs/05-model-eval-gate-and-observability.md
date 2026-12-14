# Model Eval Gate & Observability

## DeepEval + MLflow Promotion Gate
`deployment/deepeval_gate/prompt_promotion_gate.py` evaluates extraction prompt candidates against held-out SROIE receipts using `DeterministicFieldAccuracy`, logs metrics to MLflow experiment `ztpg-model-governance`, and promotes qualifying versions to `@production`.

## Telemetry & Tamper-Evident Audit
- **OpenTelemetry / Langfuse**: `TelemetryTracer` exports GenAI spans (`gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens`) per stage.
- **Prometheus & Grafana**: Scrapes `cedar-policy-pdp`, `litellm`, and `payment-orchestrator`, visualized in `ztpg_governance_dashboard.json`.
- **WORM Integrity Watchdog**: `immutable-audit-ledger` recomputes SHA-256 chain hashes and verifies MinIO byte parity every 30 seconds, logging any tamper transition into the chain itself.

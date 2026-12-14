# Zero-Trust Payments Governance Agent

**Zero-Trust Payments Governance Agent** (`zero-trust-payments-governance-agent`) is a production-styled, six-layer **AI Governance & Financial Security Platform** for autonomous accounts-payable workflows. A four-stage **LangGraph** orchestrator handles scanned invoice extraction, fraud/anomaly risk scoring, cross-provider adversarial critic approval, and double-entry treasury settlement, enforced end-to-end by **SPIFFE/SPIRE** workload attestation, **Keycloak** OIDC RBAC, **Infisical** just-in-time secret brokering, **Cedar + Dogwood** policy authorization, **Landlock** kernel-sandboxed OCR, **Microsoft Presidio** PII redaction, and a tamper-evident **WORM hash-chained audit ledger**.

---

## Six-Layer Enterprise Governance Architecture

| Governance Layer | Enforced Controls & Technologies |
| :--- | :--- |
| **1. Identity & Secret Governance** | **SPIFFE/SPIRE** fail-closed X.509 SVID workload attestation at boot; **Keycloak** OIDC role claims (`ap-analyst`, `finance-controller`, `cfo-signoff`); **Infisical** Universal Auth ephemeral brokering for treasury write tokens. |
| **2. Data & PII Governance** | **Microsoft Presidio** entity detection and anonymization before OCR text enters durable audit logs; isolated read-only payee history lookup (`PAYEE_LOOKUP_KEY`) vs. settlement write credentials; SROIE & USAspending seeding (`corpus-seeder`). |
| **3. Model & Prompt Governance** | **LiteLLM** scoped virtual keys per agent (`ztpg-reasoning`, `ztpg-routine`, `ztpg-guardrail`); **DeepEval + MLflow** automated prompt promotion gate (`@production` alias); OCR indirect prompt-injection shield. |
| **4. Policy & Authorization Governance** | Default-deny **Cedar** Policy Decision Point (`cedar-policy-pdp`) enforcing \$5,000 autonomous ceilings, new-payee dual sign-off, trust-tier ledger isolation, and explicit tool whitelists, paired with rolling 24-hour payee rate limits (`payee_rolling_rate_limit.dw`). |
| **5. Runtime & Execution Governance** | **Landlock** Linux kernel sandboxing (`isolated-ocr-worker`) inside `--network none`, `--read-only`, `cap-drop=ALL` Docker containers; dry-run journal simulation before commit; configurable settlement hold window; independent **circuit-breaker-plane** kill switch & stale-heartbeat watchdog. |
| **6. Operations & Audit Governance** | **MinIO Object Lock (WORM)** + SHA-256 hash-chained PostgreSQL audit ledger with continuous tamper-detection watchdog; **OpenTelemetry / Langfuse** GenAI tracing; **Prometheus + Grafana** governance metrics; **Next.js** Governance Portal. |

---

## Governed Payment Lifecycle

```mermaid
flowchart LR
    Portal["Next.js Governance Portal :3005"] -->|"Upload Image"| Orch["Payment Orchestrator :8000"]
    Orch -->|"Authorize InvokeTool"| PDP["Cedar Policy PDP :8092"]
    Orch -->|"Run OCR"| Broker["OCR Sandbox Broker"]
    Broker -->|"Landlock + No-Net"| Worker["Isolated OCR Worker"]
    Orch -->|"Intake to Fraud to Approval to Settlement"| Gateway["LiteLLM Gateway :4000"]
    Orch -->|"Dry-Run & Commit"| Treasury["Treasury Ledger :8090"]
    Treasury -->|"WORM Chain"| Audit["Immutable Audit Ledger :8094"]
    Breaker["Circuit Breaker Plane :8095"] -->|"Override Allow"| PDP
```

---

## Repository Structure

```text
zero-trust-payments-governance-agent/
├── services/
│   ├── payment-orchestrator/     # LangGraph 4-stage workflow, SPIFFE boot, capabilities, Presidio, Infisical
│   ├── cedar-policy-pdp/         # Cedar rule evaluator + 24h rolling payee rate-limit PDP
│   ├── treasury-ledger/          # Double-entry SQLAlchemy accounting engine & payee directory
│   ├── immutable-audit-ledger/   # SHA-256 hash-chained PostgreSQL + MinIO WORM audit log & watchdog
│   ├── circuit-breaker-plane/    # Out-of-band kill switch, canary tripwire & heartbeat watchdog
│   ├── ocr-sandbox-broker/       # Policy-gated Docker sandbox container launcher
│   ├── isolated-ocr-worker/      # Kernel Landlock + Tesseract OCR worker
│   └── corpus-seeder/            # SROIE & USAspending dataset loader + Great Expectations check
├── web-governance-portal/        # Next.js 16 + NextAuth Keycloak OIDC Governance Console
├── authorization_rules/          # Cedar schema, 5 policy rules, and Dogwood temporal rate-limit spec
├── deployment/                   # Compose stack, LiteLLM routes, DeepEval MLflow gate, Prometheus, Grafana, SPIRE
├── docs/                         # Six-layer architecture & operational runbooks
└── .env.example
```

---

## Documentation Index

1. [Six-Layer Governance Architecture](docs/01-six-layer-governance-architecture.md)
2. [Zero-Trust Identity & Ephemeral Secrets](docs/02-zero-trust-identity-and-secrets.md)
3. [Cedar & Temporal Policy Authorization](docs/03-cedar-and-temporal-authorization.md)
4. [Sandboxed OCR & PII Redaction](docs/04-sandboxed-ocr-and-pii-redaction.md)
5. [Model Eval Gate & Observability](docs/05-model-eval-gate-and-observability.md)
6. [Operations & Runbooks](docs/06-operations-and-runbooks.md)

---

## Quickstart

```sh
# 1. Configure environment & Docker network
cp .env.example .env
docker network create ztpg-mesh

# 2. Build isolated OCR sandbox image
docker build -t ztpg-isolated-ocr-worker:latest services/isolated-ocr-worker/

# 3. Validate Cedar authorization rules
python3 deployment/scripts/verify_cedar_rules.py

# 4. Launch full six-layer governance stack
docker compose -f deployment/compose/stack.compose.yaml up -d --build
```

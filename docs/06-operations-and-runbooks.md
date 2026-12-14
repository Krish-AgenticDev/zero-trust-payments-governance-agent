# Operations & Runbooks

## Service Ports
- **Web Governance Portal**: `http://localhost:3005`
- **Payment Orchestrator API**: `http://localhost:8000`
- **Treasury Ledger API**: `http://localhost:8090`
- **Cedar Policy PDP**: `http://localhost:8092`
- **Immutable Audit Ledger**: `http://localhost:8094`
- **Circuit Breaker Plane**: `http://localhost:8095`
- **Keycloak IAM**: `http://localhost:8180`
- **LiteLLM Proxy**: `http://localhost:4000`
- **MLflow Registry**: `http://localhost:5000`
- **Grafana / Prometheus**: `http://localhost:3000` / `http://localhost:9095`

## Emergency Circuit Breaker
Operators can trip or reset `global`, `agent`, `thread`, or `tool` halts via the portal (`/circuit-breaker`) or `POST /v1/kill-switch/trip` on `circuit-breaker-plane`. Automated watchdogs also trip on stale heartbeats, repeated PDP denials, or canary payee touches.

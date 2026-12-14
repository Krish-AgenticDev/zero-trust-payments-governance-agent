// Server-side service endpoints for Next.js Route Handlers
export const ORCHESTRATOR_URL = process.env.ORCHESTRATOR_URL ?? "http://localhost:8000";
export const TREASURY_URL = process.env.TREASURY_LEDGER_URL ?? "http://localhost:8090";
export const TREASURY_KEY = process.env.TREASURY_MASTER_KEY ?? "";
export const AUDIT_URL = process.env.AUDIT_LEDGER_URL ?? "http://localhost:8094";
export const BREAKER_URL = process.env.CIRCUIT_BREAKER_URL ?? "http://localhost:8095";
export const PROMETHEUS_URL = process.env.PROMETHEUS_URL ?? "http://localhost:9095";
export const RULES_DIRECTORY = process.env.AUTHORIZATION_RULES_DIR ?? "../authorization_rules";

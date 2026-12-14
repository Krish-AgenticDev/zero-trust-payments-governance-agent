# Sandboxed OCR & PII Redaction

## Two-Layer OCR Isolation
Untrusted invoice images never run Tesseract inside the orchestrator process:
1. `ocr-sandbox-broker` authorizes `InvokeTool(name="sandbox-ocr")` with `cedar-policy-pdp`.
2. It launches an ephemeral Docker container with `--network none`, `--read-only`, `--cap-drop ALL`, `no-new-privileges`, `uid/gid 10001`, 256MB RAM, and 0.5 CPU.
3. Inside that container, `sandbox_launcher.py` enforces a Linux **Landlock** filesystem ruleset via `NonoSandboxProvider` before executing `tesseract_task.py`.

## Presidio Audit Scrubbing & Prompt-Injection Shield
- `OcrInjectionShield` classifies OCR text on the dedicated `ztpg-guardrail` LiteLLM route before structured extraction sees it.
- `AuditPiiScrubber` invokes Presidio Analyzer & Anonymizer so sensitive entities are masked before landing in `evidence_log` and WORM storage.

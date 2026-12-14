# Cedar & Temporal Policy Authorization

## Cedar Ruleset (`authorization_rules/`)

| File | Rule Purpose |
| :--- | :--- |
| `payments_gov.cedarschema.json` | Defines `PaymentsGov::Agent`, `User`, `Disbursement`, `Tool`, and permitted actions |
| `rule_01_disbursement_ceiling.cedar` | Blocks agent auto-approval above \$5,000; permits `signoffLevel >= 2` human approvers |
| `rule_02_new_payee_dual_signoff.cedar` | Requires `signoffCount >= 2` whenever `isNewPayee == true` |
| `rule_03_ledger_writer_tier.cedar` | Restricts `PostLedgerJournal` strictly to `trustTier == "write-ledger"` |
| `rule_04_agent_tool_whitelist.cedar` | Explicit default-deny tool allowlist per agent principal |
| `rule_05_escalation_and_audit_actions.cedar` | Permits `FlagTransaction`, `RequestSupportingDocs`, and `AppendPayeeHistory` by role |
| `temporal_constraints/payee_rolling_rate_limit.dw` | Blocks `AuthorizeDisbursement` when a payee already received 3 approvals within 24 hours |

Run offline verification:
```sh
python3 deployment/scripts/verify_cedar_rules.py
```

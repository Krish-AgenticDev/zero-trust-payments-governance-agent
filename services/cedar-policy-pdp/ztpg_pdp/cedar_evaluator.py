"""Cedar policy engine wrapper under the PaymentsGov namespace."""

import glob
import json
import os
from typing import Dict
import cedarpy

RULES_DIRECTORY = os.environ.get("AUTHORIZATION_RULES_DIR", "/authorization_rules")


class CedarRuleEvaluator:
    """Loads Cedar policy files and schema, evaluating default-deny authorization requests."""

    def __init__(self) -> None:
        self.policy_source: str = ""
        self.schema_source: str = ""
        self.policy_set = None
        self.reload_rules()

    def reload_rules(self) -> None:
        chunks = []
        for path in sorted(glob.glob(os.path.join(RULES_DIRECTORY, "*.cedar"))):
            with open(path, "r", encoding="utf-8") as handle:
                chunks.append(handle.read())
        self.policy_source = "\n".join(chunks)

        schema_path = os.path.join(RULES_DIRECTORY, "payments_gov.cedarschema.json")
        with open(schema_path, "r", encoding="utf-8") as handle:
            self.schema_source = handle.read()

        self.policy_set = cedarpy.PolicySet.from_str(self.policy_source)

    def evaluate(self, principal: Dict, action: str, resource: Dict, context: Dict) -> Dict:
        def fmt_uid(entity: Dict) -> str:
            return f'PaymentsGov::{entity["type"]}::"{entity["id"]}"'

        res_attrs = dict(resource.get("attrs", {}))
        if "amount" in res_attrs and res_attrs["amount"] is not None:
            res_attrs["amount"] = round(float(res_attrs["amount"]))

        entities_payload = [
            {
                "uid": {"type": f"PaymentsGov::{principal['type']}", "id": principal["id"]},
                "attrs": principal.get("attrs", {}),
                "parents": [],
            },
            {
                "uid": {"type": f"PaymentsGov::{resource['type']}", "id": resource["id"]},
                "attrs": res_attrs,
                "parents": [],
            },
        ]

        outcome = cedarpy.is_authorized(
            {
                "principal": fmt_uid(principal),
                "action": f'PaymentsGov::Action::"{action}"',
                "resource": fmt_uid(resource),
                "context": context,
            },
            self.policy_set,
            cedarpy.Entities.from_json_str(json.dumps(entities_payload)),
        )

        verdict = "Allow" if outcome.decision == cedarpy.Decision.Allow else "Deny"
        reasons = list(outcome.diagnostics.reasons) if outcome.diagnostics else []
        errors = [str(err) for err in outcome.diagnostics.errors] if outcome.diagnostics else []
        return {"decision": verdict, "matched_policies": reasons, "errors": errors}


cedar_evaluator = CedarRuleEvaluator()

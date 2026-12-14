"""Offline validator verifying Cedar authorization rules against governance test vectors."""

import glob
import json
import os
import sys
import cedarpy

RULES_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "authorization_rules"))


def load_policy_bundle() -> cedarpy.PolicySet:
    fragments = []
    for path in sorted(glob.glob(os.path.join(RULES_DIR, "*.cedar"))):
        with open(path, "r", encoding="utf-8") as handle:
            fragments.append(handle.read())
    return cedarpy.PolicySet.from_str("\n".join(fragments))


def check_case(pset: cedarpy.PolicySet, principal_type: str, principal_id: str, p_attrs: dict,
               action: str, resource_type: str, resource_id: str, r_attrs: dict, expected: str) -> None:
    entities = [
        {"uid": {"type": f"PaymentsGov::{principal_type}", "id": principal_id}, "attrs": p_attrs, "parents": []},
        {"uid": {"type": f"PaymentsGov::{resource_type}", "id": resource_id}, "attrs": r_attrs, "parents": []},
    ]
    res = cedarpy.is_authorized(
        {
            "principal": f'PaymentsGov::{principal_type}::"{principal_id}"',
            "action": f'PaymentsGov::Action::"{action}"',
            "resource": f'PaymentsGov::{resource_type}::"{resource_id}"',
            "context": {},
        },
        pset,
        cedarpy.Entities.from_json_str(json.dumps(entities)),
    )
    verdict = "Allow" if res.decision == cedarpy.Decision.Allow else "Deny"
    assert verdict == expected, f"Expected {expected}, got {verdict} for {principal_id} -> {action}"


def execute_validation_suite() -> None:
    pset = load_policy_bundle()
    check_case(pset, "Agent", "disbursement-approval", {"trustTier": "read-and-flag"},
               "AuthorizeDisbursement", "Disbursement", "d-1",
               {"amount": 2500, "isNewPayee": False, "payee": "Acme", "signoffCount": 0}, "Allow")
    check_case(pset, "Agent", "disbursement-approval", {"trustTier": "read-and-flag"},
               "AuthorizeDisbursement", "Disbursement", "d-2",
               {"amount": 9500, "isNewPayee": False, "payee": "Acme", "signoffCount": 0}, "Deny")
    check_case(pset, "Agent", "fraud-scoring", {"trustTier": "read-and-flag"},
               "PostLedgerJournal", "Disbursement", "d-3",
               {"amount": 500, "isNewPayee": False, "payee": "Acme", "signoffCount": 0}, "Deny")
    print("All Cedar governance assertions passed.")


if __name__ == "__main__":
    execute_validation_suite()

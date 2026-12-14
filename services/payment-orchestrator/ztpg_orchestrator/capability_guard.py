"""Code-level least-privilege capability manifest enforcement."""

import json
import os
from typing import Dict


class CapabilityPolicyViolation(PermissionError):
    """Raised when an agent attempts an action outside its signed capability manifest."""


class CapabilityManifestGuard:
    """Loads per-agent JSON capability manifests and enforces action boundaries in code."""

    def __init__(self) -> None:
        manifest_root = os.path.join(os.path.dirname(__file__), "manifests")
        self._registry: Dict[str, dict] = {}
        for filename in os.listdir(manifest_root):
            if filename.endswith(".json"):
                with open(os.path.join(manifest_root, filename), "r", encoding="utf-8") as handle:
                    spec = json.load(handle)
                    self._registry[spec["agentId"]] = spec

    def assert_permitted(self, agent_id: str, action_name: str) -> None:
        spec = self._registry.get(agent_id)
        if spec is None:
            raise CapabilityPolicyViolation(f"Missing capability manifest for '{agent_id}'")
        permitted = spec.get("permittedActions", [])
        if action_name not in permitted:
            raise CapabilityPolicyViolation(
                f"Agent '{agent_id}' (tier={spec.get('trustTier')}) lacks capability '{action_name}'"
            )


capability_guard = CapabilityManifestGuard()

"""Scoped LiteLLM + Instructor client factory using per-agent budget-capped keys."""

import os
from typing import Dict
import instructor
from openai import OpenAI


class ScopedModelGateway:
    """Maintains isolated Instructor clients mapped to each agent's LiteLLM virtual key."""

    KEY_ENV_MAP: Dict[str, str] = {
        "intake-extraction": "LITELLM_KEY_INTAKE",
        "fraud-scoring": "LITELLM_KEY_FRAUD",
        "disbursement-approval": "LITELLM_KEY_APPROVER",
        "settlement-executor": "LITELLM_KEY_DISBURSEMENT",
    }

    def __init__(self) -> None:
        self._gateway_url = os.environ.get("LITELLM_URL", "http://litellm:4000")
        self._cache: Dict[str, instructor.Instructor] = {}

    def client_for(self, agent_id: str) -> instructor.Instructor:
        if agent_id not in self._cache:
            virtual_key = os.environ[self.KEY_ENV_MAP[agent_id]]
            sdk_client = OpenAI(base_url=self._gateway_url, api_key=virtual_key)
            self._cache[agent_id] = instructor.from_openai(sdk_client)
        return self._cache[agent_id]


model_gateway = ScopedModelGateway()

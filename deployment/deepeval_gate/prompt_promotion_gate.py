"""MLflow + DeepEval model promotion gate scoring extraction prompts on held-out SROIE receipts."""

import json
import os
import re
import sys
import time
from typing import Dict, List

import mlflow
import psycopg2
import requests
from deepeval import evaluate
from deepeval.evaluate.configs import AsyncConfig, DisplayConfig
from deepeval.metrics import BaseMetric
from deepeval.test_case import LLMTestCase

LITELLM_GATEWAY = os.environ.get("LITELLM_URL", "http://litellm:4000")
LITELLM_TOKEN = os.environ["LITELLM_KEY"]
MLFLOW_URI = os.environ.get("MLFLOW_TRACKING_URI", "http://mlflow:5000")
ACCURACY_FLOOR = float(os.environ.get("PROMOTION_THRESHOLD", "0.6"))
REGISTRY_PROMPT_NAME = "ztpg-invoice-extractor"
CANDIDATE_DIR = os.path.join(os.path.dirname(__file__), "prompt_candidates")

CANDIDATE_MAP = {
    "v1-strict": "candidate_v1_strict.txt",
    "v2-unstructured": "candidate_v2_unstructured.txt",
}


class DeterministicFieldAccuracy(BaseMetric):
    def __init__(self, threshold: float = ACCURACY_FLOOR) -> None:
        self.threshold = threshold

    @staticmethod
    def _clean(value: object) -> str:
        return re.sub(r"\s+", " ", str(value or "")).strip().lower()

    @staticmethod
    def _within_tolerance(pred: object, truth: object, tol: float = 0.02) -> bool:
        try:
            p, t = float(pred), float(truth)
        except (TypeError, ValueError):
            return False
        return p == 0 if t == 0 else abs(p - t) / abs(t) <= tol

    def measure(self, test_case: LLMTestCase) -> float:
        pred = json.loads(test_case.actual_output)
        exp = json.loads(test_case.expected_output)
        checks: List[bool] = []

        if exp.get("total") is not None:
            checks.append(self._within_tolerance(pred.get("gross_amount"), exp["total"]))
        if exp.get("vendor"):
            p, e = self._clean(pred.get("payee_name")), self._clean(exp["vendor"])
            checks.append(bool(p) and (p in e or e in p))
        if exp.get("address"):
            p, e = self._clean(pred.get("payee_address")), self._clean(exp["address"])
            checks.append(bool(p) and (p in e or e in p))
        if exp.get("date"):
            checks.append(self._clean(pred.get("invoice_date")) == self._clean(exp["date"]))

        self.score = sum(checks) / len(checks) if checks else 0.0
        self.success = self.score >= self.threshold
        return self.score

    async def a_measure(self, test_case: LLMTestCase) -> float:
        return self.measure(test_case)

    def is_successful(self) -> bool:
        return bool(self.success)

    @property
    def __name__(self) -> str:
        return "DeterministicFieldAccuracy"


def load_heldout_invoices(limit: int = 50) -> List[Dict]:
    conn = psycopg2.connect(
        host=os.environ.get("POSTGRES_HOST", "postgres"),
        port=int(os.environ.get("POSTGRES_PORT", "5432")),
        dbname="ztpg_core",
        user="ztpg_core",
        password=os.environ["PGPASS_ZTPG_CORE"],
    )
    with conn.cursor() as cur:
        cur.execute(
            "SELECT external_ref, ground_truth, raw_payload FROM benchmark_invoices "
            "WHERE dataset_source = 'sroie' AND split_name = 'test' ORDER BY external_ref LIMIT %s",
            (limit,),
        )
        rows = cur.fetchall()
    conn.close()
    return [{"ref": r[0], "truth": r[1], "raw": r[2]} for r in rows]


def invoke_candidate(template: str, ocr_text: str) -> Dict:
    res = requests.post(
        f"{LITELLM_GATEWAY}/chat/completions",
        headers={"Authorization": f"Bearer {LITELLM_TOKEN}"},
        json={
            "model": "ztpg-routine",
            "messages": [{"role": "user", "content": template.replace("{ocr_text}", ocr_text)}],
            "temperature": 0,
            "max_tokens": 800,
        },
        timeout=60,
    )
    res.raise_for_status()
    content = res.json()["choices"][0]["message"]["content"]
    found = re.search(r"\{.*\}", content, re.DOTALL)
    if not found:
        return {}
    try:
        return json.loads(found.group(0))
    except json.JSONDecodeError:
        return {}


def execute_promotion_gate() -> None:
    mlflow.set_tracking_uri(MLFLOW_URI)
    mlflow.set_experiment("ztpg-model-governance")
    samples = load_heldout_invoices()

    summary: Dict[str, bool] = {}
    for label, filename in CANDIDATE_MAP.items():
        with open(os.path.join(CANDIDATE_DIR, filename), "r", encoding="utf-8") as handle:
            template = handle.read()

        cases = []
        for item in samples:
            ocr_text = " ".join(item["raw"].get("words") or [])
            predicted = invoke_candidate(template, ocr_text)
            cases.append(
                LLMTestCase(
                    input=ocr_text,
                    actual_output=json.dumps(predicted),
                    expected_output=json.dumps(item["truth"]),
                )
            )
            time.sleep(0.8)

        eval_out = evaluate(
            cases,
            [DeterministicFieldAccuracy()],
            display_config=DisplayConfig(print_results=False, show_indicator=False),
            async_config=AsyncConfig(run_async=False),
        )
        scores = [r.metrics_data[0].score for r in eval_out.test_results]
        mean_acc = sum(scores) / len(scores) if scores else 0.0
        promoted = mean_acc >= ACCURACY_FLOOR

        with mlflow.start_run(run_name=f"gate-{label}"):
            mlflow.log_metric("mean_accuracy", mean_acc)
            pv = mlflow.genai.register_prompt(
                name=REGISTRY_PROMPT_NAME,
                template=template,
                commit_message=f"Gate verdict={promoted} accuracy={mean_acc:.3f}",
            )
            if promoted:
                mlflow.genai.set_prompt_alias(REGISTRY_PROMPT_NAME, "production", pv.version)
        summary[label] = promoted

    if not summary.get("v1-strict") or summary.get("v2-unstructured"):
        sys.exit(1)


if __name__ == "__main__":
    execute_promotion_gate()

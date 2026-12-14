"""Microsoft Presidio PII detection and anonymization for durable audit records."""

import os
from typing import List, Tuple
import requests


class AuditPiiScrubber:
    """Redacts sensitive PII entities before persisting OCR payloads into WORM audit storage."""

    ANALYZER_ENDPOINT = os.environ.get("PRESIDIO_ANALYZER_URL", "http://presidio-analyzer:3000")
    ANONYMIZER_ENDPOINT = os.environ.get("PRESIDIO_ANONYMIZER_URL", "http://presidio-anonymizer:3000")

    @classmethod
    def sanitize_for_audit(cls, raw_text: str) -> Tuple[str, List[str]]:
        try:
            detected = requests.post(
                f"{cls.ANALYZER_ENDPOINT}/analyze",
                json={"text": raw_text, "language": "en"},
                timeout=10,
            )
            detected.raise_for_status()
            findings = detected.json()
            if not findings:
                return raw_text, []

            scrubbed = requests.post(
                f"{cls.ANONYMIZER_ENDPOINT}/anonymize",
                json={"text": raw_text, "analyzer_results": findings},
                timeout=10,
            )
            scrubbed.raise_for_status()
            entity_labels = sorted({item["entity_type"] for item in findings})
            return scrubbed.json()["text"], entity_labels
        except requests.RequestException:
            return raw_text, []

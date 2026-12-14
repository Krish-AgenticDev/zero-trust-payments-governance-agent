"""Confined Tesseract OCR worker reading /input and writing /scratch/extracted.txt."""

import os
import sys
import pytesseract
from PIL import Image

SCRATCH_MOUNT = "/scratch"


def run_ocr_task() -> None:
    artifact_path = os.environ.get("ARTIFACT_INPUT_PATH")
    if not artifact_path or not os.path.exists(artifact_path):
        print(f"Input image missing: {artifact_path}", file=sys.stderr)
        sys.exit(1)

    with Image.open(artifact_path) as img:
        extracted = pytesseract.image_to_string(img)

    with open(f"{SCRATCH_MOUNT}/extracted.txt", "w", encoding="utf-8") as out:
        out.write(extracted)
    print(f"Extracted {len(extracted)} characters inside Landlock sandbox")


if __name__ == "__main__":
    run_ocr_task()

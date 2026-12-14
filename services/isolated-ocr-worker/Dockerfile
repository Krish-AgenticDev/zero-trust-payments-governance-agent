FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
    tesseract-ocr \
    libtesseract-dev && \
    apt-get clean && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir pillow pytesseract agent-governance-toolkit-cli

WORKDIR /worker
COPY sandbox_launcher.py tesseract_task.py ./

USER 10001:10001
CMD ["python3", "/worker/sandbox_launcher.py"]

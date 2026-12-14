FROM python:3.12-slim

WORKDIR /srv/orchestrator
COPY runtime-deps.txt .
RUN pip install --no-cache-dir -r runtime-deps.txt

COPY ztpg_orchestrator ./ztpg_orchestrator

CMD ["uvicorn", "ztpg_orchestrator.http_gateway:orchestrator_api", "--host", "0.0.0.0", "--port", "8000"]

FROM python:3.12-slim
WORKDIR /srv/audit
COPY runtime-deps.txt .
RUN pip install --no-cache-dir -r runtime-deps.txt
COPY ztpg_audit ./ztpg_audit
CMD ["uvicorn", "ztpg_audit.worm_ledger_api:audit_api", "--host", "0.0.0.0", "--port", "8000"]

FROM python:3.12-slim
WORKDIR /srv/broker
COPY runtime-deps.txt .
RUN pip install --no-cache-dir -r runtime-deps.txt
COPY ztpg_sandbox_broker ./ztpg_sandbox_broker
CMD ["uvicorn", "ztpg_sandbox_broker.broker_api:broker_api", "--host", "0.0.0.0", "--port", "8000"]

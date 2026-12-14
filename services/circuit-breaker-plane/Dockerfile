FROM python:3.12-slim
WORKDIR /srv/circuit
COPY runtime-deps.txt .
RUN pip install --no-cache-dir -r runtime-deps.txt
COPY ztpg_circuit_breaker ./ztpg_circuit_breaker
CMD ["uvicorn", "ztpg_circuit_breaker.breaker_api:breaker_api", "--host", "0.0.0.0", "--port", "8000"]

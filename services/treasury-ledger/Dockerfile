FROM python:3.12-slim
WORKDIR /srv/treasury
COPY runtime-deps.txt .
RUN pip install --no-cache-dir -r runtime-deps.txt
COPY ztpg_treasury ./ztpg_treasury
CMD ["uvicorn", "ztpg_treasury.treasury_api:treasury_api", "--host", "0.0.0.0", "--port", "8000"]

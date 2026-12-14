FROM python:3.12-slim
WORKDIR /srv/pdp
COPY runtime-deps.txt .
RUN pip install --no-cache-dir -r runtime-deps.txt
COPY ztpg_pdp ./ztpg_pdp
CMD ["uvicorn", "ztpg_pdp.pdp_api:pdp_api", "--host", "0.0.0.0", "--port", "8000"]

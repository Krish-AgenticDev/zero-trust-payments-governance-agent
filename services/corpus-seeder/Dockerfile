FROM python:3.12-slim
WORKDIR /srv/seeder
COPY runtime-deps.txt .
RUN pip install --no-cache-dir -r runtime-deps.txt
COPY ztpg_seeder ./ztpg_seeder
CMD ["python3", "-m", "ztpg_seeder.seed_runner"]

FROM python:3.12-slim
WORKDIR /evals
COPY gate-deps.txt .
RUN pip install --no-cache-dir -r gate-deps.txt
COPY prompt_promotion_gate.py .
COPY prompt_candidates ./prompt_candidates
CMD ["python3", "/evals/prompt_promotion_gate.py"]

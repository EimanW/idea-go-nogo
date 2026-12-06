FROM python:3.12.14-slim-bookworm@sha256:392307d22300de8b5986851a12d9176dfc0fc073e65bf6523ebd7dcbeb23564e AS builder
WORKDIR /build
COPY services/orchestrator/requirements.txt ./
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt

FROM python:3.12.14-slim-bookworm@sha256:392307d22300de8b5986851a12d9176dfc0fc073e65bf6523ebd7dcbeb23564e
RUN groupadd --gid 10001 app && useradd --uid 10001 --gid 10001 --no-create-home app \
    && install -d -o 10001 -g 10001 /app/traces
WORKDIR /app
COPY --from=builder /install /usr/local
COPY shared/schemas/schemas/ ./schemas/
COPY services/__init__.py ./services/
COPY services/orchestrator/src/ ./services/orchestrator/src/
COPY services/analyst/src/ ./services/analyst/src/
COPY services/ideation/src/ ./services/ideation/src/
COPY services/agentops/src/ ./services/agentops/src/
COPY services/agentops/replay.py ./services/agentops/
COPY services/critic/src/ ./services/critic/src/
COPY services/validators/src/ ./services/validators/src/
COPY services/tools/src/security.py ./services/tools/src/security.py
COPY services/verdict/src/ ./services/verdict/src/
COPY services/verdict/config/ ./services/verdict/config/
COPY config/orchestration.json ./config/
COPY prompts/ ./prompts/
COPY rubrics/ ./rubrics/
COPY jobs/evaluation/ ./jobs/evaluation/
COPY eval/labelled/ ./eval/labelled/
COPY eval/fixtures/ ./eval/fixtures/
COPY eval/results/baseline.json ./eval/results/baseline.json
COPY scripts/check_eval.sh ./scripts/
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/app
USER 10001:10001
EXPOSE 8000
CMD ["uvicorn", "services.orchestrator.src.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]

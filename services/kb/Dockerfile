FROM python:3.12.14-slim-bookworm@sha256:392307d22300de8b5986851a12d9176dfc0fc073e65bf6523ebd7dcbeb23564e AS builder
WORKDIR /build
COPY shared/schemas/ shared/schemas/
COPY services/kb/requirements.txt .
RUN python -m pip install --no-cache-dir --prefix=/install -r requirements.txt ./shared/schemas
COPY services/kb/src/model.py services/kb/src/provision.py ./model_setup/
RUN PYTHONPATH=/install/lib/python3.12/site-packages python -m model_setup.provision /models/minilm

FROM python:3.12.14-slim-bookworm@sha256:392307d22300de8b5986851a12d9176dfc0fc073e65bf6523ebd7dcbeb23564e
WORKDIR /app
RUN apt-get update && apt-get upgrade -y \
    && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --gid 10001 app && useradd --uid 10001 --gid 10001 --no-create-home app
COPY --from=builder /install /usr/local
COPY --from=builder /models /models
COPY services/__init__.py ./services/
COPY services/kb/__init__.py ./services/kb/
COPY services/kb/src/ ./services/kb/src/
COPY services/kb/migrations/ ./services/kb/migrations/
COPY jobs/ingestion/ ./jobs/ingestion/
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 KB_MODEL_DIR=/models/minilm
USER 10001:10001
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=4s CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3).close()"]
CMD ["uvicorn", "services.kb.src.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]

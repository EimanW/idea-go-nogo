# Base pinned by digest (python:3.12-slim, resolved 2026-12-06). Update the digest deliberately.
ARG PYTHON_IMAGE=python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016

FROM ${PYTHON_IMAGE} AS builder
RUN apt-get update && apt-get upgrade -y && apt-get install -y --no-install-recommends build-essential cmake \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /build
COPY services/scorer/requirements.txt .
ENV CMAKE_ARGS="-DGGML_NATIVE=OFF -DGGML_METAL=OFF -DGGML_CUDA=OFF" FORCE_CMAKE=1
# Compile llama-cpp-python here. Only the finished virtualenv is copied to the runtime.
RUN python -m venv /opt/venv && /opt/venv/bin/pip install --no-cache-dir --upgrade pip \
    && /opt/venv/bin/pip install --no-cache-dir -r requirements.txt

FROM ${PYTHON_IMAGE}
# No compilers, git or curl here. libgomp1 is the only runtime library llama.cpp needs.
RUN apt-get update && apt-get upgrade -y && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/* \
    && pip uninstall -y pip setuptools wheel \
    && rm -rf /root/.cache /usr/local/lib/python3.12/site-packages/pip* /usr/local/lib/python3.12/ensurepip/_bundled \
    && useradd --create-home --uid 10001 app
COPY --from=builder /opt/venv /opt/venv
WORKDIR /app
COPY shared/schemas/schemas /app/shared/schemas/schemas
COPY jobs/finetune/src/core.py /app/jobs/finetune/src/core.py
COPY jobs/finetune/src/hosted.py /app/jobs/finetune/src/hosted.py
COPY services/scorer/app.py /app/services/scorer/app.py
ENV PATH=/opt/venv/bin:$PATH MODEL_PATH=/models/m10-rubric.gguf MODEL_BACKEND=gguf PYTHONDONTWRITEBYTECODE=1
USER app
EXPOSE 8000
CMD ["uvicorn", "app:app", "--app-dir", "/app/services/scorer", "--host", "0.0.0.0", "--port", "8000"]

FROM python:3.12-slim AS builder
RUN apt-get update && apt-get install -y --no-install-recommends build-essential cmake && rm -rf /var/lib/apt/lists/*
WORKDIR /build
COPY services/scorer/requirements.txt .
ENV CMAKE_ARGS="-DGGML_NATIVE=OFF -DGGML_METAL=OFF -DGGML_CUDA=OFF" FORCE_CMAKE=1
RUN pip wheel --no-cache-dir --wheel-dir /wheels -r requirements.txt

FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 && rm -rf /var/lib/apt/lists/* && useradd --create-home --uid 10001 app
COPY --from=builder /wheels /wheels
RUN pip install --no-cache-dir /wheels/* && rm -rf /wheels
WORKDIR /app
COPY shared/schemas/schemas /app/shared/schemas/schemas
COPY jobs/finetune/src/core.py /app/jobs/finetune/src/core.py
COPY jobs/finetune/src/hosted.py /app/jobs/finetune/src/hosted.py
COPY services/scorer/app.py /app/services/scorer/app.py
ENV MODEL_PATH=/models/m10-rubric.gguf MODEL_BACKEND=gguf PYTHONDONTWRITEBYTECODE=1
USER app
EXPOSE 8000
CMD ["uvicorn", "app:app", "--app-dir", "/app/services/scorer", "--host", "0.0.0.0", "--port", "8000"]

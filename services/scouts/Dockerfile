FROM python:3.12.14-alpine3.23@sha256:d339953547bb5bc57eb5c1ff3224c40890ce56e494b13a52a574658e5a0f888a AS builder

WORKDIR /build
COPY shared/schemas/pyproject.toml shared/schemas/
COPY shared/schemas/schemas/ shared/schemas/schemas/
COPY services/scouts/requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt ./shared/schemas

FROM python:3.12.14-alpine3.23@sha256:d339953547bb5bc57eb5c1ff3224c40890ce56e494b13a52a574658e5a0f888a
RUN apk upgrade --no-cache \
    && addgroup -g 10001 app \
    && adduser -D -u 10001 -G app app
WORKDIR /app
COPY --from=builder /install /usr/local
COPY services/__init__.py ./services/__init__.py
COPY services/scouts/__init__.py ./services/scouts/__init__.py
COPY services/scouts/src/ ./services/scouts/src/
COPY config/acquisition-daily.json ./config/acquisition-daily.json
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
USER 10001:10001
EXPOSE 8000
CMD ["uvicorn", "services.scouts.src.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]

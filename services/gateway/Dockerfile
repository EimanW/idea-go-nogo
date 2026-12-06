FROM python:3.12.14-alpine3.23@sha256:d339953547bb5bc57eb5c1ff3224c40890ce56e494b13a52a574658e5a0f888a AS builder

WORKDIR /build
COPY shared/schemas/pyproject.toml shared/schemas/
COPY shared/schemas/schemas/ shared/schemas/schemas/
RUN pip install --no-cache-dir --prefix=/install ./shared/schemas
COPY services/gateway/requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt

FROM python:3.12.14-alpine3.23@sha256:d339953547bb5bc57eb5c1ff3224c40890ce56e494b13a52a574658e5a0f888a
RUN apk upgrade --no-cache \
    && addgroup -g 10001 app \
    && adduser -D -u 10001 -G app app
WORKDIR /app
COPY --from=builder /install /usr/local
COPY services/__init__.py ./services/__init__.py
COPY services/gateway/__init__.py ./services/gateway/__init__.py
COPY services/gateway/src/ ./services/gateway/src/
COPY services/gateway/alembic/ ./services/gateway/alembic/
COPY services/gateway/alembic.ini ./services/gateway/alembic.ini
COPY services/verdict/__init__.py ./services/verdict/__init__.py
COPY services/verdict/src/ ./services/verdict/src/
COPY services/verdict/config/ ./services/verdict/config/
ENV PYTHONPATH=/app:/app/services/gateway
ENV PYTHONDONTWRITEBYTECODE=1
USER 10001:10001
EXPOSE 8000
CMD ["uvicorn", "src.main:app", "--host", "0.0.0.0", "--port", "8000"]

FROM python:3.12-slim AS builder

WORKDIR /build
COPY shared/schemas/pyproject.toml shared/schemas/
COPY shared/schemas/schemas/ shared/schemas/schemas/
RUN pip install --no-cache-dir --prefix=/install ./shared/schemas
COPY services/verdict/requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt

FROM python:3.12-slim
RUN useradd --create-home --uid 10001 appuser
WORKDIR /app
COPY --from=builder /install /usr/local
COPY services/verdict/src/ ./src/
COPY services/verdict/config/ ./config/
ENV PYTHONPATH=/app
USER appuser
EXPOSE 8000
CMD ["uvicorn", "src.main:app", "--host", "0.0.0.0", "--port", "8000"]

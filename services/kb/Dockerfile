FROM python:3.12.14-slim-trixie@sha256:f77ac9e44ae96ef2c90b8053ea08c31f8be030f824196b0ae4db6d462c84e51f AS builder
WORKDIR /build
COPY shared/schemas/ shared/schemas/
COPY services/kb/requirements.txt .
RUN python -m pip install --no-cache-dir --prefix=/install -r requirements.txt ./shared/schemas
COPY services/kb/src/model.py services/kb/src/provision.py ./model_setup/
RUN PYTHONPATH=/install/lib/python3.12/site-packages python -m model_setup.provision /models/minilm

# Keep the Python runtime's native libraries and their Debian package records.
RUN sed -i 's|http://deb.debian.org|https://deb.debian.org|g' /etc/apt/sources.list.d/debian.sources \
    && printf 'Acquire::Retries "2";\nAcquire::https::Timeout "30";\n' > /etc/apt/apt.conf.d/80-download-timeout \
    && apt-get update \
    && mkdir -p /runtime/usr/local/bin /runtime/usr/local/lib /runtime/var/lib/dpkg/status.d /tmp/kb-debs \
    && cp -a /usr/local/bin/python /usr/local/bin/python3 /usr/local/bin/python3.12 /runtime/usr/local/bin/ \
    && cp -a /usr/local/lib/libpython3.12.so.1.0 /usr/local/lib/python3.12 /runtime/usr/local/lib/ \
    && rm -rf /runtime/usr/local/lib/python3.12/site-packages \
    && rm /runtime/usr/local/lib/python3.12/lib-dynload/_sqlite3*.so \
    && cd /tmp/kb-debs \
    && apt-get download zlib1g libffi8 libbz2-1.0 liblzma5 \
    && for package in *.deb; do \
        dpkg-deb --extract "$package" /runtime; \
        name="$(dpkg-deb --field "$package" Package)"; \
        dpkg-deb --field "$package" > "/runtime/var/lib/dpkg/status.d/$name"; \
    done

FROM gcr.io/distroless/cc-debian13:nonroot@sha256:46bae1955087b0be4992274c775bbc94896c664fad4a45c0ab0cbbb6d4cf47ea
WORKDIR /app
COPY --from=builder /runtime /
COPY --from=builder /install /usr/local
COPY --from=builder /models /models
COPY services/__init__.py ./services/
COPY services/kb/__init__.py ./services/kb/
COPY services/kb/src/ ./services/kb/src/
COPY services/kb/migrations/ ./services/kb/migrations/
COPY jobs/ingestion/ ./jobs/ingestion/
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 KB_MODEL_DIR=/models/minilm PATH=/usr/local/bin:/usr/bin:/bin
USER 10001:10001
RUN ["python", "-c", "from services.kb.src.main import app; from services.kb.src.model import MiniLM, model_directory; assert len(MiniLM(model_directory()).encode(['build check'])[0]) == 384"]
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=4s CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3).close()"]
ENTRYPOINT []
CMD ["python", "-m", "uvicorn", "services.kb.src.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]

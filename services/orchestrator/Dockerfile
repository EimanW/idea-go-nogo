FROM python:3.12.14-slim-trixie@sha256:f77ac9e44ae96ef2c90b8053ea08c31f8be030f824196b0ae4db6d462c84e51f AS builder
WORKDIR /build
COPY services/orchestrator/requirements.txt ./
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt

# Preserve the native dependency package records for image vulnerability scans.
RUN sed -i 's|http://deb.debian.org|https://deb.debian.org|g' /etc/apt/sources.list.d/debian.sources \
    && apt-get -o Acquire::Retries=2 update \
    && mkdir -p /runtime/usr/local/bin /runtime/usr/local/lib /runtime/var/lib/dpkg/status.d /tmp/runtime-debs \
    && install -d -o 10001 -g 10001 /runtime/app/traces \
    && cp -a /usr/local/bin/python /usr/local/bin/python3 /usr/local/bin/python3.12 /runtime/usr/local/bin/ \
    && cp -a /usr/local/lib/libpython3.12.so.1.0 /usr/local/lib/python3.12 /runtime/usr/local/lib/ \
    && rm -rf /runtime/usr/local/lib/python3.12/site-packages \
    && rm /runtime/usr/local/lib/python3.12/lib-dynload/_sqlite3*.so \
    && cd /tmp/runtime-debs \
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
COPY eval/results/baseline.json eval/results/behavior.json ./eval/results/
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/app PATH=/usr/local/bin:/usr/bin:/bin
USER 10001:10001
ENTRYPOINT []
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "services.orchestrator.src.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]

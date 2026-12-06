FROM python:3.12.14-slim-trixie@sha256:f77ac9e44ae96ef2c90b8053ea08c31f8be030f824196b0ae4db6d462c84e51f
WORKDIR /src
COPY requirements-dev.txt ./
COPY services/gateway/requirements.txt gateway.txt
COPY services/verdict/requirements.txt verdict.txt
COPY services/tools/requirements.txt tools.txt
COPY services/scouts/requirements.txt scouts.txt
COPY services/kb/requirements.txt kb.txt
COPY services/orchestrator/requirements.txt orchestrator.txt
COPY shared/schemas/ /schema/
RUN python -m venv /starter && python -m venv /kb \
    && /starter/bin/pip install --no-cache-dir -r requirements-dev.txt -r gateway.txt -r verdict.txt -r tools.txt -r scouts.txt -r orchestrator.txt /schema \
    && /kb/bin/pip install --no-cache-dir -r requirements-dev.txt -r kb.txt /schema

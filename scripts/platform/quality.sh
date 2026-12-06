#!/bin/sh
set -eu

python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-dev.txt -r services/gateway/requirements.txt \
    -r services/verdict/requirements.txt -e shared/schemas
ruff check services/verdict/src services/gateway shared/schemas/schemas
mypy services/verdict services/gateway shared/schemas/schemas
pytest services/gateway -q
pytest services/verdict -q --cov=services.verdict.src --cov-report=term-missing

cd services/ui
npm ci
npm run lint
npm test
npm run build

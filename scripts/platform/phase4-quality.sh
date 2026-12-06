#!/bin/sh
set -eu
revision=$(git rev-parse HEAD)
tree=$(git write-tree)
tag="$revision"
if [ "$tree" != "$(git rev-parse 'HEAD^{tree}')" ]; then
    tag="$revision-local-$tree"
fi
docker build -f platform/phase4/jenkins/quality.Dockerfile -t "idea-phase4-quality:$tag" .
git archive "$tree" | docker run --rm -i --network none "idea-phase4-quality:$tag" sh -ec '
    tar -xf -
    area="services/gateway services/verdict services/tools services/scouts services/orchestrator services/agentops services/analyst services/ideation services/validators services/critic"
    /starter/bin/ruff check $area jobs/evaluation scripts/orchestration
    /starter/bin/mypy $area jobs/evaluation scripts/orchestration
    /starter/bin/python -m pytest -q $area jobs/finetune services/scorer
    /kb/bin/ruff check services/kb jobs/ingestion eval/retrieval
    /kb/bin/mypy services/kb/src jobs/ingestion eval/retrieval/benchmark.py
    /kb/bin/python -m pytest -q services/kb eval/retrieval
'
docker build --target build -t "idea-phase4-ui-quality:$tag" services/ui
git archive "$tree:services/ui" | docker run --rm -i --network none "idea-phase4-ui-quality:$tag" sh -ec '
    tar -xf -
    npm run lint
    npm test
    npm run build
'

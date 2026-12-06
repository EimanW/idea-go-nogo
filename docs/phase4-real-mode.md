# Phase 4 real-mode continuation

This procedure targets the isolated `idea-validator-final` namespace in `kind-idea-validator`. The reconciled candidate base is `d0471658a4ff2d3a21a8a728d4d329f507f1d428` (prior pre-reconciliation delivery builds #2–#4 ran on `0631e190836b923c6a24d65e332098281dfab236`). Use the reviewed and scanned platform revision containing this runbook.

## Inputs and ownership

| Input | Required value or location |
| --- | --- |
| M10 model | Eiman's approved Llama 3.2 1B Instruct QLoRA v1 checkpoint 200, fused F16 GGUF. Filename `m10-rubric.gguf`. Expected size 2,479,595,424 bytes. |
| Integrity | `f4653a2497ecd5ed6e7ad32c576d0fcf45cad2e565f12e3d59874a4067d3d160` from `jobs/finetune/results/export.json`. The adapter receipt is separate and the CPU service consumes the fused GGUF. |
| Transfer | Downloaded from approved GitHub release `m10-v1` (`m10-rubric.gguf.part-aa` + `part-ab`), binary-concatenated into ignored `jobs/finetune/models/m10-rubric.gguf`, and verified locally (`2,479,595,424` bytes, SHA-256 `f4653a2497ecd5ed6e7ad32c576d0fcf45cad2e565f12e3d59874a4067d3d160`) via `python scripts/platform/phase4-m10.py verify`. Keep weights out of Git and container images. |
| Scorer container | Owner-approved source package remediation and fresh HIGH/CRITICAL vulnerability and secret scan exit 0. Verify the results for the actual published registry digest. |
| Local services | Running Gateway, Orchestrator, Verdict, M4/M5, Redis, PostgreSQL and the verified M6 corpus. Confirm Ready workloads and the tested scoped network policy. M5 successfully used the public providers without credentials in the saved run. Its optional `acquisition-provider-credentials` Secret takes `TOOLS_USE_GITHUB_TOKEN=1`, a GitHub read token or `TOOLS_STACKEXCHANGE_KEY` when authorized and needed. |
| Hosted scorer | Keep `GEMINI_API_KEY`, `OPENAI_API_KEY` and `ANTHROPIC_API_KEY` out of the scorer environment for this local CPU path. Existing server code automatically falls back when a key is present. A paid baseline or fallback requires distinct approval, configured limits and an owner-reviewed route. Calico keeps direct internet access confined to M5. |
| Final labels | Match every packaged ID in `eval/labelled/ideas.jsonl` with a final verdict from the two-reviewer-reviewed `eval/labelled/labelling_sheet.csv` cohort. Use a private workbook export. The tracked sheet has draft labels. M10's separate score handcheck `eval/finetune_handcheck.csv` does not supply these system-verdict labels. |
| Model PVC | `scorer-model` in `idea-validator-final`, 4 GiB, mounted read-only at `/models` in the scorer. The import pod is temporary. PostgreSQL, acquisition and trace PVCs remain in use. |

## Verify and install after the handoff

Run PowerShell from the candidate or its reviewed publication successor. Point the commands at the intended local test cluster. Keep a separate log and detached runner for image compilation, the transfer and long live jobs.

```powershell
$env:IDEA_KUBECONFIG = (Resolve-Path '../idea-go-nogo/.cache/sulaim/kubeconfig').Path
$env:PHASE4_TRIVY_CACHE = (Resolve-Path '../idea-go-nogo/.cache/sulaim/m6/trivy-cache').Path
$env:PYTHONPATH = (Resolve-Path 'shared/schemas').Path
python scripts/platform/phase4-m10.py verify
```

On the reviewed clean commit with the approved scorer remediations, build, scan and push only M10 to the loopback registry. Continue only after each step returns exit 0.

```powershell
python scripts/platform/phase4-images.py build --scorer
python scripts/platform/phase4-images.py scan --scorer
python scripts/platform/phase4-images.py publish --scorer
python scripts/platform/phase4-m10.py install
python scripts/platform/phase4-m10.py smoke
```

The scoped image receipt is `phase4-evidence/scorer-images.json`. Installation verifies the file locally and again on the mounted PVC. It then deploys by digest with a non-root user, a read-only filesystem and model mount, dropped capabilities, and a writable `/tmp` only. Kubernetes sets `MODEL_BACKEND=gguf`, `MODEL_PATH=/models/m10-rubric.gguf`, `MODEL_CHAT_FORMAT=chat_template.default` and `MODEL_THREADS=4`. The scorer uses a 2,048-token CPU context with zero GPU layers. Configure eight threads separately if repeating the original eight-thread experiment. The scorer serializes generation internally. M3 uses a 308-second model timeout with a bounded request queue.

The smoke runs inside the orchestrator pod and uses only internal routes. It requires HTTP 200 from `/health` and `/ready`, fetches real KB citations, and submits `POST /score` for `risk@v1`. It checks the model and rubric identifiers, half-step score schema, citation membership and abstention shape. Record a genuine non-abstaining response with cited support before treating it as usable scoring for full system acceptance. A valid structured abstention still belongs in the evidence.

Capture measurements during the actual score and while idle.

```powershell
kubectl --kubeconfig $env:IDEA_KUBECONFIG -n idea-validator-final top pod -l app=scorer --containers
kubectl --kubeconfig $env:IDEA_KUBECONFIG -n idea-validator-final describe deploy/scorer
```

The previous CPU demo measured 2,587.6 MiB peak and 7.93 CPU cores. The current deployment begins with requests of 4 cores and 3,072 MiB, and limits of 8 cores and 3,584 MiB. The historical 12-request run with eight threads measured 51.209 s p50 and 102.512 s p95. Record the fresh thread setting, resource samples, actual HTTP elapsed time and result separately.

## Run real Discover and Validate

After scorer readiness and the real `/score` result, use the scoped Gateway ConfigMap. Set the real-mode flag through the ConfigMap so the delivery guard detects it. The approval ceilings remain the merged orchestration defaults. Keep paid credentials absent.

```powershell
@{data=@{FAKE_DOWNSTREAM='false'}} | ConvertTo-Json -Compress |
    Set-Content -Encoding ascii .cache/phase4/gateway-real.json
kubectl --kubeconfig $env:IDEA_KUBECONFIG -n idea-validator-final patch configmap gateway-config --type merge --patch-file .cache/phase4/gateway-real.json
kubectl --kubeconfig $env:IDEA_KUBECONFIG -n idea-validator-final rollout restart deploy/gateway
kubectl --kubeconfig $env:IDEA_KUBECONFIG -n idea-validator-final rollout status deploy/gateway --timeout=120s
kubectl --kubeconfig $env:IDEA_KUBECONFIG -n idea-validator-final port-forward svc/orchestrator 18093:8000
```

In a second terminal, run the genuine Gateway flows one at a time and keep the output and trace IDs.

```powershell
python scripts/orchestration/smoke.py --url http://final.phase4.localhost:8081/api --orchestrator-url http://127.0.0.1:18093 --require-kb --require-actionable
python scripts/orchestration/smoke.py --url http://final.phase4.localhost:8081/api --orchestrator-url http://127.0.0.1:18093 --require-kb --discover
```

If the Windows Python resolver cannot resolve the Ingress hostname, pass the loopback URL and the same Ingress host explicitly.

```powershell
$api = 'http://127.0.0.1:8081/api'
$hostHeader = 'final.phase4.localhost'
$orchestrator = 'http://127.0.0.1:18093'
python scripts/orchestration/smoke.py --url $api --host $hostHeader --orchestrator-url $orchestrator --require-kb --require-actionable
python scripts/orchestration/smoke.py --url $api --host $hostHeader --orchestrator-url $orchestrator --require-kb --discover
```

Existing smoke checks cover input rejection, real approval, SSE completion, citations and actual tool traces. Read scorer usage in both traces and preserve any abstention or failed gate. Normal fake-mode delivery now stops before changing a Gateway configured for real mode. An explicit restoration of the fake demo sets the ConfigMap value to `true` and restarts Gateway.

## Install the final label set and run live evaluation

Use a fresh, reviewed orchestrator/evaluation image containing the updated nightly entry point. If the main platform is already deployed, build and scan only the evaluator and refresh only the suspended template. This leaves existing application workloads and claims intact.

```powershell
python scripts/platform/phase4-images.py build --orchestrator
python scripts/platform/phase4-images.py scan --orchestrator
python scripts/platform/phase4-images.py publish --orchestrator
python scripts/platform/phase4-evaluation.py --mode configure
python -m jobs.evaluation.nightly --prepare-labels .cache/phase4/reviewed-private.csv .cache/phase4/final-labels.csv
kubectl --kubeconfig $env:IDEA_KUBECONFIG -n idea-validator-final create configmap phase4-evaluation-labels --from-file=labelling_sheet.csv=.cache/phase4/final-labels.csv --dry-run=client -o yaml |
    kubectl --kubeconfig $env:IDEA_KUBECONFIG -n idea-validator-final apply -f -
python scripts/platform/phase4-evaluation.py --mode evaluation
```

Only the case ID and agreed verdict enter that ConfigMap. Retain review notes and author information in the private handoff. The live wrapper requires the full reviewed cohort and rescoring of the saved predictions against those same final labels, then runs the existing regression gate. It records the sanitized sheet SHA-256 and actual baseline/new confusion matrices. Keep the original draft-label baseline unchanged. Behavior mode uses its own prior baseline. Preserve the Job JSON/log and actual result.

For scheduled verification, configure the authorized SCM job with the root Jenkinsfile, trusted dev checkout, the `idea-platform` agent and `idea-kind-kubeconfig` file credential. The Jenkins parser verified `H/2 * * * *` for polling and one match during the 02:00 PKT hour for `TZ=Asia/Karachi` plus `H 2 * * *`. The minute depends on the Jenkins job name. Keep the Kubernetes template suspended so Jenkins is the only live scheduler. Record a build with `TimerTriggerCause` and its completed evaluation Job before claiming observed nightly execution. Candidate builds #4 and #5 were manually triggered.

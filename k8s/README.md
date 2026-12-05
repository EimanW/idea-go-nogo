# Platform foundation

The Phase 1 stack runs gateway, React UI, and verdict images with PostgreSQL
and Redis. Gateway uses its existing fake orchestrator. Verdict is independently
deployable, while the fake gateway's verdict calculation uses the existing
in-process engine. The simulated Discover results contain fake evidence.

## Compose

Run from the repository root in PowerShell with Docker Desktop's Linux engine.

```powershell
python scripts/platform/dev-config.py
$env:IMAGE_TAG = (git rev-parse HEAD)
docker compose -p idea-m14 config --quiet
docker compose -p idea-m14 build gateway verdict ui
docker compose -p idea-m14 up -d --wait --no-build
docker compose -p idea-m14 ps -a
docker compose -p idea-m14 logs migrate
python scripts/platform/smoke.py http://localhost:8080
```

Open [localhost:8080](http://localhost:8080). The UI reads `API_BASE_URL=/api`
from runtime configuration and proxies to `GATEWAY_UPSTREAM`. Both proxies disable
buffering for streaming. Postgres and Redis are bound to loopback for existing
local-development callers. Compose waits for Postgres, runs Alembic to head and
then starts the gateway. Secrets in `.env` use local generated defaults. Choose
URL-safe PostgreSQL credentials because Compose interpolates them into an internal
database URL. Adding optional external API credentials is unnecessary for fake mode.

For a reviewed migration on an existing local stack, run
`docker compose -p idea-m14 run --rm migrate` after building its gateway image.
`docker compose -p idea-m14 down` stops the stack and keeps the named volumes.

## Dedicated kind cluster

Use kind v0.32.0, kubectl v1.35 or v1.36, Docker Desktop Linux containers,
and Python 3.12 or newer. Check that host port 8081 is free before creating the
single-node cluster.

```powershell
$kube = Join-Path $PWD '.cache/idea-validator/kubeconfig'
python scripts/platform/bootstrap-kind.py --kubeconfig "$kube"
python scripts/platform/dev-config.py --kubeconfig "$kube"
$env:IMAGE_TAG = (git rev-parse HEAD)
docker compose -p idea-m14 build gateway verdict ui
python scripts/platform/deploy.py --tag "$env:IMAGE_TAG" --kubeconfig "$kube"
```

Bootstrap uses `k8s/kind.yaml`, disables the default CNI, and installs Calico
3.33.1, ingress-nginx 1.15.1, and metrics-server 0.8.1. It writes a dedicated
kubeconfig and maps ingress only to loopback. Kubernetes retired ingress-nginx
in March 2026. Its use here is confined to the isolated academic demonstration.
Metrics-server skips local kubelet certificate verification in this kind cluster.
Use trusted kubelet certificates if this setup moves to a shared environment.
See [Kubernetes' retirement announcement](https://kubernetes.io/blog/2025/11/11/ingress-nginx-retirement/).

The secret example lists the required keys. The setup script creates the
namespace and applies generated credentials through stdin. It preserves existing
Secrets. Keep `.env` and the dedicated kubeconfig private and under the ignored
paths shown above. Credential rotation also needs the existing Postgres role
password updated. Never apply the example Secret values.

Deployment loads the SHA-tagged images into kind, creates verdict configuration
from the existing `services/verdict/config/verdict.yaml`, waits for storage and
runs the revision's Alembic job before updating the applications. A failed
migration Job can be inspected with `kubectl logs job/gateway-migrate-<SHA>`;
after correcting its cause, an authorized operator can delete that failed Job
and rerun deployment with the same tag. Rollback restores only application
Deployment revisions. Keep schema changes compatible with the prior release.

```powershell
kubectl --kubeconfig "$kube" --context kind-idea-validator -n idea-validator get deploy,pods,svc,pvc,jobs,ingress,hpa
kubectl --kubeconfig "$kube" --context kind-idea-validator -n idea-validator top pods --containers
kubectl --kubeconfig "$kube" --context kind-idea-validator -n idea-validator describe hpa gateway
kubectl --kubeconfig "$kube" --context kind-idea-validator -n idea-validator rollout history deploy/gateway
python scripts/platform/smoke.py http://localhost:8081
python scripts/platform/check-network.py --kubeconfig "$kube"
```

Browse to [localhost:8081](http://localhost:8081) for Ingress. The policy test
uses the actual gateway pod to check allowed PostgreSQL and Redis traffic, DNS
resolution, and a blocked external TCP/443 connection. Compare against a reachable
host-side destination before treating a timeout as proof of policy. Future M5
policy must allow only approved provider traffic and be tested from M5 and a
restricted workload. Verdict is currently isolated from other application pods;
when a real caller exists, add a policy for that caller.

### Preliminary sizing

| Workload | CPU request / limit | Memory request / limit |
|---|---:|---:|
| Gateway | 100m / 500m | 128Mi / 384Mi |
| Verdict | 50m / 300m | 64Mi / 192Mi |
| UI | 25m / 150m | 32Mi / 96Mi |
| PostgreSQL | 100m / 500m | 128Mi / 384Mi |
| Redis | 25m / 200m | 32Mi / 128Mi |

These are starting settings. The HPA targets 65% CPU, with a planned range of
one to three pods. Scale-up is disabled during fake mode because its discovery
approval and SSE state live in a single process. Phase 4 must enable scaling after
replica-safe real-mode tests and record representative resource measurements.

## GitHub and Jenkins

All implementation branches start at freshly fetched `origin/dev` and integrate
via reviewed PRs into `dev`. Use the same PR checks for the final reviewed
`dev` to `main` release PR. The repository admin should require one independent
review and select these check names in the rulesets for `dev` and `main` after
GitHub has observed them. Require an up-to-date head, stale review dismissal and resolved
conversations. Disallow direct updates, forced pushes, deletion and bypass.
The `platform-pr-target` check validates the same-repository `dev` source for
release PRs when the workflow is present.

- `gateway-tests`, `verdict-tests`, `ui-tests`
- `platform-image-gateway`, `platform-image-verdict`, `platform-image-ui`
- `platform-manifests`, `platform-pr-target`

The separate platform workflow preserves the existing PR checks. Each image
build runs a high/critical vulnerability and secret scan. Phase 3 can add a
`retrieval-quality` job to `.github/workflows/pr-checks.yml` calling
`pytest eval/retrieval -q` once the reviewed dataset, pinned snapshot and thresholds
are in place.

Start the dedicated loopback-only Jenkins controller from PowerShell.

```powershell
docker run -d --name idea-m14-jenkins -p 127.0.0.1:8082:8080 -v idea-m14-jenkins-home:/var/jenkins_home jenkins/jenkins:2.555.3-lts-jdk21@sha256:e82bbdcffb6361c081ac66bbdcd5802a299b3631c78c3be04a0a91c7f952fff3
```

Finish initial setup at [localhost:8082](http://localhost:8082) and configure
Pipeline, Git, Credentials Binding and Timestamper plugins. Set up a dedicated
Linux agent labelled `idea-platform` on the Docker host (or in an equivalent
environment that can reach the project's kind API and loopback ingress). The agent
needs Git, Python 3.12, Node 22, Docker, kind and kubectl. Grant Docker access only
to the trusted agent account. Configure a Pipeline from SCM for `*/dev` using a
read-only repository credential, and add the project kubeconfig as a Secret File
named `idea-kind-kubeconfig`. Use a scoped deploy identity instead of sharing
the bootstrap administrator's kubeconfig when using a shared Jenkins agent.
The delivery identity needs namespace deployment and Job operations, read access
to the two project Secrets and node identity, and connectivity to the named kind
cluster. Phase 1 uses controlled kind image loading. The build log records
migration, readiness, smoke, and rollout undo errors. The nightly trigger calls
`jobs/evaluation/nightly.sh` once Phase 4 supplies that real evaluation entry point.

# Run the starter platform on kind with Calico

**Status** Accepted for the academic starter environment. Full-topology acceptance
is planned for Phase 4.

We chose a single-node kind cluster to reuse Docker Desktop and keep the demo
reproducible on student hardware. Calico enforces NetworkPolicy, which the default
kind networking does not supply. This avoids repurposing the unrelated k3d
context. Minikube with a policy-capable CNI would also work. The dedicated
kubeconfig, loopback bindings and explicit context make the deployment target
visible in every command.

Application pods begin with ingress and egress denied. Explicit rules permit
CoreDNS, ingress controller to UI, UI to gateway, and gateway or migration
traffic to PostgreSQL and Redis as applicable. The independent verdict service
has no Phase 1 cross-pod caller. Add its real orchestrator policy with that
integration. M5's provider allow-list and internet policy require the real
M5 workload and positive and negative tests.

Use one browser origin and forward requests through the UI's NGINX API proxy so
Compose and Ingress share path handling and stream progress without buffering.
Retired ingress-nginx is pinned for the isolated academic demo. The UI generates
runtime configuration at startup, gateway and verdict settings come from
ConfigMaps, and credentials come from local `.env` or the two Secrets created
outside Git. A PostgreSQL StatefulSet and revision-labelled migration Job put
schema readiness before application deployment.

Jenkins polls the trusted development branch every two minutes because a webhook
cannot reach a laptop-local controller. It builds immutable SHA-tagged images,
loads them into kind, verifies readiness, and runs the same ingress smoke test
as local validation. Rollback restores prior application revisions if compatible
with the applied migration. Registry delivery, evaluation, workload sizing and
multi-replica readiness remain Phase 4 decisions. See the [platform runbook](../../k8s/README.md).

## Phase 4

Use a test namespace with dedicated database, acquisition and trace volume claims.
The local registry accepts SHA-tagged images after scans, and workloads pull
digest-qualified references. Record the base commit and patch hash whenever
delivery verifies local uncommitted changes. Keep prior delivery and rollback
records tied to their original revisions. The orchestrator hosts the in-process
agents and reaches the independent scorer, Verdict, Scouts and KB services over
the cluster network. See the [Phase 4 runbook](../phase4-platform.md).

# ADR 001. Run the starter platform on kind with Calico

**Date** 2026-12-06

**Status** Accepted for the academic starter environment. Full-topology acceptance is planned for Phase 4.

## Context

The demo must be reproducible on student hardware and the cluster must enforce NetworkPolicy, which the default kind networking does not. Application pods begin with ingress and egress denied. M5's provider allow-list and internet policy need the real M5 workload and positive and negative tests.

## Options considered

- **Single-node kind cluster with Calico.** Reuses Docker Desktop and enforces NetworkPolicy.
- **The unrelated k3d context.** Rejected to avoid repurposing it.
- **Minikube with a policy-capable CNI.** Would also work.

## Decision

Use a single-node kind cluster with Calico. A dedicated kubeconfig, loopback bindings and an explicit context make the deployment target visible in every command.

Explicit rules permit CoreDNS, ingress controller to UI, UI to gateway, and gateway or migration traffic to PostgreSQL and Redis as applicable. The independent verdict service has no Phase 1 cross-pod caller. Add its real orchestrator policy with that integration.

Use one browser origin and forward requests through the UI's NGINX API proxy so Compose and Ingress share path handling and stream progress without buffering. Retired ingress-nginx is pinned for the isolated academic demo. The UI generates runtime configuration at startup, gateway and verdict settings come from ConfigMaps, and credentials come from local `.env` or the two Secrets created outside Git. A PostgreSQL StatefulSet and revision-labelled migration Job put schema readiness before application deployment.

Jenkins polls the trusted development branch every two minutes because a webhook cannot reach a laptop-local controller. It builds immutable SHA-tagged images, loads them into kind, verifies readiness, and runs the same ingress smoke test as local validation.

## Consequences

Rollback restores prior application revisions if compatible with the applied migration. Registry delivery, evaluation, workload sizing and multi-replica readiness remain Phase 4 decisions. The pinned ingress controller is retired software and is acceptable only for this isolated demo. See the [platform runbook](../../k8s/README.md).

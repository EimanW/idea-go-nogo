#!/bin/sh
set -eu

kube() {
    kubectl --kubeconfig "${IDEA_KUBECONFIG:?Set IDEA_KUBECONFIG}" -n idea-validator "$@"
}

image=$(kube get deployment/orchestrator -o jsonpath='{.spec.template.spec.containers[0].image}')
case "$image" in
    idea-orchestrator:*) ;;
    *) echo "Unexpected deployed evaluation image: $image" >&2; exit 1 ;;
esac

job=$(sed "s@idea-orchestrator:set-commit-sha@$image@g" k8s/eval-job.yaml | kube create -f - -o name)
mkdir -p eval/results
# A failed Job will never satisfy kubectl wait --for=condition=complete.
attempts=0
while [ "$attempts" -lt 420 ]; do
    status=$(kube get "$job" -o jsonpath='{.status.conditions[?(@.status=="True")].type}')
    case "$status" in
        Complete|Failed)
            kube logs "$job" > eval/results/nightly.log
            cat eval/results/nightly.log
            [ "$status" = Complete ]
            exit
            ;;
    esac
    attempts=$((attempts + 1))
    sleep 15
done
kube logs "$job" > eval/results/nightly.log || true
echo "Evaluation Job did not finish before the Jenkins wait expired." >&2
exit 1

"""Create or resume the loopback-only academic demonstration cluster."""

import argparse
import json
import subprocess
from pathlib import Path
from urllib.request import urlopen

CLUSTER = "idea-validator"
CONTEXT = f"kind-{CLUSTER}"
CALICO = "https://raw.githubusercontent.com/projectcalico/calico/v3.33.1/manifests/calico.yaml"
INGRESS = (
    "https://raw.githubusercontent.com/kubernetes/ingress-nginx/controller-v1.15.1"
    "/deploy/static/provider/baremetal/deploy.yaml"
)
METRICS = "https://github.com/kubernetes-sigs/metrics-server/releases/download/v0.8.1/components.yaml"


def fetch(url: str) -> str:
    with urlopen(url, timeout=45) as response:
        return response.read().decode("utf-8")


def bootstrap(kind: str, kubeconfig: Path) -> None:
    kubeconfig.parent.mkdir(parents=True, exist_ok=True)
    kube = ["kubectl", "--kubeconfig", str(kubeconfig), "--context", CONTEXT]
    clusters = subprocess.check_output([kind, "get", "clusters"], text=True).split()
    if CLUSTER not in clusters:
        subprocess.run(
            [kind, "create", "cluster", "--name", CLUSTER, "--config", "k8s/kind.yaml",
             "--kubeconfig", str(kubeconfig)], check=True,
        )
    if not kubeconfig.exists():
        subprocess.run(
            [kind, "export", "kubeconfig", "--name", CLUSTER, "--kubeconfig", str(kubeconfig)],
            check=True,
        )
    nodes = subprocess.check_output(kube + ["get", "nodes", "-o", "name"], text=True).split()
    if nodes != [f"node/{CLUSTER}-control-plane"]:
        raise RuntimeError(f"Unexpected nodes in {CONTEXT}: {nodes}")

    def apply(manifest: str) -> None:
        subprocess.run(kube + ["apply", "-f", "-"], input=manifest.encode(), check=True)

    calico = fetch(CALICO)
    old_pool = '# - name: CALICO_IPV4POOL_CIDR\n            #   value: "192.168.0.0/16"'
    if calico.count(old_pool) != 1:
        raise RuntimeError("Pinned Calico pool declaration changed")
    apply(calico.replace(old_pool, '- name: CALICO_IPV4POOL_CIDR\n              value: "10.244.0.0/16"'))
    subprocess.run(kube + ["-n", "kube-system", "rollout", "status",
                          "daemonset/calico-node", "--timeout=300s"], check=True)
    subprocess.run(kube + ["wait", "--for=condition=Ready", "node", "--all", "--timeout=180s"], check=True)

    apply(fetch(INGRESS))
    patch = {"spec": {"ports": [{"port": 80, "nodePort": 30080}]}}
    # A file avoids command-line JSON quoting differences on Windows.
    patch_path = kubeconfig.parent / "ingress-nodeport.patch.json"
    patch_path.write_text(json.dumps(patch), encoding="utf-8")
    subprocess.run(kube + ["-n", "ingress-nginx", "patch", "svc", "ingress-nginx-controller",
                          "--patch-file", str(patch_path)], check=True)
    subprocess.run(kube + ["-n", "ingress-nginx", "rollout", "status",
                          "deployment/ingress-nginx-controller", "--timeout=300s"], check=True)
    # Completed upstream admission jobs have a zero-second TTL.
    subprocess.run(kube + ["wait", "--for=jsonpath={.webhooks[0].clientConfig.caBundle}",
                          "validatingwebhookconfiguration/ingress-nginx-admission",
                          "--timeout=180s"], check=True)

    metrics = fetch(METRICS)
    flag = "        - --metric-resolution=15s"
    if metrics.count(flag) != 1:
        raise RuntimeError("Pinned metrics-server arguments changed")
    apply(metrics.replace(flag, flag + "\n        - --kubelet-insecure-tls"))
    subprocess.run(kube + ["-n", "kube-system", "rollout", "status",
                          "deployment/metrics-server", "--timeout=240s"], check=True)
    subprocess.run(kube + ["wait", "--for=condition=Available",
                          "apiservice/v1beta1.metrics.k8s.io", "--timeout=180s"], check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kind", default="kind")
    parser.add_argument("--kubeconfig", type=Path, required=True)
    args = parser.parse_args()
    bootstrap(args.kind, args.kubeconfig.resolve())

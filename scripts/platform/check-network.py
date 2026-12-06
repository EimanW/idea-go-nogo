"""Check allowed service flows and external HTTPS isolation from a gateway pod."""

import argparse
import subprocess
from pathlib import Path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kubeconfig", type=Path, required=True)
    args = parser.parse_args()
    program = """
import socket

for host, port in [('postgres', 5432), ('redis', 6379)]:
    with socket.create_connection((host, port), timeout=4):
        print(f'PASS gateway to {host}:{port}')
socket.getaddrinfo('example.com', 443)
print('PASS gateway DNS lookup via CoreDNS')
try:
    with socket.create_connection(('1.1.1.1', 443), timeout=4):
        raise RuntimeError('Unexpected external TCP connection from gateway')
except OSError as exc:
    print(f'PASS external TCP/443 unavailable from gateway: {type(exc).__name__}')
"""
    subprocess.run([
        "kubectl", "--kubeconfig", str(args.kubeconfig.resolve()), "--context",
        "kind-idea-validator", "-n", "idea-validator", "exec", "deploy/gateway",
        "--", "python", "-c", program,
    ], check=True)

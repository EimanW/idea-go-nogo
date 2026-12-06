"""Kubernetes evaluation entry point for a shell-free runtime."""

from pathlib import Path
import subprocess
import sys

from .check_report import check
from .harness import ROOT


def main() -> int:
    output = Path("/tmp/eval/latest.json")
    completed = subprocess.run(
        [sys.executable, "-m", "jobs.evaluation.harness", "--output", str(output)], check=False,
    )
    if output.exists():
        print(output.read_text(), flush=True)
    if completed.returncode:
        return completed.returncode
    return check(ROOT / "eval/results/baseline.json", output)


if __name__ == "__main__":
    raise SystemExit(main())

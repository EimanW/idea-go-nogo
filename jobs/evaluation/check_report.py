"""Compare a current evaluation with its stored regression baseline."""

import argparse
import json
from pathlib import Path


def check(baseline_path: Path, result_path: Path) -> int:
    baseline, result = (json.loads(path.read_text()) for path in (baseline_path, result_path))
    failures = []
    for behavior, required in baseline["behavior"].items():
        if required and not result["behavior"].get(behavior):
            failures.append(f"behavior check failed: {behavior}")
    if baseline["mode"] == "live":
        if result["mode"] != "live" or result["cases"] != baseline["cases"]:
            failures.append("the live labelled set is incomplete")
        if result["live_scored_cases"] < baseline["live_scored_cases"]:
            failures.append("fewer labelled cases received a successful M10 response")
        if result["agreement"] < baseline["agreement"]:
            failures.append("verdict agreement fell below the baseline")
        if result["false_gos"] > baseline["false_gos"]:
            failures.append("false GO count exceeded the baseline")
    if failures:
        print("\n".join(failures))
        return 1
    print("Evaluation met the baseline.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("result", type=Path)
    args = parser.parse_args()
    return check(args.baseline, args.result)


if __name__ == "__main__":
    raise SystemExit(main())

"""Extract MLX loss lines and plot without loading a model."""

import argparse
import csv
import re
from pathlib import Path


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--log", required=True)
    p.add_argument("--name", default="0.5b")
    p.add_argument("--force", action="store_true")
    args = p.parse_args()
    base = Path(__file__).resolve().parents[1] / "results"
    csv_path = base / f"train_loss_{args.name}.csv"
    png_path = base / f"loss_{args.name}.png"
    rows = []
    for line in Path(args.log).read_text().splitlines():
        clean = re.sub(r"\x1b\[[0-9;]*m", "", line)
        match = re.search(r"Iter (\d+): (Train|Val) loss ([\d.]+)", clean)
        if match:
            rows.append((int(match[1]), match[2].lower(), float(match[3])))
            continue
        val = re.match(r"\s*(\d+)\s+val\s+([\d.]+)\s", clean)
        train = re.match(r"\s*(\d+)\s+([\d.]+)\s+[▼▲]", clean)
        if val:
            rows.append((int(val[1]), "val", float(val[2])))
        elif train:
            rows.append((int(train[1]), "train", float(train[2])))
    if not rows:
        raise SystemExit("No loss lines found")
    if not args.force and csv_path.exists() and png_path.exists():
        with csv_path.open() as f:
            old = list(csv.reader(f))[1:]
        if (
            old == [[str(v) for v in row] for row in rows]
            and png_path.stat().st_size > 1000
        ):
            return
    with csv_path.open("w") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["iteration", "split", "loss"])
        writer.writerows(rows)
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    for split in ("train", "val"):
        pairs = [(i, loss) for i, s, loss in rows if s == split]
        if pairs:
            plt.plot(*zip(*pairs), label=split)
    plt.xlabel("Iteration")
    plt.ylabel("Cross-entropy loss")
    plt.title("MLX LoRA: " + args.name)
    plt.legend()
    plt.tight_layout()
    plt.savefig(png_path, dpi=150)


if __name__ == "__main__":
    main()

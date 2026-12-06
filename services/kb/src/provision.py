"""Build/setup-only fetch of the pinned model and tokenizer."""

import argparse
import hashlib
from pathlib import Path
from urllib.request import urlopen

from .model import MODEL_FILE, MODEL_NAME, MODEL_REVISION, MODEL_SHA256, TOKENIZER_SHA256


def provision(destination: Path) -> None:
    for filename, checksum in ((MODEL_FILE, MODEL_SHA256), ("tokenizer.json", TOKENIZER_SHA256)):
        target = destination / filename
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists() and hashlib.sha256(target.read_bytes()).hexdigest() == checksum:
            continue
        url = f"https://huggingface.co/{MODEL_NAME}/resolve/{MODEL_REVISION}/{filename}"
        with urlopen(url, timeout=90) as response:
            payload = response.read(30_000_000)
        if hashlib.sha256(payload).hexdigest() != checksum:
            raise ValueError(f"checksum mismatch for {filename}")
        temporary = target.with_suffix(".tmp")
        temporary.write_bytes(payload)
        temporary.replace(target)
        print(f"Provisioned {filename}", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    provision(parser.parse_args().destination)

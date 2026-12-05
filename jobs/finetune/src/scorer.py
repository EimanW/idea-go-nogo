"""Optional Mac-local inference wrapper for the per-dimension contract."""

import json
import os
from pathlib import Path

from .core import extract_json, messages_for

BASE = Path(__file__).resolve().parents[1]


def score_idea(
    idea: dict, evidence: list[dict], profile: dict, dimension: str
) -> dict | None:
    selection = BASE / "results/best_model.json"
    if not selection.exists():
        return None
    best = json.loads(selection.read_text())
    adapter = Path(
        os.environ.get("M10_ADAPTER_PATH", str(BASE.parents[1] / best["adapter"]))
    )
    if not (adapter / "adapters.safetensors").exists():
        return None
    try:
        from huggingface_hub import snapshot_download
        from mlx_lm import generate, load
        from mlx_lm.sample_utils import make_sampler

        model_path = snapshot_download(best["model"], local_files_only=True)
        model, tokenizer = load(model_path, adapter_path=str(adapter))
        prompt = tokenizer.apply_chat_template(
            messages_for(idea, profile, evidence, dimension),
            tokenize=False,
            add_generation_prompt=True,
        )
        text = generate(
            model,
            tokenizer,
            prompt=prompt,
            max_tokens=220,
            sampler=make_sampler(temp=0),
        )
        return extract_json(text, {e["evidence_id"] for e in evidence}, dimension)
    except (ImportError, OSError, ValueError, RuntimeError):
        return None

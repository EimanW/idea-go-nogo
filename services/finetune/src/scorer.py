"""Experimental local inference; unavailable weights or malformed output abstain."""

import json
import logging
import os
import threading
from pathlib import Path
from typing import Any

from .core import SYSTEM, Scores, extract_json

BASE = Path(__file__).resolve().parents[1]
_CACHE: dict[tuple[str, str, int], tuple[Any, Any]] = {}
_LOCK = threading.Lock()
LOGGER = logging.getLogger(__name__)


def score_idea(title: str, description: str, profile: dict[str, Any]) -> Scores | None:
    """Return six score/reason entries, or None. No implicit network downloads."""
    selected = BASE / "results/best_model.json"
    settings = json.loads(selected.read_text()) if selected.exists() else {}
    adapter = Path(
        os.environ.get(
            "M10_ADAPTER_PATH", settings.get("adapter", str(BASE / "adapters/llama1b"))
        )
    )
    if not adapter.is_absolute():
        adapter = BASE.parents[1] / adapter
    model_id = os.environ.get(
        "M10_MODEL", settings.get("model", "mlx-community/Llama-3.2-1B-Instruct-4bit")
    )
    if not (adapter / "adapters.safetensors").is_file():
        return None
    try:
        from huggingface_hub import snapshot_download
        from mlx_lm import generate, load
        from mlx_lm.sample_utils import make_sampler

        model_path = (
            str(Path(model_id))
            if Path(model_id).is_dir()
            else snapshot_download(model_id, local_files_only=True)
        )
        with _LOCK:
            key = (
                model_path,
                str(adapter),
                (adapter / "adapters.safetensors").stat().st_mtime_ns,
            )
            if key not in _CACHE:
                _CACHE.clear()
                _CACHE[key] = load(model_path, adapter_path=str(adapter))
            model, tokenizer = _CACHE[key]
            messages = [
                {"role": "system", "content": SYSTEM},
                {
                    "role": "user",
                    "content": json.dumps(
                        {
                            "idea": {"title": title, "description": description},
                            "profile": profile,
                        },
                        sort_keys=True,
                    ),
                },
            ]
            prompt = tokenizer.apply_chat_template(
                messages, tokenize=False, add_generation_prompt=True
            )
            return extract_json(
                generate(
                    model,
                    tokenizer,
                    prompt=prompt,
                    max_tokens=400,
                    sampler=make_sampler(temp=0),
                    verbose=False,
                )
            )
    except (ImportError, OSError, ValueError, RuntimeError):
        LOGGER.warning("M10 local scorer unavailable or generation failed")
        return None

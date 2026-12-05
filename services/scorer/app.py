"""CPU-only serving for the offline M10 rubric model."""

import json
import math
import os
import sys
import threading
from pathlib import Path

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, ConfigDict, Field

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "finetune"))
from src.core import DIMS, SYSTEM

app = FastAPI(title="M10 rubric model")
_LOCK = threading.Lock()
_MODEL = None


class ScoreRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=1, max_length=300)
    description: str = Field(min_length=1, max_length=6000)
    profile: dict


def normalize(text: str) -> dict | None:
    """Extract first object and normalize finite numeric scores, half-up rounding."""
    if not isinstance(text, str):
        return None
    try:
        obj, _ = json.JSONDecoder().raw_decode(text[text.index("{") :])
        if not isinstance(obj, dict) or set(obj) != set(DIMS):
            return None
        result = {}
        for dim in DIMS:
            item = obj[dim]
            if not isinstance(item, dict) or set(item) != {"score", "reason"}:
                return None
            score, reason = item["score"], item["reason"]
            if (
                isinstance(score, bool)
                or not isinstance(score, (int, float))
                or not math.isfinite(score)
                or not isinstance(reason, str)
                or not reason.strip()
            ):
                return None
            result[dim] = {
                "score": math.floor(min(5.0, max(1.0, score)) * 2 + 0.5) / 2,
                "reason": reason.strip(),
            }
        return result
    except (ValueError, TypeError, KeyError):
        return None


def generate(messages):
    global _MODEL
    path = os.environ.get("MODEL_PATH", "/models/m10-rubric.gguf")
    if not Path(path).exists():
        raise HTTPException(503, "Model file unavailable")
    backend = os.environ.get("MODEL_BACKEND", "gguf")
    if backend == "gguf":
        from llama_cpp import Llama

        if _MODEL is None:
            _MODEL = Llama(
                model_path=path,
                n_ctx=2048,
                n_gpu_layers=0,
                chat_format=os.environ.get("MODEL_CHAT_FORMAT", "llama-3"),
                n_threads=int(os.environ.get("MODEL_THREADS", "4")),
                verbose=False,
            )
        output = _MODEL.create_chat_completion(
            messages=messages, temperature=0, max_tokens=400
        )
        return output["choices"][0]["message"]["content"]
    if backend == "transformers":
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer

        if _MODEL is None:
            _MODEL = (
                AutoTokenizer.from_pretrained(path, local_files_only=True),
                AutoModelForCausalLM.from_pretrained(
                    path, local_files_only=True, dtype=torch.float32
                ).eval(),
            )
        tokenizer, model = _MODEL
        inputs = tokenizer.apply_chat_template(
            messages, add_generation_prompt=True, return_tensors="pt", return_dict=True
        )
        with torch.inference_mode():
            output = model.generate(**inputs, max_new_tokens=400, do_sample=False)
        return tokenizer.decode(
            output[0, inputs["input_ids"].shape[1] :], skip_special_tokens=True
        )
    raise HTTPException(503, "Unsupported model backend")


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/ready")
def ready():
    if not Path(os.environ.get("MODEL_PATH", "/models/m10-rubric.gguf")).exists():
        raise HTTPException(503, "Model file unavailable")
    return {"status": "ready"}


@app.post("/score")
def score(request: ScoreRequest):
    messages = [
        {"role": "system", "content": SYSTEM},
        {
            "role": "user",
            "content": json.dumps(
                {
                    "idea": {
                        "title": request.title,
                        "description": request.description,
                    },
                    "profile": request.profile,
                },
                sort_keys=True,
            ),
        },
    ]
    with _LOCK:
        for attempt in range(2):
            text = generate(messages)
            result = normalize(text)
            if result is not None:
                return result
            if attempt == 0:
                messages += [
                    {"role": "assistant", "content": text or ""},
                    {
                        "role": "user",
                        "content": "Return only the required six-dimension JSON "
                        "object. Each dimension needs a numeric score and a short reason.",
                    },
                ]
    raise HTTPException(422, "Model returned invalid rubric JSON after two attempts")

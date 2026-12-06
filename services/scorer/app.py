"""Evidence-backed CPU scorer with validated retry and explicit abstention."""

import json
import logging
import os
import sys
import threading
import urllib.error
from collections import Counter
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, ConfigDict, model_validator

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "jobs/finetune"))
from src.core import Dimension, abstain, extract_json, messages_for
from src.hosted import generate as hosted_generate
from src.hosted import provider

LOGGER = logging.getLogger("scorer")
_LOCK = threading.Lock()
_MODEL = None
_BACKEND = None


def load_model():
    global _MODEL, _BACKEND
    path = os.environ.get("MODEL_PATH", "/models/m10-rubric.gguf")
    if not Path(path).exists():
        raise FileNotFoundError("Model volume unavailable")
    _BACKEND = os.environ.get("MODEL_BACKEND", "gguf")
    if _BACKEND == "gguf":
        from llama_cpp import Llama

        _MODEL = Llama(
            model_path=path,
            n_ctx=2048,
            n_gpu_layers=0,
            chat_format=os.environ.get("MODEL_CHAT_FORMAT", "llama-3"),
            n_threads=int(os.environ.get("MODEL_THREADS", "4")),
            verbose=False,
        )
    elif _BACKEND == "transformers":
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer

        _MODEL = (
            AutoTokenizer.from_pretrained(path, local_files_only=True),
            AutoModelForCausalLM.from_pretrained(
                path, local_files_only=True, dtype=torch.float32
            ).eval(),
        )
    else:
        raise ValueError("Unsupported MODEL_BACKEND")


@asynccontextmanager
async def lifespan(app):
    try:
        load_model()
    except (ImportError, OSError, RuntimeError, ValueError):
        LOGGER.error("Model loading failed; readiness remains false", exc_info=False)
    yield


app = FastAPI(title="M10 evidence scorer", lifespan=lifespan)


class ScoreRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    rubric: str
    idea: dict
    evidence: list[dict]
    profile: dict
    dimension: Dimension

    @model_validator(mode="after")
    def validate_request(self):
        if self.rubric != f"{self.dimension.value}@v1":
            raise ValueError("Rubric must match dimension@v1")
        if not all(
            isinstance(self.idea.get(k), str) and self.idea[k].strip()
            for k in ("title", "description")
        ):
            raise ValueError("Idea requires title and description")
        for key in ("hours_per_week", "weeks_available", "team_size", "skills", "goal"):
            if key not in self.profile:
                raise ValueError("Missing profile field: " + key)
        if not isinstance(self.profile["skills"], list) or not all(
            isinstance(v, str) for v in self.profile["skills"]
        ):
            raise ValueError("skills must be a string list")
        ids = []
        for card in self.evidence:
            if not all(
                isinstance(card.get(k), str) and card[k]
                for k in ("evidence_id", "quote", "source", "url")
            ):
                raise ValueError("Evidence requires evidence_id, quote, source, url")
            ids.append(card["evidence_id"])
        if len(ids) != len(set(ids)):
            raise ValueError("Duplicate evidence ids")
        return self


def unique_evidence_excerpts(evidence):
    excerpts = {
        card["evidence_id"]: card["quote"].strip()[:200].rstrip()
        for card in evidence
    }
    counts = Counter(excerpts.values())
    return {identifier: quote for identifier, quote in excerpts.items() if quote and counts[quote] == 1}


def gguf_score_grammar(excerpts):
    # Encode each JSON string as a grammar literal so JSON's own escapes remain intact.
    def literal(value):
        return json.dumps(json.dumps(value, ensure_ascii=True))

    options = [r'"null" reason json-string confidence citations "[" ws "]"']
    options.extend(
        f'number reason {literal(quote)} confidence citations "[" ws {literal(identifier)} ws "]"'
        for identifier, quote in excerpts.items()
    )
    root = r'root ::= "{" ws "\"score\"" ws ":" ws answer ws "}" ws'
    return root + "\nanswer ::= " + " | ".join(options) + r'''
reason ::= ws "," ws "\"reason\"" ws ":" ws
confidence ::= ws "," ws "\"confidence\"" ws ":" ws number
citations ::= ws "," ws "\"evidence_ids\"" ws ":" ws
number ::= "-"? ("0" | [1-9] [0-9]*) ("." [0-9]+)? ([eE] [-+]? [0-9]+)?
json-string ::= "\"" ([^"\\\x00-\x1f] | "\\" (["\\/bfnrt] | "u" [0-9a-fA-F]{4}))* "\""
ws ::= [ \t\n\r]*
'''


def generate(messages, excerpts=None):
    if _MODEL is None:
        raise RuntimeError("Model not loaded")
    if _BACKEND == "gguf":
        from llama_cpp import LlamaGrammar

        result = _MODEL.create_chat_completion(
            messages=messages,
            temperature=0,
            max_tokens=220,
            grammar=LlamaGrammar.from_string(gguf_score_grammar(excerpts or {}), verbose=False),
        )
        return result["choices"][0]["message"]["content"]
    import torch

    tokenizer, model = _MODEL
    inputs = tokenizer.apply_chat_template(
        messages, add_generation_prompt=True, return_tensors="pt", return_dict=True
    )
    with torch.inference_mode():
        output = model.generate(**inputs, max_new_tokens=220, do_sample=False)
    return tokenizer.decode(
        output[0, inputs["input_ids"].shape[1] :], skip_special_tokens=True
    )


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/ready")
def ready():
    if _MODEL is None:
        raise HTTPException(503, "Model not loaded")
    return {"status": "ready", "model": "scorer-lora@v1"}


@app.post("/score")
def score(request: ScoreRequest):
    dimension = request.dimension.value
    evidence = request.evidence
    excerpts = unique_evidence_excerpts(evidence) if _BACKEND == "gguf" else {}
    if _BACKEND == "gguf":
        evidence = [{**card, "quote": f"{dimension}: {card['quote']}"} for card in evidence]
    messages = messages_for(request.idea, request.profile, evidence, dimension)
    if _BACKEND == "gguf":
        messages[0]["content"] += (
            " Cite the one supplied evidence item with the most direct support."
            " Use the verbatim start of that quote as reason. If no supplied evidence supports this dimension,"
            " return score null and evidence_ids []."
        )
    allowed = {e["evidence_id"] for e in request.evidence}
    result = None
    with _LOCK:
        for attempt in range(2):
            try:
                text = generate(messages, excerpts) if _BACKEND == "gguf" else generate(messages)
            except (ValueError, RuntimeError, OSError):
                text = ""
                LOGGER.warning("local_generation_failed attempt=%s", attempt + 1)
            result = extract_json(text, allowed, dimension)
            if result and _BACKEND == "gguf" and result["score"] is not None:
                citations = result["evidence_ids"]
                if len(citations) != 1 or excerpts.get(citations[0]) != result["reason"]:
                    result = None
            if result is not None:
                break
            LOGGER.warning("invalid_local_output retry=%s", attempt == 0)
            if attempt == 0:
                messages += [
                    {"role": "assistant", "content": text or ""},
                    {
                        "role": "user",
                        "content": "Return JSON with score (0–5 in half steps or null), "
                        "confidence (0–1), evidence_ids (only supplied ids), and reason. "
                        "Without supporting evidence return score null and evidence_ids [].",
                    },
                ]
        if result is None and provider():
            LOGGER.warning("fallback=hosted provider=%s", provider())
            try:
                result = extract_json(
                    hosted_generate(messages, require_pricing=False)["text"],
                    allowed,
                    dimension,
                )
            except (OSError, ValueError, KeyError, RuntimeError, urllib.error.URLError):
                # Avoid logging exception bodies, which can contain provider payloads or credentials.
                LOGGER.warning("hosted_fallback_failed")
        if result is None:
            LOGGER.warning("fallback=abstain dimension=%s", dimension)
            result = abstain()
    return {**result, "rubric_version": request.rubric, "model": "scorer-lora@v1"}

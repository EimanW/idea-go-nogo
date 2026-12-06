"""Optional local Apple Silicon runtime for the same M10 scoring contract."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from importlib import import_module
import os
from typing import Any

from fastapi import FastAPI

m10: Any = import_module("services.scorer.app")


def load_mlx() -> None:
    mlx_lm = import_module("mlx_lm")
    sampler = import_module("mlx_lm.sample_utils").make_sampler(temp=0.0)
    model, tokenizer = mlx_lm.load(os.environ["MLX_MODEL_DIR"])

    def generate(messages: list[dict[str, str]]) -> str:
        prompt = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
        return str(mlx_lm.generate(model, tokenizer, prompt, max_tokens=220, sampler=sampler))

    m10._MODEL = model
    m10.generate = generate
    m10.provider = lambda: None


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    load_mlx()
    yield


app = FastAPI(title="M10 scorer on local MLX", lifespan=lifespan)
app.add_api_route("/health", m10.health, methods=["GET"])
app.add_api_route("/ready", m10.ready, methods=["GET"])


@app.post("/score")
async def score(request: m10.ScoreRequest) -> dict[str, Any]:
    result = dict(m10.score(request))
    result["model"] = "scorer-lora@v1-mlx"
    return result

"""Optional hosted drafting/evaluation; keys are read from environment, never logged."""

import json
import os
import time
import urllib.request
from urllib.parse import quote

KEYS = {
    "gemini": "GEMINI_API_KEY",
    "openai": "OPENAI_API_KEY",
    "anthropic": "ANTHROPIC_API_KEY",
}
DEFAULT_MODELS = {
    "gemini": "gemini-3.5-flash-lite",
    "openai": "gpt-4.1-mini",
    "anthropic": "claude-3-5-haiku-latest",
}


def provider():
    return next((name for name, key in KEYS.items() if os.environ.get(key)), None)


def model_name(selected):
    return os.environ.get("M10_HOSTED_MODEL", DEFAULT_MODELS[selected])


def generate(messages, *, require_pricing=True):
    selected = provider()
    if not selected:
        raise RuntimeError("No hosted API key")
    input_rate = os.environ.get("M10_HOSTED_INPUT_USD_PER_MILLION")
    output_rate = os.environ.get("M10_HOSTED_OUTPUT_USD_PER_MILLION")
    pricing = None
    if input_rate is not None and output_rate is not None:
        pricing = {"input": float(input_rate), "output": float(output_rate)}
    elif require_pricing:
        raise ValueError("Set input and output token prices for hosted evaluation")
    start = time.monotonic()
    model = model_name(selected)
    if selected == "openai":
        url = "https://api.openai.com/v1/chat/completions"
        payload = {
            "model": model,
            "messages": messages,
            "temperature": 0,
            "max_tokens": 300,
        }
        headers = {"Authorization": "Bearer " + os.environ["OPENAI_API_KEY"]}
    elif selected == "anthropic":
        url = "https://api.anthropic.com/v1/messages"
        payload = {
            "model": model,
            "system": messages[0]["content"],
            "messages": messages[1:],
            "temperature": 0,
            "max_tokens": 300,
        }
        headers = {
            "x-api-key": os.environ["ANTHROPIC_API_KEY"],
            "anthropic-version": "2023-06-01",
        }
    else:
        url = (
            "https://generativelanguage.googleapis.com/v1beta/models/"
            + quote(model, safe="")
            + ":generateContent"
        )
        payload = {
            "systemInstruction": {"parts": [{"text": messages[0]["content"]}]},
            "contents": [
                {
                    "role": "model" if m["role"] == "assistant" else "user",
                    "parts": [{"text": m["content"]}],
                }
                for m in messages[1:]
            ],
            "generationConfig": {"temperature": 0, "maxOutputTokens": 1024},
        }
        headers = {"x-goog-api-key": os.environ["GEMINI_API_KEY"]}
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode(),
        headers={**headers, "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=120) as response:
        data = json.loads(response.read())
    usage = data["usageMetadata"] if selected == "gemini" else data["usage"]
    if selected == "openai":
        text = data["choices"][0]["message"]["content"]
        input_tokens, output_tokens = usage["prompt_tokens"], usage["completion_tokens"]
    elif selected == "anthropic":
        text = "".join(b["text"] for b in data["content"] if b["type"] == "text")
        input_tokens, output_tokens = usage["input_tokens"], usage["output_tokens"]
    else:
        candidates = data.get("candidates") or [{}]
        parts = candidates[0].get("content", {}).get("parts", [])
        text = "".join(
            part.get("text", "") for part in parts if not part.get("thought")
        )
        input_tokens = usage["promptTokenCount"]
        output_tokens = usage.get("candidatesTokenCount", 0) + usage.get(
            "thoughtsTokenCount", 0
        )
    return {
        "text": text,
        "latency_seconds": time.monotonic() - start,
        "cost_usd": (
            input_tokens * pricing["input"] + output_tokens * pricing["output"]
        )
        / 1e6
        if pricing
        else None,
        "usage": {"input_tokens": input_tokens, "output_tokens": output_tokens},
        "pricing_usd_per_million": pricing,
        "model": model,
    }

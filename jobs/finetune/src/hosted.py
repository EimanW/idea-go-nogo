"""Optional hosted drafting/evaluation; keys are read from environment, never logged."""

import json
import os
import time
import urllib.request


def provider():
    return (
        "openai"
        if os.environ.get("OPENAI_API_KEY")
        else "anthropic"
        if os.environ.get("ANTHROPIC_API_KEY")
        else None
    )


def generate(messages):
    selected = provider()
    if not selected:
        raise RuntimeError("No hosted API key")
    # Explicit prices avoid silently assuming stale provider rates.
    input_price = float(os.environ["M10_HOSTED_INPUT_USD_PER_MILLION"])
    output_price = float(os.environ["M10_HOSTED_OUTPUT_USD_PER_MILLION"])
    start = time.monotonic()
    if selected == "openai":
        model = os.environ.get("M10_HOSTED_MODEL", "gpt-4.1-mini")
        url = "https://api.openai.com/v1/chat/completions"
        payload = {
            "model": model,
            "messages": messages,
            "temperature": 0,
            "max_tokens": 300,
        }
        headers = {"Authorization": "Bearer " + os.environ["OPENAI_API_KEY"]}
    else:
        model = os.environ.get("M10_HOSTED_MODEL", "claude-3-5-haiku-latest")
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
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode(),
        headers={**headers, "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=120) as response:
        data = json.loads(response.read())
    usage = data["usage"]
    if selected == "openai":
        text = data["choices"][0]["message"]["content"]
        input_tokens, output_tokens = usage["prompt_tokens"], usage["completion_tokens"]
    else:
        text = "".join(b["text"] for b in data["content"] if b["type"] == "text")
        input_tokens, output_tokens = usage["input_tokens"], usage["output_tokens"]
    return {
        "text": text,
        "latency_seconds": time.monotonic() - start,
        "cost_usd": (input_tokens * input_price + output_tokens * output_price) / 1e6,
        "usage": {"input_tokens": input_tokens, "output_tokens": output_tokens},
        "pricing_usd_per_million": {"input": input_price, "output": output_price},
        "model": model,
    }

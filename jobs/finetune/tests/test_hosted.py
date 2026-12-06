import io
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src import hosted


def test_gemini_request_and_token_cost(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setenv("M10_HOSTED_MODEL", "gemini-test")
    monkeypatch.setenv("M10_HOSTED_INPUT_USD_PER_MILLION", "1")
    monkeypatch.setenv("M10_HOSTED_OUTPUT_USD_PER_MILLION", "2")

    def fake_open(request, timeout):
        assert request.full_url.endswith("/gemini-test:generateContent")
        assert "test-key" not in request.full_url
        payload = json.loads(request.data)
        assert payload["systemInstruction"]["parts"] == [{"text": "system prompt"}]
        assert [part["role"] for part in payload["contents"]] == [
            "user",
            "model",
            "user",
        ]
        return io.BytesIO(
            json.dumps(
                {
                    "candidates": [
                        {
                            "content": {
                                "parts": [
                                    {"text": "hidden", "thought": True},
                                    {"text": "{}"},
                                ]
                            }
                        }
                    ],
                    "usageMetadata": {
                        "promptTokenCount": 100,
                        "candidatesTokenCount": 20,
                        "thoughtsTokenCount": 30,
                    },
                }
            ).encode()
        )

    monkeypatch.setattr(hosted.urllib.request, "urlopen", fake_open)
    result = hosted.generate(
        [
            {"role": "system", "content": "system prompt"},
            {"role": "user", "content": "idea"},
            {"role": "assistant", "content": "bad output"},
            {"role": "user", "content": "try again"},
        ]
    )
    assert result["text"] == "{}"
    assert result["usage"] == {"input_tokens": 100, "output_tokens": 50}
    assert result["cost_usd"] == 0.0002

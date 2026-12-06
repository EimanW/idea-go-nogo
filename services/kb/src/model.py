"""Local MiniLM inference shared by the API and ingestion."""

import hashlib
import os
from pathlib import Path
from typing import Protocol, cast

import numpy as np
import onnxruntime as ort  # type: ignore[import-untyped]
from tokenizers import Tokenizer  # type: ignore[import-untyped]

MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
MODEL_REVISION = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
MODEL_FILE = "onnx/model_quint8_avx2.onnx"
MODEL_SHA256 = "b941bf19f1f1283680f449fa6a7336bb5600bdcd5f84d10ddc5cd72218a0fd21"
TOKENIZER_SHA256 = "be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037"
MODEL_KEY = f"{MODEL_NAME}@{MODEL_REVISION}:{MODEL_FILE}:mean-l2-v1"
DIMENSIONS = 384
MAX_TOKENS = 256
BATCH_SIZE = 32


class Embedder(Protocol):
    def encode(self, texts: list[str]) -> list[list[float]]: ...


def model_directory() -> Path:
    return Path(os.environ.get("KB_MODEL_DIR", "/models/minilm"))


class MiniLM:
    def __init__(self, directory: Path) -> None:
        weights = directory / MODEL_FILE
        with weights.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != MODEL_SHA256:
                raise ValueError("MiniLM weight checksum mismatch")
        if hashlib.sha256((directory / "tokenizer.json").read_bytes()).hexdigest() != TOKENIZER_SHA256:
            raise ValueError("MiniLM tokenizer checksum mismatch")
        self.tokenizer = Tokenizer.from_file(str(directory / "tokenizer.json"))
        self.tokenizer.enable_padding(pad_id=0, pad_token="[PAD]")
        self.tokenizer.enable_truncation(max_length=MAX_TOKENS)
        options = ort.SessionOptions()
        options.intra_op_num_threads = int(os.environ.get("KB_MODEL_THREADS", "2"))
        options.inter_op_num_threads = 1
        self.session = ort.InferenceSession(
            str(weights), sess_options=options, providers=["CPUExecutionProvider"]
        )

    def encode(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        tokens = self.tokenizer.encode_batch(texts)
        mask = np.asarray([token.attention_mask for token in tokens], dtype=np.int64)
        inputs = {
            "input_ids": np.asarray([token.ids for token in tokens], dtype=np.int64),
            "attention_mask": mask,
            "token_type_ids": np.asarray([token.type_ids for token in tokens], dtype=np.int64),
        }
        hidden = self.session.run(["last_hidden_state"], inputs)[0]
        pooled = (hidden * mask[:, :, None]).sum(axis=1) / mask.sum(axis=1, keepdims=True)
        normalized = pooled / np.maximum(np.linalg.norm(pooled, axis=1, keepdims=True), 1e-12)
        return cast(list[list[float]], normalized.astype(np.float32).tolist())

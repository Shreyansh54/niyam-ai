"""Local MiniLM embeddings with mean pooling over non-padding tokens."""
import logging
from pathlib import Path

import numpy as np
import onnxruntime as ort
import requests
from tokenizers import Tokenizer

REVISION = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
MODEL = "sentence-transformers/all-MiniLM-L6-v2"


def asset(name: str, model: str = MODEL, revision: str = REVISION) -> Path:
    path = Path.home() / ".cache/niyam" / revision / name
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        logging.info("Downloading %s", name)
        response = requests.get(f"https://huggingface.co/{model}/resolve/{revision}/{name}", timeout=120)
        response.raise_for_status()
        temp = path.with_suffix(".part")
        temp.write_bytes(response.content)
        temp.replace(path)
    return path


class Encoder:
    def __init__(self) -> None:
        self.tokenizer = Tokenizer.from_file(str(asset("tokenizer.json")))
        self.tokenizer.enable_truncation(max_length=256, stride=32)
        self.tokenizer.enable_padding()
        options = ort.SessionOptions()
        options.intra_op_num_threads = 4
        self.model = ort.InferenceSession(str(asset("onnx/model_qint8_arm64.onnx")),
                                          options, providers=["CPUExecutionProvider"])

    def encode(self, texts: list[str]) -> np.ndarray:
        # Encode overlapping windows for long paragraphs, keeping one citation.
        windows = []
        owners = []
        for i, text in enumerate(texts):
            tokens = self.tokenizer.encode(text)
            for part in [tokens, *tokens.overflowing]:
                windows.append(part.ids)
                owners.append(i)
        vectors = np.zeros((len(texts), 384), dtype=np.float32)
        order = sorted(range(len(windows)), key=lambda j: len(windows[j]))
        for start in range(0, len(order), 24):
            batch = order[start:start+24]
            ids = np.zeros((len(batch), len(windows[batch[-1]])), dtype=np.int64)
            for row, j in enumerate(batch):
                ids[row, :len(windows[j])] = windows[j]
            mask = (ids != 0).astype(np.int64)
            output = self.model.run(None, dict(input_ids=ids, attention_mask=mask,
                                               token_type_ids=np.zeros_like(ids)))[0]
            pooled = (output * mask[:, :, None]).sum(axis=1)
            for j, vector in zip(batch, pooled):
                vectors[owners[j]] += vector
        return vectors / np.linalg.norm(vectors, axis=1, keepdims=True)

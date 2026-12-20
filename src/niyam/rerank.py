"""Jointly score each question and candidate passage on the local CPU."""
import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer

from niyam.embeddings import asset

MODEL = "cross-encoder/ms-marco-MiniLM-L6-v2"
REVISION = "233902d25c440f23af6f7d6e94d2946bac0bee0a"


class Reranker:
    def __init__(self) -> None:
        tokenizer = asset("tokenizer.json", MODEL, REVISION)
        self.tokenizer = Tokenizer.from_file(str(tokenizer))
        self.tokenizer.enable_truncation(max_length=512)
        self.tokenizer.enable_padding()
        path = asset("onnx/model_qint8_arm64.onnx", MODEL, REVISION)
        options = ort.SessionOptions()
        options.intra_op_num_threads = 4
        self.model = ort.InferenceSession(str(path), options, providers=["CPUExecutionProvider"])

    def scores(self, query: str, passages: list[str]) -> list[float]:
        scores = []
        for start in range(0, len(passages), 8):
            pairs = [(query, p) for p in passages[start:start + 8]]
            tokens = self.tokenizer.encode_batch(pairs)
            inputs = {
                "input_ids": np.array([t.ids for t in tokens], dtype=np.int64),
                "attention_mask": np.array([t.attention_mask for t in tokens], dtype=np.int64),
                "token_type_ids": np.array([t.type_ids for t in tokens], dtype=np.int64),
            }
            logits = self.model.run(None, inputs)[0]
            scores.extend(logits.flatten().tolist())
        return scores


def table_headers(blocks: list[dict]) -> dict[str, str]:
    """Supply column names to the scorer without changing the cited row."""
    headers = {}
    header = ""
    previous = ""
    for block in blocks:
        if block["kind"] != "row" or block["id"] != previous:
            header = ""
        previous = block["id"]
        if block["kind"] == "row":
            if header:
                headers[block["chunk_id"]] = header
            elif not block["text"][0].isdigit():
                header = block["text"]
    return headers

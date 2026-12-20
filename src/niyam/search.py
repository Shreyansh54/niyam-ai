"""Build or query the local paragraph index from the project root."""
import argparse
import json
import logging
import re

import numpy as np
from rank_bm25 import BM25Okapi

from niyam.chunks import OUT, corpus
from niyam.embeddings import Encoder, REVISION

INDEX = OUT / "index.npz"


def build() -> None:
    chunks = corpus()
    logging.info("Embedding %d blocks from %d notifications", len(chunks),
                 len({c["id"] for c in chunks}))
    vectors = Encoder().encode([f"{c['title']} — {c['text']}" for c in chunks])
    OUT.mkdir(parents=True, exist_ok=True)
    temp = INDEX.with_suffix(".tmp.npz")
    np.savez_compressed(temp, chunks=json.dumps(chunks, ensure_ascii=False),
                        vectors=vectors, revision=REVISION)
    temp.replace(INDEX)
    logging.info("Saved %s", INDEX)


def terms(text: str) -> list[str]:
    return re.findall(r"\w+", text.casefold())


def fuse(lexical: np.ndarray, semantic: np.ndarray) -> dict[int, float]:
    """Reciprocal rank fusion of the best 50 hits from each channel."""
    scores: dict[int, float] = {}
    for channel in (lexical, semantic):
        for rank, idx in enumerate(np.argsort(-channel, kind="stable")[:50], 1):
            if channel[idx] <= 0:
                break
            scores[int(idx)] = scores.get(int(idx), 0.0) + 1 / (60 + rank)
    return scores


def searchable(chunk: dict) -> bool:
    """Keep short numbered clauses and rows, skip standalone front matter."""
    text = chunk["text"]
    if text.casefold() == chunk["title"].casefold():
        return False
    if chunk["position"] <= 2 and text.startswith("RBI/"):
        return False
    return bool(chunk["label"] or chunk["kind"] == "row" or len(terms(text)) >= 8)


class Search:
    def __init__(self) -> None:
        with np.load(INDEX) as data:
            if data["revision"].item() != REVISION:
                raise ValueError("Model changed. Rebuild the index.")
            self.chunks = json.loads(data["chunks"].item())
            self.vectors = data["vectors"]
        keep = [i for i, chunk in enumerate(self.chunks) if searchable(chunk)]
        self.chunks = [self.chunks[i] for i in keep]
        self.vectors = self.vectors[keep]
        self.encoder = Encoder()
        self.bm25 = BM25Okapi([terms(f"{c['circular_number']} {c['title']} {c['text']}")
                              for c in self.chunks])

    def query(self, text: str, limit: int = 5) -> list[dict]:
        tokens = terms(text)
        if not tokens or limit < 1:
            return []
        lexical = self.bm25.get_scores(tokens)
        semantic = self.vectors @ self.encoder.encode([text])[0]
        scores = fuse(lexical, semantic)
        hits = sorted(scores, key=scores.get, reverse=True)[:limit]
        return [dict(self.chunks[i], score=scores[i]) for i in hits]


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--build", action="store_true")
    action.add_argument("--query")
    parser.add_argument("-k", type=int, default=5)
    args = parser.parse_args()
    if args.build:
        build()
    else:
        for hit in Search().query(args.query, args.k):
            print(f"[{hit['chunk_id']}] {hit['circular_number']} · {hit['date']} · {hit['title']}")
            print(hit["text"], hit["source_url"], "", sep="\n")


if __name__ == "__main__":
    main()

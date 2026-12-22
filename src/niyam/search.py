"""Build or query the local paragraph index from the project root."""
import argparse
from datetime import date
from functools import cached_property
import json
import logging
import re

import numpy as np
from rank_bm25 import BM25Okapi

from niyam.rerank import Reranker, table_headers
from niyam.supersession import references, key, status
from niyam.chunks import OUT, corpus, contextual_headers
from niyam.embeddings import Encoder, REVISION

INDEX = OUT / "index.npz"


def build() -> None:
    chunks = corpus()
    logging.info("Embedding %d blocks from %d documents", len(chunks),
                 len({c["id"] for c in chunks}))
    prefixes = contextual_headers(chunks)
    vectors = Encoder().encode([f"{prefixes[c['chunk_id']]} — {c['text']}" for c in chunks])
    OUT.mkdir(parents=True, exist_ok=True)
    temp = INDEX.with_suffix(".tmp.npz")
    np.savez_compressed(temp, chunks=json.dumps(chunks, ensure_ascii=False),
                        vectors=vectors, revision=REVISION, schema=3)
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


def visible_documents(documents: dict[str, dict], cutoff: date, include_superseded: bool) -> set[str]:
    cutoff_iso = cutoff.isoformat()
    visible = set()
    for uid, doc in documents.items():
        if doc["date"] > cutoff_iso:
            continue
        if not include_superseded and doc["status"] == "superseded":
            # Preserve the snapshot status even for a query before replacement.
            full = [edge for edge in doc["superseded_by"] if edge["type"] == "full"]
            if not full or any(
                (edge["effective_date"] or documents[edge["new_id"]]["date"]) <= cutoff_iso
                for edge in full
            ):
                continue
        visible.add(uid)
    return visible


class Search:
    def __init__(self, as_of: date | None = None, rerank: bool = True,
                 include_superseded: bool = False) -> None:
        with np.load(INDEX) as data:
            if "schema" not in data or data["schema"].item() != 3:
                raise ValueError("Rebuild from cleaned text with python -m niyam.search --build")
            if data["revision"].item() != REVISION:
                raise ValueError("Model changed. Rebuild the index.")
            self.blocks = json.loads(data["chunks"].item())
            self.vectors = data["vectors"]
        self.as_of = as_of or date.fromisoformat(max(b["date"] for b in self.blocks))
        self.rerank = rerank
        self.prefixes = contextual_headers(self.blocks)
        self.headers = table_headers(self.blocks)
        docs = {b["id"]: b for b in self.blocks}
        self.links = references(list(docs.values()), self.as_of)
        allowed = visible_documents(docs, self.as_of, include_superseded)
        keep = [i for i, chunk in enumerate(self.blocks)
                if chunk["id"] in allowed and searchable(chunk)]
        self.chunks = [self.blocks[i] for i in keep]
        self.vectors = self.vectors[keep]
        self.encoder = Encoder()
        # Reduce the length penalty for substantive clauses alongside short headings.
        tokens = [terms(f"{c['circular_number']} {self.prefixes[c['chunk_id']]} {c['text']}") for c in self.chunks]
        self.bm25 = BM25Okapi(tokens, b=0.5) if tokens else None

    @cached_property
    def scorer(self) -> Reranker:
        return Reranker()

    def status(self, target: str) -> dict:
        return status(self.blocks, self.links.get(key(target), []), target, self.as_of)

    def passage(self, index: int) -> str:
        hit = self.chunks[index]
        header = self.headers.get(hit["chunk_id"], "")
        return f"{self.prefixes[hit['chunk_id']]} — {header} {hit['text']}"

    def query(self, text: str, limit: int = 5) -> list[dict]:
        tokens = terms(text)
        if not tokens or limit < 1 or self.bm25 is None:
            return []
        lexical = self.bm25.get_scores(tokens)
        semantic = self.vectors @ self.encoder.encode([text])[0]
        scores = fuse(lexical, semantic)
        hits = sorted(scores, key=scores.get, reverse=True)
        if self.rerank and hits:
            hits = hits[:max(20, limit)]
            logits = self.scorer.scores(text, [self.passage(i) for i in hits])
            scores = dict(zip(hits, logits, strict=True))
            hits.sort(key=scores.get, reverse=True)
        hits = hits[:limit]
        return [dict(self.chunks[i], score=scores[i]) for i in hits]


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--build", action="store_true")
    action.add_argument("--query")
    action.add_argument("--status", help="Check an exact superseded circular reference")
    parser.add_argument("--as-of", type=date.fromisoformat)
    parser.add_argument("--no-rerank", action="store_true")
    parser.add_argument("--include-superseded", action="store_true",
                        help="Also search historical documents marked superseded")
    parser.add_argument("-k", type=int, default=5)
    args = parser.parse_args()
    if args.build:
        build()
    else:
        search = Search(args.as_of, not args.no_rerank, args.include_superseded)
        if args.status is not None:
            report = search.status(args.status)
            print(f"Snapshot check as of {search.as_of}")
            print(report["answer"])
            for block in report["citations"]:
                print(f'[{block["chunk_id"]}] {block["quote"]}\n{block["source_url"]}')
            return
        for hit in search.query(args.query, args.k):
            print(f"[{hit['chunk_id']}] {hit['circular_number']} · {hit['date']} · {hit['title']}")
            print(f"{hit['status']} · {hit['doc_type']} · {hit['text_file']}:{hit['line_start']}"
                  f" · label {hit['label'] or 'unnumbered'}")
            print(hit["text"], hit["source_url"], "", sep="\n")


if __name__ == "__main__":
    main()

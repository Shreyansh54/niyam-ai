"""Run the snapshot benchmark or rescore saved predictions without Ollama."""
import argparse
import csv
import json
import logging
import os
import re
from collections import defaultdict
from copy import copy
from pathlib import Path
from statistics import mean
from time import perf_counter

os.environ["RAGAS_DO_NOT_TRACK"] = "true"

from ragas import SingleTurnSample
from ragas.embeddings.base import BaseRagasEmbedding
from ragas.metrics import IDBasedContextPrecision, IDBasedContextRecall
from ragas.metrics.collections import SemanticSimilarity

from niyam.agent import ABSTAIN, DEFAULT_MODEL, build_agent, retrieve_with_context
from niyam.embeddings import Encoder
from niyam.search import Search, OUT


class LocalEmbedding(BaseRagasEmbedding):
    def __init__(self, encoder: Encoder) -> None:
        super().__init__()
        self.encoder = encoder

    def embed_text(self, text: str, **kwargs: object) -> list[float]:
        return self.encoder.encode([text])[0].tolist()

    async def aembed_text(self, text: str, **kwargs: object) -> list[float]:
        return self.embed_text(text)


def questions(search: Search, path: Path = Path("eval/questions.csv")) -> list[dict]:
    with path.open(encoding="utf8", newline="") as stream:
        cases = list(csv.DictReader(stream))
    blocks = {c["chunk_id"]: c for c in search.blocks}
    known = {c["chunk_id"] for c in search.chunks}
    if len({r["id"] for r in cases}) != len(cases):
        raise ValueError("Duplicate question ID")
    if any(case.get("category") == "supersession" for case in cases):
        with Path("data/processed/supersession.csv").open() as links:
            pairs = {(r["old_id"], r["new_id"]) for r in csv.DictReader(links)}
        documents = {ref["id"] for ref in blocks.values()}
    for case in cases:
        if case.get("category") == "supersession":
            old = case["old_id"]
            targets = set(case["reference_doc_id"].split())
            if not old or old not in documents or len(targets) != 1 or not all(
                    (old, target) in pairs for target in targets):
                raise ValueError(f"Unverified supersession pair for {case['id']}")
        ids = set(case["reference_ids"].split())
        if not ids <= known or bool(ids) != bool(case["reference"] and case["reference"] != ABSTAIN):
            raise ValueError(f"Invalid reference or mismatched snapshot for {case['id']}")
        if "evidence" in case:
            validate_sources(case, blocks)
    return cases


def validate_sources(case: dict, blocks: dict[str, dict]) -> None:
    refs = [blocks[key] for key in case["reference_ids"].split()]
    quotes = []
    for ref in refs:
        lines = Path(f"data/processed/text/{ref['id']}.txt").read_text().splitlines()
        quote = "\n".join(lines[ref["line_start"] - 1:ref["line_end"]])
        if quote != ref["text"]:
            raise ValueError(f"Stale index for {ref['chunk_id']}")
        quotes.append(quote)
    if (case["evidence"] != "\n\n".join(quotes)
            or case["reference_doc_id"].split() != [ref["id"] for ref in refs]
            or bool(refs) != bool(case["paragraph_label"])
            or (not refs and case["category"] != "unsupported")):
        raise ValueError(f"Evidence mismatch for {case['id']}")


def predict(search: Search, cases: list[dict], output: Path) -> list[dict]:
    retrieve = retrieve_with_context(search)
    raw = copy(search)
    raw.rerank = False
    trace = []

    def traced(query: str) -> list[dict]:
        hits = retrieve(query)
        trace.append(dict(query=query, hits=[h["chunk_id"] for h in hits]))
        return hits

    traced.status_context = retrieve.status_context
    agent = build_agent(traced)
    predictions = []
    with output.open("w") as stream:
        for case in cases:
            logging.info("Running %s: %s", case["id"], case["question"])
            trace.clear()
            start = perf_counter()
            state = agent.invoke({"question": case["question"]})
            elapsed = perf_counter() - start
            hits = [h["chunk_id"] for h in state["hits"]]
            if hits != trace[-1]["hits"]:
                raise RuntimeError("Final retrieval and scored hits disagree")
            # Replay hybrid retrieval outside the timed invocation for diagnosis.
            candidates = raw.query(trace[-1]["query"], 20)
            row = dict(
                id=case["id"], question=case["question"], answer=state["answer"],
                hits=hits, retrieval=list(trace), seconds=elapsed,
                gate_blocked=state.get("gate_blocked", False),
                pre_rerank=[h["chunk_id"] for h in candidates],
                citations=[c["chunk_id"] for c in state["citations"]],
                attempts=state["attempts"], model=os.getenv("NIYAM_MODEL", DEFAULT_MODEL),
            )
            predictions.append(row)
            print(json.dumps(row, ensure_ascii=False), file=stream, flush=True)
    return predictions


def score(case: dict, row: dict, similarity: SemanticSimilarity) -> dict:
    if (case["id"], case["question"]) != (row["id"], row["question"]):
        raise ValueError("Predictions do not match the question set")
    refs = case["reference_ids"].split()
    abstained = row["answer"] == ABSTAIN and not row["citations"]
    if not refs:
        return {"correct_abstention": abstained}

    hits = row["hits"]
    if "retrieval" in row and row["retrieval"][-1]["hits"] != hits:
        raise ValueError("Scored hits differ from final agent retrieval")
    sample = SingleTurnSample(retrieved_context_ids=hits, reference_context_ids=refs)
    scores = {
        "hit_at_1": bool(set(hits[:1]) & set(refs)),
        "hit_at_5": bool(set(hits[:5]) & set(refs)),
        "ragas_id_precision": IDBasedContextPrecision().single_turn_score(sample),
        "ragas_id_recall": IDBasedContextRecall().single_turn_score(sample),
        "answered": not abstained,
        "gold_citation": bool(row["citations"]) and set(row["citations"]) <= set(refs) & set(hits),
    }
    if not abstained:
        response = re.sub(r"\s*\[\d+:\d+\]$", "", row["answer"])
        scores["ragas_similarity_answered"] = similarity.score(
            reference=case["reference"], response=response).value
    return scores


def verify_reranking(search: Search, rows: list[dict]) -> None:
    """Reconstruct the last retrieval independently from the hybrid pool."""
    raw = copy(search)
    raw.rerank = False
    indices = {c["chunk_id"]: i for i, c in enumerate(search.chunks)}
    for row in rows:
        if row["attempts"] > 1 and "retrieval" not in row:
            raise ValueError("Missing retry query")
        query = row["retrieval"][-1]["query"] if "retrieval" in row else row["question"]
        pool = [h["chunk_id"] for h in raw.query(query, 20)]
        if row.get("pre_rerank", pool) != pool:
            raise ValueError(f"Candidate mismatch for {row['id']}")
        passages = [search.passage(indices[key]) for key in pool]
        logits = dict(zip(pool, search.scorer.scores(query, passages), strict=True))
        if sorted(pool, key=logits.__getitem__, reverse=True)[:5] != row["hits"]:
            raise ValueError(f"Reranking mismatch for {row['id']}")
    logging.info("Verified ordered final hits for %d cases", len(rows))


def summarize(cases: list[dict], rows: list[dict]) -> None:
    groups = defaultdict(list)
    for case, row in zip(cases, rows, strict=True):
        if "review_pass" in row:
            groups[case.get("category", case.get("topic"))].append(row["review_pass"])
    for name, grades in groups.items():
        print(f"{name:28} {sum(grades)}/{len(grades)} reviewed correct")
    if rows and all("seconds" in r for r in rows):
        print(f"Mean agent seconds           {mean(r['seconds'] for r in rows):.3f}")
    for name in sorted({k for r in rows for k in r["scores"]}):
        values = [r["scores"][name] for r in rows if name in r["scores"]]
        print(f"{name:28} {mean(values):.4f}  n={len(values)}")


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--replay", type=Path, help="Rescore a saved JSONL run")
    parser.add_argument("--questions", type=Path, default=Path("eval/questions.csv"))
    parser.add_argument("--output", type=Path)
    parser.add_argument("--verify-reranking", action="store_true")
    parser.add_argument("--model", help="Override NIYAM_MODEL for this Ollama run")
    args = parser.parse_args()
    if args.model:
        if args.replay:
            parser.error("--model requires a fresh run")
        os.environ["NIYAM_MODEL"] = args.model
    search = Search()
    cases = questions(search, args.questions)
    path = args.output or OUT / ("replay.jsonl" if args.replay else "predictions.jsonl")
    if args.replay:
        rows = [json.loads(line) for line in args.replay.read_text().splitlines()]
    else:
        rows = predict(search, cases, path)
    if args.verify_reranking:
        verify_reranking(search, rows)
    metric = SemanticSimilarity(embeddings=LocalEmbedding(search.encoder))
    for case, row in zip(cases, rows, strict=True):
        row["scores"] = score(case, row, metric)
        if "review_pass" in row:
            row["scores"]["reviewed_accuracy"] = row["review_pass"]
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
    logging.info("Saved %s", path)
    summarize(cases, rows)


if __name__ == "__main__":
    main()
